"""Sources, tried harder: what take leaves behind, credentials in addresses, pulls after a rewritten history, the
record under parallel commands, filters and configuration nothing may run, the record's fields, and which folders
may be a source. Local git repositories stand in for remote ones; nothing reaches the network."""
import json
import os
import subprocess
import sys
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from support import SCRIPTS, TOOL, write
from test_sources import SourceFlow

sys.path.insert(0, str(SCRIPTS))


class Take(SourceFlow):
    def test_files_of_the_skill_named_like_startup_files_are_kept_and_the_rest_listed(self):
        skill = self.remote / "skills" / "alpha"
        for rel in ("CLAUDE.md", "assets/claude.md", "references/AGENTS.md", "scripts/sub/GEMINI.md", ".mcp.json",
                    "opencode.json", ".claude/settings.json", ".config/x", "node_modules/m/i.js", "deep/CLAUDE.md",
                    "deep/x/.claude/skills/s/SKILL.md"):
            write(skill / rel, "x\n")
        self.commit("startup files")
        self.add()
        out = self.source("take", "demo", "--skill", "skills/alpha")
        item = self.home / "inbox" / "alpha"
        for kept in ("assets/claude.md", "references/AGENTS.md", "scripts/sub/GEMINI.md"):
            self.assertTrue((item / kept).is_file(), kept)
        behind = [".claude/", ".config/", ".mcp.json", "CLAUDE.md", "deep/CLAUDE.md", "deep/x/.claude/",
                  "node_modules/", "opencode.json"]
        self.assertEqual(out["left_behind"], behind)
        self.assertEqual(out["origin"]["left_behind"], behind)
        self.assertNotIn("untouched", out["note"])
        for gone in behind:
            self.assertFalse((item / gone.rstrip("/")).exists(), gone)

    def test_a_clean_take_says_untouched_and_keeps_modes(self):
        (self.remote / "skills" / "alpha" / "scripts" / "run.sh").chmod(0o755)
        self.commit("executable")
        self.add()
        out = self.source("take", "demo", "--skill", "skills/alpha")
        self.assertEqual(out["left_behind"], [])
        self.assertIn("untouched", out["note"])
        self.assertTrue(os.access(self.home / "inbox" / "alpha" / "scripts" / "run.sh", os.X_OK))

    def test_take_twice_is_refused(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/alpha")
        self.assertIn("already exists", self.fails("source", "take", "--home", self.home, "demo", "--skill", "skills/alpha"))

    def test_take_records_the_clone_head_and_the_license_line(self):
        self.add()
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "more\n")
        new = self.commit("more")
        clone = self.home / "local" / "sources" / "demo"
        self.git("pull", "-q", "--ff-only", cwd=clone)  # a pull that moved HEAD but never reached the record
        out = self.source("take", "demo", "--skill", "skills/alpha")
        self.assertEqual(out["origin"]["commit"], new)
        self.assertEqual(out["origin"]["license_line"], "MIT")

    def test_no_origin_record_is_left_without_its_item_or_the_other_way(self):
        import organizer
        import sources
        from pathlib import Path
        self.add()
        args = Namespace(home=str(self.home), name="demo", skill="skills/alpha", as_name=None)
        real_replace, real_write = os.replace, Path.write_text
        no_move = lambda a, b: (_ for _ in ()).throw(OSError("disk full")) if "inbox" in str(b) else real_replace(a, b)
        no_record = lambda path, *x, **k: (_ for _ in ()).throw(OSError("disk full")) \
            if path.name.endswith(".origin.json") else real_write(path, *x, **k)
        for patch in (mock.patch.object(sources.os, "replace", no_move), mock.patch.object(Path, "write_text", no_record)):
            with mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}), patch:
                with self.assertRaises((OSError, SystemExit)):
                    sources.cmd_take(args)
            self.assertFalse((self.home / "inbox" / "alpha").exists())
            self.assertFalse(organizer.origin_path(self.home / "inbox", "alpha").exists())


