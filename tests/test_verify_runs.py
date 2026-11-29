"""Every run of the verifier on a unit is on record where removing VERIFY.json cannot reset it: each run made again
goes into LOOP.json (with no loop, into the two answer files) and onto VERIFY.md, and a running hash of the list is
kept in RESULTS.json and local/runs/<id>/, so a cut list is noticed. Any kind that failed in an earlier run on the
same staged skill in the same round stays on the page ("failed in run N of M") and blocks unless accepted by name,
rubric kinds too; runs on another staged skill or in another round do not count. Each rubric reading's hash is kept
with its consultation, so an edited verify_readings.json or VERIFY.json is refused; a kept reading that is gone is
read again, counted and shown; a deleted or edited VERIFY.md is written again from a current record."""
import json
import unittest
from unittest import mock

from runner_support import GOOD, UNIT
from test_loop import SPEC, LoopFlow
from test_verify import VerifyFlow

FLAKY = {"old": ["good"], "new": ["bad", "bad", "good"]}  # c1 fails twice in the first run, then passes
TWICE = {"old": ["good"], "new": ["bad", "bad", "bad", "bad", "good"]}  # fails in two runs, then passes
ALL_GOOD = {c: GOOD for c in ("c1", "c2", "c3")}


class Runs:
    def unit_dir(self):
        return self.home / "staging" / UNIT

    def data(self):
        return json.loads((self.unit_dir() / "VERIFY.json").read_text())

    def page(self):
        return (self.unit_dir() / "VERIFY.md").read_text()

    def verified(self, *args):
        p = self.verify(UNIT, *args)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout)

    def again(self, n):
        """Something the reading is not bound to changes (a teammate's skill appears), and verify runs again."""
        self.add_skill(f"teammate-{n}")
        return self.verified()

    def accept(self, *kinds):
        path = self.unit_dir() / "UNIT.json"
        found = [{"case": k, "reason": "The person accepts this for the reason they gave."} for k in kinds]
        path.write_text(json.dumps({**json.loads(path.read_text()), "accepted_losses": found}))

    def apply_result(self):
        return self.apply_reviewed(UNIT, tests_reason=False, verify=False)


