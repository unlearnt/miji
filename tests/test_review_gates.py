"""Review of the text pass: apply requires the spec review (or SPEC.md on the one page), (the test results gate is
in test_runner_gate.py), stamping never shows as a change for any skill, and messages say MIJIDIR."""
import json
import unittest

from support import Sandbox, write
from test_history import Flow


class SpecGate(Flow):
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

    def merge_setup(self):
        self.adopt("a")
        self.adopt("b")
        return self.stage("merge-b-into-a", "fa-a", remove=["fa-a", "fa-b"])

    def test_a_merge_whose_spec_was_not_approved_is_refused(self):
        stage = self.merge_setup()
        self.review("merge-b-into-a-spec", "--doc", "Spec", stage / "SPEC.md")
        self.feedback("merge-b-into-a-spec", "changes-requested")

        p = self.diff_review("merge-b-into-a", "--doc", "Tests", stage / "RESULTS.md")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("merge-b-into-a-spec", p.stderr)
        self.assertTrue((self.live / "fa-b").is_dir())

    def test_an_improvement_with_no_spec_review_is_refused(self):
        self.adopt("a")
        self.stage("improve-a", "fa-a", body="Better.\n", remove=["fa-a"], kind="improvement")

        p = self.diff_review("improve-a")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spec", p.stderr)

    def test_a_spec_changed_after_its_review_is_refused(self):
        self.adopt("a")
        stage = self.stage("improve-a", "fa-a", body="Better.\n", remove=["fa-a"], kind="improvement")
        self.approve_spec("improve-a")
        (stage / "SPEC.md").write_text("# Spec\nchanged after approval\n")

        self.assertNotEqual(self.diff_review("improve-a").returncode, 0)

    def test_an_approved_spec_review_lets_it_apply(self):
        self.adopt("a")
        self.stage("improve-a", "fa-a", body="Better.\n", remove=["fa-a"], kind="improvement")
        self.approve_spec("improve-a")

        p = self.diff_review("improve-a")

        self.assertEqual(p.returncode, 0, p.stderr)

    def forge_draft(self):
        self.add_skill("fa-new", root=self.home / "inbox")
        write(self.home / "inbox" / "fa-new.origin.json", json.dumps({"origin": "forged", "is_local": False}))
        stage = self.stage("adopt-new", inbox=["fa-new"], kind="adoption")
        self.add_skill("fa-new", root=stage)
        return stage

    def test_one_page_for_a_new_skill(self):
        stage = self.forge_draft()

        p = self.diff_review("adopt-new", "--doc", "Spec", stage / "SPEC.md")

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_one_page_is_refused_for_a_merge(self):
        stage = self.merge_setup()

        p = self.diff_review("merge-b-into-a", "--doc", "Spec", stage / "SPEC.md", "--doc", "Tests", stage / "RESULTS.md")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("one page", p.stderr)

    def test_one_page_is_refused_with_edits(self):
        stage = self.forge_draft()
        write(self.project / "AGENTS.md", "x\n")
        write(stage / "edits" / "AGENTS.md", "y\n")

        p = self.diff_review("adopt-new", "--doc", "Spec", stage / "SPEC.md", "--diff", "a", self.project / "AGENTS.md",
                             stage / "edits" / "AGENTS.md")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("one page", p.stderr)


class StampingPending(Flow):
    def test_stamping_does_not_make_a_pending_skill_changed(self):
        self.install_miji()
        self.add_skill("foo")
        self.scan("--record")

        self.ok("stamp", "--live", self.live)

        self.assertEqual(self.scan()[("live", "foo")]["status"], "unchanged")


class Messages(Sandbox):
    def test_messages_name_mijidir_not_home(self):
        (self.home / "staging").mkdir(parents=True)
        (self.root / "elsewhere").mkdir()
        (self.home / "staging" / "u").symlink_to(self.root / "elsewhere")
        out = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "u", "--approved-in-chat", "y")
        self.assertNotIn("HOME", out)
        self.assertIn("MIJIDIR", out)


if __name__ == "__main__":
    unittest.main()
