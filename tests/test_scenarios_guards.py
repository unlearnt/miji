"""The parts the review broke without a test noticing: the budget (marking and stopping over the cap, the minimum
allowance, the scenario cap when reserving, nested spend settled), the stop (KILL after the grace, strays ended by
their marker), an ungraded run never shown as a pass, and a transcript too long to grade whole."""
import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from scenario_support import ScenarioFlow, scenario
import budget as bd
import conduct
import procs
import sessions as s


class BudgetParts(unittest.TestCase):
    def test_over_the_cap_is_marked_and_every_session_stopped(self):
        b = bd.Budget(1.0)
        with mock.patch.object(bd.s, "stop_all") as stop:
            b.settle(0.0, 1.5)
            time.sleep(0.2)
        self.assertTrue(b.over)
        stop.assert_called_once()

    def test_no_allowance_below_the_minimum(self):
        b = bd.Budget(1.0)
        b.spent = 0.995
        with mock.patch.object(bd.s, "stop_all"):
            self.assertEqual(b.reserve(5), 0.0)
        self.assertTrue(b.over)

    def test_the_scenarios_own_cap_bounds_what_is_reserved(self):
        b = bd.Budget(100.0)
        spend = bd.Spend(b, 0.5)
        got = []
        spend.session("agent", 10, lambda allowance: (got.append(allowance), 0.1))
        self.assertEqual(got, [0.5])

    def test_nested_spend_is_settled_into_the_whole_run(self):
        b = bd.Budget(100.0)
        spend = bd.Spend(b, 10)
        with mock.patch.object(bd, "nested_cost", return_value=0.7):
            self.assertEqual(spend.nested_now({"mijidir": "x"}), 0.7)
            self.assertEqual(spend.nested_now({"mijidir": "x"}), 0.0)
        self.assertEqual((b.spent, spend.nested), (0.7, 0.7))


class Stopping(unittest.TestCase):
    def test_a_group_ignoring_sigterm_is_killed_after_the_grace(self):
        child = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, "
                                  "signal.SIG_IGN); time.sleep(60)"], start_new_session=True)
        self.addCleanup(lambda: child.poll() is None and child.kill())
        time.sleep(0.3)
        with mock.patch.object(s, "STOPPED", threading.Event()), mock.patch.object(s, "GROUPS", {child.pid}), \
                mock.patch.object(s, "RUNNING", set()):
            s.stop_all(grace=0.5)
        child.wait(timeout=5)
        self.assertEqual(child.returncode, -signal.SIGKILL)

    def test_strays_carrying_the_runs_marker_are_ended_at_stop(self):
        if not procs.available():
            raise unittest.SkipTest("this machine does not show a process's environment")
        import runall
        child = subprocess.Popen([sys.executable, "-c", "import os, time; os.setsid(); time.sleep(60)"],
                                 env={**os.environ, procs.MARKER: "run-x:1"})
        self.addCleanup(lambda: child.poll() is None and child.kill())
        time.sleep(0.3)
        with mock.patch.object(s, "STOPPED", threading.Event()), mock.patch.object(s, "GROUPS", set()):
            runall.stop_everything("run-x")
        self.assertIsNotNone(child.wait(timeout=5))


class Grading(unittest.TestCase):
    def test_a_transcript_too_long_to_grade_whole_is_ungraded_not_cut(self):
        huge = json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "x" * 200000}]}})
        turns = [{"said": "hi", "stdout": huge, "started": 0, "ended": 1}]
        self.assertIsNone(conduct.render(turns, []))
        out = conduct.grade(["never-started"], turns, [], [{"id": "a", "text": "t", "kind": "fact"}], {}, {}, None)
        self.assertEqual((out["facts"], out["why"]), (None, "the run is too long to grade whole"))


class Ungraded(ScenarioFlow):
    def test_a_run_the_grader_cannot_grade_is_ungraded_end_to_end(self):
        self.add_scenario(scenario(person={"brief": "b"}, checks=[{"check": "nothing-applied"}]))
        self.agent([{"say": "Done."}])
        (self.stub / "person.json").write_text(json.dumps({"says": ["END"], "grader_malformed": True}))
        out = self.run_ok()
        self.assertEqual(self.record()["status"], "ungraded")
        self.assertIn("| ungraded |", out)
        self.assertNotIn("| pass |", out)


if __name__ == "__main__":
    unittest.main()
