"""The standard shape, the requires report, the one-page transform adoption, and miji-transform as miji's sixth
own skill. Stub sessions only."""
import json
import shutil
import sys

from runner_support import GOOD, RunnerFlow
from support import REPO, skill_md, write
from test_history import Flow


class Shape(Flow):
    def shape(self, *folders):
        return self.ok("shape", "--skill", folders[0], *[x for f in folders[1:] for x in ("--with", f)])

    def test_a_short_skill_meets_the_layout(self):
        self.add_skill("short")
        write(self.live / "short" / "references" / "detail.md", "detail\n" * 300)
        write(self.live / "short" / "scripts" / "run.py", "print(1)\n")
        out = self.shape(self.live / "short")
        self.assertTrue(out["meets_layout"], out)

    def test_a_long_skill_and_programs_beside_skill_md_do_not(self):
        self.add_skill("long", body="line\n" * 260)
        write(self.live / "tidy" / "SKILL.md", skill_md("tidy"))
        write(self.live / "tidy" / "helper.py", "print(1)\n")
        write(self.live / "tidy" / "GUIDE.md", "guide\n" * 150)
        long_ = self.shape(self.live / "long")
        self.assertFalse(long_["meets_layout"])
        self.assertIn("lines", " ".join(long_["reasons"]))
        tidy = self.shape(self.live / "tidy")
        self.assertFalse(tidy["meets_layout"])
        reasons = " ".join(tidy["reasons"])
        self.assertIn("helper.py", reasons)
        self.assertIn("GUIDE.md", reasons)

    def test_paragraphs_repeated_across_a_set_are_found(self):
        shared = ("Always run the validation command before you report success, and if it fails, show the "
                  "person the exact error and stop, because a half-applied change is worse than none at all.")
        for n in ("one", "two"):
            self.add_skill(n, body=f"Own text for {n}.\n\n{shared}\n")
        out = self.shape(self.live / "one", self.live / "two")
        self.assertEqual(len(out["repeated"]), 1)
        self.assertEqual(sorted(out["repeated"][0]["skills"]), ["one", "two"])


class Requires(Flow):
    def test_programs_from_frontmatter_and_commands_with_installed_or_not(self):
        write(self.live / "deploy" / "SKILL.md",
              "---\nname: deploy\ndescription: x\nallowed-tools: Bash(gh:*), Read\n---\n\n"
              "Run `python3 scripts/check.py` first.\n\n```bash\ncd build\ndefinitely-missing-tool --go\n"
              "scripts/run.sh\nexport X=1\n```\n")
        out = self.ok("requires", "--live", self.live)
        self.assertEqual(out["label"], "detected, check each")
        progs = out["programs"]
        self.assertEqual(sorted(progs), ["definitely-missing-tool", "gh", "python3"])
        self.assertFalse(progs["definitely-missing-tool"]["installed"])
        self.assertTrue(progs["python3"]["installed"])
        self.assertEqual(progs["gh"]["skills"], ["deploy"])

    def test_catalog_data_lists_what_each_skill_requires(self):
        self.adopt("deploy", body="```bash\njq . file.json\n```\n")
        facts = self.ok("catalog-data", "--home", self.home, "--live", self.live)["skills"][0]
        self.assertEqual(facts["requires"], ["jq"])


class TransformBase(RunnerFlow):
    """An original in the inbox (VERSION: old), transformed in staging (VERSION: new), approved on one page."""

    def staged(self, transform=True, unit="transform-alpha"):
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha", "VERSION: old\n"))
        write(self.home / "inbox" / "alpha.origin.json", json.dumps({"origin": "source", "source": "demo",
                                                                     "is_local": False}))
        stage = self.stage(unit, "fa-alpha", body="VERSION: new\n", inbox=["alpha"])
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "transform": transform}))
        write(stage / "SUGGESTIONS.md", "# Suggestions\n\nNone.\n")
        self.staged_dir = stage / "fa-alpha"
        self.staged = self.staged_dir
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        return stage

    def one_page(self, unit="transform-alpha"):
        stage = self.home / "staging" / unit
        items = [*self.unit_doc(unit), "--doc", "Suggestions", stage / "SUGGESTIONS.md"]
        if (stage / "RESULTS.md").is_file():
            items += ["--doc", "Results", stage / "RESULTS.md"]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review(f"{unit}-diff", *items)
        self.feedback(f"{unit}-diff")
        return self.apply(unit, "--review", f"{unit}-diff")


