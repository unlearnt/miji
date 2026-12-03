"""`callers --id` refuses a unit whose UNIT.json names a batch, as `stage` does: a family member's caller edits are
made only by `family stage`, which rewrites the calls between members. On the last member `callers` would call the
family's own rewrites "added by hand"; on another it would stage one-name edits into another member's source."""
from test_family import FamilyFlow


def tree(folder):
    return {p.relative_to(folder): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class CallersFamilyMember(FamilyFlow):
    def refused(self, unit):
        # Arrange
        self.family(*self.MEMBERS)
        before = tree(self.home / "staging")

        # Act
        err = self.fails("callers", "--home", self.home, "--live", self.live, "--id", unit)

        # Assert
        self.assertIn("member of the batch fam", err)
        self.assertIn("abandon", err)
        self.assertIn("family stage", err)
        self.assertNotIn("added by hand", err)
        self.assertEqual(tree(self.home / "staging"), before)

    def test_first_member_is_refused_and_nothing_changes(self):
        self.refused("fam-fa-plan")

    def test_middle_member_is_refused_and_nothing_changes(self):
        self.refused("fam-fa-code-review")

    def test_last_member_is_refused_and_nothing_changes(self):
        self.refused("fam-fa-code")
