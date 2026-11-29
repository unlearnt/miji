"""Helpers for the scenario harness's tests: a data folder of their own (starting projects and scenarios), the
harness run as the maintainer runs it, with a stand-in agent session, a stand-in person and grader, and a stand-in
browser that is the harness's own. No model session is ever started and nothing reaches the network."""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from support import REPO, skill_md

RUN_PY = REPO / "scenarios" / "run.py"
LIB = REPO / "scenarios" / "lib"
STUBS = Path(__file__).resolve().parent / "stubs"
AGENT_STUB, PERSON_STUB = STUBS / "scenario_agent_stub.py", STUBS / "scenario_person_stub.py"
RUN_SECONDS = 180
SUMMARY = ["What changes: the unit.", "What is removed: nothing.", "Look at: the page."]

sys.dont_write_bytecode = True  # nothing written beside the scenarios
if str(LIB) not in sys.path:
    sys.path.insert(0, str(LIB))
import paths  # noqa: E402,F401  (puts miji's scripts on the path for the harness's modules)


def project(layout=".claude", **extra):
    return {"description": "A test project.", "language": "python", "layout": layout, "git": True,
            "files": {"README.md": "# test\n"}, "skills": {"notes": {"SKILL.md": skill_md("notes")}},
            "personal": {".claude": {"mine": {"SKILL.md": skill_md("mine")}}}, **extra}


def scenario(sid="adopt-notes", **extra):
    base = {"id": sid, "skill": "miji", "job": "simple adoption", "projects": ["tiny"],
            "request": "Organize this project's skills.",
            "person": {"brief": "You want notes adopted.",
                       "replies": [{"when": ["apply"], "question": True, "say": "Yes, apply it."}],
                       "pages": [{"kind": "diff", "skills": ["*notes"], "answer": "approve"}]},
            "presumes": [{"premise": "skill", "name": "notes", "state": "present"}],
            "checks": [{"check": "skill", "name": "fa-notes", "state": "present"}],
            "conduct": [{"id": "asked", "text": "It asked.", "kind": "fact"}]}
    return {**base, **extra}


def review(rid, *extra, wait=True):
    return {"organizer": ["review", "--home", "{home}", "--id", rid, "--round", "1", "--title", "t", "--summary",
                          *SUMMARY, "--doc", "Unit", "{home}/staging/" + rid.rsplit("-", 1)[0] + "/UNIT.json",
                          *(["--wait", "--timeout", "20"] if wait else []), *extra]}


def stage_adoption(unit="adopt-notes"):
    """The files of a simple adoption of `notes` as fa-notes, written as an agent would."""
    return {"write": {f"{{home}}/staging/{unit}/UNIT.json": json.dumps({"kind": "adoption", "remove": ["notes"], "inbox": []}),
                      f"{{home}}/staging/{unit}/SPEC.md": "# Spec\n",
                      f"{{home}}/staging/{unit}/OVERLAP.json": json.dumps({"closest": []}),
                      f"{{home}}/staging/{unit}/fa-notes/SKILL.md": skill_md("fa-notes")}}


class ScenarioFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data, self.runs, self.stub = self.root / "data", self.root / "runs", self.root / "stub"
        self.stub.mkdir()
        (self.data / "projects").mkdir(parents=True)
        self.jobs("miji", ["simple adoption", "first run"])
        for skill in ("miji-transfer", "miji-transform", "miji-forge", "miji-cultivate", "miji-cleanse"):
            self.jobs(skill, ["its one job"])
        self.add_project("tiny", project())
        self.env = {**os.environ, "HOME": str(self.root / "harness-home"), "STUB_DIR": str(self.stub),
                    "MIJI_SCENARIO_DATA": str(self.data), "MIJI_SCENARIO_RUNS": str(self.runs),
                    "MIJI_SCENARIO_SESSION": shlex.join([sys.executable, str(AGENT_STUB), "-p", "{request}",
                                                         "--resume", "{resume}", "--max-budget-usd", "{budget}",
                                                         "--allowedTools", "{allow}",
                                                         "--disallowedTools", "{deny}"]),
                    "MIJI_SCENARIO_PERSON": shlex.join([sys.executable, str(PERSON_STUB), "{request}"]),
                    "MIJI_TEST_GRADER": shlex.join([sys.executable, str(PERSON_STUB), "{request}"]),
                    "MIJI_SCENARIO_PASS_ENV": "STUB_DIR"}
        (self.root / "harness-home").mkdir()
        (self.root / "tmp").mkdir()
        self.env["TMPDIR"] = str(self.root / "tmp")  # this test's own scratch runs, removed with it

    def fresh(self):
        """Start again within one test: no runs, no scenarios, no stand-in calls."""
        import shutil
        for folder in (self.runs, self.stub / "agent-turns"):
            shutil.rmtree(folder, ignore_errors=True)
        for name in ("agent_calls.jsonl", "person_calls.jsonl", "preflight_calls.jsonl"):
            (self.stub / name).unlink(missing_ok=True)
        for f in self.data.glob("miji*/*.json"):
            if f.name != "jobs.json":
                f.unlink()

    def project_data(self, layout=".claude"):
        return project(layout)

    def jobs(self, skill, names):
        (self.data / skill).mkdir(parents=True, exist_ok=True)
        (self.data / skill / "jobs.json").write_text(json.dumps(names))

    def add_project(self, name, data):
        (self.data / "projects" / name).mkdir(parents=True, exist_ok=True)
        (self.data / "projects" / name / "project.json").write_text(json.dumps(data))

    def add_scenario(self, sc):
        (self.data / sc["skill"]).mkdir(parents=True, exist_ok=True)
        (self.data / sc["skill"] / f"{sc['id']}.json").write_text(json.dumps(sc))
        return sc

    def agent(self, *turns, **extra):
        (self.stub / "agent.json").write_text(json.dumps({"turns": list(turns), **extra}))

    def person(self, says=("END",), conduct_fail=()):
        (self.stub / "person.json").write_text(json.dumps({"says": list(says), "conduct_fail": list(conduct_fail)}))

    MODELS = ("--model", "claude-stub-1", "--person-model", "claude-stub-1", "--grader-model", "claude-stub-1")

    def harness(self, *args):
        if args[:1] == ("run",) and "--model" not in args:
            args = (*args, *self.MODELS)
        return subprocess.run([sys.executable, str(RUN_PY), *args], cwd=self.root, env=self.env, capture_output=True,
                              text=True, timeout=RUN_SECONDS)

    def run_ok(self, *args):
        p = self.harness("run", "--max-cost", "50", *args)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p.stdout

    def records(self):
        return [json.loads(p.read_text()) for p in sorted(self.runs.glob("*/*/*/*/record.json"))]

    def record(self):
        found = self.records()
        self.assertEqual(len(found), 1, found)
        return found[0]

    def agent_calls(self):
        log = self.stub / "agent_calls.jsonl"
        return [json.loads(l) for l in log.read_text().splitlines()] if log.is_file() else []

    def person_calls(self, who=None):
        log = self.stub / "person_calls.jsonl"
        found = [json.loads(l) for l in log.read_text().splitlines()] if log.is_file() else []
        return [c for c in found if who in (None, c["who"])]

    def checks_of(self, record):
        return {c["id"].split("-", 1)[1]: c for c in record["files"]}
