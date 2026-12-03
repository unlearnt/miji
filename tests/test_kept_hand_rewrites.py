"""`callers --id` never overwrites a rewrite the agent added by hand inside an edit the script staged (a caller with
a certain call and a likely line): an edit holding more than the rule's rewrites of the file it was made from is left
as it is, and the output names it with the remedy. When its live file has changed since, `apply` refuses it until the
remedy is followed: remove it from edits/, run `callers --id`, and add the rewrites again."""
import json

from test_caller_guards import Base
from support import skill_md, write

YES = ("--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to those edits")
BODY = 'Call the Skill tool with "aaa".\nThen use /aaa again.\n'


class KeptHandRewrites(Base):
    def setUp(self):
        super().setUp()
        self.add_skill("both", body=BODY)
        out = self.adopt_staged("aaa")
        self.assertIn(".claude/skills/both/SKILL.md", [x["file"] for x in out["likely_in_callers"]])
        self.edit = self.home / "staging" / "adopt-aaa" / "edits" / ".claude" / "skills" / "both" / "SKILL.md"
        self.assertIn('"fa-aaa"', self.edit.read_text())
        self.edit.write_text(self.edit.read_text().replace("use /aaa", "use /fa-aaa"))  # the agent's hand rewrite

    def callers(self):
        return self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-aaa")

    def test_callers_again_keeps_the_hand_rewrite_and_names_the_file(self):
        # Act
        out = self.callers()
        p = self.apply("adopt-aaa", *YES)

        # Assert
        kept = out.get("not_restaged", [])
        self.assertEqual([x["path"] for x in kept], [".claude/skills/both/SKILL.md"])
        self.assertIn("remove it from edits/", kept[0]["why"])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("use /fa-aaa", (self.live / "both" / "SKILL.md").read_text())

    def test_after_the_live_file_changes_the_remedy_works_and_keeps_the_persons_line(self):
        # Arrange
        md = self.live / "both" / "SKILL.md"
        md.write_text(md.read_text() + "A line the person added.\n")
        self.assertIn("not_restaged", self.callers())
        refused = self.apply("adopt-aaa", *YES)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Remove it from edits/", refused.stderr)

        # Act: the remedy the message names
        self.edit.unlink()
        self.callers()
        self.edit.write_text(self.edit.read_text().replace("use /aaa", "use /fa-aaa"))
        p = self.apply("adopt-aaa", *YES)

        # Assert
        self.assertEqual(p.returncode, 0, p.stderr)
        text = md.read_text()
        self.assertIn("use /fa-aaa", text)
        self.assertIn('"fa-aaa"', text)
        self.assertIn("A line the person added.", text)
