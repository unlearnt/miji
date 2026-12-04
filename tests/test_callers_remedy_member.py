"""A refusal that would tell the agent to run `callers --id <unit>` gives, for a family member, the family's remedy
instead (abandon the batch, `family stage` again): `callers --id` on a member is itself refused. For a unit staged on
its own the message still names `callers --id`."""
import json
import shutil

from support import SUMMARY, write
from test_family import FamilyFlow
from test_rename_callers import Base


def bogus_renames(stage):
    write(stage / "callers" / "renames.json", json.dumps({"ghost": "fa-ghost"}))


def drop_edit(stage, rel):
    (stage / "edits" / rel).unlink()
    shutil.rmtree(stage / "callers" / "base", ignore_errors=True)


class Member(FamilyFlow):
    def page_fails(self):
        return self.fails("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                          "--summary", *SUMMARY, "--no-open")

    def assert_family_remedy(self, err):
        self.assertNotIn("callers --id", err)
        self.assertIn("abandon --home MIJIDIR --live LIVE --id fam", err)
        self.assertIn("family stage --home MIJIDIR --live LIVE --batch fam", err)

    def test_renames_record_refusal_names_the_family_remedy(self):
        # Arrange
        self.staged_family()
        bogus_renames(self.home / "staging" / "fam-fa-plan")

        # Act
        err = self.page_fails()

        # Assert
        self.assertIn("ghost", err)
        self.assert_family_remedy(err)

    def test_call_left_refusal_names_the_family_remedy(self):
        # Arrange
        self.staged_family()
        drop_edit(self.home / "staging" / "fam-fa-code", f"{self.DOTDIR}/skills/fa-ship/SKILL.md")

        # Act
        err = self.page_fails()

        # Assert
        self.assertIn("would still call it", err)
        self.assert_family_remedy(err)


class Single(Base):
    def setUp(self):
        super().setUp()
        self.add_skill("foo", body="Do foo.\n")
        self.add_skill("other")
        self.add_skill("fa-ship", body="Ship once you run /foo and it passes.\n")
        self.stage("adopt-ship", "fa-ship", body="Ship once you run /foo and it passes.\n", remove=["fa-ship"])
        self.assertEqual(self.apply("adopt-ship", "--approved-in-chat", "yes").returncode, 0)
        self.adopt_staged("foo")

    def test_renames_record_refusal_names_callers(self):
        bogus_renames(self.home / "staging" / "adopt-foo")

        err = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-foo",
                         "--approved-in-chat", "yes")

        self.assertIn("ghost", err)
        self.assertIn("`callers --id adopt-foo`", err)

    def test_call_left_refusal_names_callers(self):
        drop_edit(self.home / "staging" / "adopt-foo", f"{self.DOTDIR}/skills/fa-ship/SKILL.md")

        err = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-foo",
                         "--approved-in-chat", "yes")

        self.assertIn("would still call it", err)
        self.assertIn("`callers --id adopt-foo`", err)


def append(path, line):
    write(path, path.read_text() + line)


class SingleMore(Base):
    """The refusals only a unit staged on its own can reach name `callers --id`. A member never reaches them: it is
    applied only on its batch page (no chat), `stage` and `callers` refuse it, its edits must be the family's renames
    alone (check_renames_only), and a live file changed after its page is refused as changed since review first."""

    def setUp(self):
        super().setUp()
        for name in ("other", "zzz"):
            self.add_skill(name)
        self.add_skill("foo", body="Do foo.\n")
        self.add_skill("bar", body="Run /foo first.\n")  # a pending caller: its edit is approved in chat
        self.adopt_staged("foo")
        self.stage_dir = self.home / "staging" / "adopt-foo"

    def hand_edit(self, skill, line):
        rel = f"{self.DOTDIR}/skills/{skill}/SKILL.md"
        write(self.stage_dir / "edits" / rel, (self.project / rel).read_text() + line)
        return self.project / rel

    def callers(self):
        return self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")

    def chat_apply_fails(self):
        return self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-foo",
                          "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")

    def test_hand_edit_not_recorded_names_callers(self):
        self.hand_edit("other", "More.\n")

        err = self.chat_apply_fails()

        self.assertIn("was not recorded when the lines were shown", err)
        self.assertIn("`callers --id adopt-foo`", err)

    def test_hand_edit_whose_file_changed_since_shown_names_callers(self):
        live = self.hand_edit("other", "More.\n")
        self.callers()
        append(live, "Changed live.\n")

        err = self.chat_apply_fails()

        self.assertIn("has changed since the edit's lines were shown", err)
        self.assertIn("`callers --id adopt-foo`", err)

    def test_hand_edit_left_unrecorded_names_callers(self):
        live = self.hand_edit("other", "More.\n")
        self.callers()
        append(live, "Changed live.\n")

        out = self.callers()

        self.assertIn("edit still holds the old file's lines", out["not_recorded"][0]["why"])
        self.assertIn("`callers --id adopt-foo`", out["not_recorded"][0]["why"])

    def test_edit_holding_more_on_a_moved_file_names_callers(self):
        rel = f"{self.DOTDIR}/skills/bar/SKILL.md"
        append(self.stage_dir / "edits" / rel, "A rewrite added by hand.\n")
        append(self.project / rel, "A line added live.\n")

        err = self.chat_apply_fails()

        self.assertIn("holds more than the rename's rewrites", err)
        self.assertIn("`callers --id adopt-foo`", err)

    def test_edit_holding_more_is_kept_by_callers_and_names_callers(self):
        rel = f"{self.DOTDIR}/skills/bar/SKILL.md"
        append(self.stage_dir / "edits" / rel, "A rewrite added by hand.\n")

        out = self.callers()

        why = out["not_restaged"][0]["why"]
        self.assertIn("holds more than the rule's rewrites of the file it was made from", why)
        self.assertIn("`callers --id adopt-foo`", why)

    def test_bringing_back_a_call_to_an_archived_name_names_callers(self):
        self.stage("arch-zzz", remove=["zzz"])
        p = self.apply_reviewed("arch-zzz")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.hand_edit("other", "Run /zzz first.\n")
        self.callers()

        err = self.chat_apply_fails()

        self.assertIn("would bring back calls", err)
        self.assertIn("`callers --id adopt-foo`", err)
