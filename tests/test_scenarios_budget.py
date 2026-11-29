"""--max-cost bounds the run: every session is started with an allowance (the tool's --max-budget-usd), reserved
from what is left and shared among the workers; a turn whose nested test sessions pass its allowance is stopped
while it runs; the person, the grader and the preflight count; the run ends non-zero, marked over budget."""
import json
import time

from scenario_support import ScenarioFlow, scenario


def quiet():
    return {"brief": "b"}


class Budget(ScenarioFlow):
    def allowances(self):
        return [float(c["argv"][c["argv"].index("--max-budget-usd") + 1]) for c in self.agent_calls()]

    def test_each_turn_gets_an_allowance_within_what_is_left(self):
        self.add_scenario(scenario(person=quiet(), checks=[{"check": "nothing-applied"}], limits={"cost_usd": 1.0}))
        self.agent([{"say": "One?", "cost": 0.6}], [{"say": "Two.", "cost": 0.1}])
        self.person(["Go on.", "END"])
        self.run_ok()
        first, second = self.allowances()
        self.assertLessEqual(first, 1.0)
        self.assertLessEqual(second, round(1.0 - 0.6 - 0.001, 4))  # the person's 0.001 counted too

    def test_workers_share_what_is_left(self):
        self.add_project("other", self.project_data())
        self.add_scenario(scenario(person=quiet(), checks=[{"check": "nothing-applied"}], projects=["tiny", "other"],
                                   limits={"cost_usd": 50}))
        self.agent(*([{"say": "Done.", "sleep": 1, "cost": 0.1}] for _ in range(2)))
        self.person(["END"])
        self.run_ok("--workers", "2", "--max-cost", "4")
        self.assertTrue(all(a <= 2.0 for a in self.allowances()), self.allowances())

    def test_a_turn_whose_test_sessions_pass_its_allowance_is_stopped_while_it_runs(self):
        line = json.dumps({"kind": "test", "cost_usd": 5.0})
        self.add_scenario(scenario(person=quiet(), checks=[{"check": "nothing-applied"}], limits={"cost_usd": 1.0}))
        self.agent([{"write": {"{home}/local/runs/sessions.jsonl": line + "\n"}}, {"sleep": 20}, {"say": "Late."}])
        started = time.monotonic()
        p = self.harness("run", "--max-cost", "50")
        self.assertLess(time.monotonic() - started, 15)
        record = self.record()
        self.assertEqual(record["status"], "errored")
        self.assertIn("passed the turn's allowance", record["errored"])
        self.assertEqual(record["cost"]["nested_test_sessions"], 5.0)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_person_the_grader_and_the_preflight_count(self):
        self.add_scenario(scenario(person=quiet(), checks=[{"check": "nothing-applied"}]))
        self.agent([{"say": "Anything?", "cost": 0.0}], [{"say": "Done.", "cost": 0.0}])
        self.person(["Go on.", "END"])
        self.run_ok()
        cost = self.record()["cost"]
        self.assertEqual((cost["person"], cost["grader"]), (0.002, 0.001))
        saved = json.loads(next(self.runs.glob("*/results.json")).read_text())
        self.assertEqual(saved["spent"], round(0.002 + 0.001 + 0.001, 6))  # with the preflight's

    def test_every_agent_reading_counts_not_only_the_last(self):
        self.add_scenario(scenario(person=quiet(), checks=[{"check": "nothing-applied"}], limits={"cost_usd": 0.5}))
        self.agent([{"say": "One?", "cost": 0.3}], [{"say": "Two?", "cost": 0.3}], [{"say": "Three."}])
        self.person(["Go on."])
        self.run_ok()
        record = self.record()
        self.assertEqual(record["status"], "errored")
        self.assertIn("cost cap", record["errored"])
        self.assertEqual(record["cost"]["counted"] >= 0.6, True)


if __name__ == "__main__":
    import unittest
    unittest.main()
