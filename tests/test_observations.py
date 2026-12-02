"""Observations: one short note that a skill did badly in real use, recorded by log_use.py --note into
MIJIDIR/local/observations.jsonl, listed by `observations`, counted by `scan`, and addressed by an improvement's
UNIT.json ("addresses"), which `apply` checks and records by id only. Nothing personal reaches the history."""
import json
import os
import stat
import subprocess
import sys
import unittest

from support import REPO, Sandbox, in_layouts, skill_md, write

NOTE = "Step 3 says to run the linter but names no command."


@in_layouts(".opencode")
class Recording(Sandbox):
    def setUp(self):
        super().setUp()
        self.logger = self.install_miji()
        self.agree_to_logging()

    def note(self, *args):
        p = self.run_script(self.logger, *args)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        return p

    def lines(self):
        path = self.home / "local" / "observations.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []

    def test_a_note_is_appended_with_time_skill_and_id(self):
        self.note("--note", NOTE, "foo")
        self.note("bar", "--note", "Another one.")

        first, second = self.lines()
        self.assertEqual(set(first), {"ts", "skill", "note", "id"})
        self.assertEqual((first["skill"], first["note"]), ("foo", NOTE))
        self.assertEqual((second["skill"], second["note"]), ("bar", "Another one."))
        self.assertNotEqual(first["id"], second["id"])
        self.assertLessEqual(len(first["id"]), 12)
        self.assertEqual((self.home / "local" / ".gitignore").read_text(), "*\n")
        self.assertFalse((self.home / "local" / "usage.jsonl").exists())

    def test_a_note_is_one_line_without_control_characters(self):
        self.note("--note", "first line\nsecond\r\nthird\tend\x07\x1b[31m red x", "foo")
        note = self.lines()[0]["note"]
        self.assertNotIn("\n", note)
        self.assertFalse(any(ord(c) < 32 or ord(c) == 127 or c == " " for c in note), note)
        self.assertTrue(note.startswith("first line second third end"), note)

    def test_a_long_note_is_cut_and_marked(self):
        self.note("--note", "x" * 5000, "foo")
        note = self.lines()[0]["note"]
        self.assertLessEqual(len(note), 200)
        self.assertTrue(note.endswith("[cut]"), note[-20:])

    def test_every_failure_is_silent_and_exits_zero(self):
        for args in (("--note", NOTE, "../x"), ("--note", NOTE, "Bad Name"), ("--note", NOTE, ""),
                     ("--note", "", "foo"), ("--note", "\n\t", "foo"), ("foo", "--note"), ("--note", NOTE),
                     ("a", "b"), ()):
            with self.subTest(args=args):
                self.note(*args)
        self.assertEqual(self.lines(), [])
        self.assertFalse((self.home / "local" / "usage.jsonl").exists())

    def stdin_note(self, text, *args):
        p = subprocess.run([sys.executable, str(self.logger), *args], input=text, cwd=self.project, env=self.env,
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))

    def test_a_dash_reads_the_note_from_standard_input_first_non_empty_line(self):
        self.stdin_note("\n  \nThe step's order is unclear.\nsecond line ignored\n", "foo", "--note", "-")
        self.stdin_note("y" * 5000 + "\n", "--note", "-", "foo")
        first, second = self.lines()
        self.assertEqual(first["note"], "The step's order is unclear.")
        self.assertLessEqual(len(second["note"]), 200)
        self.assertTrue(second["note"].endswith("[cut]"))

    def test_an_empty_standard_input_records_nothing(self):
        self.stdin_note("\n\n", "foo", "--note", "-")
        self.assertEqual(self.lines(), [])

    def test_stray_words_after_the_note_are_joined_not_lost(self):
        self.note("foo", "--note", "Step", "three", "names", "no", "command.")
        self.assertEqual(self.lines()[0]["note"], "Step three names no command.")

    def test_a_note_that_names_a_command_is_kept(self):
        self.note("--note", "Step 2 says `make` but means `make test`", "foo")
        self.assertEqual(self.lines()[0]["note"], "Step 2 says make but means make test")

    def test_a_failed_check_is_not_agreement(self):
        write(self.home / "local" / "logging.json", json.dumps({"answer": "yes", "works": False}))
        sys.path.insert(0, str(self.logger.parent))
        self.addCleanup(sys.path.remove, str(self.logger.parent))
        import log_use
        self.assertFalse(log_use.agreed(self.home))
        write(self.home / "local" / "logging.json", json.dumps({"answer": "yes", "works": True}))
        self.assertTrue(log_use.agreed(self.home))
        self.note("--note", NOTE, "foo")
        write(self.home / "local" / "logging.json", json.dumps({"answer": "yes", "works": False}))
        self.note("--note", NOTE, "foo")
        self.assertEqual(len(self.lines()), 1)

    def test_an_unwritable_folder_is_silent(self):
        if os.geteuid() == 0:
            self.skipTest("root can write anywhere")
        local = self.home / "local"
        local.chmod(stat.S_IRUSR | stat.S_IXUSR)
        self.addCleanup(local.chmod, stat.S_IRWXU)
        self.note("--note", NOTE, "foo")
        self.note("foo")
        self.assertFalse((local / "observations.jsonl").exists())

    def test_not_installed_in_a_layout_is_silent(self):
        p = self.run_script(REPO / "skills" / "miji" / "scripts" / "log_use.py", "--note", NOTE, "foo")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertFalse((self.home / "local" / "observations.jsonl").exists())


