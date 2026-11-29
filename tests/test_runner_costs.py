"""Every session miji's test runner starts is written, with what it cost, to MIJIDIR/local/runs/sessions.jsonl, so a
scenario run can count the test sessions a unit started inside it against its budget."""
import json

from runner_support import GOOD, RunnerFlow


class Costs(RunnerFlow):
    def test_each_test_and_grading_session_is_listed_with_its_cost(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        lines = [json.loads(l) for l in (self.home / "local" / "runs" / "sessions.jsonl").read_text().splitlines()]
        self.assertEqual(sorted(l["kind"] for l in lines), ["grader", "grader", "test", "test"])
        self.assertTrue(all(l["cost_usd"] > 0 for l in lines))


if __name__ == "__main__":
    import unittest
    unittest.main()
