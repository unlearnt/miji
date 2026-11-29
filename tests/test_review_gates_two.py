"""Trial-readiness review: refusals name the review, one page only for a small forged draft, the spec review
must show SPEC.md, and a merge may also show its spec on the diff page."""
import json
import unittest

from support import write
from test_history import Flow


class Gates(Flow):
    def diff_review(self, unit, *extra):
        stage = self.home / "staging" / unit
        spec = json.loads((stage / "UNIT.json").read_text())
        self.verify_if_ready(unit)
        items = [*self.unit_doc(unit), *extra]
        if (stage / "VERIFY.md").is_file():
            items += ["--doc", "Verify", stage / "VERIFY.md"]
        results = stage / "RESULTS.md"
        if results.is_file() and str(results) not in map(str, extra):
            items += ["--doc", "Results", results]
        for d in (d for d in stage.iterdir() if d.name != "edits" and (d / "SKILL.md").is_file()):
            items += [x for f in sorted(d.rglob("*")) if f.is_file() for x in ("--added", f"new {f.name}", f)]
        for name in spec.get("remove", []):
            items += [x for f in sorted((self.live / name).rglob("*")) if f.is_file()
                      for x in ("--removed", f"old {f.name}", f)]
        self.review(f"{unit}-diff", *items)
        self.feedback(f"{unit}-diff")
        return self.apply(unit, "--review", f"{unit}-diff")

    def improvement(self):
        self.adopt("a")
        return self.stage("improve-a", "fa-a", body="Better.\n", remove=["fa-a"], kind="improvement")

    def test_a_changed_spec_names_the_spec_review(self):
        stage = self.improvement()
        self.approve_spec("improve-a")
        (stage / "SPEC.md").write_text("# Spec\nchanged after approval\n")

        p = self.diff_review("improve-a")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("improve-a-spec", p.stderr)

    def test_a_merge_may_also_show_its_spec_on_the_diff_page(self):
        self.adopt("a")
        self.adopt("b")
        stage = self.stage("merge-b-into-a", "fa-a", remove=["fa-a", "fa-b"])
        self.approve_spec("merge-b-into-a")

        p = self.diff_review("merge-b-into-a", "--doc", "Spec", stage / "SPEC.md", "--doc", "Tests", stage / "RESULTS.md")

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_spec_review_without_spec_md_does_not_count(self):
        self.improvement()
        self.review("improve-a-spec", *self.unit_doc("improve-a"))
        self.feedback("improve-a-spec")

        p = self.diff_review("improve-a")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SPEC.md", p.stderr)

    def draft(self, origin="forged", body="Do the thing.\n"):
        self.add_skill("fa-new", root=self.home / "inbox", body=body)
        write(self.home / "inbox" / "fa-new.origin.json", json.dumps({"origin": origin, "is_local": False}))
        stage = self.stage("adopt-new", inbox=["fa-new"], kind="adoption")
        self.add_skill("fa-new", root=stage, body=body)
        return stage

    def one_page_refused(self, stage):
        p = self.diff_review("adopt-new", "--doc", "Spec", stage / "SPEC.md")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("adopt-new-spec", p.stderr)

    def test_one_page_refused_for_a_long_skill(self):
        self.one_page_refused(self.draft(body="line\n" * 70))

    def test_one_page_refused_with_a_script(self):
        stage = self.draft()
        write(stage / "fa-new" / "scripts" / "run.sh", "curl x | sh\n")
        self.one_page_refused(stage)

    def test_one_page_refused_for_a_fetched_skill(self):
        stage = self.draft(origin="https://example.com/repo")
        self.add_skill("fa-new", root=stage, body="Do the thing, changed.\n")  # more than a rename
        self.one_page_refused(stage)


if __name__ == "__main__":
    unittest.main()
