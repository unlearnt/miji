"""Five items left by the last review: the verifier's page says when no loop recorded the change; whitespace does
not buy another reading, and every earlier answer for the round is on the page; a round that changes nothing is
not recorded; a sub-agent route the agent declares counts as able to run tests; and the not-fixed rule as the
reference states it."""
import json
import shlex

from runner_support import GOOD, UNIT
from support import REPO, write
from test_loop import LoopFlow
from test_verify import VerifyFlow

REASON = "The person accepts this for the reason they gave in chat."
NO_SESSIONS = "No tool here can start a session; the person accepted that."


class NoLoop(VerifyFlow):
    def test_the_page_says_no_loop_recorded_the_change(self):
        self.verified()
        self.assertIn("No loop record: whoever wrote the change could see every case.", self.page())

    def test_every_earlier_answer_is_listed_without_a_loop(self):
        self.verified()
        self.respec()
        self.verified()
        page = self.page()
        self.assertIn("Earlier answers", page)
        self.assertEqual(len(self.data()["earlier_answers"]), 1)
        self.assertEqual(self.data()["earlier_answers"][0]["verdict"], "pass")

    def test_removing_the_files_in_staging_does_not_reset_the_list(self):
        self.verified()
        self.respec(1)
        self.verified()
        stage = self.home / "staging" / UNIT
        for name in ("verify_answers.json", "verify_runs.json", "VERIFY.json"):
            (stage / name).unlink(missing_ok=True)
        self.respec(2)
        self.verified()
        self.assertEqual(len(self.data()["earlier_answers"]), 2)
        self.assertEqual(self.data()["consultations"], 3)


class FishingForAPass(LoopFlow):
    def finished(self):
        self.start()
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()
        self.assertEqual(self.verify(UNIT).returncode, 0)

    def test_whitespace_in_unit_json_or_the_spec_buys_no_new_reading(self):
        self.finished()
        stage = self.home / "staging" / UNIT
        unit = stage / "UNIT.json"
        unit.write_text(json.dumps(json.loads(unit.read_text()), indent=3) + " \n")
        self.assertIn("already answered", self.verify(UNIT).stderr)
        spec = stage / "SPEC.md"
        spec.write_text(spec.read_text().replace("step two", "step  two") + "\n\n")
        p = self.verify(UNIT)  # the same words: the verifier only runs again, with the reading it has
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads((stage / "VERIFY.json").read_text())["consultations"], 1)

    def test_unrelated_changes_buy_no_new_reading(self):
        self.finished()
        self.set_unit(accepted_losses=[{"case": "verify:regression", "reason": REASON}])
        self.assertIn("already answered", self.verify(UNIT).stderr)
        self.add_skill("unrelated-pending")
        self.assertEqual(self.verify(UNIT).returncode, 0)  # run again: the cases again, the reading kept
        data = json.loads((self.home / "staging" / UNIT / "VERIFY.json").read_text())
        self.assertEqual((data["consultations"], len(data["repeated_runs"])), (1, 1))

    def test_a_real_change_buys_one_and_the_page_lists_the_earlier_answers_of_this_round_only(self):
        self.finished()
        spec = self.home / "staging" / UNIT / "SPEC.md"
        spec.write_text(spec.read_text().replace("fixed means the reply", "fixed means that the reply"))
        self.assertEqual(self.verify(UNIT).returncode, 0)
        stage = self.home / "staging" / UNIT
        page = (stage / "VERIFY.md").read_text()
        self.assertIn("Earlier answers for round 1", page)
        earlier = json.loads((stage / "VERIFY.json").read_text())["loop"]["earlier_answers"]
        self.assertEqual([a["verdict"] for a in earlier], ["pass"])
        self.one_round("Another round.")
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertEqual(json.loads((stage / "VERIFY.json").read_text())["earlier_answers"], [])

    def set_unit(self, **extra):
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))


class NoChangeNoRound(LoopFlow):
    def test_a_hand_edit_in_staging_with_the_work_folder_unchanged_records_no_round(self):
        self.start()
        self.loop("brief")
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "changed by hand in staging\n")
        out = self.loop_fails("round")
        self.assertIn("the version the last round recorded", out)
        self.assertEqual(self.loop("status")["rounds_used"], 0)
        self.assertIn("changed by hand in staging", md.read_text())


class DeclaredSubAgents(LoopFlow):
    def setUp(self):
        super().setUp()
        self.env["MIJI_TEST_SESSION"] = shlex.join(["no-such-session-here", "{request}"])
        self.env["MIJI_TEST_GRADER"] = shlex.join(["no-such-reader-here", "{request}"])
        self.set_unit(no_tests_reason=NO_SESSIONS)

    def set_unit(self, **extra):
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def can_run(self, *extra):
        return self.ok("test", "--home", self.home, "--live", self.live, "--can-run", "--i-own-this-command", *extra)

    def test_can_run_counts_a_declared_sub_agent_route(self):
        out = self.can_run()
        self.assertFalse(out["direct"])
        self.assertIsNone(out["can_run"])
        out = self.can_run("--sub-agents", "yes")
        self.assertEqual((out["can_run"], out["sub_agents_stated"]), (True, "yes"))
        out = self.can_run("--sub-agents", "no")
        self.assertEqual((out["can_run"], out["sub_agents_stated"]), (False, "no"))

    def test_the_no_tests_route_needs_the_statement_and_refuses_a_sub_agent_route(self):
        self.assertIn("--sub-agents", self.fails_test("--no-tests"))
        self.assertIn("sub-agent", self.fails_test("--no-tests", "--sub-agents", "yes"))
        self.run_test("--no-tests", "--sub-agents", "no")
        page = (self.home / "staging" / UNIT / "RESULTS.md").read_text()
        self.assertIn("The agent stated that its tool cannot start other agents", page)

    def test_the_gate_refuses_a_page_written_with_a_sub_agent_route(self):
        self.run_test("--no-tests", "--sub-agents", "no")
        stage = self.home / "staging" / UNIT
        write(stage / "NO_TESTS.json", json.dumps({"sub_agents": "yes"}))
        self.set_unit(accepted_losses=[{"case": "verify:not-verified", "reason": REASON}])
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("sub-agent", p.stderr)


class NoStatement(DeclaredSubAgents):
    def test_the_gate_refuses_a_no_tests_page_without_the_statement(self):
        self.run_test("--no-tests", "--sub-agents", "no")
        (self.home / "staging" / UNIT / "NO_TESTS.json").unlink()
        self.set_unit(accepted_losses=[{"case": "verify:not-verified", "reason": REASON}])
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--sub-agents", p.stderr)


class NotFixedText(LoopFlow):
    def test_the_reference_states_the_rule_the_code_applies(self):
        text = (REPO / "skills" / "miji" / "references" / "test-and-tune.md").read_text()
        self.assertNotIn("an improvement that addresses that id", text)
        self.assertIn("whether or not the unit addresses", text)


if __name__ == "__main__":
    import unittest
    unittest.main()
