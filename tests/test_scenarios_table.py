"""The tables: `run` prints one row per scenario and project (held-out rows only as counts unless asked), a status
that holds across the projects, and saves the run with the models and the text it ran on; `results` gives, per
skill, the latest run beside the latest earlier run on other text, refuses to compare unlike runs, names
regressions and those accepted by name, shows held-out results apart and flags a fitted change; `list` lists."""
import json

from scenario_support import ScenarioFlow, project, scenario
import table


def record(sid, status, project="tiny", held=False, skill="miji", models=("m-1",)):
    return {"scenario": sid, "skill": skill, "project": project, "held_out": held, "status": status, "errored": None,
            "files": [{"id": "1-x", "pass": status == "pass", "reason": f"reason of {sid}"}], "conduct": {},
            "judgment": {}, "models_seen": list(models)}


class Results(ScenarioFlow):
    def save(self, run_id, started, digest, records, **meta):
        folder = self.runs / run_id
        folder.mkdir(parents=True)
        (folder / "results.json").write_text(json.dumps({
            "run_id": run_id, "started": started, "model": "haiku", "person_model": "haiku", "grader_model": "haiku",
            "set": "all", "command": "default", "digests": {"miji": digest}, "coverage": {"miji": ["first run"]},
            "records": records, **meta}))

    def results(self, *args):
        return self.harness("results", *args)

    def test_the_latest_run_beside_the_last_one_on_other_text(self):
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "fail"), record("b", "pass"), record("h", "fail", held=True)])
        self.save("r2", "2026-11-02T00:00:00", "aaa", [record("a", "fail"), record("b", "pass"), record("h", "fail", held=True)])
        self.save("r3", "2026-11-03T00:00:00", "bbb", [record("a", "pass"), record("b", "fail"), record("h", "fail", held=True)])
        p = self.results("--accept", "b=The new wording is worth this loss for now.")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Before: run r2 on 2026-11-02, set all, models m-1", p.stdout)
        self.assertIn("After: run r3 on 2026-11-03", p.stdout)
        self.assertIn("| a | tiny | fail | pass |", p.stdout)
        self.assertIn("Regression b on tiny: accepted by name: The new wording is worth this loss for now.", p.stdout)
        self.assertIn("reason of b", p.stdout)
        self.assertIn("Held-out: before 0/1 pass, after 0/1 pass.", p.stdout)
        self.assertNotIn("| h |", p.stdout)
        self.assertIn("Held-out runs of miji so far: 3.", p.stdout)
        self.assertEqual((self.runs / "RESULTS.md").read_text(), p.stdout)

    def test_a_regression_not_accepted_is_named(self):
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass")])
        self.save("r2", "2026-11-02T00:00:00", "bbb", [record("a", "fail")])
        self.assertIn("Regression a on tiny: NOT accepted", self.results().stdout)

    def test_visible_better_and_held_out_not_is_flagged(self):
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "fail"), record("h", "fail", held=True)])
        self.save("r2", "2026-11-02T00:00:00", "bbb", [record("a", "pass"), record("h", "fail", held=True)])
        self.assertIn("visible scenarios improved and the held-out ones did not", self.results().stdout)

    def test_unlike_runs_are_not_compared(self):
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass", models=("m-1",))])
        self.save("r2", "2026-11-02T00:00:00", "bbb", [record("a", "pass", models=("m-2",))])
        p = self.results()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("models that ran", p.stderr)
        self.fresh()
        self.save("r3", "2026-11-01T00:00:00", "aaa", [record("a", "pass")], set="visible")
        self.save("r4", "2026-11-02T00:00:00", "bbb", [record("a", "pass"), record("b", "pass")])
        p = self.results()
        self.assertIn("set: visible before, all after", p.stderr)
        self.assertIn("scenarios", p.stderr)

    def test_a_stand_in_over_budget_or_interrupted_run_is_no_baseline_unless_labelled(self):
        for meta, words in (({"command": "custom"}, "stand-in"), ({"over_budget": True}, "over budget"),
                            ({"interrupted": True}, "interrupted")):
            with self.subTest(words=words):
                self.fresh()
                self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass")], **meta)
                p = self.results()
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(words, p.stderr)
                p = self.results("--label-unreal")
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn("NOT EVIDENCE", p.stdout)
        self.assertIn("INTERRUPTED", self.results("--label-unreal").stdout)

    def test_unlike_runs_by_person_grader_command_or_runs_per_scenario_are_not_compared(self):
        for meta, words in (({"person_model": "other"}, "person model"), ({"grader_model": "other"}, "grader model")):
            with self.subTest(words=words):
                self.fresh()
                self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass")])
                self.save("r2", "2026-11-02T00:00:00", "bbb", [record("a", "pass")], **meta)
                self.assertIn(words, self.results().stderr)
        self.fresh()
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass")])
        self.save("r2", "2026-11-02T00:00:00", "bbb", [record("a", "pass"), record("a", "pass")])
        self.assertIn("runs per scenario", self.results().stderr)

    def test_an_accepted_loss_needs_a_reason(self):
        self.save("r1", "2026-11-01T00:00:00", "aaa", [record("a", "pass")])
        self.assertIn("reason", self.results("--accept", "a=ok").stderr)


