"""End to end: a scenario session runs miji's `test` inside a confined run, and the test sessions it starts get what
the confinement file says. No model: `claude` on the session's PATH is a stand-in that logs how it was called and
hands the request to the session or grader stub. Before anything runs, the test checks that `claude` on that PATH
is the stand-in and nothing else.

These break when `organizer.main` stops applying the file's settings (workers clamped, graders on the file's model),
or when the harness writes the file without the per-test-session budget. Earlier tests missed the budget three
times because each checked one piece alone (`confine.write_confinement` given a number, `sessions.session_values`
given a file), never the harness writing the file at the start of a real scenario run and a test session reading it."""
import json
import os
import shutil
import stat
import sys
import unittest

from runner_support import GRADER_STUB, SESSION_STUB
from scenario_support import ScenarioFlow, scenario, stage_adoption
from test_scenarios_play import person
from support import write

WRAPPER = """#!{python}
import json, os, subprocess, sys, time
argv = sys.argv[1:]
request = argv[argv.index("-p") + 1]
stub = os.environ["STUB_DIR"]
active = os.path.join(stub, "active")
os.makedirs(active, exist_ok=True)
mine = os.path.join(active, str(os.getpid()))
open(mine, "w").close()
grading = request.startswith("You are grading") or "RUBRIC LINES:" in request
with open(os.path.join(stub, "claude_calls.jsonl"), "a") as log:
    log.write(json.dumps({{"argv": argv, "grading": grading, "active": len(os.listdir(active))}}) + "\\n")
time.sleep(0 if grading else 0.4)
p = subprocess.run([sys.executable, {grader!r} if grading else {session!r}, request], capture_output=True, text=True)
os.remove(mine)
sys.stdout.write(p.stdout)
sys.exit(p.returncode)
"""
CASES = ("c1", "c2", "c3", "c4")


class NestedTestSessions(ScenarioFlow):
    def setUp(self):
        super().setUp()
        bin_dir = self.root / "bin"
        claude = write(bin_dir / "claude", WRAPPER.format(python=sys.executable, grader=GRADER_STUB,
                                                         session=SESSION_STUB))
        claude.chmod(claude.stat().st_mode | stat.S_IXUSR)
        path = os.pathsep.join([str(bin_dir), os.path.dirname(sys.executable), "/usr/bin", "/bin"])
        if shutil.which("claude", path=path) != str(claude):  # never the real tool
            self.fail(f"`claude` on the test PATH is not the stand-in: {shutil.which('claude', path=path)}")
        self.env["PATH"] = path
        for name in ("MIJI_TEST_GRADER", "MIJI_TEST_SESSION"):  # custom commands are refused in a confined run
            self.env.pop(name, None)
        write(self.stub / "config.json", json.dumps({"answers": {c: {"none": ["good"]} for c in CASES}}))

    def staged_with_cases(self):
        step = stage_adoption()
        cases = "{home}/staging/adopt-notes/fa-notes/evals"
        step["write"][f"{cases}/jobs.json"] = json.dumps(["take notes"])
        for c in CASES:
            step["write"][f"{cases}/{c}.json"] = json.dumps(
                {"id": c, "job": "take notes", "request": f"case:{c} take a note",
                 "checklist": [{"id": "a", "kind": "fact", "text": "It took a note."}]})
        return step

    def claude_calls(self):
        log = self.stub / "claude_calls.jsonl"
        return [json.loads(l) for l in log.read_text().splitlines()] if log.is_file() else []

    def test_test_sessions_get_the_files_workers_grader_model_and_budget(self):
        self.add_scenario(scenario(person=person(), checks=[{"check": "nothing-applied"}],
                                   limits={"cost_usd": 3.0, "turns": 4}))
        self.agent([self.staged_with_cases(),
                    {"organizer": ["test", "--home", "{home}", "--live", "{live}", "--id", "adopt-notes",
                                   "--workers", "8", "--grader-model", "claude-other-9", "--model", "claude-test-1"]},
                    {"say": "Tested."}])
        self.person(["END"])
        self.run_ok()
        calls = self.claude_calls()
        sessions, graders = [c for c in calls if not c["grading"]], [c for c in calls if c["grading"]]
        self.assertTrue(sessions and graders, calls)
        self.assertLessEqual(max(c["active"] for c in calls), 2)  # clamped to the file's test_workers
        for c in graders:
            self.assertEqual(c["argv"][c["argv"].index("--model") + 1], "claude-stub-1")  # the file's, not the flag's
        for c in calls:  # the harness wrote the budget into the file at the start of the run: half the 3.0 cap
            self.assertEqual(float(c["argv"][c["argv"].index("--max-budget-usd") + 1]), 1.5)


if __name__ == "__main__":
    unittest.main()
