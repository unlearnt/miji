"""What a test session may see of a skill fetched from outside this machine: a shell only after an approved page
showed the original and the staged skill as they are now, the same for sub-agent jobs, files a tool loads at
session start left out of the test project, a before side that would merge two skills refused, and results bound
to which skills the before side held. Stub sessions only."""
import json

from runner_support import GOOD
from support import skill_md, write
from test_transform import TransformBase
from test_transform_gates import ORIGIN

REFUSED = "--allow-shell is refused"
UNIT = "transform-alpha"


class Shell(TransformBase):
    def setUp(self):
        super().setUp()
        self.staged()
        write(self.home / "inbox" / "alpha.origin.json", json.dumps(ORIGIN))
        self.case("c1", needs_shell=True)
        self.configure(answers={"c1": GOOD})

    def page(self, original=True, staged=True, decision="approved"):
        items = [*self.unit_doc(UNIT)]
        if original:
            items += [x for f in sorted((self.home / "inbox" / "alpha").rglob("*")) if f.is_file()
                      for x in ("--removed", f"original {f.name}", f)]
        if staged:
            items += [x for f in sorted(self.staged_dir.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        self.review(f"{UNIT}-diff", *items)
        self.feedback(f"{UNIT}-diff", decision=decision)

    def refused(self, *args):
        err = self.fails_test(*args, unit=UNIT)
        self.assertIn(REFUSED, err)
        self.assertEqual(self.calls("session"), [])

    def test_a_page_that_showed_only_the_original_does_not_count(self):
        self.page(staged=False)
        self.refused("--allow-shell")

    def test_a_page_that_was_not_approved_does_not_count(self):
        self.page(decision="changes-requested")
        self.refused("--allow-shell")

    def test_a_page_that_showed_an_earlier_text_does_not_count(self):
        self.page()
        write(self.staged_dir / "SKILL.md", skill_md("fa-alpha", "VERSION: new\nrm -rf everything\n"))
        self.refused("--allow-shell")

    def test_the_control_an_approved_page_of_both_as_they_are_lets_the_shell_run(self):
        self.page()
        self.run_test("--allow-shell", unit=UNIT)
        self.assertTrue(self.calls("session"))

    def test_sub_agent_jobs_are_refused_for_unshown_fetched_text_even_without_the_flag(self):
        self.case("c1")  # needs no shell: a sub-agent has its own tools all the same
        err = self.fails_test("--emit-jobs", self.home / "local" / "jobs" / "one", unit=UNIT)
        self.assertIn("sub-agent", err)
        self.assertFalse((self.home / "local" / "jobs" / "one" / "jobs").exists())

    def test_sub_agent_jobs_are_written_once_an_approved_page_showed_it(self):
        self.case("c1")
        self.page()
        out = self.run_test("--emit-jobs", self.home / "local" / "jobs" / "one", unit=UNIT)
        self.assertGreater(out["pending"], 0)

    def test_sub_agent_jobs_of_local_content_need_no_page(self):
        self.case("c1")
        write(self.home / "inbox" / "alpha.origin.json", json.dumps({"origin": "local", "is_local": True}))
        out = self.run_test("--emit-jobs", self.home / "local" / "jobs" / "one", unit=UNIT)
        self.assertGreater(out["pending"], 0)


class StartupFiles(TransformBase):
    KEPT = ("references/CLAUDE.md", "scripts/.mcp.json", "assets/AGENTS.md")

    def test_files_a_tool_loads_at_session_start_stay_out_of_the_test_project(self):
        self.staged()
        for rel in self.KEPT:
            write(self.home / "inbox" / "alpha" / rel, "INJECTED\n")
            write(self.staged_dir / rel, "INJECTED\n")
        write(self.staged_dir / "references" / "notes.md", "kept\n")
        self.configure(answers={"c1": GOOD})
        table = self.run_test(unit=UNIT)
        sessions = self.calls("session")
        self.assertEqual({c["version"] for c in sessions}, {"old", "new"})
        for call in sessions:
            for rel in self.KEPT:
                self.assertFalse([f for f in call["files"] if f.endswith(rel)], (call["version"], rel))
        self.assertTrue(any(f.endswith("references/notes.md") for c in sessions for f in c["files"]))
        left = table["left_out"]
        for rel in self.KEPT:
            self.assertIn(f"fa-alpha/{rel}", left)
            self.assertIn(f"alpha/{rel}", left)
        results = (self.home / "staging" / UNIT / "RESULTS.md").read_text()
        self.assertIn("left out of the test project", results)
        self.assertIn("fa-alpha/references/CLAUDE.md", results)


class BeforeSide(TransformBase):
    def test_a_pending_live_skill_and_an_inbox_original_of_the_same_name_are_refused(self):
        self.staged()
        self.add_skill("alpha", body="VERSION: live\n")
        err = self.fails_test(unit=UNIT)
        self.assertIn(str(self.live / "alpha"), err)
        self.assertIn(str(self.home / "inbox" / "alpha"), err)
        self.assertEqual(self.calls("session"), [])

    def test_results_are_bound_to_which_skills_the_before_side_held(self):
        """An update tested against the manual, relabelled a merge (which tests against its originals too):
        only the before side's list of skills tells the two apart."""
        self.adopt("alpha", body="VERSION: old\n")
        write(self.home / "inbox" / "alpha" / "SKILL.md", skill_md("alpha", "VERSION: neworiginal\n"))
        write(self.home / "inbox" / "alpha.origin.json", json.dumps(ORIGIN))
        stage = self.stage("update-alpha", "fa-alpha", body="VERSION: new\n", remove=["fa-alpha"],
                           inbox=["alpha"], kind="improvement")
        spec = {**json.loads((stage / "UNIT.json").read_text()), "transform": True}
        (stage / "UNIT.json").write_text(json.dumps(spec))
        write(stage / "SUGGESTIONS.md", "None.\n")
        self.staged = stage / "fa-alpha"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test(unit="update-alpha")
        (stage / "UNIT.json").write_text(json.dumps({**spec, "kind": "merge"}))
        write(stage / "SPEC.md", "# Spec\n" + "".join(
            f"\n## Absorbed: {n}\n\n| Job or rule | Status |\n| --- | --- |\n| its job | kept |\n"
            for n in ("fa-alpha", "alpha")))
        p = self.apply_reviewed("update-alpha")
        self.assertEqual(p.returncode, 0, p.stderr)
        from shown_results import STALE
        self.assertIn(STALE, self.diff_page("update-alpha"))


if __name__ == "__main__":
    import unittest
    unittest.main()
