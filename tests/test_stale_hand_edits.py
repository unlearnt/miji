"""`callers --id` never records again the target of a hand-written edit (one with no base) whose live file changed
since its target was first recorded, while the edit itself is unchanged: the record stays as it was, and the output
names the file and the remedy. So the refusal on a yes in chat stays until the edit is written again from the live
file. A hand edit with no record yet is recorded as now."""
from test_caller_guards import Base
from support import write

YES = ("--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to those edits")


class StaleHandEdit(Base):
    def setUp(self):
        super().setUp()
        write(self.project / "NOTES.md", "Our notes.\n")
        self.adopt_staged("aaa")
        self.edit = write(self.home / "staging" / "adopt-aaa" / "edits" / "NOTES.md", "Our notes. Mine.\n")
        self.callers()  # the hand edit's first record

    def callers(self):
        return self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-aaa")

    def test_callers_again_on_an_unchanged_edit_keeps_the_refusal_and_says_so(self):
        # Arrange
        (self.project / "NOTES.md").write_text("Our notes.\nA rule added since.\n")
        self.assertNotEqual(self.apply("adopt-aaa", *YES).returncode, 0)

        # Act
        out = self.callers()
        p = self.apply("adopt-aaa", *YES)

        # Assert
        stale = out.get("not_recorded", [])
        self.assertEqual([x["path"] for x in stale], ["NOTES.md"])
        self.assertIn("Write the edit again from the live file", stale[0]["why"])
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Write it again from the live file", p.stderr)
        self.assertIn("A rule added since.", (self.project / "NOTES.md").read_text())

    def test_an_edit_written_again_from_the_live_file_is_recorded_and_applied(self):
        # Arrange
        (self.project / "NOTES.md").write_text("Our notes.\nA rule added since.\n")
        self.callers()
        self.edit.write_text("Our notes.\nA rule added since.\nMine.\n")

        # Act
        out = self.callers()
        p = self.apply("adopt-aaa", *YES)

        # Assert
        self.assertNotIn("not_recorded", out)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.project / "NOTES.md").read_text(), "Our notes.\nA rule added since.\nMine.\n")

    def test_a_new_hand_edit_is_recorded_as_now(self):
        # Arrange
        write(self.project / "MORE.md", "More.\n")
        write(self.home / "staging" / "adopt-aaa" / "edits" / "MORE.md", "More. Mine.\n")

        # Act
        out = self.callers()
        p = self.apply("adopt-aaa", *YES)

        # Assert
        self.assertNotIn("not_recorded", out)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.project / "MORE.md").read_text(), "More. Mine.\n")