@in_layouts(".opencode")
class Reading(Sandbox):
    def setUp(self):
        super().setUp()
        self.logger = self.install_miji()
        self.agree_to_logging()

    def record(self, skill, note):
        self.run_script(self.logger, "--note", note, skill)

    def test_open_observations_are_listed_per_skill_with_counts(self):
        self.record("foo", "One.")
        self.record("foo", "Two.")
        self.record("bar", "Three.")

        out = self.ok("observations", "--home", self.home)

        self.assertEqual(out["counts"], {"open": 3, "addressed": 0, "refused": 0})
        foo = out["skills"]["foo"]
        self.assertEqual(foo["open"], 2)
        self.assertEqual([o["note"] for o in foo["observations"]], ["One.", "Two."])
        self.assertEqual(set(foo["observations"][0]), {"id", "date", "note"})
        only = self.ok("observations", "--home", self.home, "--skill", "bar")
        self.assertEqual(list(only["skills"]), ["bar"])

    def test_nothing_recorded_lists_nothing(self):
        self.assertEqual(self.ok("observations", "--home", self.home)["skills"], {})

    def test_a_bad_skill_name_is_refused(self):
        self.assertIn("--skill", self.fails("observations", "--home", self.home, "--skill", "../x"))

    def test_scan_counts_open_observations_for_manual_pending_and_own_skills(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.add_skill("bar")
        write(self.home / "inbox" / "baz" / "SKILL.md", skill_md("baz"))
        for skill in ("fa-foo", "fa-foo", "bar", "baz", "miji", "gone"):
            self.record(skill, f"A note on {skill}.")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        skills = {(s["where"], s["folder"]): s for s in out["skills"]}
        self.assertEqual(skills[("live", "fa-foo")]["observations_open"], 2)
        self.assertEqual(skills[("live", "bar")]["observations_open"], 1)
        self.assertEqual(skills[("inbox", "baz")]["observations_open"], 1)
        self.assertEqual(skills[("live", "miji")]["observations_open"], 1)
        self.assertEqual(out["counts"]["observations_open"], 5)


@in_layouts(".opencode")
class Addressing(Sandbox):
    def setUp(self):
        super().setUp()
        self.logger = self.install_miji()
        self.agree_to_logging()
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.add_skill("bar")
        self.run_script(self.logger, "--note", NOTE, "fa-foo")
        self.run_script(self.logger, "--note", "Bar is unclear.", "bar")
        listed = self.ok("observations", "--home", self.home)["skills"]
        self.foo_id = listed["fa-foo"]["observations"][0]["id"]
        self.bar_id = listed["bar"]["observations"][0]["id"]

    def improve(self, unit, addresses, reviewed=True):
        """Stage an improvement addressing these ids and apply it after both reviews; with reviewed=False, apply it
        with no page at all, for a refusal that comes before any page is looked at."""
        stage = self.stage(unit, "fa-foo", remove=["fa-foo"], kind="improvement")
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "addresses": addresses}))
        return self.apply_reviewed(unit) if reviewed else self.apply(unit, "--review", f"{unit}-diff")

    def test_an_improvement_records_the_ids_and_marks_them_addressed(self):
        p = self.improve("improve-foo", [self.foo_id])

        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        entry = self.entries()[-1]
        self.assertEqual(self.record(entry)["addresses"], [self.foo_id])
        out = self.ok("observations", "--home", self.home)
        self.assertEqual(out["counts"], {"open": 1, "addressed": 1, "refused": 0})
        self.assertNotIn("fa-foo", out["skills"])
        every = self.ok("observations", "--home", self.home, "--all")["skills"]["fa-foo"]["observations"][0]
        self.assertEqual(every["addressed_by"], entry.name)
        lines = (self.home / "local" / "observations.jsonl").read_text().splitlines()
        self.assertEqual(len(lines), 3)  # nothing is deleted; the mark is a line of its own
        for f in (p for p in (self.home / "history").rglob("*") if p.is_file()):
            self.assertNotIn("names no command", f.read_text(encoding="utf-8", errors="replace"), f)

    def test_unknown_other_skills_and_already_addressed_ids_are_refused(self):
        for addresses, needle in (([], "addresses"), (["nope"], "nope"), ([self.bar_id], "bar"),
                                  ([self.foo_id, self.foo_id], "twice"), ("x", "list")):
            with self.subTest(addresses=addresses):
                p = self.improve(f"u{len(self.entries())}", addresses, reviewed=False)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(needle, p.stdout + p.stderr)
                self.assertNotIn("Traceback", p.stderr)
                for unit in (d for d in (self.home / "staging").iterdir() if d.is_dir()):
                    __import__("shutil").rmtree(unit)
        self.assertEqual(self.improve("improve-foo", [self.foo_id]).returncode, 0)
        p = self.improve("again", [self.foo_id], reviewed=False)
        self.assertIn("already addressed", p.stdout + p.stderr)

    def test_an_archive_or_a_restore_addresses_nothing(self):
        for unit, kind, folder in (("arch", "archive", None), ("rest", "restore", "fa-foo")):
            with self.subTest(kind=kind):
                stage = self.stage(unit, folder, remove=["fa-foo"], kind=kind)
                spec = json.loads((stage / "UNIT.json").read_text())
                (stage / "UNIT.json").write_text(json.dumps({**spec, "addresses": [self.foo_id]}))
                p = self.apply(unit, "--approved-in-chat", "yes")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(f"{'an' if kind == 'archive' else 'a'} {kind} addresses no observation", p.stderr)

    def test_a_pending_skill_adopted_with_changes_may_address_its_observations(self):
        stage = self.stage("adopt-bar", "fa-bar", remove=["bar"])
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "addresses": [self.bar_id]}))
        p = self.apply_reviewed("adopt-bar")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["addresses"], [self.bar_id])

    def test_observations_follow_a_skill_adopted_under_its_new_name(self):
        self.stage("adopt-bar", "fa-bar", remove=["bar"], body="Do the thing.\n")
        self.assertEqual(self.apply("adopt-bar", "--approved-in-chat", "yes").returncode, 0)

        skills = {s["folder"]: s for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]}
        self.assertEqual(skills["fa-bar"]["observations_open"], 1)
        listed = self.ok("observations", "--home", self.home, "--skill", "fa-bar")
        self.assertEqual([o["id"] for o in listed["skills"]["fa-bar"]["observations"]], [self.bar_id])
        self.assertIn("never copies", listed["reminder"])
        empty = self.ok("observations", "--home", self.home, "--skill", "fa-nothing-here")
        self.assertEqual(empty["skills"], {})
        self.assertNotIn("reminder", empty)
        stage = self.stage("improve-bar", "fa-bar", remove=["fa-bar"], kind="improvement")
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "addresses": [self.bar_id]}))
        p = self.apply_reviewed("improve-bar")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_a_teammates_entry_with_ids_unknown_here_replays(self):
        self.assertEqual(self.improve("improve-foo", [self.foo_id]).returncode, 0)
        (self.home / "local" / "observations.jsonl").unlink()  # another machine: the ids are unknown here

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        self.assertEqual(out["history_problems"], [])
        self.assertEqual(out["counts"]["manual"], 1)
        self.assertEqual(self.ok("observations", "--home", self.home)["counts"], {"open": 0, "addressed": 0, "refused": 0})
        self.stage("improve-again", "fa-foo", remove=["fa-foo"], kind="improvement", body="Again.\n")
        self.assertEqual(self.apply_reviewed("improve-again").returncode, 0)


if __name__ == "__main__":
    unittest.main()
