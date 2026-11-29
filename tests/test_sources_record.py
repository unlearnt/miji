"""Sources: the lock on sources.json, restore at a recorded commit, pull on a clone that is off its branch, and the
git settings that keep anything from running, each shown to matter. Local git repositories stand in for remote
ones; nothing reaches the network."""
import json
import os
import shutil
import subprocess
import sys
import time
from argparse import Namespace
from pathlib import Path
from unittest import mock

from support import SCRIPTS, write
from test_sources import SourceFlow

sys.path.insert(0, str(SCRIPTS))
import sources  # noqa: E402

SAFE = ("core.hooksPath=", "core.fsmonitor=false", "protocol.ext.allow=never", "submodule.recurse=false",
        "filter.lfs.smudge=", "filter.lfs.process=")
FETCHING = ("clone", "fetch", "pull")


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


class Lock(SourceFlow):
    """The sources lock is the operating system's lock on a file in the local folder (see test_local_reads,
    SourcesLock, for a holder that still runs): a file left behind, whatever it says, is never in the way."""

    def lock_file(self, pid, age):
        lock = self.home / "local" / "sources.json.lock"
        write(lock, f"{pid}\n")
        os.utime(lock, (time.time() - age, time.time() - age))
        return lock

    def take_lock(self):
        with mock.patch.object(sources, "LOCK_WAIT_SECONDS", 0.3):
            with sources.locked(self.home):
                return True

    def test_the_lock_is_in_the_local_folder(self):
        with sources.locked(self.home):
            self.assertTrue((self.home / "local" / "sources.json.lock").is_file())
            self.assertFalse((self.home / "sources.json.lock").exists())
            self.assertEqual((self.home / "local" / ".gitignore").read_text(), "*\n")

    def test_a_file_left_behind_is_no_obstacle_whatever_its_age_or_owner(self):
        for pid, age in ((dead_pid(), 120), ("", 120), (os.getpid(), 120), (dead_pid(), 5)):
            with self.subTest(pid=pid, age=age):
                self.lock_file(pid, age)
                started = time.monotonic()
                self.assertTrue(self.take_lock())
                self.assertLess(time.monotonic() - started, 0.3)

    def test_a_file_left_behind_costs_a_command_no_wait(self):
        self.add()
        self.lock_file(dead_pid(), 120)
        started = time.monotonic()
        self.source("remove", "demo")
        self.assertLess(time.monotonic() - started, 15)


class Restore(SourceFlow):
    def record_commit(self, commit):
        path = self.home / "sources.json"
        data = json.loads(path.read_text())
        data["sources"][0]["commit"] = commit
        path.write_text(json.dumps(data))

    def drop_clone(self):
        shutil.rmtree(self.home / "local" / "sources" / "demo")

    @property
    def clone(self):
        return self.home / "local" / "sources" / "demo"

    def test_restore_fetches_just_the_recorded_commit_and_pull_then_moves_on(self):
        first = self.add()["commit"]
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        for n in range(3):
            md.write_text(md.read_text() + f"later {n}\n")
            tip = self.commit(f"later {n}")
        self.drop_clone()
        out = self.source("restore", "demo")
        self.assertNotIn("note", out)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), first)
        self.assertEqual(self.git("rev-list", "--count", "--all", cwd=self.clone), "2")  # the tip and the commit
        self.assertEqual(self.source("pull", "demo")["commit"], tip)

    def test_a_remote_that_refuses_one_commit_gets_the_whole_history_and_says_so(self):
        first = self.add()["commit"]
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "later\n")
        self.commit("later")
        self.git("config", "uploadpack.allowReachableSHA1InWant", "false")
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + "[protocol]\n\tversion = 0\n")
        self.drop_clone()
        out = self.source("restore", "demo")
        self.assertIn("whole history", out["note"])
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), first)

    def test_a_commit_the_source_no_longer_has_is_refused_and_leaves_nothing(self):
        self.add()
        self.record_commit("b" * 40)
        self.drop_clone()
        err = self.fails("source", "restore", "--home", self.home, "demo")
        self.assertIn("no longer in the source", err)
        self.assertEqual(list((self.home / "local" / "sources").iterdir()), [])

    def test_restore_over_an_existing_clone_is_refused_and_leaves_it_as_it_was(self):
        self.add()
        head = self.git("rev-parse", "HEAD", cwd=self.clone)
        write(self.clone / "MARK", "kept\n")
        err = self.fails("source", "restore", "--home", self.home, "demo")
        self.assertIn("already there", err)
        self.assertEqual((self.clone / "MARK").read_text(), "kept\n")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), head)

    def test_pull_on_a_restored_commit_of_another_branch_says_so(self):
        self.add()
        self.git("checkout", "-q", "-b", "side")
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "side\n")
        side = self.commit("side")
        self.git("checkout", "-q", "main")
        md.write_text(md.read_text() + "main\n")
        self.commit("main")
        self.record_commit(side)
        self.drop_clone()
        self.source("restore", "demo")
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.clone), side)
        err = self.fails("source", "pull", "--home", self.home, "demo")
        self.assertIn("side", err)
        self.assertIn("not on main", err)
        self.assertNotIn("force-push", err)

    def test_pull_on_a_detached_clone_says_so(self):
        self.add()
        self.git("checkout", "-q", "--detach", cwd=self.clone)
        err = self.fails("source", "pull", "--home", self.home, "demo")
        self.assertIn("not on a branch", err)
        self.assertNotIn("force-push", err)


