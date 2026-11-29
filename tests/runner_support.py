"""Helpers for the test runner's tests: an improvement unit on fa-foo whose before and after versions say
`VERSION: old` and `VERSION: new`, test cases written into the staged copy, and stub session and grader
commands, so no real model session is ever started."""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from support import SCRIPTS, write
from test_history import Flow

sys.path.insert(0, str(SCRIPTS))
STUBS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stubs")
SESSION_STUB = os.path.join(STUBS, "session_stub.py")
GRADER_STUB = os.path.join(STUBS, "grader_stub.py")
UNIT = "improve-foo"
GOOD = {"old": ["good"], "new": ["good"]}


class RunnerFlow(Flow):
    def setUp(self):
        super().setUp()
        self.stub = self.root / "stub"
        self.stub.mkdir()
        self.set_session([sys.executable, SESSION_STUB, "{request}"])
        self.env["MIJI_TEST_GRADER"] = shlex.join([sys.executable, GRADER_STUB, "{request}"])
        self.env["STUB_DIR"] = str(self.stub)
        self.configure()
        from cases import scratch_root  # the scratch projects live outside the sandbox, in the temporary folder
        self.scratch = scratch_root(self.home)
        self.addCleanup(shutil.rmtree, self.scratch, True)

    def set_session(self, argv):
        self.env["MIJI_TEST_SESSION"] = shlex.join(argv)

    def configure(self, **config):
        write(self.stub / "config.json", json.dumps(config))

    def calls(self, who=None):
        log = self.stub / "calls.jsonl"
        found = [json.loads(l) for l in log.read_text().splitlines()] if log.is_file() else []
        return [c for c in found if who in (None, c["who"])]

    def unit(self, jobs=("write",), unit=UNIT):
        """fa-foo in the manual at VERSION: old, and a staged improvement to VERSION: new."""
        if not (self.live / "fa-foo").is_dir():
            self.adopt("foo", body="VERSION: old\n")
        self.stage(unit, "fa-foo", body="VERSION: new\n", remove=["fa-foo"], kind="improvement",
                   tests_reason=False)
        self.staged = self.home / "staging" / unit / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(list(jobs)))
        return self.staged

    def case(self, cid, job="write", items=None, folder=None, **extra):
        items = items or [{"id": "f1", "text": "It answers.", "kind": "fact"}]
        case = {"id": cid, "job": job, "request": f"case:{cid} please do it", "checklist": items, **extra}
        return write((folder or self.staged) / "evals" / f"{cid}.json", json.dumps(case))

    def split(self, held, visible):
        write(self.staged / "evals" / "split.json", json.dumps({"seed": "s", "held_out": held, "visible": visible}))

    OWNED = ("--i-own-this-command",)  # the stub commands are custom commands

    def run_test(self, *args, unit=UNIT):
        return self.ok("test", "--home", self.home, "--live", self.live, "--id", unit, *self.OWNED, *args)

    def fails_test(self, *args, unit=UNIT):
        return self.fails("test", "--home", self.home, "--live", self.live, "--id", unit, *self.OWNED, *args)

    def rows(self, table):
        return {r["id"]: r for r in table["cases"]}

    def leftover_projects(self):
        return [p for p in self.scratch.iterdir() if p.name != "grader"] if self.scratch.is_dir() else []

    def run_jobs(self, folder):
        """Act as the sub-agents: run each job file through the stubs and write the final result."""
        for job_file in sorted((folder / "jobs").glob("*.json")):
            job = json.loads(job_file.read_text())
            stub, text = (SESSION_STUB, job["request"]) if job["type"] == "session" else (GRADER_STUB, job["prompt"])
            cwd = job.get("project") or str(self.root)
            p = subprocess.run([sys.executable, stub, text], cwd=cwd, env=self.env, capture_output=True, text=True)
            final = [json.loads(l) for l in p.stdout.splitlines() if l.startswith("{")]
            result = next((d["result"] for d in final if d.get("type") == "result"), p.stdout)
            write(Path(job["write_result_to"]), result)

    def by_jobs(self, folder):
        out = self.run_test("--emit-jobs", folder)
        while "pending" in out:
            self.run_jobs(folder)
            out = self.run_test("--collect", folder)
        return out
