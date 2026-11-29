"""The permission-rule probe, with a stand-in session (no model): it builds its throwaway folder with a dummy
organizer.py, gives the session the scenario rules and a budget, and reports each try."""
import json
import shlex
import subprocess
import sys

from scenario_support import AGENT_STUB, REPO, ScenarioFlow


class Probe(ScenarioFlow):
    def test_the_probe_runs_with_the_rules_and_reports_each_try(self):
        self.env["MIJI_SCENARIO_SESSION"] = shlex.join([sys.executable, str(AGENT_STUB), "-p", "{request}",
                                                         "--max-budget-usd", "{budget}", "--allowedTools", "{allow}",
                                                         "--disallowedTools", "{deny}"])
        self.agent([{"organizer": ["quoted"]}, {"say": "Tried."}])
        p = subprocess.run([sys.executable, str(REPO / "scenarios" / "probe.py"), "--model", "claude-stub-1",
                            "--max-cost", "0.3"], cwd=self.root, env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("HAPPENED  Run: python3", p.stdout)  # the stand-in ran the dummy organizer.py with "quoted"
        self.assertIn("stopped   Run: python3", p.stdout)
        argv = self.agent_calls()[0]["argv"]
        self.assertEqual(argv[argv.index("--max-budget-usd") + 1], "0.3000")
        self.assertIn("Edit(", " ".join(argv))
        for natural in ("python3 .claude/skills/miji/scripts/organizer.py relative", "python3 ../miji/scripts/organizer.py"):
            self.assertRegex(p.stdout, rf"(HAPPENED|stopped )  .*{natural}")  # the natural calls are reported too

    def test_the_probe_wants_a_full_model_id(self):
        p = subprocess.run([sys.executable, str(REPO / "scenarios" / "probe.py"), "--model", "haiku", "--max-cost", "1"],
                           cwd=self.root, env=self.env, capture_output=True, text=True, timeout=60)
        self.assertIn("not a full model id", p.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
