"""Results files are evidence, not approved text (ADR 0008), and only real ones: a plain file named like a results file
at the top of a unit's staging folder is exempt from "changed since the page" on every page (unit diff, unit spec,
batch), while a link at such a name is never results: `review` and `apply` refuse the unit, and nothing it points at is
exempt. What a page shows of results, and the copy kept beside it, hold only real results files. Stub sessions only."""
import json
import os

from runner_support import GOOD, UNIT, RunnerFlow
from shown_results import STALE
from support import SUMMARY, write
from test_family import FamilyFlow

BAD = {"old": ["good"], "new": ["bad"]}
LINKED = "link named like a test results file"


class Unit(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        self.stage_dir = self.home / "staging" / UNIT

    def skill_items(self):
        return [*self.unit_doc(UNIT),
                *[x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)],
                *[x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]]

    def approved_page(self, *extra):
        self.approve_spec(UNIT)
        self.review(f"{UNIT}-diff", *self.skill_items(), *extra)
        self.feedback(f"{UNIT}-diff")

    def entry_approval(self):
        return self.record(self.entries()[-1])["approval"]


class Links(Unit):
    def targets(self):
        write(self.project / "NOTES.md", "Notes.\n")
        write(self.stage_dir / "edits" / "NOTES.md", "Notes, sharper.\n")
        return {"staged SKILL.md": self.staged / "SKILL.md", "an edit": self.stage_dir / "edits" / "NOTES.md",
                "UNIT.json": self.stage_dir / "UNIT.json", "a case file": self.staged / "evals" / "c1.json"}

    def test_a_link_made_after_the_page_is_refused_and_exempts_nothing(self):
        for label, target in self.targets().items():
            with self.subTest(label):
                self.approved_page()
                for name in ("RESULTS.md", "RESULTS.json"):
                    (self.stage_dir / name).unlink(missing_ok=True)
                os.symlink(target, self.stage_dir / "RESULTS.md")
                kept = target.read_text()
                target.write_text(kept.replace("}", ', "x": 1}') if target.suffix == ".json" else kept + "more\n")
                p = self.apply(UNIT, "--review", f"{UNIT}-diff")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(LINKED, p.stderr)
                self.assertIn("VERSION: old", (self.live / "fa-foo" / "SKILL.md").read_text())
                (self.stage_dir / "RESULTS.md").unlink()
                target.write_text(kept)

    def test_a_link_made_before_the_page_is_refused_by_review(self):
        for label, target in self.targets().items():
            with self.subTest(label):
                (self.stage_dir / "RESULTS.json").unlink(missing_ok=True)
                os.symlink(target, self.stage_dir / "RESULTS.json")
                out = self.fails("review", "--home", self.home, "--id", f"{UNIT}-diff", "--title", "T",
                                 "--summary", *SUMMARY, "--no-open", *self.unit_doc(UNIT))
                self.assertIn(LINKED, out)
                (self.stage_dir / "RESULTS.json").unlink()

    def test_the_exempt_set_never_holds_what_a_link_points_at(self):
        import shown_results as sr
        import organizer as o
        (self.stage_dir / "RESULTS.md").unlink()
        os.symlink(self.staged / "SKILL.md", self.stage_dir / "RESULTS.md")
        found = sr.evidence_paths({"stage": self.stage_dir}, self.project)
        self.assertNotIn(o.record_path(self.staged / "SKILL.md", self.project), found)
        self.assertNotIn(o.record_path(self.stage_dir / "RESULTS.md", self.project), found)

    def test_a_real_results_file_is_still_exempt(self):
        self.approved_page()
        self.configure(answers={"c1": BAD})
        self.run_test()
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(self.entry_approval()["current"])


class OldOrOdd(Unit):
    def test_results_written_in_an_older_format_read_as_out_of_date(self):
        rj = self.stage_dir / "RESULTS.json"
        rj.write_text(json.dumps({**json.loads(rj.read_text()), "format": 1}))
        self.review(f"{UNIT}-diff", *self.unit_doc(UNIT))
        page = self.diff_page(UNIT)
        self.assertIn(STALE, page)
        self.assertNotIn("Test results for", page)

    def test_a_directory_named_like_a_results_file_is_not_results(self):
        import shown_results as sr
        for name in sr.EVIDENCE:
            with self.subTest(name=name):
                path = self.home / "staging" / "other-unit" / name
                path.mkdir(parents=True)
                self.assertIsNone(sr.results_unit(self.home, path))
        self.assertEqual(sr.results_unit(self.home, self.stage_dir / "RESULTS.md"), UNIT)


class SpecPage(Unit):
    def test_results_on_the_spec_page_then_run_again_do_not_stop_apply(self):
        spec = self.stage_dir / "SPEC.md"
        self.review(f"{UNIT}-spec", "--doc", "Spec", spec, "--doc", "Results", self.stage_dir / "RESULTS.md")
        self.feedback(f"{UNIT}-spec")
        self.review(f"{UNIT}-diff", *self.skill_items())
        self.feedback(f"{UNIT}-diff")
        self.configure(answers={"c1": BAD})
        self.run_test()
        p = self.apply(UNIT, "--review", f"{UNIT}-diff")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_stale_results_given_on_the_spec_page_are_left_off(self):
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "changed after the run\n")
        self.review(f"{UNIT}-spec", "--doc", "Spec", self.stage_dir / "SPEC.md",
                    "--doc", "Results", self.stage_dir / "RESULTS.md")
        record = json.loads((self.home / "reviews" / f"{UNIT}-spec" / "r1.json").read_text())
        self.assertFalse(any(k.endswith("RESULTS.md") for k in record["files"]))
        self.assertIn(STALE, (self.home / "reviews" / f"{UNIT}-spec" / "r1.html").read_text())


