"""The catalog is rendered by the code that completes an apply, after the history entry is complete: after every
applied unit and every batch. A failure to render is reported in the output and never fails or undoes the apply.
The trial's case: a skill adopted while the skills it calls were pending shows them as adopted once they are."""
import json

from support import write
from test_catalog_render import Catalog


class AfterApply(Catalog):
    def test_written_after_an_applied_unit_without_being_asked(self):
        out = self.adopt("foo", "Do foo.\n")

        self.assertIn("### fa-foo\n", self.page())
        self.assertEqual(out["catalog"]["needs_lines"], ["fa-foo"])

    def test_written_after_a_batch(self):
        self.add_skill("bbb", body="Run /ccc first.\n")
        self.add_skill("ccc", body="Then run /bbb.\n")
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "bbb", "--skill", "ccc")
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in ("fa-bbb", "fa-ccc")}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", "a", "b", "c", "--no-open")
        self.feedback("fam-diff")

        out = self.ok("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")

        self.assertEqual(out["catalog"]["needs_lines"], ["fa-bbb", "fa-ccc"])
        self.assertIn("- **Includes:** instructions only; calls fa-ccc", self.entry_of("fa-bbb"))

    def test_a_render_failure_is_reported_and_the_unit_stays_applied(self):
        write(self.home / "catalog-notes.json", "{not json")

        out = self.adopt("foo", "Do foo.\n")

        self.assertIn("catalog-notes.json", out["catalog"]["error"])
        self.assertEqual(self.record(self.only_entry())["state"], "complete")
        self.assertTrue((self.live / "fa-foo" / "SKILL.md").is_file())
        self.assertFalse((self.home / "CATALOG.md").exists())

    def test_a_hand_edit_is_gone_after_the_next_applied_unit(self):
        self.adopt("foo", "Do foo.\n")
        write(self.home / "CATALOG.md", self.page() + "A line written by hand.\n")

        self.adopt("bar", "Do bar.\n")

        self.assertNotIn("A line written by hand.", self.page())
        self.assertIn("### fa-bar\n", self.page())


class TrialCase(Catalog):
    def test_a_skill_adopted_calling_pending_skills_shows_their_adopted_names_later(self):
        self.add_skill("tdd", body="Test first.\n")
        self.add_skill("code-review", body="Review it.\n")
        self.adopt("implement", "Run /tdd first. When it passes, run /code-review.\n")
        self.assertIn("calls code-review (pending) and tdd (pending)", self.entry_of("fa-implement"))

        self.adopt("tdd")
        self.adopt("code-review")

        text = (self.live / "fa-implement" / "SKILL.md").read_text()
        self.assertIn("/fa-tdd", text)
        self.assertIn("/fa-code-review", text)
        entry = self.entry_of("fa-implement")
        self.assertIn("- **Includes:** instructions only; calls fa-code-review and fa-tdd", entry)
        self.assertNotIn("(pending)", entry)


if __name__ == "__main__":
    import unittest
    unittest.main()