class TransformUnit(TransformBase):
    def test_one_page_with_results_against_the_original(self):
        self.staged()
        self.configure(answers={"c1": GOOD})
        table = self.run_test(unit="transform-alpha")
        self.assertEqual(self.rows(table)["c1"]["before"], "1/1")
        self.assertIn("old", {c["version"] for c in self.calls("session")})
        p = self.one_page()
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.entries()[-1]
        self.assertTrue((entry / "before" / "inbox" / "alpha" / "SKILL.md").is_file())
        self.assertTrue((entry / "unit" / "SUGGESTIONS.md").is_file())
        self.assertTrue((entry / "unit" / "RESULTS.json").is_file())
        self.assertEqual(self.record(entry)["approval"]["spec"], "transform: the standard shape is the spec")

    def test_a_transform_applies_on_its_one_page_with_no_results(self):
        self.staged()
        p = self.one_page()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["approval"]["spec"], "transform: the standard shape is the spec")

    def test_the_one_page_must_be_the_latest_build(self):
        self.staged()
        self.review("transform-alpha-diff", *self.unit_doc("transform-alpha"))
        self.feedback("transform-alpha-diff")
        self.review("transform-alpha-diff", *self.unit_doc("transform-alpha"), round_no=2)
        self.assertIn("round 2", self.apply("transform-alpha", "--review", "transform-alpha-diff").stderr)
        self.assertFalse((self.live / "fa-alpha").exists())

    def test_a_file_changed_since_the_page_is_refused(self):
        self.staged()
        md = self.staged_dir / "SKILL.md"
        items = [*self.unit_doc("transform-alpha"), "--doc", "Suggestions",
                 self.home / "staging" / "transform-alpha" / "SUGGESTIONS.md"]
        items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                  for x in ("--removed", f"original {f.name}", f)]
        items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review("transform-alpha-diff", *items)
        self.feedback("transform-alpha-diff")
        md.write_text(md.read_text() + "changed after the page\n")
        self.assertIn("Changed since review", self.apply("transform-alpha", "--review", "transform-alpha-diff").stderr)

    def test_results_for_another_original_are_left_out_and_the_one_page_still_applies(self):
        self.staged()
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="transform-alpha")
        md = self.home / "inbox" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "changed by its author\n")
        p = self.one_page()
        self.assertEqual(p.returncode, 0, p.stderr)
        from shown_results import STALE
        self.assertIn(STALE, self.diff_page("transform-alpha"))

    def test_a_regression_is_shown_and_the_one_page_still_applies(self):
        self.staged()
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"]}})
        self.run_test(unit="transform-alpha")
        p = self.one_page()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("c1 (regression)", self.diff_page("transform-alpha"))

    def test_a_unit_not_marked_transform_needs_its_spec_review(self):
        self.staged(transform=False)
        self.configure(answers={"c1": GOOD})
        self.assertIn("spec review", self.one_page().stderr)


class TransformIntoMerge(Flow):
    def test_a_transform_feeding_a_merge_takes_the_merge_path(self):
        self.adopt("foo")
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha"))
        stage = self.stage("merge-alpha", "fa-foo", remove=["fa-foo"], inbox=["alpha"], kind="merge")
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "transform": True}))
        write(stage / "SUGGESTIONS.md", "None.\n")
        p = self.apply_reviewed("merge-alpha")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.entries()[-1] / "before" / "inbox" / "alpha" / "SKILL.md").is_file())


class TransformIntoMergeOnePage(Flow):
    def test_a_transform_feeding_a_merge_is_not_approved_on_one_page(self):
        self.adopt("foo")
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha"))
        stage = self.stage("merge-alpha", "fa-foo", remove=["fa-foo"], inbox=["alpha"], kind="merge")
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "transform": True}))
        write(stage / "SUGGESTIONS.md", "None.\n")
        items = [*self.unit_doc("merge-alpha"), "--doc", "Suggestions", stage / "SUGGESTIONS.md"]
        for folder, label in ((self.home / "inbox" / "alpha", "original"), (self.live / "fa-foo", "old")):
            items += [x for f in sorted(folder.rglob("*")) if f.is_file() for x in ("--removed", f"{label} {f.name}", f)]
        items += [x for f in sorted((stage / "fa-foo").rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review("merge-alpha-diff", *items)
        self.feedback("merge-alpha-diff")
        p = self.apply("merge-alpha", "--review", "merge-alpha-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spec review", p.stderr)
        self.assertTrue((self.home / "inbox" / "alpha").is_dir())


class UnprefixedOriginal(Flow):
    def test_an_original_in_shape_is_adopted_on_a_yes(self):
        write(self.home / "inbox" / "foo" / "SKILL.md", skill_md("foo"))
        write(self.home / "inbox" / "foo.origin.json", json.dumps({"origin": "local", "is_local": True,
                                                                   "source": "~/.claude/skills/foo"}))
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", inbox=["foo"])
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-foo" / "SKILL.md").is_file())
        self.assertFalse((self.home / "inbox" / "foo").exists())


class OwnSkills(Flow):
    def test_miji_transform_is_one_of_mijis_own(self):
        self.install_miji()
        shutil.copytree(REPO / "skills" / "miji-transform", self.live / "miji-transform")
        skills = self.scan()
        self.assertTrue(skills[("live", "miji-transform")]["own"])
        self.stage("x", "miji-transform", remove=[])
        self.assertIn("miji", self.apply("x", "--approved-in-chat", "yes").stderr)
        self.add_skill("transform", root=self.personal)
        self.assertEqual(self.ok("transfer", "--home", self.home, "--source", "transform")["new_name"], "fa-transform")
        install = (REPO / "install.sh").read_text()
        self.assertIn("miji-transform", install)


if __name__ == "__main__":
    import unittest
    unittest.main()
