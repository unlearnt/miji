"""The standard shape's limits at their edges, the places a skill may use, and what `requires` counts as a
program."""
import json
import shutil

from support import REPO, write
from test_history import Flow

FM = "---\nname: {}\ndescription: A test skill.\n{}---\n\n"


class Limits(Flow):
    def shape(self, folder):
        return self.ok("shape", "--skill", folder)

    def skill(self, name, body, extra=""):
        write(self.live / name / "SKILL.md", FM.format(name, extra) + body)
        return self.live / name

    def test_two_hundred_lines_pass_and_two_hundred_and_one_do_not(self):
        out = self.shape(self.skill("b200", "x\n" * 199))  # with the blank line after the frontmatter: 200
        self.assertEqual(out["skill_md"]["lines"], 200)
        self.assertTrue(out["meets_layout"], out["reasons"])
        self.assertFalse(self.shape(self.skill("b201", "x\n" * 200))["meets_layout"])

    def test_a_long_body_on_few_lines_does_not_pass(self):
        out = self.shape(self.skill("wide", " ".join(["word"] * 9000) + "\n"))
        self.assertFalse(out["meets_layout"])
        self.assertIn("words", " ".join(out["reasons"]))

    def test_documents_of_a_hundred_lines_belong_in_references(self):
        skill = self.skill("docs", "Do it.\n")
        write(skill / "assets" / "NOTES.md", "x\n" * 99)
        self.assertTrue(self.shape(skill)["meets_layout"])
        write(skill / "scripts" / "notes.md", "x\n" * 100)
        reasons = " ".join(self.shape(skill)["reasons"])
        self.assertIn("scripts/notes.md", reasons)

    def test_programs_may_sit_in_assets_and_tool_metadata_in_agents(self):
        skill = self.skill("kit", "Do it.\n")
        write(skill / "assets" / "template.py", "print()\n")
        write(skill / "agents" / "openai.yaml", "interface: {}\n")
        out = self.shape(skill)
        self.assertTrue(out["meets_layout"], out["reasons"])

    def test_anything_else_outside_the_places_is_reported(self):
        skill = self.skill("odd", "Do it.\n")
        write(skill / "templates" / "t.md", "t\n")
        out = self.shape(skill)
        self.assertEqual(out["outside"], ["templates/t.md"])
        self.assertFalse(out["meets_layout"])

    def test_a_repeated_paragraph_counts_from_twenty_five_words(self):
        short = " ".join(f"w{i}" for i in range(24))
        long_ = " ".join(f"v{i}" for i in range(25))
        for n in ("one", "two"):
            self.skill(n, f"{short}\n\n{long_}\n")
        out = self.ok("shape", "--skill", self.live / "one", "--with", self.live / "two")
        self.assertEqual([r["words"] for r in out["repeated"]], [25])


class Requires(Flow):
    def requires(self, *skills):
        return self.ok("requires", "--live", self.live, *[x for s in skills for x in ("--skill", s)])["programs"]

    def test_prose_tool_names_and_placeholders_are_not_programs(self):
        write(self.live / "talk" / "SKILL.md", FM.format("talk", "") +
              "Press `Ctrl C` to stop. Type `yes please`. Use the `Read tool` and the `Task tool`. Call "
              "`mcp__github__create_issue with title`. Run `MIJI organizer go`.\n\n"
              "```\nsome output text here\nTotal: 5 files\n```\n")
        self.assertEqual(self.requires("talk"), {})

    def test_every_command_of_a_line_is_found(self):
        write(self.live / "pipe" / "SKILL.md", FM.format("pipe", "") +
              "```bash\ncat f | definitely-missing-a --x && definitely-missing-b; definitely-missing-c || true\n```\n"
              "Run `definitely-missing-d --strict` and `git status`.\n")
        progs = self.requires("pipe")
        for name in ("cat", "definitely-missing-a", "definitely-missing-b", "definitely-missing-c",
                     "definitely-missing-d", "git"):
            self.assertIn(name, progs)

    def test_compatibility_names_programs_in_backticks(self):
        write(self.live / "compat" / "SKILL.md",
              FM.format("compat", "compatibility: Requires `definitely-missing-cli` and `node` 20+.\n") + "Do it.\n")
        self.assertEqual(sorted(self.requires("compat")), ["definitely-missing-cli", "node"])

    def test_mijis_own_skills_are_never_reported(self):
        for own in ("miji", "miji-transform"):
            shutil.copytree(REPO / "skills" / own, self.live / own, ignore=shutil.ignore_patterns("__pycache__"))
        out = self.ok("requires", "--live", self.live)
        self.assertEqual(out["programs"], {}, json.dumps(out["skills"]))


if __name__ == "__main__":
    import unittest
    unittest.main()
