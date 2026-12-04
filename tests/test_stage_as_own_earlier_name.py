"""`stage --as NEW` on a live fa- skill that still calls its own earlier name (one the history renamed to the name
the unit now takes away): the call ends at NEW, the name the skill will have, never at the name the unit removes."""
import json

from support import Sandbox, write


class StageAsOwnEarlierName(Sandbox):
    def test_a_call_to_its_own_earlier_name_goes_to_the_new_name(self):
        # Arrange
        for name in ("foo", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-foo", "--skill", "foo",
                "--as", "fa-foo")
        stage = self.home / "staging" / "adopt-foo"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["foo"]}))
        self.write_overlap(stage, {"foo"})
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        md = self.live / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text() + "Run /foo first.\n")  # a call to its earlier name, added by hand

        # Act
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "rename-foo", "--skill", "fa-foo",
                "--as", "fa-bar")

        # Assert
        staged = (self.home / "staging" / "rename-foo" / "fa-bar" / "SKILL.md").read_text()
        self.assertIn("Run /fa-bar first.", staged)
        self.assertNotIn("/fa-foo", staged)
