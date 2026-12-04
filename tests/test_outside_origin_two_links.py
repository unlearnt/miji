"""One real folder reached through two links (`~/.claude/skills/bar` and `~/.agents/skills/bar`, both leading to
`~/shared/bar`) is one origin: transferred through the first and adopted, then through the second and folded in as
an improvement, the skill keeps one origin. Two different real folders with one name stay two
(test_outside_origins_same_name)."""
from support import in_layouts
from test_updates import UpdatesFlow


@in_layouts(".agents")
class OutsideOriginTwoLinks(UpdatesFlow):
    def test_one_folder_through_two_links_is_one_origin(self):
        # Arrange
        shared = self.fake_home / "shared"
        self.add_skill("bar", root=shared, body="Shared steps.\n")
        (self.personal / "bar").symlink_to(shared / "bar")
        (self.personal_dir(".agents") / "bar").symlink_to(shared / "bar")
        self.ok("transfer", "--home", self.home, "--source", self.personal / "bar")
        self.adopt_item("fa-bar")
        md = shared / "bar" / "SKILL.md"
        md.write_text(md.read_text() + "A new step.\n")

        # Act
        self.ok("transfer", "--home", self.home, "--source", self.fake_home / ".agents" / "skills" / "bar")
        self.stage("upd", "fa-bar", body="Updated.\n", remove=["fa-bar"], inbox=["fa-bar"], kind="improvement")
        p = self.apply_reviewed("upd")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

        # Assert
        found = self.origins()["fa-bar"]
        self.assertEqual([(x["kind"], x["folder_name"]) for x in found], [("local", "bar")])
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged"])
