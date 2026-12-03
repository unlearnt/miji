"""`updates take` of a folder outside the project keeps one key for that folder in MIJIDIR/local/origins.json: a take
that finds nothing to do leaves no key behind, and one that proceeds uses the key the folder is already kept under,
which the origin in the manual still points to."""
import json

from support import in_layouts
from test_updates import UpdatesFlow


@in_layouts(".agents")
class TakeOutsideKeys(UpdatesFlow):
    def places(self):
        return json.loads((self.home / "local" / "origins.json").read_text())

    def test_a_take_with_nothing_to_do_leaves_no_key_behind(self):
        # Arrange
        self.bar_adopted()
        before = self.places()

        # Act
        out = self.take("fa-bar")

        # Assert
        self.assertTrue(out["nothing_to_do"])
        self.assertEqual(self.places(), before)

    def test_a_take_that_proceeds_keeps_one_key_for_the_folder(self):
        # Arrange
        folder = self.bar_adopted()
        (key,) = self.places()
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")

        # Act
        out = self.take("fa-bar")

        # Assert
        self.assertEqual(out["record"]["local_key"], key)
        self.assertEqual(list(self.places()), [key])
        self.assertEqual(self.origins()["fa-bar"][0]["local_key"], key)