class Addresses(SourceFlow):
    def base(self):
        return ("source", "add", "--home", self.home, "--name", "x", "--url")

    def test_credentials_and_odd_addresses_are_refused(self):
        for url in ("https://ghp_TOKEN@github.com/o/r.git", "https://user:pw@example.com/r.git",
                    "ssh://user:pw@example.com/r.git"):
            self.assertIn("credential", self.fails(*self.base(), url), url)
        self.assertIn("option", self.fails(*self.base(), "--upload-pack=touch x"))
        self.assertIn("not an address", self.fails(*self.base(), f"ext::sh -c touch% {self.root / 'EXT'}"))
        self.assertFalse((self.root / "EXT").exists())

    def test_the_project_and_a_clone_are_not_sources(self):
        self.add()
        self.assertIn("project", self.fails(*self.base(), self.project))
        self.assertIn("sources", self.fails(*self.base(), self.home / "local" / "sources" / "demo"))

    def test_a_folder_outside_home_and_project_says_what_is_recorded(self):
        outside = self.root / "elsewhere"
        self.git("clone", "-q", str(self.remote), str(outside), cwd=self.root)
        out = self.source("add", "--url", outside, "--name", "outside")
        self.assertEqual(out["address"], str(outside))
        self.assertIn("absolute", out["note"])

    def test_a_failed_clone_leaves_nothing(self):
        empty = self.root / "notrepo"
        empty.mkdir()
        self.fails(*self.base(), empty)
        sources = self.home / "local" / "sources"
        self.assertEqual([p.name for p in sources.iterdir()] if sources.is_dir() else [], [])
        self.assertFalse((self.home / "sources.json").exists())


class Pull(SourceFlow):
    def rewrite_upstream(self):
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "rewritten\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "rewritten")

    def test_a_rewritten_history_is_reported_the_same_way_every_time(self):
        self.add()
        clone = self.home / "local" / "sources" / "demo"
        head = self.git("rev-parse", "HEAD", cwd=clone)
        self.rewrite_upstream()
        for _ in range(2):
            err = self.fails("source", "pull", "--home", self.home, "demo")
            self.assertIn("fast-forward", err)
            self.assertNotIn("unshallow", err)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=clone), head)

    def test_a_full_clone_never_merges_a_rewritten_history(self):
        write(self.remote / "skills" / "beta" / "notes.md", "second\n")
        self.commit("second")  # the commit the rewrite replaces, so a merge would go through cleanly
        self.add()
        clone = self.home / "local" / "sources" / "demo"
        self.git("fetch", "-q", "--unshallow", cwd=clone)
        head = self.git("rev-parse", "HEAD", cwd=clone)
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@example.com")  # so a merge, if one were tried, could be made
        self.rewrite_upstream()
        self.assertIn("fast-forward", self.fails("source", "pull", "--home", self.home, "demo"))
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=clone), head)

    def test_an_unknown_recorded_commit_does_not_stop_pulls(self):
        self.add()
        record = self.home / "sources.json"
        data = json.loads(record.read_text())
        data["sources"][0]["commit"] = "b" * 40
        record.write_text(json.dumps(data))
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "x\n")
        new = self.commit("x")
        out = self.source("pull", "demo")
        self.assertEqual(out["commit"], new)
        self.assertIn("skills/alpha", [c["path"] for c in out["changed"]])
        self.assertEqual(json.loads(record.read_text())["sources"][0]["commit"], new)
        self.source("pull", "demo")

    def test_restore_fetches_the_recorded_commit(self):
        first = self.add()["commit"]
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "later\n")
        self.commit("later")
        clone = self.home / "local" / "sources" / "demo"
        subprocess.run(["rm", "-rf", str(clone)], check=True)
        out = self.source("restore", "demo")
        self.assertEqual(out["commit"], first)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=clone), first)
        self.assertNotIn("later", (clone / "skills" / "alpha" / "SKILL.md").read_text())
        self.assertIn("clone", self.fails("source", "restore", "--home", self.home, "demo"))


