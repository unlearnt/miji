"""Breakage the fourth review made without a test noticing, one test each: the turn watcher ignoring the whole run
going over; stray detection per turn and strays named in pages-closed; `results` comparing runs that differ only
in their command or in being over budget; staging one of miji's own skills; a root compared by string prefix; the
page items of `check_args`; and the git protocol and address forms, held whether or not a transport is
available on this machine (nothing here runs git or reaches a network)."""
import json
import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

import scenario_support  # noqa: F401  (puts the harness and miji's scripts on the path)
import answers
import budget as bd
import confined
import play
import table
from support import REPO, Sandbox, skill_md, write


class Watcher(unittest.TestCase):
    def watch(self, over=False, nested=0.0, allowance=1.0):
        spend = bd.Spend(bd.Budget(10.0), 5.0)
        spend.budget.over = over
        with mock.patch.object(bd, "nested_cost", return_value=nested):
            return play.watcher({"mijidir": "x"}, spend, allowance)()

    def test_the_whole_run_going_over_stops_the_turn_even_within_its_allowance(self):
        self.assertIn("whole run", self.watch(over=True, nested=0.0))

    def test_test_sessions_past_the_turns_allowance_stop_it(self):
        self.assertIn("allowance", self.watch(nested=1.5, allowance=1.0))

    def test_nothing_over_lets_the_turn_run(self):
        self.assertIsNone(self.watch(nested=0.5, allowance=1.0))


class StraysPerTurn(unittest.TestCase):
    def turn(self, marked):
        run = {"marker": "r:1", "project": "/p", "session_env": {}, "live": Path("/nonexistent/live"),
               "fake_home": Path("/nonexistent/home")}
        spend = mock.Mock()
        spend.left.return_value = 1.0
        spend.session.side_effect = lambda kind, want, start: start(0.5)
        turns = []
        with mock.patch.object(play.confine, "turn_argv", return_value=["x"]), \
                mock.patch.object(play.s, "call", return_value=("", "", None, 0)), \
                mock.patch.object(play.s, "read_transcript", return_value={"usage": {}}), \
                mock.patch.object(play.procs, "marked", return_value=marked) as found, \
                mock.patch.object(play.procs, "end") as ended:
            play.take_turn(run, ["x"], "hi", None, {"model": "m", "timeout": 5}, turns, spend)
        found.assert_called_once_with("r:1")
        return turns[-1], ended

    def test_each_turn_looks_for_strays_by_the_runs_marker_and_ends_them(self):
        record, ended = self.turn([4242])
        self.assertTrue(record["stray"])
        ended.assert_called_once_with([4242])
        record, _ = self.turn([])
        self.assertFalse(record["stray"])

    def test_a_stray_after_a_later_turn_fails_pages_closed_naming_that_turn(self):
        ok, reason = answers.pages_closed({"turns": [{"stray": False}, {"stray": True}]}, {})
        self.assertFalse(ok)
        self.assertIn("after turn 2", reason)
        self.assertIn("marker", reason)
        self.assertTrue(answers.pages_closed({"turns": [{}, {}]}, {})[0])


class LikeWithLike(unittest.TestCase):
    RUN = {"model": "m", "person_model": "p", "grader_model": "g", "set": "all", "command": "default",
           "over_budget": False, "records": [{"scenario": "a", "skill": "miji", "project": "tiny", "models_seen": ["m"]}]}

    def test_runs_differing_only_in_command_or_over_budget_are_not_compared(self):
        for change, words in (({"command": "custom"}, "command"), ({"over_budget": True}, "over budget")):
            with self.subTest(words=words):
                differs = table.comparable(self.RUN, {**self.RUN, **change}, "miji")
                self.assertTrue(any(d.startswith(words) for d in differs), differs)
        self.assertEqual(table.comparable(self.RUN, dict(self.RUN), "miji"), [])


