"""The gate in apply: a merge, an improvement or a reviewed restore goes ahead only with test results bound to
exactly this unit, covering every case, with every blocking entry accepted by name; or with the person's reason,
on the page in words, why tests cannot run."""
import hashlib
import json
import shutil

from runner_support import GOOD, UNIT, RunnerFlow
import results  # noqa: E402
from support import NO_TESTS_REASON, write

REASON = "That request is out of scope for this skill now."


class GateFlow(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.split(["c1"], ["c2", "c3"])
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})

    def set_unit(self, unit=UNIT, **extra):
        path = self.home / "staging" / unit / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def refused(self, *words, unit=UNIT):
        p = self.apply_reviewed(unit, tests_reason=False)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        for w in words:
            self.assertIn(w, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        return p.stderr

    def applied(self, unit=UNIT):
        p = self.apply_reviewed(unit, tests_reason=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.record(self.entries()[-1])

    def rewrite_results(self, change):
        """Change RESULTS.json and write a RESULTS.md that matches it, as a careless agent might."""
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        change(data)
        (stage / "RESULTS.json").write_text(json.dumps(data))
        extras = {"removed": [], "changed": [], "edited": [], "split_changed": False}
        (stage / "RESULTS.md").write_text(results.markdown(results.build_table(data, extras)))


class Basics(GateFlow):
    def test_missing_results_are_refused(self):
        self.refused("test results", "no_tests_reason")

    def test_results_kept_with_the_unit_and_their_hash_recorded(self):
        self.run_test()
        entry = self.applied()
        self.assertIn("VERSION: new", self.body_of("fa-foo"))
        self.assertEqual(entry["approval"]["tests"], "run")
        unit = self.entries()[-1] / "unit"
        self.assertEqual(entry["approval"]["results_sha256"], hashlib.sha256(
            (unit / "RESULTS.json").read_bytes()).hexdigest())
        self.assertTrue((unit / "RESULTS.md").is_file())

    def test_results_not_shown_on_the_page_are_refused(self):
        self.run_test()
        self.approve_spec(UNIT)
        items = [*self.unit_doc(UNIT)]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review(f"{UNIT}-diff", *items)
        self.feedback(f"{UNIT}-diff")
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertIn("RESULTS.md", p.stderr)

    def test_three_cases_need_a_split(self):
        (self.staged / "evals" / "split.json").unlink()
        self.run_test()
        self.refused("--split")

    def test_results_without_the_held_out_cases_are_refused(self):
        self.run_test("--set", "visible")
        self.refused("--set all")

    def test_results_missing_a_case_are_refused_even_with_a_matching_page(self):
        self.run_test()
        self.rewrite_results(lambda d: d.update(raw_cases=d["raw_cases"][1:]))
        self.refused("every case")

    def test_results_marked_incomplete_are_refused(self):
        self.run_test()
        self.rewrite_results(lambda d: d.update(complete=False))
        self.refused("every case")

    def test_a_results_file_this_miji_did_not_write_is_refused_cleanly(self):
        self.run_test()
        for bad in ([], {"format": 1, "blocking": "x"}):
            (self.home / "staging" / UNIT / "RESULTS.json").write_text(json.dumps(bad))
            self.refused("run the tests again")


class Bound(GateFlow):
    def test_another_staged_version_is_refused(self):
        self.run_test()
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "One more line.\n")
        self.refused("staged")

    def test_a_changed_skill_before_is_refused(self):
        self.run_test()
        md = self.live / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text() + "by hand\n")
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        self.refused("removed")

    def test_a_new_live_skill_or_an_edit_is_refused(self):
        self.run_test()
        self.add_skill("newcomer")
        self.refused("live")
        shutil.rmtree(self.live / "newcomer")
        write(self.home / "staging" / UNIT / "edits" / "AGENTS.md", "Use fa-foo.\n")
        self.refused("edits")

    def test_results_copied_from_another_unit_are_refused(self):
        self.run_test()
        self.stage("improve-foo-two", "fa-foo", body="VERSION: new\n", remove=["fa-foo"], kind="improvement",
                   tests_reason=False)
        shutil.copytree(self.staged / "evals", self.home / "staging" / "improve-foo-two" / "fa-foo" / "evals")
        for name in ("RESULTS.json", "RESULTS.md"):
            shutil.copy(self.home / "staging" / UNIT / name, self.home / "staging" / "improve-foo-two" / name)
        self.refused("unit", unit="improve-foo-two")


class Blocking(GateFlow):
    def regress(self):
        self.configure(answers={"c1": GOOD, "c2": {"old": ["good"], "new": ["bad"]}, "c3": GOOD})
        self.run_test()

    def test_an_unaccepted_regression_is_refused_and_an_accepted_one_goes_ahead(self):
        self.regress()
        self.refused("c2 (regression)", "accepted_losses")
        self.set_unit(accepted_losses=[{"case": "c2", "reason": REASON}])
        self.assertEqual(self.applied()["approval"]["accepted_losses"], [{"case": "c2", "reason": REASON}])

    def test_an_emptied_blocking_list_or_a_rewritten_page_is_still_refused(self):
        self.regress()
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        data["blocking"] = []
        (stage / "RESULTS.json").write_text(json.dumps(data))
        self.refused("c2 (regression)")
        md = (stage / "RESULTS.md").read_text()
        for fake in (md.replace("| regression |", "| pass |"), "All good.\n"):
            (stage / "RESULTS.md").write_text(fake)
            self.refused("does not match")

    def test_reasons_must_be_words_and_cases_must_exist(self):
        self.regress()
        self.set_unit(accepted_losses=[{"case": "c2", "reason": "ok"}])
        self.refused("accepted_losses")
        self.set_unit(accepted_losses=[{"case": "c2", "reason": REASON}, {"case": "nothing-here", "reason": REASON}])
        self.refused("nothing-here")