class Record(SourceFlow):
    def test_parallel_adds_keep_every_record(self):
        names = [f"r{i}" for i in range(5)]
        run = lambda n: subprocess.run([sys.executable, str(TOOL), "source", "add", "--home", str(self.home), "--url",
                                        str(self.remote), "--name", n], env=self.env, capture_output=True, text=True)
        with ThreadPoolExecutor(5) as pool:
            results = list(pool.map(run, names))
        self.assertEqual([p.returncode for p in results], [0] * 5, [p.stderr for p in results])
        recorded = [s["name"] for s in json.loads((self.home / "sources.json").read_text())["sources"]]
        self.assertEqual(recorded, names)
        self.assertEqual([p.name for p in self.home.iterdir() if ".tmp" in p.name or ".lock" in p.name], [])

    def test_remove_deletes_an_unrecorded_clone(self):
        write(self.home / "local" / "sources" / "orphan" / ".git" / "HEAD", "x\n")
        self.source("remove", "orphan")
        self.assertFalse((self.home / "local" / "sources" / "orphan").exists())

    def test_fields_of_the_record_are_checked(self):
        self.add()
        record = self.home / "sources.json"
        good = json.loads(record.read_text())["sources"][0]
        for bad, word in (({**good, "commit": f"--output={self.root / 'OUT'}"}, "commit"),
                          ({**good, "name": "../../victim"}, "name"), ({"address": "x"}, "name")):
            record.write_text(json.dumps({"sources": [bad]}))
            for cmd in (("list",), ("pull", "demo"), ("skills", "demo")):
                err = self.fails("source", cmd[0], "--home", self.home, *cmd[1:])
                self.assertIn(word, err)
        self.assertFalse((self.root / "OUT").exists())


class Running(SourceFlow):
    def test_filters_from_any_config_never_run(self):
        write(self.remote / ".gitattributes", "* filter=evil\n*.bin filter=lfs\n")
        write(self.remote / "data.bin", "version https://git-lfs.github.com/spec/v1\n")
        self.commit("attributes")
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + f'[filter "evil"]\n\tsmudge = touch {self.root / "SMUDGED"}\n'
              f'[filter "lfs"]\n\tsmudge = touch {self.root / "LFS"}\n\tprocess = touch {self.root / "LFS"}\n')
        self.add()
        self.assertFalse((self.root / "SMUDGED").exists())
        self.assertFalse((self.root / "LFS").exists())
        self.assertEqual((self.home / "local" / "sources" / "demo" / "LICENSE").read_text(), "MIT\n")

    def test_a_tampered_clone_config_runs_nothing_on_pull(self):
        self.add()
        clone = self.home / "local" / "sources" / "demo"
        (clone / ".git" / "info" / "attributes").unlink(missing_ok=True)
        with open(clone / ".git" / "config", "a") as f:
            f.write(f'[filter "evil"]\n\tsmudge = touch {self.root / "SMUDGED"}\n'
                    f'[core]\n\tfsmonitor = touch {self.root / "FSMONITOR"}\n'
                    f'[remote "origin"]\n\tuploadpack = touch {self.root / "UPLOADPACK"}; git-upload-pack\n')
        write(self.remote / ".gitattributes", "* filter=evil\n")
        write(self.remote / "skills" / "alpha" / "new.md", "new\n")
        self.commit("more")
        out = self.fails("source", "pull", "--home", self.home, "demo")
        self.assertIn("names programs", out)  # a clone whose configuration names a program is not used at all
        for marker in ("SMUDGED", "FSMONITOR", "UPLOADPACK", "HOOK-RAN"):
            self.assertFalse((self.root / marker).exists(), marker)

    def test_an_address_rewritten_by_git_config_is_reported(self):
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + f'[url "{self.remote.as_uri()}"]\n\tinsteadOf = https://example.invalid/demo.git\n')
        out = self.source("add", "--url", "https://example.invalid/demo.git", "--name", "demo")
        self.assertEqual(out["address"], "https://example.invalid/demo.git")
        self.assertIn("insteadOf", out["note"])

    def test_the_ext_protocol_is_refused_even_through_a_rewrite(self):
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + f'[url "ext::sh -c touch% {self.root / "EXT"}% >&2"]\n'
              "\tinsteadOf = https://example.invalid/\n")
        self.fails("source", "add", "--home", self.home, "--url", "https://example.invalid/r.git", "--name", "r")
        self.assertFalse((self.root / "EXT").exists())

    def test_git_never_asks_for_credentials(self):
        fake_ssh = write(self.root / "fake-ssh", f"#!/bin/sh\nenv > {self.root / 'SSH-ENV'}\nexit 1\n")
        fake_ssh.chmod(0o755)
        self.env["GIT_SSH_COMMAND"] = str(fake_ssh)
        self.fails("source", "add", "--home", self.home, "--url", "ssh://git@example.invalid/r.git", "--name", "r")
        seen = dict(l.split("=", 1) for l in (self.root / "SSH-ENV").read_text().splitlines() if "=" in l)
        self.assertEqual(seen.get("GIT_TERMINAL_PROMPT"), "0")
        self.assertEqual(seen.get("SSH_ASKPASS"), "echo")
        self.assertEqual(seen.get("GIT_ASKPASS"), "echo")