class InTheLoop(Runs, LoopFlow):
    def finished(self, c1=GOOD, rounds=1, **config):
        self.start(rounds)
        self.configure(answers={"c1": c1, "c2": GOOD, "c3": GOOD}, **config)
        self.one_round()
        return self.verified()

    def test_a_failing_run_then_a_passing_one_still_blocks_until_accepted_by_name(self):
        self.assertEqual(self.finished(FLAKY), {"verdict": "fail", "kinds": {"regression": 1}})
        self.assertEqual(self.again(1), {"verdict": "fail", "kinds": {}, "failed_in_earlier_runs": {"regression": 1}})
        loop = json.loads((self.unit_dir() / "LOOP.json").read_text())
        self.assertEqual([r["kinds"] for r in loop["repeated_runs"]], [{}])
        self.assertEqual([v["kinds"] for v in loop["verifications"]], [{"regression": 1}])
        page = self.page()
        self.assertIn("The verifier was run again 1 time", page)
        self.assertIn("regression: failed in run 1 of 2; blocks unless accepted as verify:regression", page)
        self.assertNotIn("refresh", page.lower())
        self.assertIn("verify:regression", self.apply_result().stderr)
        self.accept("verify:regression")
        p = self.apply_result()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_kind_failing_now_is_not_listed_as_an_earlier_failure(self):
        self.finished(TWICE)
        self.assertEqual(self.again(1)["kinds"], {"regression": 1})
        self.assertEqual(self.data()["earlier_runs"], {})
        self.assertEqual(self.again(2)["failed_in_earlier_runs"], {"regression": 2})
        self.assertIn("regression: failed in runs 1 and 2 of 3", self.page())

    def test_the_gate_compares_the_earlier_runs_with_the_record(self):
        self.finished(FLAKY)
        self.again(1)
        data = self.data()
        data["earlier_runs"] = {}
        (self.unit_dir() / "VERIFY.json").write_text(json.dumps(data))
        from verify_page import markdown
        (self.unit_dir() / "VERIFY.md").write_text(markdown(data))
        self.assertIn("record of its runs", self.apply_result().stderr)

    def test_a_run_in_another_round_does_not_count_even_on_the_same_skill(self):
        self.start(3)
        self.configure(answers={"c1": FLAKY, "c2": GOOD, "c3": GOOD})
        work = self.root.joinpath(self.loop("brief")["work"])
        first = (work / "SKILL.md").read_text() + "Name the order in step two.\n"
        (work / "SKILL.md").write_text(first)
        self.loop("round")
        self.run_test("--set", "visible")
        self.assertEqual(self.verified()["kinds"], {"regression": 1})
        self.one_round("Something else.")
        work = self.root.joinpath(self.loop("brief")["work"])
        (work / "SKILL.md").write_text(first)  # round 3 puts back round 1's skill
        self.loop("round")
        self.run_test("--set", "visible")
        self.assertEqual(self.verified(), {"verdict": "pass"})
        self.assertEqual(self.data()["earlier_runs"], {})

    def test_removing_verify_json_does_not_reset_the_runs_again(self):
        self.finished()
        self.again(1)
        for name in ("VERIFY.json", "VERIFY.md"):
            (self.unit_dir() / name).unlink()
        self.again(2)
        self.assertEqual(len(self.data()["repeated_runs"]), 2)
        self.assertIn("run again 2 time", self.page())
        self.assertEqual(self.data()["consultations"], 1)

    def test_cutting_the_list_of_runs_is_noticed(self):
        self.finished(FLAKY)
        self.again(1)
        path = self.unit_dir() / "LOOP.json"
        loop = json.loads(path.read_text())
        path.write_text(json.dumps({**loop, "repeated_runs": []}))
        self.assertIn("record of its runs is gone", self.apply_result().stderr)
        p = self.verify(UNIT)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("record of its runs is gone", p.stderr)
        self.assertNotIn("changed by hand", p.stderr)

    def test_an_earlier_record_put_back_is_refused_and_is_not_a_dead_end(self):
        self.finished()
        kept = {n: (self.unit_dir() / n).read_text() for n in ("VERIFY.json", "VERIFY.md")}
        (self.unit_dir() / "VERIFY.json").unlink()
        self.verified()  # run again: the record was gone
        for n, text in kept.items():
            (self.unit_dir() / n).write_text(text)
        self.assertIn("later run", self.apply_result().stderr)
        self.verified()  # run again, not "already answered"
        self.assertEqual(len(self.data()["repeated_runs"]), 2)
        self.assertIn("VERIFY.json was missing or was an earlier record", self.page())
        p = self.apply_result()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_deleted_or_edited_page_is_written_again_from_the_current_record(self):
        self.finished()
        md = self.unit_dir() / "VERIFY.md"
        kept, sessions = md.read_text(), len(self.calls())
        for damage in (md.unlink, lambda: md.write_text(kept + "edited\n")):
            damage()
            self.assertNotEqual(self.apply_result().returncode, 0)
            out = self.verified()
            self.assertIn("written again", out["page"])
            self.assertEqual(md.read_text(), kept)
            self.assertEqual(len(self.calls()), sessions)
        self.assertEqual(self.data()["consultations"], 1)
        p = self.apply_result()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_an_edited_kept_reading_is_refused(self):
        self.finished(rubric_fail={"general": "names a tool"})
        path = self.unit_dir() / "verify_readings.json"
        path.write_text(path.read_text().replace('"pass": false', '"pass": true'))
        self.add_skill("teammate")
        p = self.verify(UNIT)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed by hand", p.stderr)

    def test_an_edited_reading_in_verify_json_is_refused_by_the_gate(self):
        self.finished(rubric_fail={"general": "names a tool"})
        data = self.data()
        for line in data["rubric_lines"]:
            line["pass"] = True
        data.update(kinds={}, names={})
        (self.unit_dir() / "VERIFY.json").write_text(json.dumps(data))
        from verify_page import markdown
        (self.unit_dir() / "VERIFY.md").write_text(markdown(data))
        p = self.apply_result()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("reading", p.stderr)

    def test_a_reading_gone_then_passing_after_one_that_failed_shows_both_and_blocks(self):
        self.finished(rubric_fail={"general": "names a tool"})
        (self.unit_dir() / "verify_readings.json").unlink()
        self.configure(answers=ALL_GOOD)
        self.add_skill("teammate")
        readings = len(self.calls("rubric"))
        out = self.verified()
        self.assertEqual(len(self.calls("rubric")), readings + 1)
        self.assertEqual(out["failed_in_earlier_runs"], {"too-specific": 1})
        self.assertEqual(self.data()["consultations"], 2)
        page = self.page()
        self.assertIn("was gone, so the rubric was read again", page)
        self.assertIn("too-specific 1", page)  # the earlier answer, listed
        self.assertIn("too-specific: failed in run 1 of 2", page)
        self.assertIn("verify:too-specific", self.apply_result().stderr)

    def test_a_reading_reused_after_the_spec_is_flipped_back_says_so(self):
        self.finished()
        spec = self.unit_dir() / "SPEC.md"
        spec.write_text(SPEC + "\nA comment answered.\n")
        self.verified()
        spec.write_text(SPEC)
        self.verified()
        page = self.page()
        self.assertIn("the reading made for this version of the spec was reused", page)
        self.assertNotIn("is not bound to changed", page)


