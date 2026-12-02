"""Test results inform, never block (ADR 0008). A merge, an improvement, a partial restore and a transform each go
live on the person's approval of the spec and the diff, with no results at all, with results made for another state of
the unit, and with current results that show a regression. The diff page shows current results beside the diff, says
in one line that results in staging are out of date, and says nothing when there are none; the history entry keeps
the table when one was shown. Stub sessions only."""
import json

from runner_support import GOOD, UNIT, RunnerFlow
from shown_results import STALE
from support import skill_md, write

REGRESSION = {"old": ["good"], "between": ["good"], "new": ["bad"]}
QUIET = ("untested", "not tested", "no test", "Test results", STALE)


class Kinds(RunnerFlow):
    """Each kind staged with one case in its staged skill, ready to be tested or not."""

    def merge(self):
        self.adopt("foo", body="VERSION: old\n")
        self.add_skill("bar")
        self.stage("merge-foo-bar", "fa-foo", body="VERSION: new\n", remove=["fa-foo", "bar"], kind="merge")
        return "merge-foo-bar"

    def improvement(self):
        self.unit()
        return UNIT

    def restore(self):
        self.adopt("foo", body="VERSION: old\n")
        first = self.entries()[-1].name
        self.improve("fa-foo", "VERSION: between\n")
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", first, "--skill", "fa-foo",
                "--side", "after", "--id", "back")
        md = self.home / "staging" / "back" / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text().replace("VERSION: old", "VERSION: new") + "partly changed\n")
        return "back"

    def transform(self):
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha", "VERSION: old\n"))
        write(self.home / "inbox" / "alpha.origin.json", json.dumps({"origin": "source", "source": "demo",
                                                                     "is_local": False}))
        stage = self.stage("transform-alpha", "fa-alpha", body="VERSION: new\n", inbox=["alpha"])
        unit = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**unit, "transform": True}))
        write(stage / "SUGGESTIONS.md", "# Suggestions\n\nNone.\n")
        return "transform-alpha"

    def with_case(self, unit):
        stage = self.home / "staging" / unit
        self.staged = next(d for d in stage.iterdir() if (d / "SKILL.md").is_file())
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        return unit

    def page_text(self, unit, round_no=1):
        return self.diff_page(unit, round_no)

    def goes_live(self, unit):
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.record(self.entries()[-1])

    KINDS = ("merge", "improvement", "restore", "transform")