class Tables(ScenarioFlow):
    def test_a_status_counts_only_if_it_holds_across_the_projects(self):
        rows = table.rows([record("a", "pass", "one"), record("a", "fail", "two")])
        self.assertEqual([r["status"] for r in rows], ["pass", "fail"])
        self.assertEqual(table.across([r["status"] for r in rows]), "fail")
        self.assertEqual(table.across(["pass", "errored"]), "errored")
        self.assertEqual(table.across(["pass", "unstable"]), "unstable")

    def test_runs_of_one_scenario_on_one_project_fold_into_one_status(self):
        rows = table.rows([record("a", "pass"), record("a", "fail"), record("a", "pass")])
        self.assertEqual(rows[0]["status"], "unstable")

    def test_held_out_rows_are_counts_unless_asked(self):
        rows = table.rows([record("a", "pass"), record("h", "fail", held=True)])
        self.assertIn("Held-out runs: 1 (1 fail)", table.printed(rows))
        self.assertNotIn("| h", table.printed(rows))
        self.assertIn("| h (held out)", table.printed(rows, True))

    def test_the_digest_covers_the_hub_for_a_companion(self):
        import paths
        from unittest import mock
        first = table.skill_digest("miji-forge")
        real = table.tree
        with mock.patch.object(table, "tree", lambda f, ignore=(): {**real(f, ignore), "x": "changed"}
                               if str(f).endswith("references") and "skills/miji/" in str(f) + "/" else real(f, ignore)):
            self.assertNotEqual(table.skill_digest("miji-forge"), first)
        self.assertTrue(paths.SKILLS.is_dir())

    def test_a_run_prints_its_table_and_saves_the_models_and_the_skill_text(self):
        self.add_project("other", project(".opencode"))
        self.add_scenario(scenario(projects=["tiny", "other"], person={"brief": "b"}))
        self.agent([{"say": "Nothing to do."}], [{"say": "Nothing to do."}])
        self.person(["END"])
        out = self.run_ok("--runs", "1")
        self.assertIn("| adopt-notes | tiny |", out)
        self.assertIn("| adopt-notes | other |", out)
        saved = json.loads(next(self.runs.glob("*/results.json")).read_text())
        self.assertEqual((saved["model"], saved["command"], saved["interrupted"]), ("claude-stub-1", "custom", False))
        self.assertEqual(saved["scenarios"], ["adopt-notes"])
        self.assertEqual(set(saved["digests"]), {"miji"})
        self.assertEqual(len(saved["records"]), 2)
        self.assertEqual((self.runs / ".gitignore").read_text(), "*\n")

    def test_held_out_scenarios_run_only_with_set_all(self):
        self.add_scenario(scenario(held_out=True, person={"brief": "b"}))
        self.agent([{"say": "Nothing to do."}])
        self.person(["END"])
        p = self.harness("run", "--max-cost", "5")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--set all", p.stderr)
        for alias in ("haiku", "sonnet", "opus"):
            p = self.harness("run", "--max-cost", "5", "--set", "all", "--model", alias, "--person-model",
                             "claude-stub-1", "--grader-model", "claude-stub-1")
            self.assertIn("not a full model id", p.stderr)
        out = self.run_ok("--set", "all")
        self.assertIn("Held-out runs: 1", out)
        self.assertIn("(held out)", self.run_ok("--set", "all", "--show-held-out"))

    def test_list(self):
        self.add_scenario(scenario())
        p = self.harness("list")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("adopt-notes", p.stdout)
        self.assertIn("simple adoption", p.stdout)


if __name__ == "__main__":
    import unittest
    unittest.main()
