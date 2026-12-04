"""The name a unit is staging is not gone, even when an earlier unit archived it: a staged skill's call to itself, or
a family member's call to another member, is never listed under `calls_to_gone` (test_calls_to_archived)."""
import json

from support import Sandbox, write


class CallToOwnNewName(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")

    def adopt_then_archive(self, name, body):
        self.add_skill(name, body=body)
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{name}", "--skill", name,
                "--as", f"fa-{name}")
        stage = self.home / "staging" / f"adopt-{name}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [name]}))
        self.write_overlap(stage, {name})
        self.assertEqual(self.apply(f"adopt-{name}", "--approved-in-chat", "yes").returncode, 0)
        stage = self.stage(f"arch-{name}", remove=[f"fa-{name}"])
        write(stage / "UNIT.json", json.dumps({**json.loads((stage / "UNIT.json").read_text()), "accepted_callers": [
            {"name": f"fa-{name}", "reason": "Nothing calls it any more."}]}))
        p = self.apply_reviewed(f"arch-{name}")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.add_skill(name, body=body)  # pending again

    def test_a_call_to_the_name_being_staged_is_not_gone(self):
        # Arrange
        self.adopt_then_archive("foo", "Run /foo first.\n")

        # Act
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "again-foo", "--skill", "foo",
                      "--as", "fa-foo")

        # Assert
        self.assertIn("Run /fa-foo first.", (self.home / "staging" / "again-foo" / "fa-foo" / "SKILL.md").read_text())
        self.assertNotIn("calls_to_gone", out)

    def test_a_call_to_another_member_of_the_family_is_not_gone(self):
        # Arrange
        self.adopt_then_archive("bbb", "Called by /aaa.\n")
        self.add_skill("aaa", body="Run /bbb first.\n")

        # Act
        out = self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                      "--skill", "aaa", "--skill", "bbb")

        # Assert
        self.assertIn("Run /fa-bbb first.", (self.home / "staging" / "fam-fa-aaa" / "fa-aaa" / "SKILL.md").read_text())
        self.assertEqual([m.get("calls_to_gone") for m in out["members"]], [None, None])
