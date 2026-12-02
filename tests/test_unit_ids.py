"""A skill with any valid name is adoptable under the documented id `adopt-<name>`, even when the name ends in -spec
or -diff (`to-spec`). Review folders are told from unit ids by one rule: a review id ending in -spec or -diff is that
review of the unit before the suffix; only an archive's one review is the unit id itself, so an archive's id may not
end in either. `abandon`, `apply` and the pending-decisions page keep each unit's reviews apart."""
import json

from support import Sandbox, write


class Ids(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("to-spec", body="Turn a talk into a spec.\n")
        self.add_skill("other")
        self.add_skill("third")

    def stage_adoption(self, unit="adopt-to-spec", skill="to-spec"):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", unit, "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / unit
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.write_overlap(stage, {skill})
        return stage

    def test_a_name_ending_in_spec_is_adopted_on_a_yes_under_the_documented_id(self):
        self.stage_adoption()
        p = self.apply("adopt-to-spec", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-to-spec").is_dir())

    def test_and_on_its_diff_page(self):
        self.stage_adoption()
        p = self.apply_reviewed("adopt-to-spec")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.home / "history" / json.loads(p.stdout)["entry"] / "reviews" / "adopt-to-spec-diff").is_dir())

    def test_another_units_spec_review_never_approves_it(self):
        self.stage_adoption()
        write(self.home / "staging" / "adopt-to" / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["other"]}))
        self.review("adopt-to-spec", *self.unit_doc("adopt-to"))  # adopt-to's spec review
        self.feedback("adopt-to-spec")
        p = self.apply("adopt-to-spec", "--review", "adopt-to-spec")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("adopt-to-spec-diff", p.stderr)

    def test_an_archive_id_ending_in_spec_or_diff_is_refused(self):
        for unit in ("archive-x-spec", "archive-x-diff"):
            with self.subTest(unit=unit):
                write(self.home / "staging" / unit / "UNIT.json", json.dumps({"kind": "archive", "remove": ["third"]}))
                p = self.apply(unit, "--review", unit)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("archive", p.stderr)

    def test_abandon_keeps_the_review_of_the_unit_before_the_suffix(self):
        self.stage_adoption()
        write(self.home / "reviews" / "adopt-to-spec" / "r1.json", "{}")  # adopt-to's spec review
        write(self.home / "reviews" / "adopt-to-spec-diff" / "r1.json", "{}")
        self.ok("abandon", "--home", self.home, "--live", self.live, "--id", "adopt-to-spec",
                "--approved-in-chat", "drop it, we do not need it")
        self.assertTrue((self.home / "reviews" / "adopt-to-spec").is_dir())
        self.assertFalse((self.home / "reviews" / "adopt-to-spec-diff").exists())

    def test_apply_keeps_the_review_of_the_unit_before_the_suffix(self):
        self.stage_adoption()
        write(self.home / "reviews" / "adopt-to-spec" / "r1.json", "{}")
        self.assertEqual(self.apply("adopt-to-spec", "--approved-in-chat", "yes").returncode, 0)
        self.assertTrue((self.home / "reviews" / "adopt-to-spec").is_dir())

    def test_the_pending_decisions_page_names_the_right_unit(self):
        self.stage_adoption()
        self.review("adopt-to-spec-diff", *self.unit_doc("adopt-to-spec"))
        self.ok("reviews", "--home", self.home, "--no-open")
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import reviews as rv
        states = {s["review"]: s for s in rv.all_reviews(self.home)}
        self.assertEqual(states["adopt-to-spec-diff"]["unit"], "adopt-to-spec")
        self.assertTrue(states["adopt-to-spec-diff"]["staged"])