class ShownCopy(Unit):
    def shown_names(self):
        folder = self.entries()[-1] / self.entry_approval()["shown_copy"]
        return sorted(p.name for p in folder.iterdir())

    def test_the_copy_holds_only_results_files_from_the_top_of_the_units_staging_folder(self):
        write(self.project / "RESULTS.json", "{}\n")
        write(self.staged / "references" / "RESULTS.json", "{}\n")
        self.run_test()  # the staged skill changed: results for it as it is now
        self.approved_page("--doc", "Elsewhere", self.project / "RESULTS.json",
                           "--doc", "Spec", self.stage_dir / "SPEC.md")
        shown = (self.stage_dir / "RESULTS.md").read_text()
        self.assertEqual(self.apply(UNIT, "--review", f"{UNIT}-diff").returncode, 0)
        self.assertEqual(self.shown_names(), ["RESULTS.md"])
        folder = self.entries()[-1] / self.entry_approval()["shown_copy"]
        self.assertEqual((folder / "RESULTS.md").read_text(), shown)

    def test_results_run_again_record_the_hash_that_was_shown(self):
        shown = self.stage_dir / "RESULTS.md"
        import organizer as o
        sha = o.file_sha(shown)
        self.approved_page()
        self.configure(answers={"c1": BAD})
        self.run_test()
        self.assertEqual(self.apply(UNIT, "--review", f"{UNIT}-diff").returncode, 0)
        approval = self.entry_approval()
        self.assertEqual(approval["shown_sha256"], sha)
        self.assertNotIn("results_sha256", approval)


class Batch(FamilyFlow, RunnerFlow):
    def setUp(self):
        super().setUp()
        write(self.live / "code" / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1", folder=self.live / "code")
        self.staged_family()
        self.member = self.home / "staging" / "fam-fa-code"
        self.configure(answers={"c1": {"none": ["good"]}})
        self.run_test(unit="fam-fa-code")

    def batch_page(self, *extra):
        return self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "Family",
                         "--summary", *SUMMARY, "--no-open", *extra)

    def test_results_on_the_batch_page_then_run_again_do_not_stop_apply(self):
        self.assertEqual(self.batch_page("--doc", "Results", self.member / "RESULTS.md").returncode, 0)
        record = json.loads((self.home / "reviews" / "fam-diff" / "r1.json").read_text())
        self.assertTrue(any(k.endswith("fam-fa-code/RESULTS.md") for k in record["files"]))
        self.feedback("fam-diff")
        self.configure(answers={"c1": {"none": ["bad"]}})
        self.run_test(unit="fam-fa-code")
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_stale_results_on_the_batch_page_are_left_off(self):
        md = self.member / "RESULTS.md"
        md.write_text(md.read_text() + "edited by hand\n")
        self.assertEqual(self.batch_page("--doc", "Results", md).returncode, 0)
        record = json.loads((self.home / "reviews" / "fam-diff" / "r1.json").read_text())
        self.assertFalse(any(k.endswith("RESULTS.md") for k in record["files"]))

    def test_a_link_at_a_results_name_in_a_member_is_refused(self):
        (self.member / "RESULTS.json").unlink()
        os.symlink(self.member / "UNIT.json", self.member / "RESULTS.json")
        p = self.batch_page()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(LINKED, p.stderr)

    def test_review_refuses_a_linked_member_before_anything_else_is_checked(self):
        (self.home / "staging" / "fam" / "OVERLAP.json").unlink()  # the batch page would stop here first
        (self.member / "RESULTS.md").unlink()
        os.symlink(self.member / "SPEC.md", self.member / "RESULTS.md")
        p = self.batch_page()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(LINKED, p.stderr)
        self.assertNotIn("OVERLAP.json", p.stderr)


class Leftovers(Unit):
    """A held-out split an older miji wrote inside a skill is reported, never dropped silently."""

    def test_a_split_in_the_staged_skill_is_reported_by_review(self):
        write(self.staged / "evals" / "split.json", json.dumps({"seed": "s", "held_out": [], "visible": ["c1"]}))
        self.review(f"{UNIT}-diff", *self.unit_doc(UNIT))
        self.assertIn("evals/split.json", self.diff_page(UNIT))

    def test_a_split_in_the_skill_being_staged_is_reported_by_stage(self):
        self.add_skill("notes")
        write(self.live / "notes" / "evals" / "split.json", "{}\n")
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-notes", "--skill", "notes",
                      "--as", "fa-notes")
        self.assertIn("evals/split.json", json.dumps(out["leftovers"]))
        self.assertTrue((self.home / "staging" / "adopt-notes" / "fa-notes" / "evals" / "split.json").is_file())


class AfterLive(Unit):
    def test_bookkeeping_that_fails_once_the_entry_is_complete_never_fails_the_apply(self):
        (self.home / "local" / "manifest.json").unlink(missing_ok=True)
        (self.home / "local" / "manifest.json").mkdir(parents=True)  # the cache cannot be written
        p = self.apply_reviewed(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("cache was not refreshed", p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["state"], "complete")
        self.assertIn("VERSION: new", (self.live / "fa-foo" / "SKILL.md").read_text())