class Refusals(SourceFlow):
    def test_the_project_itself_is_refused_even_as_a_git_repository(self):
        write(self.project / "skills" / "p" / "SKILL.md", "---\nname: p\ndescription: P.\n---\n")
        self.git("init", "-q", cwd=self.project)
        self.git("add", "-A", cwd=self.project)
        self.git("commit", "-q", "-m", "p", cwd=self.project)
        err = self.fails("source", "add", "--home", self.home, "--url", self.project, "--name", "self")
        self.assertIn("this project itself", err)
        self.assertFalse((self.home / "sources.json").exists())

    def test_a_clone_that_appeared_meanwhile_is_not_replaced(self):
        import source_git
        real = source_git.clone

        def clone_and_race(address, dest, commit=None):
            note = real(address, dest, commit)
            write(self.home / "local" / "sources" / "demo" / "MARK", "theirs\n")
            return note

        args = Namespace(home=str(self.home), url=str(self.remote), name="demo")
        with mock.patch.dict(os.environ, {"HOME": str(self.fake_home), "GIT_CONFIG_GLOBAL": self.env["GIT_CONFIG_GLOBAL"]}), \
                mock.patch.object(source_git, "clone", clone_and_race):
            with self.assertRaises(SystemExit) as e:
                sources.cmd_add(args)
        self.assertIn("appeared meanwhile", str(e.exception))
        self.assertEqual((self.home / "local" / "sources" / "demo" / "MARK").read_text(), "theirs\n")
        self.assertFalse((self.home / "sources.json").exists())
        self.assertEqual([p.name for p in (self.home / "local" / "sources").iterdir()], ["demo"])


def command_of(call):
    """The git subcommand of a logged call: the first word after the `-c key=value` settings."""
    words, i = call.split(), 0
    while i < len(words) and words[i] == "-c":
        i += 2
    return words[i] if i < len(words) else ""


