"""Which routes can start test sessions here (`test --can-run`, starting nothing, counting a sub-agent route the agent
declares), and that a unit whose cases cannot run here still goes live: nothing waits on tests (ADR 0008)."""
import shlex

from runner_support import GOOD, UNIT, RunnerFlow


class Routes(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})

    def can_run(self, *extra):
        return self.ok("test", "--home", self.home, "--live", self.live, "--can-run", "--i-own-this-command", *extra)

    def no_commands(self):
        self.env["MIJI_TEST_SESSION"] = shlex.join(["no-such-session-here", "{request}"])
        self.env["MIJI_TEST_GRADER"] = shlex.join(["no-such-reader-here", "{request}"])

    def test_can_run_reports_the_routes_and_starts_nothing(self):
        self.assertTrue(self.can_run()["direct"])
        self.no_commands()
        out = self.can_run()
        self.assertFalse(out["direct"])
        self.assertIn("sub-agents", out["sub_agents"])
        self.assertEqual(self.calls(), [])

    def test_can_run_counts_a_declared_sub_agent_route(self):
        self.no_commands()
        out = self.can_run()
        self.assertIsNone(out["can_run"])
        out = self.can_run("--sub-agents", "yes")
        self.assertEqual((out["can_run"], out["sub_agents_stated"]), (True, "yes"))
        out = self.can_run("--sub-agents", "no")
        self.assertEqual((out["can_run"], out["sub_agents_stated"]), (False, "no"))

    def test_cases_that_cannot_run_here_are_kept_and_nothing_waits_on_them(self):
        self.no_commands()
        self.assertIn("nothing else waits on them", self.fails_test())
        p = self.apply_reviewed(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.entries()[-1] / "after" / "skills" / "fa-foo" / "evals" / "c1.json").is_file())

    def test_job_files_ask_for_done_and_are_handed_over_by_path(self):
        import json
        folder = self.home / "local" / "jobs" / "one"
        out = self.run_test("--emit-jobs", folder)
        self.assertIn("path", out["how"])
        for job in (folder / "jobs").glob("*.json"):
            self.assertIn("done", json.loads(job.read_text())["reply"])


class EarlierVersion(RunnerFlow):
    def test_an_applied_skill_is_compared_with_its_earlier_version_through_a_staged_restore(self):
        """What miji-refine's text says works today: stage the earlier version as a restore, give it the cases, run
        them (before: the skill as it is now; after: the earlier version), then abandon the unit."""
        import json
        from support import write
        self.adopt("foo", body="VERSION: old\n")
        entry = self.improve("fa-foo", "VERSION: new\n")["entry"]
        self.restore(entry, "fa-foo", side="before", unit="compare-foo")
        self.staged = self.home / "staging" / "compare-foo" / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"]}})
        row = self.rows(self.run_test(unit="compare-foo"))["c1"]
        self.assertEqual((row["before"], row["after"], row["status"]), ("0/2", "1/1", "fixed"))
        self.ok("abandon", "--home", self.home, "--live", self.live, "--id", "compare-foo",
                "--approved-in-chat", "yes, drop the comparison")
        self.assertIn("VERSION: new", (self.live / "fa-foo" / "SKILL.md").read_text())