class WithoutALoop(Runs, VerifyFlow):
    def test_runs_again_are_kept_in_both_answer_files_and_a_cut_list_is_noticed(self):
        self.configure(answers={"c1": TWICE, "c2": GOOD, "c3": GOOD})
        self.verified()
        self.again(1)
        self.again(2)
        files = [self.unit_dir() / "verify_answers.json", self.home / "local" / "runs" / UNIT / "verify_answers.json"]
        for f in files:
            self.assertEqual([bool(a.get("repeat")) for a in json.loads(f.read_text())], [False, True, True])
        files[0].unlink()
        (self.unit_dir() / "VERIFY.json").unlink()
        self.again(3)
        self.assertEqual((self.data()["consultations"], len(self.data()["repeated_runs"])), (1, 3))
        self.assertIn("regression: failed in runs 1 and 2 of 4", self.page())
        self.assertIn("verify:regression", self.apply_result().stderr)
        for f in files:
            f.unlink()
        self.assertIn("record of its runs is gone", self.verify(UNIT).stderr)

    def test_a_run_on_another_staged_skill_does_not_count(self):
        self.configure(answers={"c1": FLAKY, "c2": GOOD, "c3": GOOD})
        self.assertEqual(self.verified()["kinds"], {"regression": 1})
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "One more line.\n")
        self.assertEqual(self.verified(), {"verdict": "pass"})
        self.assertEqual(self.data()["earlier_runs"], {})

    def test_a_whitespace_only_change_to_the_staged_skill_buys_no_new_reading_and_clears_nothing(self):
        self.configure(answers={"c1": FLAKY, "c2": GOOD, "c3": GOOD})
        self.assertEqual(self.verified()["kinds"], {"regression": 1})
        readings = len(self.calls("rubric"))
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "\n\n   \n")
        out = self.verified()
        self.assertEqual(out["failed_in_earlier_runs"], {"regression": 1})
        self.assertEqual(len(self.calls("rubric")), readings)
        self.assertEqual(self.data()["consultations"], 1)

    def test_a_reading_reused_after_the_skill_is_changed_back_says_so(self):
        md = self.staged / "SKILL.md"
        kept = md.read_text()
        self.verified()
        md.write_text(kept + "One more line.\n")
        self.verified()
        md.write_text(kept)
        self.verified()
        self.assertIn("what the reading is bound to was changed back", self.page())

    def test_the_gate_compares_the_runs_again_shown_with_the_record(self):
        self.verified()
        self.again(1)
        data = self.data()
        data["repeated_runs"] = []
        (self.unit_dir() / "VERIFY.json").write_text(json.dumps(data))
        from verify_page import markdown
        (self.unit_dir() / "VERIFY.md").write_text(markdown(data))
        self.assertIn("record of its runs", self.apply_result().stderr)

    def test_a_list_of_the_same_length_with_other_runs_is_noticed(self):
        self.verified()
        self.again(1)
        for f in (self.unit_dir() / "verify_answers.json", self.home / "local" / "runs" / UNIT / "verify_answers.json"):
            runs = json.loads(f.read_text())
            runs[0]["kinds"] = {"too-specific": 1}
            f.write_text(json.dumps(runs))
        self.assertIn("record of its runs is gone", self.verify(UNIT).stderr)

    def test_the_hash_kept_in_results_json_is_read(self):
        self.verified()
        self.again(1)  # the cases run again, so RESULTS.json now carries the hash of the first run
        self.assertEqual(json.loads((self.unit_dir() / "RESULTS.json").read_text())["verify_runs"]["count"], 1)
        (self.home / "local" / "runs" / UNIT / "verify_chain.json").unlink()
        for f in (self.unit_dir() / "verify_answers.json", self.home / "local" / "runs" / UNIT / "verify_answers.json"):
            runs = json.loads(f.read_text())
            runs[0]["kinds"] = {"too-specific": 1}  # the consultation is still found; only the kept hash differs
            f.write_text(json.dumps(runs))
        p = self.verify(UNIT)
        self.assertIn("record of its runs is gone", p.stderr)
        self.assertIn("abandon --id", p.stderr)
        self.assertNotIn("from git", p.stderr)

    def test_a_consultation_keeps_the_hash_beside_the_run_records(self):
        self.verified()
        chain = json.loads((self.home / "local" / "runs" / UNIT / "verify_chain.json").read_text())
        self.assertEqual(chain["count"], 1)

    def test_an_edited_kept_reading_is_refused(self):
        self.configure(answers=ALL_GOOD, rubric_fail={"general": "names a tool"})
        self.verified()
        path = self.unit_dir() / "verify_readings.json"
        path.write_text(path.read_text().replace('"pass": false', '"pass": true'))
        self.add_skill("teammate")
        self.assertIn("changed by hand", self.verify(UNIT).stderr)

    def test_a_kept_reading_that_is_gone_is_read_again_and_shown(self):
        self.verified()
        (self.unit_dir() / "verify_readings.json").unlink()
        self.add_skill("teammate")
        self.verified()
        self.assertEqual(self.data()["consultations"], 2)
        self.assertIn("was gone, so the rubric was read again", self.page())
        p = self.apply_result()
        self.assertEqual(p.returncode, 0, p.stderr)


