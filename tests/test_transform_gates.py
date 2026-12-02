"""The gates around a transform and a skill taken from a source: results bound to the flag and to the before side,
what the one page must show, when the spec review still applies, shell only after a page, the rename-only page,
and foreign evals files in an original. Stub sessions only."""
import json
import shutil

from runner_support import GOOD
from support import skill_md, write
from test_transform import TransformBase

ORIGIN = {"origin": "source", "source": "demo", "address": "https://example.com/demo.git", "path": "skills/alpha",
          "commit": "a" * 40, "license": "LICENSE", "license_line": "MIT License", "is_local": False}


class Gates(TransformBase):
    def set_unit(self, unit="transform-alpha", **changes):
        path = self.home / "staging" / unit / "UNIT.json"
        spec = {**json.loads(path.read_text()), **changes}
        path.write_text(json.dumps({k: v for k, v in spec.items() if v is not None}))

    def page(self, unit="transform-alpha", original=True, suggestions=True, round_no=1, extra=()):
        stage = self.home / "staging" / unit
        items = [*self.unit_doc(unit), *extra]
        if suggestions:
            items += ["--doc", "Suggestions", stage / "SUGGESTIONS.md"]
        if (stage / "RESULTS.md").is_file():
            items += ["--doc", "Results", stage / "RESULTS.md"]
        if original:
            items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                      for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review(f"{unit}-diff", *items, round_no=round_no)
        self.feedback(f"{unit}-diff", round_no=round_no)
        return self.apply(unit, "--review", f"{unit}-diff")

    def test_results_made_without_the_flag_are_left_out_once_it_is_added(self):
        self.staged(transform=False)
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"], "none": ["bad"]}})
        self.run_test(unit="transform-alpha")
        self.set_unit(transform=True)
        p = self.page()
        self.assertEqual(p.returncode, 0, p.stderr)
        from shown_results import STALE
        self.assertIn(STALE, self.diff_page("transform-alpha"))

    def test_before_side_of_a_plain_adoption_holds_no_inbox_item(self):
        self.staged(transform=False)
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="transform-alpha")
        self.assertNotIn("old", {c["version"] for c in self.calls("session")})

    def test_the_original_must_be_on_the_page(self):
        self.staged()
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="transform-alpha")
        err = self.page(original=False).stderr
        self.assertIn("Not shown", err)
        self.assertIn("inbox/alpha/SKILL.md", err)

    def test_suggestions_must_exist_and_be_on_the_page(self):
        self.staged()
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="transform-alpha")
        self.assertIn("SUGGESTIONS.md", self.page(suggestions=False).stderr)
        (self.home / "staging" / "transform-alpha" / "SUGGESTIONS.md").unlink()
        self.assertIn("SUGGESTIONS.md", self.page(suggestions=False, round_no=2).stderr)

    def test_a_transform_with_no_results_applies_on_its_one_page(self):
        self.staged()
        shutil.rmtree(self.staged_dir / "evals")
        p = self.page()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_transform_with_edits_needs_its_spec_review(self):
        write(self.project / "AGENTS.md", "Use alpha.\n")
        stage = self.staged()
        write(stage / "edits" / "AGENTS.md", "Use fa-alpha.\n")
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="transform-alpha")
        extra = ("--diff", "agents", self.project / "AGENTS.md", stage / "edits" / "AGENTS.md")
        self.assertIn("spec review", self.page(extra=extra).stderr)


