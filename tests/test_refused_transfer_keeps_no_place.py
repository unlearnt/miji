"""A transfer refused because its inbox item already exists keeps no folder for it on this machine: the key under
MIJIDIR/local/origins.json is written only after every refusal has passed."""
import json

from support import Sandbox


class RefusedTransfer(Sandbox):
    def places(self):
        path = self.home / "local" / "origins.json"
        return json.loads(path.read_text()) if path.is_file() else {}

    def test_an_inbox_item_already_there_leaves_no_orphan_key(self):
        # Arrange
        self.add_skill("bar", root=self.personal, body="Personal steps.\n")
        self.ok("transfer", "--home", self.home, "--source", "bar")
        before = self.places()
        self.assertEqual(len(before), 1)

        # Act
        err = self.fails("transfer", "--home", self.home, "--source", "bar")

        # Assert
        self.assertIn("already exists", err)
        self.assertEqual(self.places(), before)
