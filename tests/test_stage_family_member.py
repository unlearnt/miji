"""`stage` refuses a unit whose UNIT.json names a batch: a family member is staged, and staged again, only by
`family stage`, which rewrites the calls between members. Made again by `stage`, a member would get only its own
rename, and a call to another member would go back to its old name."""
from test_family import FamilyFlow


class StageFamilyMember(FamilyFlow):
    def test_stage_on_a_member_is_refused_with_the_family_remedy_and_changes_nothing(self):
        # Arrange
        self.family(*self.MEMBERS)
        member = self.home / "staging" / "fam-fa-plan" / "fa-plan" / "SKILL.md"
        before = member.read_bytes()
        self.assertIn(b"fa-code-review", before)

        # Act
        err = self.fails("stage", "--home", self.home, "--live", self.live, "--id", "fam-fa-plan", "--skill", "plan",
                         "--as", "fa-plan")

        # Assert
        self.assertIn("fam", err)
        self.assertIn("abandon", err)
        self.assertIn("family stage", err)
        self.assertEqual(member.read_bytes(), before)
