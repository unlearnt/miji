"""A single unit's agent-added rewrites are marked as the agent's: ADDED.md on its page (bound to it at apply) and kept
in its entry, on the page route and on a yes in chat, as a family member's are. In ADDED.md a line where the agent put
an old name back is listed as that, never as an old name replaced by the new one."""
import json
import shutil

from support import SUMMARY, Sandbox, write

LOOP_ME = "Run a stateful `/grilling` session. Use the grilling discipline.\n"
LOOP_EDIT = ".claude/skills/loop-me/SKILL.md"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("grilling", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("loop-me", body=LOOP_ME)

    def adopt(self, skill):
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                      "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))
        return stage

    def add_by_hand(self, stage):
        """The agent rewrites the likely line in the staged edit by hand and records it with `callers`."""
        edit = stage / "edits" / LOOP_EDIT
        text = edit.read_text() if edit.is_file() else (self.project / LOOP_EDIT).read_text()
        self.assertIn("`/grilling` session", text)
        write(edit, text.replace("`/grilling` session", "`/fa-grilling` session"))
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-grilling")
        self.assertIn("`/fa-grilling` session", edit.read_text())

    def entry_added(self):
        return (self.entries()[-1] / "unit" / "ADDED.md").read_text()


class Single(Base):
    def test_the_page_shows_them_and_the_entry_keeps_them(self):
        stage = self.adopt("grilling")
        self.add_by_hand(stage)
        p = self.apply_reviewed("adopt-grilling")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Rewrites added by the agent", self.diff_page("adopt-grilling"))
        added = self.entry_added()
        self.assertIn(f"`{LOOP_EDIT}` line", added)
        self.assertIn("`/fa-grilling` session", added)
        self.assertFalse(stage.exists())

    def test_a_page_built_before_the_rewrite_was_added_is_refused(self):
        stage = self.adopt("grilling")
        self.approve_spec("adopt-grilling")
        self.ok("review", "--home", self.home, "--id", "adopt-grilling-diff", "--title", "T", "--summary", *SUMMARY,
                "--no-open", *self.unit_doc("adopt-grilling"))
        self.add_by_hand(stage)
        self.feedback("adopt-grilling-diff")
        err = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-grilling",
                         "--review", "adopt-grilling-diff")
        self.assertIn("Not shown on review 'adopt-grilling-diff'", err)
        self.assertIn(str(stage / "ADDED.md"), err.split("Not shown on review")[1])
        self.assertTrue((self.live / "grilling").is_dir())

    def test_an_approved_page_whose_added_md_lists_other_rewrites_is_refused(self):
        # Arrange: the page shows everything as it is staged, but its ADDED.md says the agent added none. It was
        # built while a stray folder stopped `review` from planning the unit, so nothing rewrote ADDED.md.
        stage = self.adopt("grilling")
        self.add_by_hand(stage)
        write(stage / "ADDED.md", "# Rewrites added by the agent\n\nNone: every rewrite on this page was made by "
                                  "the rule.\n")
        stray = self.add_skill("fa-grilling", body="A stray.\n").parent
        self.approve_spec("adopt-grilling")
        edit = stage / "edits" / LOOP_EDIT
        self.review("adopt-grilling-diff", *self.unit_doc("adopt-grilling"), "--doc", "Added", stage / "ADDED.md",
                    "--added", "new SKILL.md", stage / "fa-grilling" / "SKILL.md",
                    "--removed", "old SKILL.md", self.live / "grilling" / "SKILL.md",
                    "--diff", LOOP_EDIT, self.project / LOOP_EDIT, edit)
        self.feedback("adopt-grilling-diff")
        shutil.rmtree(stray)

        # Act
        err = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-grilling",
                         "--review", "adopt-grilling-diff")

        # Assert
        self.assertIn("does not list the rewrites the agent added as they are now staged", err)
        self.assertTrue((self.live / "grilling").is_dir())
        self.assertNotIn("`/fa-grilling` session", (self.live / "loop-me" / "SKILL.md").read_text())

    def test_a_yes_in_chat_records_them_in_the_entry(self):
        stage = self.adopt("grilling")
        self.add_by_hand(stage)
        p = self.apply("adopt-grilling", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes, that line")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("`/fa-grilling` session", self.entry_added())
        self.assertIn("`/fa-grilling` session", (self.live / "loop-me" / "SKILL.md").read_text())

    def test_none_added_writes_none(self):
        self.adopt("grilling")
        p = self.apply("adopt-grilling", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.entries()[-1] / "unit" / "ADDED.md").exists())


class Family(Base):
    def test_an_old_name_put_back_is_listed_as_that(self):
        self.add_skill("ask", body="Ask, then run /bbb. See the fa-bbb notes.\n")
        self.add_skill("bbb", body="Called by /ask.\n")
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "ask", "--skill", "bbb")
        md = self.home / "staging" / "fam-fa-ask" / "fa-ask" / "SKILL.md"
        md.write_text(md.read_text().replace("See the fa-bbb notes.", "See the bbb notes."))
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", *SUMMARY, "--no-open")
        added = (self.home / "staging" / "fam" / "ADDED.md").read_text()
        self.assertNotIn("replaced the old name with the new one", added)
        self.assertIn("Old names put back", added)
        self.assertIn("See the bbb notes.", added.split("Old names put back")[1])


if __name__ == "__main__":
    import unittest
    unittest.main()
