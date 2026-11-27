"""apply refuses bad input before it touches anything, and says where things stand if it stops part way."""
import importlib
import json
import os
import shutil
import sys
import unittest
from argparse import Namespace
from unittest import mock

from support import SCRIPTS, Sandbox, write


def load_apply():
    sys.dont_write_bytecode = True  # keep __pycache__ out of the checkout
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return importlib.import_module("apply")


class RefusedBeforeAnyChange(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")

    def refused(self, unit="adopt-foo", needle=""):
        p = self.apply(unit, "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn(needle, p.stderr)
        self.assertTrue((self.live / "foo" / "SKILL.md").is_file())
        self.assertFalse((self.home / "archive").exists())
        return p.stderr

    def test_id_with_traversal(self):
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        self.refused(unit="../staging/adopt-foo")

    def test_unit_entry_with_traversal(self):
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["../skills/foo"])
        self.refused(needle="plain folder name")

    def test_inbox_entry_with_traversal(self):
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", inbox=["../../skills/foo"])
        self.refused(needle="plain folder name")

    def test_duplicate_entries(self):
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo", "foo"])
        self.refused(needle="more than once")

    def test_staged_folder_without_prefix(self):
        self.stage("adopt-foo", "foo2", body="Do the thing.\n", remove=["foo"])
        self.refused(needle="miji-")

    def test_staged_frontmatter_name_mismatch(self):
        stage = self.stage("adopt-foo", remove=["foo"])
        self.add_skill("miji-foo", name="something-else", root=stage)
        self.refused(needle="frontmatter name")

    def test_symlink_inside_staged_skill(self):
        stage = self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        (stage / "miji-foo" / "notes.md").symlink_to(self.root)
        self.refused(needle="symbolic link")

    def test_staged_folder_that_is_a_symlink(self):
        stage = self.stage("adopt-foo", remove=["foo"])
        self.add_skill("miji-foo", root=self.root / "elsewhere", body="Do the thing.\n")
        (stage / "miji-foo").symlink_to(self.root / "elsewhere" / "miji-foo")
        self.refused(needle="symbolic link")

    def test_staging_folder_that_is_a_symlink(self):
        outside = self.root / "outside"
        write(outside / "UNIT.json", json.dumps({"remove": ["foo"]}))
        self.add_skill("miji-foo", root=outside, body="Do the thing.\n")
        (self.home / "staging").mkdir(parents=True)
        (self.home / "staging" / "adopt-foo").symlink_to(outside)
        self.refused(needle="symbolic link")

    def test_skip_named_entry_in_staged_skill(self):
        stage = self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        write(stage / "miji-foo" / "node_modules" / "x.js", "evil()\n")
        self.refused(needle="node_modules")

    def test_live_skill_with_a_link_pointing_outside_itself(self):
        (self.live / "foo" / "ref.md").symlink_to("../../../outside.md")
        write(self.project / "outside.md", "x\n")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        self.refused(needle="ref.md")

    def test_remove_entry_that_is_a_plain_file(self):
        write(self.live / "notes.txt", "x\n")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["notes.txt"])
        self.refused(needle="skill folder")

    def test_corrupt_manifest(self):
        write(self.home / "manifest.json", "{broken")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        self.refused(needle="manifest.json")


class Manifest(Sandbox):
    def test_without_a_manifest_apply_records_the_whole_live_state(self):
        self.add_skill("foo")
        self.add_skill("other")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])

        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)

        found = self.scan()
        self.assertEqual(found[("live", "other")]["status"], "unchanged")
        self.assertTrue(found[("live", "miji-foo")]["in_manual"])

    def test_old_format_manifest_without_adoptions(self):
        self.add_skill("miji-old")
        write(self.home / "manifest.json", json.dumps({"miji-old": {"folder": "miji-old", "name": "miji-old",
                                                                     "hash": "x"}}))

        found = self.scan()

        self.assertFalse(found[("live", "miji-old")]["in_manual"])
        self.assertEqual(found[("live", "miji-old")]["status"], "changed")


class NoBytecode(Sandbox):
    def test_running_the_installed_tool_leaves_no_pycache(self):
        self.install_miji()
        tool = self.live / "miji" / "scripts" / "organizer.py"

        self.run_script(tool, "apply", "-h")
        self.run_script(tool, "scan", "--home", self.home, "--live", self.live)

        self.assertEqual(list((self.live / "miji").rglob("__pycache__")), [])


class InProcess(Sandbox):
    """Faults that cannot be caused from outside: a bad archive copy, a failure after the swap began."""

    def setUp(self):
        super().setUp()
        self.mod = load_apply()
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.fake_home)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.add_skill("foo")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        self.args = Namespace(home=str(self.home), live=str(self.live), id="adopt-foo", review=None,
                              approved_in_chat="yes")

    def test_archive_copy_that_does_not_match_stops_before_removing(self):
        real = shutil.copytree

        def bad_copy(src, dst, **kw):
            real(src, dst, **kw)
            write(dst / "SKILL.md", "tampered\n")

        with mock.patch.object(self.mod.shutil, "copytree", bad_copy), self.assertRaises(SystemExit) as stop:
            self.mod.cmd_apply(self.args)

        self.assertIn("does not match", str(stop.exception.code))
        self.assertIn("Do the thing.", (self.live / "foo" / "SKILL.md").read_text())

    def test_failure_after_swap_began_names_the_archive_and_state(self):
        real = shutil.move

        def failing_move(src, dst):
            if str(src).endswith("adopt-foo"):
                raise OSError("disk full")
            return real(src, dst)

        with mock.patch.object(self.mod.shutil, "move", failing_move), self.assertRaises(SystemExit) as stop:
            self.mod.cmd_apply(self.args)

        archive = next((self.home / "archive").iterdir())
        self.assertIn(str(archive), str(stop.exception.code))
        self.assertEqual(json.loads((archive / "APPLIED.json").read_text())["state"], "started")


if __name__ == "__main__":
    unittest.main()