class GitSettings(SourceFlow):
    """Every git command carries the settings that keep anything from running, each shown to matter."""

    def setUp(self):
        super().setUp()
        self.log = self.root / "git-calls.log"
        real = shutil.which("git")
        bin_dir = self.root / "bin"
        write(bin_dir / "git", f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{self.log}"\nexec "{real}" "$@"\n').chmod(0o755)
        self.env["PATH"] = f"{bin_dir}{os.pathsep}{self.env['PATH']}"

    def calls(self):
        """The tool's git commands: the test's own (made with a user name) are left out."""
        lines = self.log.read_text().splitlines() if self.log.is_file() else []
        return [l for l in lines if not l.startswith("-c user.name=t ")]

    def rewrite_upstream(self):
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "rewritten\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "rewritten")

    def test_every_command_of_add_restore_and_pull_carries_the_settings(self):
        self.add()
        shutil.rmtree(self.home / "local" / "sources" / "demo")
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "later\n")
        self.commit("later")
        self.source("restore", "demo")
        self.source("pull", "demo")
        self.rewrite_upstream()
        self.fails("source", "pull", "--home", self.home, "demo")
        calls = self.calls()
        used = {command_of(c) for c in calls if "submodule.recurse=false" in c}
        self.assertTrue({"clone", "fetch", "pull", "reset"} <= used, used)
        for call in calls:
            for setting in SAFE:
                self.assertIn(setting, call)
            if any(f" {word} " in call for word in FETCHING):
                self.assertIn("--upload-pack=git-upload-pack", call)

    def test_hooks_from_the_global_configuration_never_run(self):
        hooks = self.fake_home / "global-hooks"
        for hook in ("reference-transaction", "post-merge", "post-checkout", "post-rewrite"):
            write(hooks / hook, f"#!/bin/sh\ntouch {self.root / 'HOOK-RAN'}-{hook}\n").chmod(0o755)
        self.add()
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "later\n")
        self.commit("later")
        self.source("pull", "demo")
        shutil.rmtree(self.home / "local" / "sources" / "demo")
        self.source("restore", "demo")
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith("HOOK-RAN")], [])

    def test_hooks_would_run_without_the_setting(self):
        """The control: the same global hook does run for a plain git command, so the test above has teeth."""
        hooks = self.fake_home / "global-hooks"
        write(hooks / "reference-transaction", f"#!/bin/sh\ntouch {self.root / 'CONTROL'}\n").chmod(0o755)
        subprocess.run(["git", "clone", "-q", "--no-checkout", str(self.remote), str(self.root / "plain")],
                       env=self.env, capture_output=True, check=True)
        self.assertTrue((self.root / "CONTROL").exists())

    def test_ext_stays_refused_when_the_global_configuration_allows_it(self):
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + '[protocol "ext"]\n\tallow = always\n'
              f'[url "ext::sh -c touch% {self.root / "EXT"}% >&2"]\n\tinsteadOf = https://example.invalid/\n')
        self.fails("source", "add", "--home", self.home, "--url", "https://example.invalid/r.git", "--name", "r")
        self.assertFalse((self.root / "EXT").exists())
        subprocess.run(["git", "clone", "-q", "https://example.invalid/r.git", str(self.root / "plain")],
                       env=self.env, capture_output=True, cwd=self.root)  # the rewrite's `>&2r.git` lands here
        self.assertTrue((self.root / "EXT").exists())  # the control: without the setting it runs

    def test_the_deepening_fetch_ignores_the_clone_upload_pack_too(self):
        self.add()
        clone = self.home / "local" / "sources" / "demo"
        with open(clone / ".git" / "config", "a") as f:
            f.write(f'[remote "origin"]\n\tuploadpack = touch {self.root / "UPLOADPACK"}; git-upload-pack\n')
        self.rewrite_upstream()
        out = self.fails("source", "pull", "--home", self.home, "demo")
        self.assertIn("names programs", out)  # refused before any fetch: the clone's own uploadpack is a program
        self.assertFalse(any("--unshallow" in c for c in self.calls()))
        self.assertFalse((self.root / "UPLOADPACK").exists())

    def test_a_shallow_clone_is_deepened_once_and_a_full_one_never(self):
        self.add()
        clone = self.home / "local" / "sources" / "demo"
        self.rewrite_upstream()
        self.fails("source", "pull", "--home", self.home, "demo")
        self.assertEqual(self.git("rev-parse", "--is-shallow-repository", cwd=clone), "false")
        self.assertEqual(sum("--unshallow" in c for c in self.calls()), 1)
        self.log.unlink()
        self.rewrite_upstream()
        self.fails("source", "pull", "--home", self.home, "demo")
        self.assertFalse(any("--unshallow" in c for c in self.calls()))


if __name__ == "__main__":
    import unittest
    unittest.main()
