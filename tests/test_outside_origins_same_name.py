"""Two different folders outside the project with the same name, in the same kind of place, are two origins when
this machine keeps the path of both: folding the second into the skill adopted from the first adds an origin and
`updates check` still watches both. When this machine does not know one of them (a teammate's transfer), the kind of
place and the folder name are all there is, and they count as one origin, as before."""
from support import in_layouts
from test_updates import UpdatesFlow


@in_layouts(".agents")
class OutsideOriginsSameName(UpdatesFlow):
    def other_bar(self):
        folder = self.personal_dir(".agents")
        self.add_skill("bar", root=folder, body="Other personal steps.\n")
        return folder / "bar"

    def fold_in(self, folder):
        self.ok("transfer", "--home", self.home, "--source", folder)
        self.stage("upd", "fa-bar", body="Updated.\n", remove=["fa-bar"], inbox=["fa-bar"], kind="improvement")
        p = self.apply_reviewed("upd")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_two_folders_with_the_same_name_both_known_here_are_two_origins(self):
        # Arrange
        self.bar_adopted()
        other = self.other_bar()

        # Act
        self.fold_in(other)

        # Assert
        found = self.origins()["fa-bar"]
        self.assertEqual([(x["kind"], x["place"], x["folder_name"]) for x in found],
                         [("local", "a personal skills folder", "bar")] * 2)
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged", "unchanged"])

    def test_a_folder_this_machine_does_not_know_falls_back_to_place_and_name(self):
        # Arrange
        self.bar_adopted()
        (self.home / "local" / "origins.json").unlink()
        other = self.other_bar()

        # Act
        self.fold_in(other)

        # Assert
        found = self.origins()["fa-bar"]
        self.assertEqual(len(found), 1)
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged"])
