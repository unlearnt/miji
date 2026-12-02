"""Test results beside a unit's diff (ADR 0008): the diff page shows them only when they were made for exactly this
unit as staged and live now, cover its cases and match the table their raw outcomes make; otherwise it leaves them out
and says so in one line. Nothing waits on them: the unit goes live either way, and the entry keeps what was shown."""
import hashlib
import json
import shutil

from runner_support import GOOD, UNIT, RunnerFlow
import results  # noqa: E402
from shown_results import STALE
from support import write

class GateFlow(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})

    def set_unit(self, unit=UNIT, **extra):
        path = self.home / "staging" / unit / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def left_out(self, unit=UNIT):
        """The unit goes live, and its page left the results out with the one line saying so."""
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stderr)
        page = self.diff_page(unit)
        self.assertIn(STALE, page)
        self.assertNotIn("Test results for", page)
        self.assertNotIn("tests", self.record(self.entries()[-1])["approval"])

    def shown(self, unit=UNIT):
        """The unit goes live, its page showed the results, and the entry keeps them."""
        approval = self.applied(unit)["approval"]
        page = self.diff_page(unit)
        self.assertIn("Test results for", page)
        self.assertNotIn(STALE, page)
        self.assertEqual((approval["tests"], approval["current"]), ("shown", True))
        return approval, page

    def applied(self, unit=UNIT):
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.record(self.entries()[-1])

    def rewrite_results(self, change):
        """Change RESULTS.json and write a RESULTS.md that matches it, as a careless agent might."""
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        change(data)
        (stage / "RESULTS.json").write_text(json.dumps(data))
        extras = {"removed": [], "changed": [], "edited": []}
        (stage / "RESULTS.md").write_text(results.markdown(results.build_table(data, extras)))


class Basics(GateFlow):
    def test_no_results_go_live_and_nothing_is_said(self):
        entry = self.applied()
        self.assertNotIn("tests", entry["approval"])
        self.assertNotIn(STALE, self.diff_page(UNIT))

    def test_results_kept_with_the_unit_and_their_hash_recorded(self):
        self.run_test()
        approval, _ = self.shown()
        self.assertIn("VERSION: new", self.body_of("fa-foo"))
        unit = self.entries()[-1] / "unit"
        self.assertEqual(approval["results_sha256"], hashlib.sha256((unit / "RESULTS.json").read_bytes()).hexdigest())
        self.assertTrue((unit / "RESULTS.md").is_file())

    def test_results_not_named_are_put_on_the_page_by_review(self):
        self.run_test()
        self.approve_spec(UNIT)
        items = [*self.unit_doc(UNIT)]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review(f"{UNIT}-diff", *items)
        self.feedback(f"{UNIT}-diff")
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["approval"]["tests"], "shown")

    def test_results_missing_a_case_are_left_out_even_with_a_matching_page(self):
        self.run_test()
        self.rewrite_results(lambda d: d.update(raw_cases=d["raw_cases"][1:]))
        self.left_out()

    def test_results_for_another_set_of_cases_are_left_out(self):
        self.run_test()
        self.rewrite_results(lambda d: d.update(all_cases=d["all_cases"][1:]))
        self.left_out()

    def test_a_results_file_this_miji_did_not_write_is_left_out(self):
        self.run_test()
        for n, bad in enumerate(([], {"format": 1, "flagged": "x"})):
            with self.subTest(n=n):
                (self.home / "staging" / UNIT / "RESULTS.json").write_text(json.dumps(bad))
                self.review(f"{UNIT}-diff", *self.unit_doc(UNIT), round_no=n + 1)
                self.assertIn(STALE, self.diff_page(UNIT, n + 1))

    def test_the_no_tests_route_is_gone(self):
        self.assertIn("--no-tests", self.fails_test("--no-tests"))


class Bound(GateFlow):
    def test_another_staged_version_is_left_out(self):
        self.run_test()
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "One more line.\n")
        self.left_out()

    def test_a_changed_skill_before_is_left_out(self):
        self.run_test()
        md = self.live / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text() + "by hand\n")
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        self.left_out()

    def test_a_new_live_skill_is_left_out(self):
        self.run_test()
        self.add_skill("newcomer")
        self.left_out()

    def test_a_new_edit_is_left_out(self):
        self.run_test()
        write(self.project / "AGENTS.md", "Use foo.\n")
        write(self.home / "staging" / UNIT / "edits" / "AGENTS.md", "Use fa-foo.\n")
        self.left_out()

    def test_results_copied_from_another_unit_are_left_out(self):
        self.run_test()
        self.stage("improve-foo-two", "fa-foo", body="VERSION: new\n", remove=["fa-foo"], kind="improvement")
        shutil.copytree(self.staged / "evals", self.home / "staging" / "improve-foo-two" / "fa-foo" / "evals")
        for name in ("RESULTS.json", "RESULTS.md"):
            shutil.copy(self.home / "staging" / UNIT / name, self.home / "staging" / "improve-foo-two" / name)
        self.left_out(unit="improve-foo-two")