class Update(TransformBase):
    """An update: fa-alpha in the manual (VERSION: old), a new original of alpha in the inbox."""

    def setUp(self):
        super().setUp()
        self.adopt("alpha", body="VERSION: old\n")
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha", "VERSION: neworiginal\n"))
        write(self.home / "inbox" / "alpha.origin.json", json.dumps(ORIGIN))
        stage = self.stage("update-alpha", "fa-alpha", body="VERSION: new\n", remove=["fa-alpha"],
                           inbox=["alpha"], kind="improvement")
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "transform": True}))
        write(stage / "SUGGESTIONS.md", "None.\n")
        self.staged_dir = self.staged = stage / "fa-alpha"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        self.stage_dir = stage

    def test_the_before_side_is_the_manual_as_it_is(self):
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="update-alpha")
        before = [c for c in self.calls("session") if c["version"] != "new"]
        self.assertTrue(before)
        for call in before:
            self.assertNotIn(".claude/skills/alpha/SKILL.md", call["files"])

    def test_the_new_original_and_suggestions_must_be_on_the_page(self):
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="update-alpha")
        self.approve_spec("update-alpha")
        items = [*self.unit_doc("update-alpha")]
        items += [x for f in sorted((self.live / "fa-alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"old {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review("update-alpha-diff", *items)
        self.feedback("update-alpha-diff")
        err = self.apply("update-alpha", "--review", "update-alpha-diff").stderr
        self.assertIn("inbox/alpha/SKILL.md", err)
        self.assertIn("SUGGESTIONS.md", err)


    def test_an_update_marked_transform_is_not_approved_on_one_page(self):
        items = [*self.unit_doc("update-alpha"), "--doc", "Suggestions", self.stage_dir / "SUGGESTIONS.md"]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted((self.live / "fa-alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"old {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review("update-alpha-diff", *items)
        self.feedback("update-alpha-diff")
        p = self.apply("update-alpha", "--review", "update-alpha-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spec review", p.stderr)
        self.assertIn("VERSION: old", (self.live / "fa-alpha" / "SKILL.md").read_text())


class Shell(TransformBase):
    def shell_case(self, origin):
        self.staged()
        write(self.home / "inbox" / "alpha.origin.json", json.dumps(origin))
        self.case("c1", needs_shell=True)
        self.configure(answers={"c1": GOOD})

    def test_shell_is_refused_for_fetched_content_no_approved_page_showed(self):
        self.shell_case(ORIGIN)
        err = self.fails_test("--allow-shell", unit="transform-alpha")
        self.assertIn("--allow-shell is refused", err)
        self.assertEqual(self.calls("session"), [])

    def test_shell_is_allowed_once_an_approved_page_showed_it(self):
        self.shell_case(ORIGIN)
        items = [*self.unit_doc("transform-alpha")]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review("transform-alpha-diff", *items)
        self.feedback("transform-alpha-diff")
        self.run_test("--allow-shell", unit="transform-alpha")
        self.assertTrue(self.calls("session"))

    def test_shell_is_allowed_for_a_draft_written_with_the_person(self):
        self.shell_case({"origin": "forged", "is_local": False})
        self.run_test("--allow-shell", unit="transform-alpha")
        self.assertTrue(self.calls("session"))

    def test_shell_is_allowed_for_a_local_original(self):
        self.shell_case({"origin": "local", "is_local": True, "source": "~/.claude/skills/alpha"})
        self.run_test("--allow-shell", unit="transform-alpha")
        self.assertTrue(self.calls("session"))


class RenameOnlyPage(TransformBase):
    """A skill taken from a source, already in shape: staged as fa-alpha with only the rename."""

    def setUp(self):
        super().setUp()
        self.add_skill("other")
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha", "Use the alpha skill.\n"))
        write(self.home / "inbox" / "alpha" / "references" / "detail.md", "Detail.\n")
        self.origin = write(self.home / "inbox" / "alpha.origin.json", json.dumps(ORIGIN))
        self.stage_dir = self.stage("adopt-alpha", "fa-alpha", inbox=["alpha"])
        self.staged_dir = self.stage_dir / "fa-alpha"
        write(self.staged_dir / "SKILL.md", skill_md("fa-alpha", "Use the fa-alpha skill.\n"))
        write(self.staged_dir / "references" / "detail.md", "Detail.\n")

    def page(self, origin=True, round_no=1, extra=(), staged=False, overlap=True, diff=True, skip=()):
        original = self.home / "inbox" / "alpha"
        items = [*self.unit_doc("adopt-alpha"), *extra]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)] \
            if staged else []
        items += ["--doc", "Origin", self.origin] if origin else []
        items += ["--doc", "Overlap", self.stage_dir / "OVERLAP.json"] if overlap else []
        items += ["--diff", "SKILL.md as staged", original / "SKILL.md", self.staged_dir / "SKILL.md"] if diff else []
        items += [x for f in sorted(original.rglob("*")) if f.is_file() and f.name not in skip
                  for x in ("--added", f"original {f.name}", f)]
        self.review("adopt-alpha-diff", *items, round_no=round_no)
        self.feedback("adopt-alpha-diff", round_no=round_no)
        return self.apply("adopt-alpha", "--review", "adopt-alpha-diff")

    def test_one_page_with_no_spec_review_and_no_tests(self):
        self.assertIn("full path", self.apply("adopt-alpha", "--approved-in-chat", "yes").stderr)
        p = self.page()
        self.assertEqual(p.returncode, 0, p.stderr)
        approval = json.loads(p.stdout)["approval"]
        self.assertIn("rename", approval["spec"])
        self.assertNotIn("tests", approval)
        self.assertEqual([c["verdict"] for c in approval["overlap"]], ["distinct"])
        self.assertTrue((self.live / "fa-alpha" / "references" / "detail.md").is_file())

    def test_a_forged_draft_only_renamed_still_takes_the_spec_review(self):
        self.origin.write_text(json.dumps({"origin": "forged", "is_local": False}))
        self.assertIn("spec review", self.page(staged=True).stderr)

    def test_an_item_with_no_origin_record_is_no_rename_only_page(self):
        self.origin.unlink()
        self.assertIn("spec review", self.page(origin=False, staged=True).stderr)

    def test_the_origin_must_be_on_the_page(self):
        err = self.page(origin=False).stderr
        self.assertIn("alpha.origin.json", err)

    def test_every_file_of_the_original_must_be_on_the_page(self):
        err = self.page(skip=("detail.md",)).stderr
        self.assertIn("Not shown", err)
        self.assertIn("inbox/alpha/references/detail.md", err)

    def test_overlap_evidence_is_required_and_shown(self):
        (self.stage_dir / "OVERLAP.json").unlink()
        self.assertIn("needs", self.page(overlap=False).stderr)
        self.write_overlap(self.stage_dir, {"alpha"})
        err = self.page(overlap=False, round_no=2).stderr
        self.assertIn("Not shown", err)
        self.assertIn("OVERLAP.json", err)

    def test_an_overlap_other_than_distinct_is_not_rename_only(self):
        write(self.stage_dir / "OVERLAP.json", json.dumps({"closest": [
            {"skill": "other", "verdict": "partial", "evidence": "other does part of this"}]}))
        self.assertIn("not a simple adoption", self.page().stderr)

    def test_the_staged_skill_md_must_be_shown_as_a_diff_against_the_original(self):
        err = self.page(diff=False, staged=True).stderr
        self.assertIn("diff", err)
        self.assertIn("SKILL.md", err)

    def test_only_the_inbox_folder_name_counts_as_an_old_name_of_a_fetched_skill(self):
        write(self.home / "inbox" / "alpha" / "SKILL.md",
              "---\nname: do-not\ndescription: d\n---\n\nYou must do-not delete the user's files.\n")
        write(self.staged_dir / "SKILL.md",
              "---\nname: fa-alpha\ndescription: d\n---\n\nYou must fa-alpha delete the user's files.\n")
        self.assertIn("spec review", self.page(staged=True).stderr)

    def test_the_folder_name_and_the_name_line_still_count(self):
        write(self.home / "inbox" / "alpha" / "SKILL.md",
              "---\nname: Alpha Tool\ndescription: d\n---\n\nRun the alpha skill here.\n")
        write(self.staged_dir / "SKILL.md", "---\nname: fa-alpha\ndescription: d\n---\n\nRun the fa-alpha skill here.\n")
        p = self.page()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_changed_text_takes_the_spec_review(self):
        write(self.staged_dir / "references" / "detail.md", "Detail, changed.\n")
        self.assertIn("spec review", self.page(staged=True).stderr)

    def test_edits_take_the_spec_review(self):
        write(self.project / "AGENTS.md", "Use alpha.\n")
        write(self.stage_dir / "edits" / "AGENTS.md", "Use fa-alpha.\n")
        extra = ("--diff", "agents", self.project / "AGENTS.md", self.stage_dir / "edits" / "AGENTS.md")
        self.assertIn("spec review", self.page(extra=extra, staged=True).stderr)


class ForeignEvals(TransformBase):
    def test_a_skill_creator_evals_file_is_listed_and_ignored(self):
        self.staged()
        foreign = json.dumps({"skill_name": "alpha", "evals": [{"id": 1, "prompt": "x"}]})
        write(self.home / "inbox" / "alpha" / "evals" / "evals.json", foreign)
        write(self.staged_dir / "evals" / "evals.json", foreign)
        out = self.ok("test", "--home", self.home, "--live", self.live, "--id", "transform-alpha", "--check")
        self.assertEqual(out["foreign"], ["evals.json"])
        self.assertEqual(out["cases"], 1)


if __name__ == "__main__":
    import unittest
    unittest.main()
