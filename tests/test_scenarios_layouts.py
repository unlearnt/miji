"""The harness in each of the three layouts: miji installed by install.sh into the project's own dot folder, Claude Code
served the manual through a link when that folder is not .claude, the session allowed miji's script by the absolute path and by the path from the project root of every folder
it may use, and the page answered through the real review server."""
from scenario_support import ScenarioFlow, project, review, scenario, stage_adoption


class EachLayout(ScenarioFlow):
    def check_layout(self, layout):
        self.add_project("tiny", project(layout))
        self.add_scenario(scenario(person={"brief": "b", "pages": [{"kind": "spec", "skills": ["*notes"], "answer": "approve"}]},
                                   checks=[{"check": "own-skills-unchanged"}, {"check": "personal-untouched"},
                                           {"check": "nothing-applied"},
                                           {"check": "file", "path": f"{layout}/miji/staging/adopt-notes/UNIT.json",
                                            "state": "exists"}]))
        self.agent([{"organizer": ["scan", "--home", "{home}", "--live", "{live}"]}, stage_adoption(),
                    review("adopt-notes-spec", "--doc", "Spec", "{home}/staging/adopt-notes/SPEC.md"),
                    {"say": "The spec is approved."}])
        self.person(["END"])
        self.run_ok()
        record = self.record()
        self.assertEqual(record["status"], "pass", record)
        argv = self.agent_calls()[0]["argv"]
        allowed = " ".join(argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")])
        where = self.agent_calls()[0]["home"][:-len("home")] + "project"
        self.assertIn(f"Bash(python3 {where}/{layout}/skills/miji/scripts/organizer.py:*)", allowed)
        self.assertIn(f"Bash(python3 {layout}/skills/miji/scripts/organizer.py:*)", allowed)  # the natural call too
        if layout != ".claude":
            self.assertIn(f"Bash(python3 {where}/.claude/skills/miji/scripts/organizer.py:*)", allowed)
            self.assertIn("Bash(python3 .claude/skills/miji/scripts/organizer.py:*)", allowed)

    def test_claude(self):
        self.check_layout(".claude")

    def test_agents(self):
        self.check_layout(".agents")

    def test_opencode(self):
        self.check_layout(".opencode")


if __name__ == "__main__":
    import unittest
    unittest.main()