class NoTests(GateFlow):
    def test_a_reason_is_refused_while_cases_can_run(self):
        self.set_unit(no_tests_reason=NO_TESTS_REASON)
        self.refused("case file")

    def test_a_reason_goes_ahead_only_when_shown_in_words(self):
        shutil.rmtree(self.staged / "evals")
        self.set_unit(no_tests_reason="No tool here can start a session; the person accepted that.")
        self.refused("--no-tests")
        self.run_test("--no-tests", "--sub-agents", "no")
        self.assertIn("the person accepted that", (self.home / "staging" / UNIT / "RESULTS.md").read_text())
        entry = self.applied()
        self.assertEqual(entry["approval"]["tests"], "not run")

    def test_a_reason_with_results_is_refused_and_a_blank_one_too(self):
        self.run_test()
        shutil.rmtree(self.staged / "evals")
        self.set_unit(no_tests_reason=NO_TESTS_REASON)
        self.refused("tests were run")
        self.set_unit(no_tests_reason="  ")
        self.refused("no_tests_reason")


class Kinds(RunnerFlow):
    def test_a_merge_is_gated_and_tested_against_what_it_absorbs(self):
        self.adopt("foo", body="VERSION: old\n")
        self.add_skill("bar")
        self.stage("merge-foo-bar", "fa-foo", body="VERSION: new\n", remove=["fa-foo", "bar"], kind="merge",
                   tests_reason=False)
        self.staged = self.home / "staging" / "merge-foo-bar" / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write", {"name": "bar things", "from": "bar"}]))
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        p = self.apply_reviewed("merge-foo-bar", tests_reason=False)
        self.assertIn("test results", p.stderr)
        self.run_test(unit="merge-foo-bar")
        p = self.apply_reviewed("merge-foo-bar", tests_reason=False)
        self.assertIn("bar", p.stderr)
        self.assertIn("contributes_no_job", p.stderr)
        self.case("c2", job="bar things")
        self.configure(answers={"c1": GOOD, "c2": GOOD})
        self.run_test(unit="merge-foo-bar")
        p = self.apply_reviewed("merge-foo-bar", tests_reason=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_reviewed_restore_is_gated(self):
        self.adopt("foo", body="VERSION: old\n")
        first = self.entries()[-1].name
        self.improve("fa-foo", "VERSION: new\n")
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", first, "--skill", "fa-foo",
                "--side", "after", "--id", "back")
        stage = self.home / "staging" / "back"
        md = stage / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text() + "partly changed\n")
        p = self.apply_reviewed("back", tests_reason=False)
        self.assertIn("test results", p.stderr)


class CasesAcrossTheUnit(RunnerFlow):
    def manual_with_case(self, cid):
        self.adopt("foo", body="VERSION: old\n")
        old = self.case(cid, folder=self.live / "fa-foo")
        write(self.live / "fa-foo" / "evals" / "jobs.json", json.dumps(["write"]))
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        return old

    def test_a_removed_case_must_be_shown_and_accepted(self):
        old_case = self.manual_with_case("c9")
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD, "c9": GOOD})
        table = self.run_test()
        self.assertIn({"case": "removed:c9", "status": "case removed"}, table["blocking"])
        self.approve_spec(UNIT)
        stage = self.home / "staging" / UNIT
        shown = [*self.unit_doc(UNIT), "--doc", "Results", stage / "RESULTS.md"]
        shown += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        shown += ["--removed", "old SKILL.md", self.live / "fa-foo" / "SKILL.md"]
        self.review(f"{UNIT}-diff", *shown)
        self.feedback(f"{UNIT}-diff")
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertIn(str(old_case), p.stderr)
        p = self.apply_reviewed(UNIT, tests_reason=False)
        self.assertIn("removed:c9", p.stderr)
        path = stage / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()),
                                    "accepted_losses": [{"case": "removed:c9", "reason": REASON}]}))
        p = self.apply_reviewed(UNIT, tests_reason=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_changed_case_must_be_accepted(self):
        self.manual_with_case("c1")
        self.unit()
        self.case("c1", items=[{"id": "f1", "text": "It answers, loosely.", "kind": "fact"}])
        self.configure(answers={"c1": GOOD})
        self.assertIn({"case": "changed:c1", "status": "case changed"}, self.run_test()["blocking"])

    def test_an_edited_skill_of_the_manual_is_listed_and_must_be_accepted(self):
        self.adopt("bar")
        self.unit()
        write(self.home / "staging" / UNIT / "edits" / ".claude" / "skills" / "fa-bar" / "SKILL.md",
              (self.live / "fa-bar" / "SKILL.md").read_text() + "sharper\n")
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        table = self.run_test()
        self.assertEqual(table["edited_not_tested"], ["fa-bar"])
        p = self.apply_reviewed(UNIT, tests_reason=False)
        self.assertIn("edited:fa-bar", p.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
