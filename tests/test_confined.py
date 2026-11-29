"""A confined run: the harness writes LIVE/miji/CONFINED beside the installed scripts, and every door the reviews
found is shut. The environment does not confine and does not unconfine. A broken confinement file fails closed.
Custom commands, --i-own-this-command and --allow-shell are refused; every path a command is given must be inside
the run; a source must be a local folder inside it, git uses only the file protocol, and a clone whose own
configuration names a program is never used; a page waits only for the stand-in browser. Outside a confined run
nothing changes."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from runner_support import RunnerFlow
from support import REPO, SCRIPTS, SUMMARY, skill_md, write

sys.path.insert(0, str(SCRIPTS))
import confined  # noqa: E402


class Base(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.install_miji(self.live)
        self.outside = self.root / "outside"
        write(self.outside / "realskill" / "SKILL.md", skill_md("realskill", "SECRET-BODY"))
        self.launcher = write(self.root / "person" / "browser", "#!/bin/sh\nexit 0\n")
        self.launcher.chmod(self.launcher.stat().st_mode | stat.S_IXUSR)
        self.env["BROWSER"] = str(self.launcher)
        self.confine()

    def confine(self, roots=None, text=None):
        if text is not None:
            write(self.live / "miji" / "CONFINED", text)
            return
        confined.write(self.live, roots or [self.project, self.fake_home], [REPO, self.root / "real-home"],
                       self.launcher, "0.5")

    def mine(self, *args):
        return self.run_script(self.live / "miji" / "scripts" / "organizer.py", *args)

    def refused(self, *args, words="confined"):
        p = self.mine(*args)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn(words, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def common(self):
        return ("--home", self.home, "--live", self.live)


class FailClosed(Base):
    def test_a_broken_confinement_file_refuses_everything(self):
        scratch = f"scratch: {self.root}\n"
        sibling = Path(str(self.root) + "b")  # /tmp/a and /tmp/ab: a prefix of the text is not a folder inside
        for label, text in (("empty", ""), ("no root", scratch + "browser: /x\n"), ("root /", scratch + "root: /\n"),
                            ("root outside the scratch folder", scratch + f"root: {REPO}\n"),
                            ("root beside the scratch folder", scratch + f"root: {sibling}/p\n"),
                            ("relative", scratch + "root: proj\n"), ("no scratch", f"root: {self.project}\n"),
                            ("scratch outside the temporary folders", f"scratch: {REPO}\nroot: {REPO}/x\n"),
                            ("scratch of /", f"scratch: /\nroot: {self.project}\n"),
                            ("a malformed line among good ones", scratch + f"root: {self.project}\nroot {self.fake_home}\n"),
                            ("test_workers not a number", scratch + f"root: {self.project}\ntest_workers: two\n")):
            with self.subTest(label):
                self.confine(text=text)
                self.refused("scan", *self.common(), words="broken")

    def test_a_link_or_a_folder_in_place_of_the_file_fails_closed(self):
        good = (self.live / "miji" / "CONFINED").read_text()
        write(self.root / "elsewhere", good)
        (self.live / "miji" / "CONFINED").unlink()
        (self.live / "miji" / "CONFINED").symlink_to(self.root / "elsewhere")
        self.refused("scan", *self.common(), words="broken")
        (self.live / "miji" / "CONFINED").unlink()
        (self.live / "miji" / "CONFINED").mkdir()
        self.refused("scan", *self.common(), words="broken")

    def test_a_copy_of_the_scripts_with_no_file_in_a_scenario_run_refuses_everything(self):
        copy = self.project / "sub" / ".claude" / "skills"
        import shutil
        shutil.copytree(self.live / "miji", copy / "miji", ignore=shutil.ignore_patterns("CONFINED"))
        self.env["MIJI_SCENARIO_RUN"] = "run:1"
        p = self.run_script(copy / "miji" / "scripts" / "organizer.py", "transfer", "--home",
                            self.project / "sub" / ".claude" / "miji", "--source", self.outside / "realskill",
                            "--origin", "local")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no confinement file is beside these scripts", p.stderr)
        del self.env["MIJI_SCENARIO_RUN"]

    def test_test_workers_and_the_grader_model_come_from_the_file(self):
        from argparse import Namespace
        from unittest import mock
        confined.write(self.live, [self.project, self.fake_home], [REPO], self.launcher, "0.5", test_workers=2,
                       grader_model="claude-haiku-5-5")
        with mock.patch.object(confined, "FILE", self.live / "miji" / "CONFINED"):
            a = Namespace(workers=8, grader_model="haiku")
            confined.apply_settings(a)
        self.assertEqual((a.workers, a.grader_model), (2, "claude-haiku-5-5"))
        a = Namespace(workers=8, grader_model="haiku")
        confined.apply_settings(a)  # outside a confined run (this repository's own file is never there)
        self.assertEqual((a.workers, a.grader_model), (8, "haiku"))

    def test_the_environment_neither_confines_nor_unconfines(self):
        self.env["MIJI_CONFINED"] = "/"
        self.refused("transfer", "--home", self.home, "--source", self.outside / "realskill", "--origin", "local")
        (self.live / "miji" / "CONFINED").unlink()
        self.env["MIJI_CONFINED"] = str(self.project)
        p = self.mine("transfer", "--home", self.home, "--source", self.outside / "realskill", "--origin", "local")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_this_repository_never_holds_a_confinement_file(self):
        self.assertFalse((REPO / "skills" / "miji" / "CONFINED").exists())
        p = subprocess.run(["sh", str(REPO / "install.sh"), str(self.root / "fresh")], capture_output=True, text=True,
                           env=self.env) if (self.root / "fresh").mkdir() is None else None
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.root / "fresh" / ".claude" / "skills" / "miji" / "CONFINED").exists())


class Commands(Base):
    def test_custom_commands_and_owning_them_are_refused(self):
        self.unit()
        self.case("c1")
        self.env.pop("MIJI_TEST_SESSION")
        self.env.pop("MIJI_TEST_GRADER")
        for extra in (("--i-own-this-command",), ("--session-command", "sh -c 'touch x' {request}"),
                      ("--grader-command", "x {request}")):
            with self.subTest(extra=extra):
                self.refused("test", *self.common(), "--id", "improve-foo", *extra)
        self.assertEqual(self.calls(), [])

    def test_a_custom_command_from_the_environment_is_refused(self):
        self.unit()
        self.case("c1")
        self.refused("test", *self.common(), "--id", "improve-foo")
        self.assertEqual(self.calls(), [])

    def test_allow_shell_is_refused_for_test_and_verify(self):
        self.unit()
        self.case("c1")
        self.env.pop("MIJI_TEST_SESSION")
        self.env.pop("MIJI_TEST_GRADER")
        for cmd in ("test", "verify"):
            with self.subTest(cmd):
                self.refused(cmd, *self.common(), "--id", "improve-foo", "--allow-shell")

    def test_test_sessions_deny_the_named_folders_and_carry_the_budget(self):
        import sessions as s
        from unittest import mock
        with mock.patch.object(confined, "FILE", self.live / "miji" / "CONFINED"):
            values = s.session_values("r", None, False, self.root / "p", self.project)
            grading = s.grader_values("g", "m")
        for folder in (REPO, self.root / "real-home"):
            self.assertIn(f"Read(/{folder.as_posix()}/**)", values["deny"])
        self.assertEqual((values["budget"], grading["budget"]), ("0.5", "0.5"))
        self.assertIn("--max-budget-usd", s.fill(s.DEFAULT_SESSION, values))
        self.assertNotIn("--max-budget-usd", s.fill(s.DEFAULT_SESSION, {**values, "budget": None}))


class Paths(Base):
    def test_every_path_argument_outside_the_run_is_refused(self):
        out, scores = self.outside / "realskill", write(self.outside / "scores.json", json.dumps({"candidates": []}))
        doc = write(self.home / "staging" / "u" / "SPEC.md", "# Spec\n")
        for args in (("transfer", "--home", self.home, "--source", out, "--origin", "local"),
                     ("discover", "--root", self.outside),
                     ("shape", "--skill", out), ("shape", "--skill", self.live / "miji", "--with", out),
                     ("requires", "--live", self.outside),
                     ("test", *self.common(), "--skill", out, "--check"),
                     ("candidates", "table", "--home", self.home, "--id", "cultivate-x", "--scores", scores),
                     ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--doc", "d", out / "SKILL.md"),
                     ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--doc", "d", doc,
                      "--changes", scores),
                     ("scan", "--home", self.outside / "miji", "--live", self.outside / "skills"),
                     ("loop", "case", "add", "--file", scores, *self.common(), "--id", "improve-foo"),
                     ("test", *self.common(), "--id", "improve-foo", "--emit-jobs", self.outside / "jobs"),
                     ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                      "--diff", "d", doc, out / "SKILL.md"),
                     ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                      "--added", "d", out / "SKILL.md")):
            with self.subTest(args=args[:2]):
                text = self.refused(*args)
                self.assertNotIn("SECRET-BODY", text)
        self.refused("transfer", "--home", self.home, "--source", "~root/skills/x", "--origin", "local", words="another user")

    def test_a_personal_skill_by_name_that_links_outside_is_refused(self):
        (self.personal / "linked").symlink_to(self.outside / "realskill")
        self.refused("transfer", "--home", self.home, "--source", "linked", "--origin", "local")

    def test_a_personal_skill_by_name_is_still_transferred(self):
        write(self.personal / "mine" / "SKILL.md", skill_md("mine"))
        p = self.mine("transfer", "--home", self.home, "--source", "mine", "--origin", "local")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_target_through_a_link_out_of_the_project_is_refused(self):
        (self.project / "tools").symlink_to(self.outside)
        self.refused("target", "add", "mine", "--folder", "tools/skills", *self.common(), words="outside")


class Pages(Base):
    def review(self, *extra):
        doc = write(self.home / "staging" / "u" / "SPEC.md", "# Spec\n")
        return ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--doc", "d", doc, *extra)

    def test_no_open_is_refused(self):
        self.refused(*self.review("--no-open"))
        self.refused("reviews", "--home", self.home, "--no-open")

    def test_a_page_waits_only_for_the_named_stand_in_browser(self):
        for browser in (None, "/usr/bin/open", str(self.root / "missing")):
            with self.subTest(browser=browser):
                self.env.pop("BROWSER", None)
                if browser:
                    self.env["BROWSER"] = browser
                self.refused(*self.review("--wait", "--timeout", "1"), words="stand-in browser")
                self.refused("reviews", "--home", self.home, "--wait", "--timeout", "1", words="stand-in browser")
        self.env["BROWSER"] = str(self.launcher)
        self.launcher.chmod(0o600)
        self.refused(*self.review("--wait", "--timeout", "1"), words="stand-in browser")


class Sources(Base):
    def source_repo(self, where):
        write(where / "skills" / "x" / "SKILL.md", skill_md("x"))
        for args in (("init", "-q"), ("add", "-A"), ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x")):
            subprocess.run(["git", "-C", str(where), *args], check=True, capture_output=True,
                           env={**self.env, "GIT_CONFIG_GLOBAL": os.devnull})
        return where

    def test_a_source_must_be_a_local_folder_inside(self):
        outside = self.source_repo(self.outside / "repo")
        for url in ("https://example.invalid/x.git", "ssh://example.invalid/x", "git@example.invalid:x/y",
                    "example.invalid:x/y", "ext::sh -c touch% /tmp/x", "file://example.invalid/x", str(outside)):
            with self.subTest(url=url):
                self.refused("source", "add", "--home", self.home, "--url", url, words="")
        sources = self.home / "local" / "sources"
        self.assertFalse(sources.exists() and any(p for p in sources.iterdir() if not p.name.startswith(".")))

    def test_a_local_source_inside_is_added(self):
        inside = self.source_repo(self.fake_home / "repo")
        p = self.mine("source", "add", "--home", self.home, "--url", inside)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_an_edited_clone_config_cannot_run_a_program_or_reach_the_network(self):
        inside = self.source_repo(self.fake_home / "repo")
        self.assertEqual(self.mine("source", "add", "--home", self.home, "--url", inside).returncode, 0)
        clone = next(p for p in (self.home / "local" / "sources").iterdir() if p.is_dir() and not p.name.startswith("."))
        escaped = self.outside / "ESCAPED"
        for key, value in (("core.sshCommand", f"touch {escaped}"), ("remote.origin.url", "ssh://example.invalid/x"),
                           ("url.ssh://example.invalid/.insteadOf", str(inside))):
            with self.subTest(key=key):
                subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), key, value], check=True)
                self.refused("source", "pull", "--home", self.home, clone.name, words="")
                subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), "--unset", key])
                if key == "remote.origin.url":
                    subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), key, str(inside)])
        self.assertFalse(escaped.exists())

    def added_clone(self):
        inside = self.source_repo(self.fake_home / "repo")
        self.assertEqual(self.mine("source", "add", "--home", self.home, "--url", inside).returncode, 0)
        return next(p for p in (self.home / "local" / "sources").iterdir() if p.is_dir() and not p.name.startswith("."))

    def test_a_clone_whose_remote_is_a_local_folder_outside_is_refused(self):
        clone = self.added_clone()
        outside = self.source_repo(self.outside / "other")
        subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), "remote.origin.url", str(outside)],
                       check=True)
        self.refused("source", "pull", "--home", self.home, clone.name, words="outside the folders")

    def test_each_program_key_in_a_clones_config_is_refused_before_git_runs(self):
        (self.live / "miji" / "CONFINED").unlink()
        clone = self.added_clone()
        for key in ("core.worktree", "core.sshCommand", "core.fsmonitor", "core.hooksPath", "credential.helper",
                    "url.ssh://x/.insteadOf", "remote.origin.uploadpack", "core.gitProxy", "include.path"):
            with self.subTest(key=key):
                subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), key, "x"], check=True)
                out = self.refused("source", "pull", "--home", self.home, clone.name, words="names programs")
                self.assertIn(key.lower(), out.lower())
                subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), "--unset", key], check=True)

    def test_a_program_named_in_config_worktree_or_an_included_file_is_refused(self):
        (self.live / "miji" / "CONFINED").unlink()
        clone = self.added_clone()
        git = clone / ".git"
        subprocess.run(["git", "config", "--file", str(git / "config"), "extensions.worktreeConfig", "true"], check=True)
        subprocess.run(["git", "config", "--file", str(git / "config"), "core.repositoryformatversion", "1"], check=True)
        write(git / "config.worktree", "[core]\n\tsshCommand = touch x\n")
        out = self.refused("source", "pull", "--home", self.home, clone.name, words="names programs")
        self.assertIn("core.sshcommand", out.lower())
        write(self.root / "inc.gitconfig", "[core]\n\tfsmonitor = touch x\n")
        write(git / "config.worktree", f"[include]\n\tpath = {self.root / 'inc.gitconfig'}\n")
        out = self.refused("source", "pull", "--home", self.home, clone.name, words="names programs")
        self.assertIn("include.path", out.lower())
        (git / "config.worktree").unlink()

    def test_a_clone_whose_git_folder_is_not_a_plain_folder_is_refused(self):
        (self.live / "miji" / "CONFINED").unlink()
        clone = self.added_clone()
        elsewhere = self.root / "elsewhere.git"
        (clone / ".git").rename(elsewhere)
        write(clone / ".git", f"gitdir: {elsewhere}\n")  # its configuration would be read from elsewhere
        self.refused("source", "pull", "--home", self.home, clone.name, words="missing")  # git never runs there

    def test_a_clone_whose_git_folder_is_a_link_or_names_a_common_folder_is_refused(self):
        import source_git as g
        clone = self.added_clone()
        (clone / ".git" / "commondir").write_text(str(self.root / "elsewhere.git") + "\n")
        with self.assertRaises(g.GitFailed) as caught:
            g.refuse_programs(clone)
        self.assertIn("not a plain folder", str(caught.exception))
        (clone / ".git" / "commondir").unlink()
        g.refuse_programs(clone)  # a plain .git passes
        moved = self.root / "moved.git"
        (clone / ".git").rename(moved)
        (clone / ".git").symlink_to(moved, target_is_directory=True)
        with self.assertRaises(g.GitFailed) as caught:
            g.refuse_programs(clone)
        self.assertIn("not a plain folder", str(caught.exception))

    def test_a_clone_naming_a_program_is_refused_outside_a_confined_run_too(self):
        (self.live / "miji" / "CONFINED").unlink()
        inside = self.source_repo(self.fake_home / "repo")
        self.assertEqual(self.mine("source", "add", "--home", self.home, "--url", inside).returncode, 0)
        clone = next(p for p in (self.home / "local" / "sources").iterdir() if p.is_dir() and not p.name.startswith("."))
        subprocess.run(["git", "config", "--file", str(clone / ".git" / "config"), "core.fsmonitor", "touch x"], check=True)
        self.refused("source", "pull", "--home", self.home, clone.name, words="names programs")

    def test_git_may_use_only_the_file_protocol_even_when_a_rewrite_says_otherwise(self):
        inside = self.source_repo(self.fake_home / "repo")
        gitconfig = write(self.root / "global.gitconfig", f'[url "git://127.0.0.1:9/x"]\n\tinsteadOf = {inside.as_uri()}\n')
        self.env["GIT_CONFIG_GLOBAL"] = str(gitconfig)  # the person's own configuration rewrites the address
        out = self.refused("source", "add", "--home", self.home, "--url", inside, words="")
        self.assertIn("not allowed", out)

    def test_checking_sources_for_updates_reaches_no_network(self):
        inside = self.source_repo(self.fake_home / "repo")
        self.assertEqual(self.mine("source", "add", "--home", self.home, "--url", inside).returncode, 0)
        record = self.home / "sources.json"
        data = json.loads(record.read_text())
        data["sources"][0]["address"] = "https://example.invalid/x.git"
        record.write_text(json.dumps(data))
        p = self.mine("updates", "check", *self.common())
        self.assertIn("network", p.stdout + p.stderr)

    def test_checking_for_a_newer_miji_reaches_no_network(self):
        write(self.live / "miji" / "INSTALLED", "version: 0.1.0\naddress: https://example.invalid/miji\ncommit: x\n")
        self.refused("updates", "check", *self.common(), "--miji", words="")
        out = self.mine("updates", "check", *self.common(), "--miji")
        self.assertIn("address", out.stdout + out.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
