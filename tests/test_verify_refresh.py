"""A verifier's record that went stale only because something the reading is not bound to changed (another live skill,
a teammate's pull) is made again: the cases run again and the kept rubric reading is reused, counted and shown as a
run made again, spending no round. A new reading still needs a change to what the reader judges. And the reader is held to
the spec the person approved: a record read against another SPEC.md is refused."""
import json

from runner_support import GOOD, UNIT
from test_loop import SPEC, LoopFlow
from test_verify import VerifyFlow

TEAMMATE = "teammates-skill"


class InTheLoop(LoopFlow):
    def finished(self, rounds=1):
        self.start(rounds)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()
        p = self.verify(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)

    def data(self):
        return json.loads((self.home / "staging" / UNIT / "VERIFY.json").read_text())

    def test_another_live_skill_appearing_runs_the_verifier_again_not_a_dead_end(self):
        self.finished()
        self.add_skill(TEAMMATE)
        self.assertIn("another state", self.apply_reviewed(UNIT, tests_reason=False, verify=False).stderr)
        readings = len(self.calls("rubric"))
        p = self.verify(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(self.calls("rubric")), readings)  # the rubric was not read again
        data = self.data()
        self.assertEqual((data["consultations"], len(data["repeated_runs"])), (1, 1))
        self.assertEqual(self.loop("status")["verify"]["consultations"], 1)
        self.assertIn("run again", (self.home / "staging" / UNIT / "VERIFY.md").read_text())
        self.assertIn("already answered", self.verify(UNIT).stderr)  # nothing stale now
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_reader_is_held_to_the_approved_spec(self):
        self.start(1)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()
        spec = self.home / "staging" / UNIT / "SPEC.md"
        spec.write_text(SPEC.replace("This addresses one observation.", "The person asked for every special case."))
        self.assertEqual(self.verify(UNIT).returncode, 0)
        spec.write_text(SPEC)
        stage = self.home / "staging" / UNIT
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SPEC.md", p.stderr)
        p = self.verify(UNIT)  # a new reading against the spec the person sees: not a dead end
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads((stage / "VERIFY.json").read_text())["consultations"], 2)
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_flipping_the_spec_back_reuses_the_reading_made_for_it(self):
        self.finished(rounds=1)
        spec = self.home / "staging" / UNIT / "SPEC.md"
        spec.write_text(SPEC + "\nA comment answered.\n")
        self.assertEqual(self.verify(UNIT).returncode, 0)
        spec.write_text(SPEC)
        p = self.verify(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.data()["consultations"], len(self.data()["repeated_runs"])), (2, 1))


class WithoutALoop(VerifyFlow):
    def test_running_again_without_a_loop_and_no_reading_for_nothing(self):
        self.verified()
        self.assertIn("already answered", self.verify(UNIT).stderr)
        self.add_skill(TEAMMATE)
        readings = len(self.calls("rubric"))
        self.verified()
        self.assertEqual(len(self.calls("rubric")), readings)
        data = self.data()
        self.assertEqual((data["consultations"], len(data["repeated_runs"]), data["earlier_answers"]), (1, 1, []))
        self.applied()


if __name__ == "__main__":
    import unittest
    unittest.main()
