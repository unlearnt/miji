"""The session call the scenario harness shares with the test runner: it can be given the environment a session
runs in (the fake home, the stand-in browser), and without one it inherits the runner's as before."""
import os
import sys
import unittest

from support import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import sessions as s  # noqa: E402

PRINT = [sys.executable, "-c", "import os; print(os.environ.get('MIJI_PROBE', 'unset'))"]


class CallEnvironment(unittest.TestCase):
    def test_a_given_environment_is_the_sessions(self):
        out, _, why, _ = s.call(PRINT, ".", 30, env={**os.environ, "MIJI_PROBE": "given"})
        self.assertIsNone(why)
        self.assertEqual(out.strip(), "given")

    def test_without_one_the_runners_environment_is_inherited(self):
        out, _, _, _ = s.call(PRINT, ".", 30)
        self.assertEqual(out.strip(), os.environ.get("MIJI_PROBE", "unset"))


class ProcessGroup(unittest.TestCase):
    """A session's own process group is ended when it finishes, and anything it left running is reported: a review
    server waiting on a page outlives nothing."""

    def test_a_process_left_running_is_reported_and_ended(self):
        import time
        left = [sys.executable, "-c", "import subprocess, sys; subprocess.Popen([sys.executable, '-c', "
                "'import time; time.sleep(60)'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print('done')"]
        report = {}
        out, _, why, _ = s.call(left, ".", 30, reap=report)
        self.assertIsNone(why)
        self.assertTrue(report["left_running"])
        time.sleep(0.2)
        self.assertFalse(report["still_alive_after_reap"])

    def test_a_clean_session_reports_nothing_left(self):
        report = {}
        s.call(PRINT, ".", 30, reap=report)
        self.assertFalse(report["left_running"])


if __name__ == "__main__":
    unittest.main()
