"""A skill archived directly (by an archive unit, not merged or renamed away) is a name that no longer exists: a call
to it left in a pending skill, accepted on the archive's page, is listed under `calls_to_gone` when that skill is
staged."""
import json

from support import Sandbox, write

ACCEPT = [{"name": "bbb", "reason": "The person will rewrite that line later."}]


class CallToArchivedSkill(Sandbox):
    def test_a_call_to_a_directly_archived_skill_is_listed(self):
        # Arrange
        for name in ("bbb", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("aaa", body="Run /bbb first.\n")
        stage = self.stage("arch", remove=["bbb"])
        write(stage / "UNIT.json", json.dumps({**json.loads((stage / "UNIT.json").read_text()),
                                               "accepted_callers": ACCEPT}))
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

        # Act
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-aaa", "--skill", "aaa",
                      "--as", "fa-aaa")

        # Assert
        self.assertEqual([(x["name"], x["text"]) for x in out.get("calls_to_gone", [])], [("bbb", "Run /bbb first.")])

    def test_a_skill_archived_and_restored_under_its_name_is_not_listed(self):
        # Arrange
        for name in ("fa-bbb", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("aaa", body="Run /fa-bbb first.\n")
        self.stage("adopt-bbb", "fa-bbb", body="Do fa-bbb.\n", remove=["fa-bbb"])
        self.assertEqual(self.apply("adopt-bbb", "--approved-in-chat", "yes").returncode, 0)
        stage = self.stage("arch", remove=["fa-bbb"])
        write(stage / "UNIT.json", json.dumps({**json.loads((stage / "UNIT.json").read_text()), "accepted_callers": [
            {"name": "fa-bbb", "reason": "The person will rewrite that line later."}]}))
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", json.loads(p.stdout)["entry"],
                "--skill", "fa-bbb", "--id", "restore-bbb")
        p = self.apply("restore-bbb", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

        # Act
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-aaa", "--skill", "aaa",
                      "--as", "fa-aaa")

        # Assert
        self.assertNotIn("calls_to_gone", out)