class OriginalDiff(SourceFlow):
    def adopt_and_improve(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/alpha")
        self.stage("adopt-alpha", "fa-alpha", body="Old line.\n", inbox=["alpha"])
        self.assertEqual(self.apply_reviewed("adopt-alpha").returncode, 0)
        self.improve("fa-alpha", "Improved by hand.\n")

    def test_the_diff_is_between_originals_after_an_improvement(self):
        self.adopt_and_improve()
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text().replace("Old line.", "New line."))
        self.commit("update")
        self.source("pull", "demo")
        self.source("take", "demo", "--skill", "skills/alpha")
        diff = self.ok("original-diff", "--home", self.home, "--skill", "fa-alpha")
        self.assertIn("-Old line.", diff)
        self.assertIn("+New line.", diff)
        self.assertNotIn("Improved", diff)

    def test_binary_files_are_not_printed(self):
        self.adopt_and_improve()
        (self.remote / "skills" / "alpha" / "logo.png").write_bytes(bytes(range(256)) * 10)
        self.commit("logo")
        self.source("pull", "demo")
        self.source("take", "demo", "--skill", "skills/alpha")
        (self.home / "inbox" / "alpha" / "logo.png").write_bytes(bytes(range(256)) * 11)
        diff = self.ok("original-diff", "--home", self.home, "--skill", "fa-alpha")
        self.assertIn("Binary files", diff)
        self.assertLess(len(diff), 2000)


class Boundaries(SourceFlow):
    def test_review_and_transfer_refuse_paths_inside_sources(self):
        self.add()
        inside = self.home / "local" / "sources" / "demo" / "skills" / "alpha"
        self.assertIn("sources", self.fails("review", "--home", self.home, "--id", "x", "--title", "t", "--summary",
                                            "a", "b", "c", "--no-open", "--doc", "d", inside / "SKILL.md"))
        self.assertIn("sources", self.fails("transfer", "--home", self.home, "--source", inside,
                                            "--origin", "https://example.com/r"))

    def test_catalog_data_keeps_the_whole_source_origin_and_whether_programs_are_installed(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/alpha")
        self.stage("adopt-alpha", "fa-alpha", body="```bash\njq . f.json\n```\n", inbox=["alpha"])
        self.assertEqual(self.apply_reviewed("adopt-alpha").returncode, 0)
        out = self.ok("catalog-data", "--home", self.home, "--live", self.live)
        origin = out["skills"][0]["origin"][0]
        for key in ("address", "path", "commit", "license", "license_line"):
            self.assertIn(key, origin)
        self.assertIn("installed", out["requires"]["jq"])


if __name__ == "__main__":
    import unittest
    unittest.main()