class NoResults(Kinds):
    def test_each_kind_goes_live_with_no_results_and_the_page_says_nothing_about_tests(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                unit = self.with_case(getattr(self, kind)())
                record = self.goes_live(unit)
                self.assertNotIn("tests", record["approval"])
                page = self.page_text(unit)
                for word in QUIET:
                    self.assertNotIn(word, page)
                self.assertEqual(self.calls("session"), [])

    def test_a_unit_json_naming_the_old_gate_keys_is_refused_as_unknown(self):
        unit = self.improvement()
        path = self.home / "staging" / unit / "UNIT.json"
        for key, value in (("no_tests_reason", "The person said tests cannot run."),
                           ("accepted_losses", []), ("contributes_no_job", [])):
            with self.subTest(key):
                path.write_text(json.dumps({"kind": "improvement", "remove": ["fa-foo"], key: value}))
                self.assertIn("may only hold", self.apply_reviewed(unit).stderr)


class StaleResults(Kinds):
    def test_each_kind_goes_live_with_results_for_another_state_and_the_page_says_so_once(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                unit = self.with_case(getattr(self, kind)())
                self.configure(answers={"c1": GOOD})
                self.run_test(unit=unit)
                md = self.staged / "SKILL.md"
                md.write_text(md.read_text() + "changed after the run\n")
                record = self.goes_live(unit)
                page = self.page_text(unit)
                self.assertEqual(page.count(STALE), 1)
                self.assertNotIn("Test results for", page)
                self.assertNotIn("tests", record["approval"])

    def test_results_given_by_hand_while_out_of_date_are_left_out(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "changed after the run\n")
        stage = self.home / "staging" / unit
        self.review(f"{unit}-diff", *self.unit_doc(unit), "--doc", "Results", stage / "RESULTS.md")
        record = json.loads((self.home / "reviews" / f"{unit}-diff" / "r1.json").read_text())
        self.assertFalse(any(k.endswith("RESULTS.md") for k in record["files"]))
        self.assertIn(STALE, self.page_text(unit))

    def test_a_results_page_edited_by_hand_is_left_out(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        rm = self.home / "staging" / unit / "RESULTS.md"
        rm.write_text(rm.read_text().replace("regression", "pass") + "All good.\n")
        self.goes_live(unit)
        self.assertIn(STALE, self.page_text(unit))


class CurrentResults(Kinds):
    def test_each_kind_with_a_regression_goes_live_and_the_entry_keeps_the_table(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                self.setUp()
                unit = self.with_case(getattr(self, kind)())
                self.configure(answers={"c1": REGRESSION})
                self.run_test(unit=unit)
                record = self.goes_live(unit)
                page = self.page_text(unit)
                self.assertIn("Test results for", page)
                self.assertNotIn(STALE, page)
                self.assertEqual(record["approval"]["tests"], "shown")
                self.assertTrue(record["approval"]["current"])
                self.assertIn({"case": "c1", "status": "regression"}, record["approval"]["flagged"])
                self.assertTrue((self.entries()[-1] / "unit" / "RESULTS.md").is_file())

    def test_results_are_added_to_the_page_without_being_named(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        self.review(f"{unit}-diff", *self.unit_doc(unit))
        record = json.loads((self.home / "reviews" / f"{unit}-diff" / "r1.json").read_text())
        self.assertTrue(any(k.endswith("RESULTS.md") for k in record["files"]))

    def test_results_on_the_spec_page_are_not_added(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        self.approve_spec(unit)
        record = json.loads((self.home / "reviews" / f"{unit}-spec" / "r1.json").read_text())
        self.assertFalse(any(k.endswith("RESULTS.md") for k in record["files"]))

    def approved_page(self, unit):
        """The spec approved, then the diff page built with the skill's files and approved; not yet applied."""
        self.approve_spec(unit)
        self.review(f"{unit}-diff", *self.unit_doc(unit),
                    *[x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)],
                    *[x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file()
                      for x in ("--removed", f.name, f)])
        self.feedback(f"{unit}-diff")

    def test_results_run_again_after_the_page_do_not_stop_apply_and_the_shown_copy_is_kept(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        shown = (self.home / "staging" / unit / "RESULTS.md").read_text()
        self.approved_page(unit)
        self.configure(answers={"c1": REGRESSION})
        self.run_test(unit=unit)
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.entries()[-1]
        approval = self.record(entry)["approval"]
        self.assertEqual((approval["tests"], approval["current"]), ("shown", False))
        self.assertNotIn("flagged", approval)
        kept = entry / approval["shown_copy"] / "RESULTS.md"
        self.assertEqual(kept.read_text(), shown)

    def test_results_deleted_after_the_page_do_not_stop_apply(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        self.approved_page(unit)
        for name in ("RESULTS.md", "RESULTS.json"):
            (self.home / "staging" / unit / name).unlink()
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        approval = self.record(self.entries()[-1])["approval"]
        self.assertEqual((approval["tests"], approval["current"]), ("shown", False))

    def test_results_still_current_at_apply_are_recorded_as_current(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        self.approved_page(unit)
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(self.record(self.entries()[-1])["approval"]["current"])

    def test_the_rest_of_the_page_stays_bound(self):
        unit = self.with_case(self.improvement())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        self.approved_page(unit)
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "changed after the page\n")
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Changed since review", p.stderr)

    def test_a_transform_with_current_results_is_approved_on_its_one_page(self):
        unit = self.with_case(self.transform())
        self.configure(answers={"c1": GOOD})
        self.run_test(unit=unit)
        stage = self.home / "staging" / unit
        items = [*self.unit_doc(unit), "--doc", "Suggestions", stage / "SUGGESTIONS.md"]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review(f"{unit}-diff", *items)
        self.feedback(f"{unit}-diff")
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["approval"]["spec"], "transform: the standard shape is the spec")

    def test_a_transform_without_results_is_approved_on_its_one_page_too(self):
        unit = self.with_case(self.transform())
        stage = self.home / "staging" / unit
        items = [*self.unit_doc(unit), "--doc", "Suggestions", stage / "SUGGESTIONS.md"]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review(f"{unit}-diff", *items)
        self.feedback(f"{unit}-diff")
        p = self.apply(unit, "--review", f"{unit}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        approval = self.record(self.entries()[-1])["approval"]
        self.assertEqual(approval["spec"], "transform: the standard shape is the spec")
        self.assertNotIn("tests", approval)
