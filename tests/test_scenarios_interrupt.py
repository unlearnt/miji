"""Ctrl-C, SIGTERM or SIGHUP stops a paid run: every session and its process group is ended, no further turn
starts, the results so far are saved marked interrupted, and the scratch projects are removed."""
import json
import signal
import subprocess
import sys
import time

from scenario_support import RUN_PY, ScenarioFlow, scenario

WAIT_SECONDS = 20


class Interrupt(ScenarioFlow):
    def interrupt_with(self, sig):
        self.add_project("other", self.project_data())
        for n in range(3):
            self.add_scenario(scenario(f"s-{n}", person={"brief": "b"}, checks=[{"check": "nothing-applied"}],
                                       held_out=n == 2, projects=["tiny", "other"] if n == 0 else ["tiny"]))
        import secrets
        mark = f"MARK-{secrets.token_hex(4)}"  # this test's own, so a test running beside it is never counted
        self.agent(*([{"sh": f"sleep 30 # {mark}"}, {"say": "Next?"}] for _ in range(8)))
        self.person(["Go on."])
        ignore = lambda: signal.signal(signal.SIGINT, signal.SIG_IGN)  # as a background job starts: SIGINT ignored
        p = subprocess.Popen([sys.executable, str(RUN_PY), "run", "--max-cost", "50", "--set", "all", "--workers", "2",
                              *self.MODELS], cwd=self.root, env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, preexec_fn=ignore)
        deadline = time.monotonic() + WAIT_SECONDS
        while len(self.agent_calls()) < 2 and time.monotonic() < deadline:
            time.sleep(0.2)
        p.send_signal(sig)
        out, err = p.communicate(timeout=WAIT_SECONDS)
        calls = len(self.agent_calls())
        time.sleep(1)
        self.assertEqual(len(self.agent_calls()), calls)  # no turn started after the signal
        self.assertLessEqual(calls, 2)
        for _ in range(30):  # a process sent SIGTERM may take a moment to go
            left = subprocess.run(["pgrep", "-f", mark], capture_output=True, text=True).stdout.strip()
            if not left:
                break
            time.sleep(0.1)
        self.assertEqual(left, "")
        saved = json.loads(next(self.runs.glob("*/results.json")).read_text())
        self.assertTrue(saved["interrupted"])
        in_flight = [r for r in saved["records"] if r.get("interrupted")]
        self.assertTrue(in_flight)
        self.assertTrue(all("counted" in r["cost"] for r in in_flight))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Interrupted", err)
        self.assertEqual([x for x in (self.root / "tmp" / "miji-scenarios").glob("*/*")], [])

    def test_sigint(self):
        self.interrupt_with(signal.SIGINT)

    def test_sigterm(self):
        self.interrupt_with(signal.SIGTERM)

    def test_sighup(self):
        self.interrupt_with(signal.SIGHUP)


if __name__ == "__main__":
    import unittest
    unittest.main()
