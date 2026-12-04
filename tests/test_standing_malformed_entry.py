"""Applying under a standing answer reads, besides standing.json (checked by `read_standing`), the "approval" each
committed history entry kept, the same shape a standing answer's report is made from. A malformed one stops the
command with one sentence naming the entry's file and what is wrong, before anything is written; never a
traceback."""
import json

from test_returned import WORDS, ReturnedFlow


class MalformedApprovalInHistory(ReturnedFlow):
    def refused_with(self, approval):
        # Arrange
        entry = self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen")
        self.stage_again("gen")
        path = self.home / "history" / entry / "ENTRY.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "approval": approval}))

        # Act
        err = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "again", "--standing")

        # Assert
        self.assertIn(f"{entry}/ENTRY.json", err)
        self.assertIn("approval", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertTrue((self.live / "gen").is_dir())

    def test_an_approval_that_is_not_an_object(self):
        self.refused_with("approved")

    def test_returned_skills_that_are_not_a_list(self):
        self.refused_with({"kind": "review", "returned": 5})

    def test_a_returned_skill_named_by_a_list(self):
        self.refused_with({"kind": "chat", "returned": [{"skill": ["gen"]}]})