class Flagged(GateFlow):
    def regress(self):
        self.configure(answers={"c1": GOOD, "c2": {"old": ["good"], "new": ["bad"]}, "c3": GOOD})
        self.run_test()

    def test_a_regression_is_shown_and_goes_live(self):
        self.regress()
        approval, page = self.shown()
        self.assertIn({"case": "c2", "status": "regression"}, approval["flagged"])
        self.assertIn("c2 (regression)", page)

    def test_an_emptied_flagged_list_is_rebuilt_from_the_raw_outcomes(self):
        self.regress()
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        data["flagged"] = []
        (stage / "RESULTS.json").write_text(json.dumps(data))
        _, page = self.shown()
        self.assertIn("c2 (regression)", page)

    def test_a_rewritten_results_page_is_left_out(self):
        self.regress()
        stage = self.home / "staging" / UNIT
        md = (stage / "RESULTS.md").read_text()
        for n, fake in enumerate((md.replace("| regression |", "| pass |"), "All good.\n")):
            with self.subTest(n=n):
                (stage / "RESULTS.md").write_text(fake)
                self.review(f"{UNIT}-diff", *self.unit_doc(UNIT), round_no=n + 1)
                page = self.diff_page(UNIT, n + 1)
                self.assertIn(STALE, page)
                self.assertNotIn("All good", page)


class Kinds(RunnerFlow):
    def test_a_merge_with_results_goes_live_whatever_it_absorbs(self):
        self.adopt("foo", body="VERSION: old\n")
        self.add_skill("bar")
        self.stage("merge-foo-bar", "fa-foo", body="VERSION: new\n", remove=["fa-foo", "bar"], kind="merge")
        self.staged = self.home / "staging" / "merge-foo-bar" / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write", {"name": "bar things", "from": "bar"}]))
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="merge-foo-bar")
        p = self.apply_reviewed("merge-foo-bar")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["approval"]["tests"], "shown")


class CasesAcrossTheUnit(RunnerFlow):
    def manual_with_case(self, cid):
        self.adopt("foo", body="VERSION: old\n")
        old = self.case(cid, folder=self.live / "fa-foo")
        write(self.live / "fa-foo" / "evals" / "jobs.json", json.dumps(["write"]))
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        return old

    def test_a_removed_case_must_be_shown_and_is_flagged(self):
        old_case = self.manual_with_case("c9")
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD, "c9": GOOD})
        table = self.run_test()
        self.assertIn({"case": "removed:c9", "status": "case removed"}, table["flagged"])
        self.approve_spec(UNIT)
        shown = [*self.unit_doc(UNIT)]
        shown += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        shown += ["--removed", "old SKILL.md", self.live / "fa-foo" / "SKILL.md"]
        self.review(f"{UNIT}-diff", *shown)
        self.feedback(f"{UNIT}-diff")
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertIn(str(old_case), p.stderr)
        p = self.apply_reviewed(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn({"case": "removed:c9", "status": "case removed"},
                      self.record(self.entries()[-1])["approval"]["flagged"])

    def test_a_changed_case_is_flagged(self):
        self.manual_with_case("c1")
        self.unit()
        self.case("c1", items=[{"id": "f1", "text": "It answers, loosely.", "kind": "fact"}])
        self.configure(answers={"c1": GOOD})
        self.assertIn({"case": "changed:c1", "status": "case changed"}, self.run_test()["flagged"])

    def test_an_edited_skill_of_the_manual_is_listed_and_flagged(self):
        self.adopt("bar")
        self.unit()
        write(self.home / "staging" / UNIT / "edits" / ".claude" / "skills" / "fa-bar" / "SKILL.md",
              (self.live / "fa-bar" / "SKILL.md").read_text() + "sharper\n")
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        table = self.run_test()
        self.assertEqual(table["edited_not_tested"], ["fa-bar"])
        p = self.apply_reviewed(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn({"case": "edited:fa-bar", "status": "edited, not tested"},
                      self.record(self.entries()[-1])["approval"]["flagged"])


if __name__ == "__main__":
    import unittest
    unittest.main()
