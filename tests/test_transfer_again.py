"""A folder outside the project transferred again by hand, and folded into its skill as an improvement, replaces the
origin it was taken from: an outside origin is the same place by its kind of place and folder name (and, where this
machine keeps its path, by the folder that path resolves to); the folder keeps one key however often it is
transferred. Also when the transfer again is what `updates take` asks for, for an origin transferred on another
machine."""
from support import in_layouts
from test_updates import UpdatesFlow


@in_layouts(".agents")
class TransferAgain(UpdatesFlow):
    def fold_in_again(self, folder):
        self.ok("transfer", "--home", self.home, "--source", folder)
        self.stage("upd", "fa-bar", body="Updated.\n", remove=["fa-bar"], inbox=["fa-bar"], kind="improvement")
        p = self.apply_reviewed("upd")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_the_same_outside_folder_transferred_again_replaces_its_origin(self):
        # Arrange
        folder = self.bar_adopted()
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")

        # Act
        self.fold_in_again(folder)

        # Assert
        found = self.origins()["fa-bar"]
        self.assertEqual([(x["kind"], x["folder_name"]) for x in found], [("local", "bar")])
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged"])
        self.assertTrue(self.take("fa-bar")["nothing_to_do"])

    def test_the_another_machine_remedy_followed_leaves_one_origin_and_check_works(self):
        # Arrange
        folder = self.bar_adopted()
        (self.home / "local" / "origins.json").unlink()
        self.assertIn("transfer it again", self.take_fails("fa-bar"))

        # Act
        self.fold_in_again(folder)

        # Assert
        self.assertEqual(len(self.origins()["fa-bar"]), 1)
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged"])
