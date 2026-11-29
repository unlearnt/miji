"""With a linked target present, miji still sees one manual: skills reached through the link are not elsewhere in
the project, not same-name copies, not returned and not transfer candidates; apply, archive and restore work on the
real skills folder; a scan notes, read-only, a committed link missing on this machine. On Windows the link is a
directory junction made by one small function, tested here with a stand-in (it has not been run on Windows)."""
import json
import os
import sys
from argparse import Namespace
from unittest import mock

from support import SCRIPTS, in_layouts, write
from test_history import Flow

sys.path.insert(0, str(SCRIPTS))


@in_layouts(".opencode")
class OneManual(Flow):
    DOTDIR = ".agents"

    def setUp(self):
        super().setUp()
        self.ok("target", "add", "claude-code", "--home", self.home, "--live", self.live)
        self.link = self.project / ".claude" / "skills"
        self.assertTrue(self.link.is_symlink())

    def scanned(self):
        return self.ok("scan", "--home", self.home, "--live", self.live)

    def test_the_scan_sees_one_manual(self):
        self.adopt("foo")
        self.add_skill("bar")
        out = self.scanned()
        self.assertEqual(out["elsewhere_in_project"], [])
        self.assertTrue(all(s.get("same_name_at") == [] for s in out["skills"] if s["where"] != "removed"))
        self.assertEqual(out["counts"]["manual"], 1)
        self.assertNotIn("targets", out)

    def test_a_real_folder_elsewhere_is_still_reported(self):
        self.ok("target", "remove", "claude-code", "--home", self.home, "--live", self.live)
        self.add_skill("bar", root=self.project / ".claude" / "skills")
        self.assertEqual([t["folder"] for t in self.scanned()["elsewhere_in_project"]], ["bar"])

    def test_skills_through_the_link_are_not_transfer_candidates(self):
        self.add_skill("bar")
        out = self.fails("transfer", "--home", self.home, "--source", "bar")
        self.assertNotIn(str(self.link), out)
        out = self.fails("transfer", "--home", self.home, "--source", str(self.link / "bar"))
        self.assertIn("link", out)
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())

    def test_archive_restore_and_returned_work_on_the_real_folder(self):
        self.adopt("gen")
        self.stage("archive-gen", remove=["fa-gen"])
        p = self.apply_reviewed("archive-gen")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "fa-gen").exists())
        self.assertTrue(self.link.is_symlink())
        self.assertEqual([s for s in self.scanned()["skills"] if s.get("returned")], [])
        entry = json.loads(p.stdout)["entry"]
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", entry, "--skill", "fa-gen",
                "--side", "before", "--id", "restore-gen")
        p = self.apply("restore-gen", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-gen" / "SKILL.md").is_file())
        self.assertTrue(self.link.is_symlink())
        self.assertTrue((self.link / "fa-gen" / "SKILL.md").is_file())

    def test_apply_through_the_linked_folder_is_refused_naming_the_real_one(self):
        self.add_skill("foo")
        out = self.fails("scan", "--home", self.project / ".claude" / "miji", "--live", self.link)
        self.assertIn(str(self.live), out)
        self.assertFalse((self.project / ".claude" / "miji").exists())

    def test_an_edit_reaching_the_skills_folder_through_a_link_is_refused(self):
        self.ok("target", "add", "mine", "--folder", "tools/skills", "--home", self.home, "--live", self.live)
        self.adopt("foo")
        self.add_skill("bar")
        stage = self.stage("adopt-bar", "fa-bar", remove=["bar"])
        write(stage / "edits" / "tools" / "skills" / "fa-foo" / "SKILL.md", "changed\n")
        p = self.apply("adopt-bar", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
        self.assertNotIn("changed", (self.live / "fa-foo" / "SKILL.md").read_text())

    def test_a_missing_link_is_noted_by_the_scan_without_changing_anything(self):
        self.link.unlink()
        out = self.scanned()
        self.assertIn(".claude/skills", out["targets"])
        self.assertIn("target link", out["targets"])
        self.assertFalse(self.link.exists() or self.link.is_symlink())

    def test_a_damaged_targets_file_is_noted_by_the_scan(self):
        (self.home / "targets.json").write_text("{")
        self.assertIn("targets.json", self.scanned()["targets"])


class NeverLive(Flow):
    """A folder reached through a link inside the project is never LIVE, whether the skills folder or its dot
    folder is the link, for every command that takes --live or --home."""

    DOTDIR = ".agents"

    def linked(self, whole_dot_folder=False):
        if whole_dot_folder:
            (self.project / ".claude").symlink_to(".agents")
        else:
            (self.project / ".claude").mkdir()
            (self.project / ".claude" / "skills").symlink_to("../.agents/skills")
        return self.project / ".claude" / "skills", self.project / ".claude" / "miji"

    def test_every_command_refuses_a_linked_folder_naming_the_real_one(self):
        for whole in (False, True):
            with self.subTest(whole_dot_folder=whole):
                live, home = self.linked(whole)
                self.add_skill("foo")
                for args in (("stamp", "--live", live), ("requires", "--live", live),
                             ("scan", "--home", home, "--live", live), ("transfer", "--home", home, "--source", "x"),
                             ("history", "--home", home)):
                    out = self.fails(*args)
                    self.assertIn(str(self.live), out)
                    self.assertIn("link", out)
                self.assertNotIn("miji:log", (self.live / "foo" / "SKILL.md").read_text())
                target = self.project / ".claude"
                target.unlink() if target.is_symlink() else (live.unlink(), target.rmdir())

    def test_the_logging_line_run_through_a_linked_folder_logs_into_the_real_project(self):
        self.install_miji(self.live)
        self.agree_to_logging()
        live, _ = self.linked()
        p = self.run_script(live / "miji" / "scripts" / "log_use.py", "foo")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"foo"', (self.home / "local" / "usage.jsonl").read_text())
        self.assertFalse((self.project / ".claude" / "miji").exists())


class Installed(Flow):
    DOTDIR = ".agents"

    def test_miji_run_through_the_linked_folder_manages_the_real_one(self):
        self.install_miji(self.live)
        self.ok("target", "add", "claude-code", "--home", self.home, "--live", self.live)
        script = self.project / ".claude" / "skills" / "miji" / "scripts" / "organizer.py"
        p = self.run_script(script, "scan", "--home", self.home, "--live", self.live)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.project / ".claude" / "miji").exists())


