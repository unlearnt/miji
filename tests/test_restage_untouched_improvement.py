"""An improvement staged with `stage` and not touched, of a skill that calls a name another unit renames after it was
staged: staging it again makes the copy again with the call at the name live now, never refuses it as differing from
its source. A copy changed by hand is still refused (test_stale_calls)."""
import json

from support import Sandbox, write
from test_stale_calls import Base


class RestageUntouchedImprovement(Base):
    def stage_improvement(self):
        return self.ok("stage", "--home", self.home, "--live", self.live, "--id", "imp", "--skill", "fa-ask")

    def test_an_untouched_improvement_is_made_again_after_a_rename(self):
        # Arrange
        self.add_skill("ask", body="Run /tdd first.\n")
        self.chat_adopt("ask")  # fa-ask, in the manual, calls /tdd
        self.stage_improvement()
        self.chat_adopt("tdd")  # tdd -> fa-tdd, after imp was staged

        # Act
        p = self.tool("stage", "--home", self.home, "--live", self.live, "--id", "imp", "--skill", "fa-ask")

        # Assert
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(json.loads(p.stdout)["copied"])
        self.assertIn("Run /fa-tdd first.", (self.home / "staging" / "imp" / "fa-ask" / "SKILL.md").read_text())

    def test_an_untouched_improvement_whose_source_changed_by_more_than_the_rename_is_refused(self):
        # Arrange
        self.add_skill("ask", body="Run /tdd first.\n")
        self.chat_adopt("ask")
        self.stage_improvement()
        staged = (self.home / "staging" / "imp" / "fa-ask" / "SKILL.md").read_text()
        self.chat_adopt("tdd")  # rewrites the live fa-ask's call to /fa-tdd
        live = self.live / "fa-ask" / "SKILL.md"
        write(live, live.read_text() + "A line added by hand.\n")

        # Act
        p = self.tool("stage", "--home", self.home, "--live", self.live, "--id", "imp", "--skill", "fa-ask")

        # Assert
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("is already staged and differs from", p.stderr)
        self.assertEqual((self.home / "staging" / "imp" / "fa-ask" / "SKILL.md").read_text(), staged)
