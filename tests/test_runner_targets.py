"""The test runner and targets: the scratch project each session runs in gets the same links the project's
targets.json calls for, so a tool served through a link loads the skills under test there too, and the default
command (Claude Code's) is not refused when Claude Code is a linked target."""
import os
import sys
from argparse import Namespace
from unittest import mock

from runner_support import RunnerFlow
from support import SCRIPTS

sys.path.insert(0, str(SCRIPTS))


class LinkedInScratch(RunnerFlow):
    DOTDIR = ".agents"

    def setUp(self):
        super().setUp()
        self.ok("target", "add", "claude-code", "--home", self.home, "--live", self.live)
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": {"old": ["bad"], "new": ["bad"]}})  # kept by --keep-scratch

    def test_each_scratch_project_has_the_links_targets_json_calls_for(self):
        self.run_test("--keep-scratch")
        projects = self.leftover_projects()
        self.assertTrue(projects)
        for root in projects:
            link = root / ".claude" / "skills"
            self.assertTrue(link.is_symlink(), root)
            self.assertEqual(os.readlink(link), os.path.join("..", ".agents", "skills"))
            self.assertTrue((link / "fa-foo" / "SKILL.md").is_file())

    def test_the_default_command_is_not_refused_when_claude_code_is_linked(self):
        import runner
        a = Namespace(session_command=None, emit_jobs=None, collect=None)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MIJI_TEST_SESSION", None)
            runner.check_layout({"dotdir": ".agents", "links": [".claude/skills"]}, a)
            with self.assertRaises(SystemExit):
                runner.check_layout({"dotdir": ".agents", "links": []}, a)
        can = self.ok("test", "--home", self.home, "--live", self.live, "--can-run", "--sub-agents", "no")
        self.assertTrue(can["layout_ok"])


class FixtureThroughALink(RunnerFlow):
    """A fixture whose path goes through a linked target's folder would be written through the link into the skill
    under test: it is refused before any session starts, as a fixture under `.claude/skills` already is."""

    def test_a_fixture_through_a_declared_tools_link_is_refused(self):
        self.ok("target", "add", "mine", "--folder", "tools/skills", "--home", self.home, "--live", self.live)
        self.unit()
        self.case("c1", files={"tools/skills/fa-foo/SKILL.md": "VERSION: planted\n"})
        out = self.fails_test()
        self.assertIn("tools/skills/fa-foo/SKILL.md", out)
        self.assertIn("link", out)
        self.assertEqual(self.calls("session"), [])

    def test_the_scratch_project_never_writes_a_fixture_through_a_link(self):
        import sessions
        case = {"files": {"tools/skills/x/SKILL.md": "planted\n"}}
        root = self.root / "scratch-one"
        with self.assertRaises(SystemExit) as caught:
            sessions.build_scratch(root, ".claude", [], [], case, ["tools/skills"])
        self.assertIn("through a link", str(caught.exception))
        self.assertFalse((root / ".claude" / "skills" / "x").exists())

    def test_the_same_fixture_without_the_target_is_fine(self):
        self.unit()
        self.case("c1", files={"tools/skills/notes.md": "plain\n"})
        self.configure(answers={"c1": {"old": ["good"], "new": ["good"]}})
        self.run_test()
        self.assertTrue(self.calls("session"))


if __name__ == "__main__":
    import unittest
    unittest.main()