class OtherUnits(Runs, VerifyFlow):
    """Consultations are kept per unit; abandoning one keeps a line of them, and VERIFY.md for the same skill lists
    every other unit's consultations (abandoned or still staged) since the skill's last applied change: shown, not
    blocking."""

    def abandon(self, unit=UNIT):
        p = self.tool("abandon", "--home", self.home, "--live", self.live, "--id", unit, "--approved-in-chat", "Drop it.")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_an_abandoned_units_consultations_are_shown_for_the_next_unit_of_the_same_id(self):
        self.configure(answers=ALL_GOOD, rubric_fail={"general": "names a tool"})
        self.verified()
        kept = self.abandon()["kept"]
        self.assertEqual((kept["names"], kept["consultations"], kept["kinds_seen"]), (["fa-foo"], 1, ["too-specific"]))
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.split(["c1"], ["c2", "c3"])
        self.configure(answers=ALL_GOOD)
        self.assertEqual(self.verified(), {"verdict": "pass"})  # shown, not blocking
        self.assertEqual(self.data()["consultations"], 1)  # the count within this unit starts again
        page = self.page()
        self.assertIn("The verifier on this skill in other units", page)
        self.assertIn("improve-foo (abandoned; about fa-foo): 1 consultation(s)", page)
        self.assertIn("too-specific", page)

    def test_a_second_unit_for_the_same_skill_still_staged_is_shown(self):
        self.verified()
        other = self.home / "staging" / "improve-foo-two"
        import shutil
        shutil.copytree(self.unit_dir(), other)
        p = self.verify("improve-foo-two")
        self.assertEqual(p.returncode, 0, p.stderr)
        page = (other / "VERIFY.md").read_text()
        self.assertIn("improve-foo (still staged; about fa-foo): 1 consultation(s)", page)


class RunsAgainShown(unittest.TestCase):
    def test_only_the_runs_again_of_this_round_are_shown(self):
        import verify_runs as vr
        runs = [{"n": 1, "at": "a", "kinds": {}, "repeat": True}, {"n": 2, "at": "b", "kinds": {}, "repeat": True},
                {"n": 2, "at": "c", "kinds": {}, "repeat": False}]
        with mock.patch.object(vr, "all_runs", return_value=runs), mock.patch.object(vr, "round_now", return_value=2):
            self.assertEqual([r["at"] for r in vr.repeats_shown("stage")], ["b"])


if __name__ == "__main__":
    import unittest
    unittest.main()
