"""A name the history renamed to one this unit keeps live goes no further: `stage --inbox --skill fa-x --as fa-y`
leaves live fa-x in place, so a call to k (merged into fa-x) in the staged copy goes to fa-x, never to fa-y, the
copy's own new name. Only a name the unit removes from the live skills folder carries a history rename on
(test_stage_as_own_earlier_name)."""
import json

from support import Sandbox, skill_md, write


class HistoryRenameToAKeptName(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("x", "k", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-x", "--skill", "x", "--as", "fa-x")
        stage = self.home / "staging" / "adopt-x"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["x"]}))
        self.write_overlap(stage, {"x"})
        self.assertEqual(self.apply("adopt-x", "--approved-in-chat", "yes").returncode, 0)
        self.stage("merge-k", "fa-x", remove=["fa-x", "k"])
        p = self.apply_reviewed("merge-k")  # the history: k -> fa-x
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_an_inbox_item_staged_under_another_name_calls_the_live_skill(self):
        # Arrange
        write(self.root / "src" / "x" / "SKILL.md", skill_md("x", "Run /k first.\n"))
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / "x", "--origin", "local")

        # Act
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-y", "--inbox", "--skill", "fa-x",
                "--as", "fa-y")

        # Assert
        staged = (self.home / "staging" / "adopt-y" / "fa-y" / "SKILL.md").read_text()
        self.assertIn("Run /fa-x first.", staged)
        self.assertNotIn("/fa-y first", staged)

    def test_a_copy_made_again_after_a_later_rename_still_calls_the_live_skill(self):
        # Arrange
        self.add_skill("mmm", body="Do mmm.\n")
        write(self.root / "src" / "x" / "SKILL.md", skill_md("x", "Run /k first.\nThen run /mmm.\n"))
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / "x", "--origin", "local")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-y", "--inbox", "--skill", "fa-x",
                "--as", "fa-y")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-m", "--skill", "mmm",
                "--as", "fa-mmm")
        stage = self.home / "staging" / "adopt-m"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["mmm"]}))
        self.write_overlap(stage, {"mmm"})
        self.assertEqual(self.apply("adopt-m", "--approved-in-chat", "yes").returncode, 0)
        item = self.home / "inbox" / "fa-x" / "SKILL.md"
        item.write_text(item.read_text().replace("/mmm.", "/fa-mmm."))  # only the later unit's rename

        write(self.home / "staging" / "adopt-y" / "UNIT.json", json.dumps({"kind": "adoption", "inbox": ["fa-x"]}))

        # Act
        self.review("adopt-y-diff")  # the page is built on the copy made again

        # Assert
        staged = (self.home / "staging" / "adopt-y" / "fa-y" / "SKILL.md").read_text()
        self.assertIn("Run /fa-x first.\nThen run /fa-mmm.", staged)