class NoLinkHere(Flow):
    """Where the file system refuses a link (Windows without Developer Mode), miji says what the person can do and
    stops: nothing half-made, nothing copied, nothing recorded, no other kind of link attempted."""

    def args(self, **extra):
        return Namespace(home=str(self.home), live=str(self.live), tool="mine", folder="tools/deep/skills",
                         rendered=False, **extra)

    def test_a_link_refused_by_the_file_system_leaves_nothing_and_says_what_to_do(self):
        import target_links as tl
        import targets
        refuse = mock.patch.object(tl.os, "symlink", side_effect=OSError("A required privilege is not held"))
        with refuse, self.assertRaises(SystemExit) as caught:
            targets.add(self.args())
        message = str(caught.exception)
        for word in ("A required privilege is not held", "Developer Mode", "core.symlinks", "copied"):
            self.assertIn(word, message)
        self.assertFalse((self.project / "tools").exists())
        self.assertFalse((self.home / "targets.json").exists())

    def test_no_junction_code_is_left(self):
        import target_links as tl
        self.assertFalse(hasattr(tl, "junction"))
        self.assertFalse(hasattr(tl, "IS_WINDOWS"))

    def test_an_edit_through_a_link_python_does_not_see_as_one_is_refused(self):
        import apply as ap
        from pathlib import Path
        (self.project / "tools").mkdir()
        (self.project / "tools" / "skills").symlink_to(self.live)
        self.add_skill("fa-foo")
        target = self.project / "tools" / "skills" / "fa-foo" / "SKILL.md"
        with mock.patch.object(Path, "is_symlink", lambda p: False), self.assertRaises(SystemExit) as caught:
            ap.check_edit_target(target, "tools/skills/fa-foo/SKILL.md", self.project, self.home, self.live, set())
        self.assertIn("through a link", str(caught.exception))


def subprocess_result(code, err=""):
    import subprocess
    return subprocess.CompletedProcess([], code, "", err)


if __name__ == "__main__":
    import unittest
    unittest.main()