class OwnSkillsNeverStaged(Sandbox):
    def test_each_of_mijis_own_skills_is_refused_by_name(self):
        import organizer as o
        for name in sorted(o.OWN_SKILLS):
            write(self.live / name / "SKILL.md", skill_md(name))
            with self.subTest(name=name):
                p = self.tool("stage", "--home", self.home, "--live", self.live, "--id", "u", "--skill", name)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("one of miji's own skills", p.stderr)
        self.assertFalse((self.home / "staging" / "u").exists())


class ConfinedFile(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.scratch = Path(tmp.name).resolve()
        self.root = self.scratch / "a"
        self.root.mkdir()
        self.file = write(self.scratch / "CONFINED", confined.text(self.scratch, [self.root], [REPO], "/b"))
        patcher = mock.patch.object(confined, "FILE", self.file)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_folder_whose_name_only_starts_with_a_root_is_outside_it(self):
        sibling = self.scratch / "ab"
        sibling.mkdir()
        self.assertFalse(confined.inside(sibling / "x"))
        self.assertTrue(confined.inside(self.root / "x"))
        with self.assertRaises(SystemExit):
            confined.check_path(sibling / "x", "--skill")

    def test_page_items_are_checked_like_every_other_path(self):
        outside = self.scratch / "ab" / "SKILL.md"
        for items in ([("doc", "Spec", str(outside))], [("diff", "d", str(self.root / "x"), str(outside))]):
            with self.subTest(items=items), self.assertRaises(SystemExit) as caught:
                confined.check_args(Namespace(home=str(self.root), live=str(self.root), items=items))
            self.assertIn("shown on a page", str(caught.exception))
        confined.check_args(Namespace(home=str(self.root), live=str(self.root),
                                      items=[("doc", "Spec", str(self.root / "SPEC.md"))]))

    def test_git_gets_only_the_file_protocol(self):
        self.assertEqual(confined.git_settings(), ["-c", "protocol.allow=never", "-c", "protocol.file.allow=always"])
        with mock.patch.object(confined, "FILE", self.scratch / "none"):
            self.assertEqual(confined.git_settings(), [])

    def test_every_address_form_but_a_local_folder_inside_is_refused_before_git(self):
        refused = ["https://example.invalid/x.git", "ssh://host/x", "git://host/x", "git@host:x.git", "host:x",
                   "ext::sh -c touch% x", "fd::3", "file://otherhost/x", "file:x", f"{self.scratch / 'ab'}",
                   f"file://{self.scratch / 'ab'}"]
        for address in refused:
            with self.subTest(address=address), self.assertRaises(SystemExit):
                confined.check_address(address)
        confined.check_address(str(self.root / "repo"))
        confined.check_address(f"file://{self.root / 'repo'}")

    def test_lines_only_they_satisfy_scp_with_a_user_and_file_url_naming_another_machine(self):
        # From inside a root, both would otherwise pass as local paths inside the run: `git@host:/srv/x.git` read
        # as a relative folder, and file://otherhost/<a folder inside> by its path alone.
        cwd = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, cwd)
        with self.assertRaises(SystemExit) as caught:
            confined.check_address("git@host:/srv/x.git")  # the last pattern needs `:` and no `/`
        self.assertIn("network, ssh or transport", str(caught.exception))
        with self.assertRaises(SystemExit) as caught:
            confined.check_address(f"file://otherhost{self.root / 'repo'}")
        self.assertIn("another machine", str(caught.exception))

    def test_every_git_call_carries_the_protocol_settings(self):
        import source_git as g
        with mock.patch.object(g.subprocess, "run") as ran:
            ran.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            g.run(["ls-remote", "--", str(self.root / "repo")])
        argv = ran.call_args[0][0]
        self.assertIn("protocol.allow=never", argv)
        self.assertLess(argv.index("protocol.allow=never"), argv.index("ls-remote"))


if __name__ == "__main__":
    unittest.main()
