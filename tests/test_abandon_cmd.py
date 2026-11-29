"""`organizer.py abandon --id <unit>`: a unit the person gave up is taken away by the script, not by a shell. It removes
the unit's staging folder, the loop's work folder, its review folders (<id>, <id>-spec, <id>-diff) and its records of
test and verifier runs (local/runs/<id>, which would otherwise make a new unit of the same id look cut), and nothing
else: never the history, the catalog, the inbox or LIVE. It refuses an applied (or half-applied) unit, an id that is
not a plain unit name, and anything reached through a link, and says what it removed."""
import json
import stat
import sys

from support import REPO, SCRIPTS, Sandbox, skill_md, write

sys.path.insert(0, str(SCRIPTS))
import confined  # noqa: E402
from test_history import Flow  # noqa: E402


class Abandon(Flow):
    def make_unit(self, unit="improve-notes"):
        stage = write(self.home / "staging" / unit / "UNIT.json", json.dumps({"kind": "improvement", "remove": []}))
        write(self.home / "local" / "loop" / unit / "work" / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        write(self.home / "local" / "runs" / unit / "verify_chain.json", "{}")
        for rid in (unit, f"{unit}-spec", f"{unit}-diff"):
            write(self.home / "reviews" / rid / "r1.json", "{}")
        return stage.parent

    WORDS = "Yes, drop that change."

    def abandon(self, unit="improve-notes", words=WORDS):
        return self.tool("abandon", "--home", self.home, "--live", self.live, "--id", unit,
                         *(("--approved-in-chat", words) if words is not None else ()))

    def keep(self):
        """What abandon must never touch: other units, LIVE, the inbox, the catalog, the history."""
        write(self.live / "fa-keep" / "SKILL.md", skill_md("fa-keep"))
        write(self.home / "inbox" / "fa-x" / "SKILL.md", skill_md("fa-x"))
        write(self.home / "CATALOG.md", "# Catalog\n")
        write(self.home / "staging" / "other" / "UNIT.json", "{}")
        write(self.home / "reviews" / "other-spec" / "r1.json", "{}")
        write(self.home / "reviews" / "improve-notes-extra" / "r1.json", "{}")
        return [self.live / "fa-keep", self.home / "inbox" / "fa-x", self.home / "CATALOG.md",
                self.home / "staging" / "other", self.home / "reviews" / "other-spec",
                self.home / "reviews" / "improve-notes-extra"]

    def test_the_units_folders_go_and_nothing_else(self):
        stage, kept = self.make_unit(), self.keep()
        p = self.abandon()
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(len(out["removed"]), 6)
        for gone in (stage, self.home / "local" / "loop" / "improve-notes", self.home / "local" / "runs" / "improve-notes",
                     *(self.home / "reviews" / r for r in ("improve-notes", "improve-notes-spec", "improve-notes-diff"))):
            self.assertFalse(gone.exists(), gone)
        for path in kept:
            self.assertTrue(path.exists(), path)

    def test_the_persons_words_are_needed_and_kept(self):
        self.make_unit()
        for words in (None, "  "):
            p = self.abandon(words=words)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("approved-in-chat", p.stderr)
        self.assertTrue((self.home / "staging" / "improve-notes").exists())
        self.assertEqual(self.abandon().returncode, 0)
        kept = [json.loads(l) for l in (self.home / "local" / "verify_kept.jsonl").read_text().splitlines()]
        self.assertEqual((kept[0]["unit"], kept[0]["approved_in_chat"]), ("improve-notes", self.WORDS))
        self.assertEqual((self.home / "local" / "runs" / "verify_kept.jsonl").read_text(),
                         (self.home / "local" / "verify_kept.jsonl").read_text())

    def test_removing_one_copy_of_the_kept_record_is_noticed(self):
        self.make_unit()
        self.assertEqual(self.abandon().returncode, 0)
        (self.home / "local" / "verify_kept.jsonl").unlink()
        self.make_unit("improve-other")
        p = self.abandon("improve-other")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("was cut", p.stderr)
        self.assertTrue((self.home / "staging" / "improve-other").exists())

    def test_an_applied_unit_in_another_letter_case_is_refused(self):
        self.adopt("notes")
        self.make_unit("Adopt-Notes")
        p = self.abandon("Adopt-Notes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("applied", p.stderr)

    def test_a_unit_with_nothing_left_says_so(self):
        p = self.abandon("nothing-here")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["removed"], [])

    def test_an_applied_unit_is_refused(self):
        self.adopt("notes")  # applied as adopt-notes
        self.make_unit("adopt-notes")
        p = self.abandon("adopt-notes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("applied", p.stderr)
        self.assertTrue((self.home / "staging" / "adopt-notes").exists())

    def test_a_half_applied_unit_is_refused(self):
        self.adopt("notes")
        entry = next((self.home / "history").iterdir())
        record = json.loads((entry / "ENTRY.json").read_text())
        (entry / "ENTRY.json").write_text(json.dumps({**record, "state": "started", "id": "improve-notes"}))
        self.make_unit()
        p = self.abandon()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("applied", p.stderr)

    def test_an_unreadable_history_entry_is_refused(self):
        write(self.home / "history" / "20261128T000000Z-x-1" / "ENTRY.json", "{")
        self.make_unit()
        p = self.abandon()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("cannot be read", p.stderr)

    def test_ids_that_are_not_a_plain_unit_name_are_refused(self):
        self.make_unit()
        for bad in ("../staging", ".hidden", "a/b", "x-spec", "x-diff", ""):
            with self.subTest(bad=bad):
                p = self.abandon(bad)
                self.assertNotEqual(p.returncode, 0)
        self.assertTrue((self.home / "staging" / "improve-notes").exists())

    def test_a_folder_that_is_a_link_is_never_followed_or_removed(self):
        outside = write(self.root / "outside" / "precious.md", "keep\n").parent
        (self.home / "staging").mkdir(parents=True, exist_ok=True)
        (self.home / "staging" / "improve-notes").symlink_to(outside)
        p = self.abandon()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
        self.assertTrue((outside / "precious.md").exists())
        self.assertTrue((self.home / "staging" / "improve-notes").is_symlink())

    def test_a_link_inside_a_units_folder_is_removed_not_followed(self):
        outside = write(self.root / "outside" / "precious.md", "keep\n").parent
        stage = self.make_unit()
        (stage / "peek").symlink_to(outside)
        p = self.abandon()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((outside / "precious.md").exists())

    def test_a_mijidir_reached_through_a_link_is_refused(self):
        self.make_unit()
        (self.home / "local" / "loop").rename(self.root / "elsewhere-loop")
        (self.home / "local" / "loop").symlink_to(self.root / "elsewhere-loop")
        p = self.abandon()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
        self.assertTrue((self.root / "elsewhere-loop" / "improve-notes").exists())

    def test_a_mijidir_that_is_a_link_is_refused(self):
        self.make_unit()
        self.home.rename(self.root / "real-miji")
        self.home.symlink_to(self.root / "real-miji")
        p = self.abandon()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
        self.assertTrue((self.root / "real-miji" / "staging" / "improve-notes").exists())

    def test_in_a_confined_run_a_mijidir_outside_is_refused(self):
        self.install_miji(self.live)
        launcher = write(self.root / "browser", "#!/bin/sh\n")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
        confined.write(self.live, [self.project], [REPO], launcher)
        mine = self.live / "miji" / "scripts" / "organizer.py"
        self.make_unit()
        p = self.run_script(mine, "abandon", "--home", self.home, "--live", self.live, "--id", "improve-notes",
                            "--approved-in-chat", self.WORDS)
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_script(mine, "abandon", "--home", self.root / "x" / ".claude" / "miji",
                            "--live", self.root / "x" / ".claude" / "skills", "--id", "improve-notes",
                            "--approved-in-chat", self.WORDS)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("confined", p.stderr)

    def test_a_unit_abandoned_can_start_again_under_the_same_id(self):
        self.make_unit()
        self.assertEqual(self.abandon().returncode, 0)
        import verify_runs as vr
        self.assertIsNone(vr.chain_problem(self.home / "staging" / "improve-notes"))
        out = self.ok("reviews", "--home", self.home, "--no-open")
        index = (self.home / "reviews" / "index.html").read_text()
        self.assertNotIn("improve-notes", index)
        self.assertTrue(out)


if __name__ == "__main__":
    import unittest
    unittest.main()
