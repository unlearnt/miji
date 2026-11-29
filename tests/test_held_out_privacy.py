"""What the agent running miji sees of held-out cases: `test` prints them only as counts unless the person asks
(--show-held-out); job files are handed over by path and answered with "done"; refusals do not name them. The
runner also keeps, per results file, a record of the run (state, model, runs, and why visible cases failed)."""
import hashlib
import json

from runner_support import GOOD, UNIT, RunnerFlow
from support import write

BAD = {"old": ["good"], "new": ["bad"]}


class HeldOut(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        for cid in ("vis-one", "vis-two", "secret-case"):
            self.case(cid)
        self.split(["secret-case"], ["vis-one", "vis-two"])
        self.configure(answers={"vis-one": GOOD, "vis-two": BAD, "secret-case": BAD})

    def test_a_run_with_held_out_cases_prints_them_only_as_counts(self):
        p = self.tool("test", "--home", self.home, "--live", self.live, "--id", UNIT, *self.OWNED)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("secret-case", p.stdout)
        out = json.loads(p.stdout)
        self.assertEqual(out["held_out"]["cases"], 1)
        self.assertEqual(out["held_out"]["statuses"], {"regression": 1})
        self.assertIn("secret-case", (self.home / "staging" / UNIT / "RESULTS.md").read_text())
        shown = self.run_test("--show-held-out")
        self.assertIn("secret-case", json.dumps(shown))

    def test_job_files_ask_for_done_and_are_handed_over_by_path(self):
        folder = self.home / "local" / "jobs" / "one"
        out = self.run_test("--emit-jobs", folder)
        self.assertIn("path", out["how"])
        for job in (folder / "jobs").glob("*.json"):
            self.assertIn("done", json.loads(job.read_text())["reply"])

    def test_a_shell_refusal_does_not_name_a_held_out_case(self):
        self.case("secret-case", needs_shell=True)
        self.case("vis-two", needs_shell=True)
        out = self.fails_test()
        self.assertIn("vis-two", out)
        self.assertNotIn("secret-case", out)
        self.assertIn("1 held-out", out)

    def test_visible_runs_are_counted_in_the_results(self):
        self.run_test("--set", "visible")
        self.run_test("--set", "visible")
        data = json.loads((self.home / "staging" / UNIT / "RESULTS.json").read_text())
        self.assertEqual(data["visible_runs"], 2)
        self.run_test("--set", "all")
        data = json.loads((self.home / "staging" / UNIT / "RESULTS.json").read_text())
        self.assertEqual((data["visible_runs"], data["held_out_runs"]), (2, 1))

    def test_a_run_record_holds_why_visible_cases_failed_and_never_held_out_ones(self):
        self.configure(answers={"vis-one": GOOD, "vis-two": BAD, "secret-case": BAD}, fail_items=[])
        self.run_test()
        rj = self.home / "staging" / UNIT / "RESULTS.json"
        sha = hashlib.sha256(rj.read_bytes()).hexdigest()
        record = json.loads((self.home / "local" / "runs" / UNIT / f"record-{sha[:16]}.json").read_text())
        self.assertEqual(record["runs"], 1)
        self.assertEqual(record["model"], "tool default")
        self.assertEqual(set(record["visible_failures"]), {"vis-two"})
        failed = record["visible_failures"]["vis-two"]
        self.assertEqual(failed["request"], "case:vis-two please do it")
        self.assertEqual(failed["failed"][0]["item"], "f1")
        self.assertEqual(failed["failed"][0]["reason"], "stub")
        self.assertNotIn("secret-case", json.dumps(record))
        write(self.root / "x", "")
