"""The history (ADR 0004): entries hold the full before and after, edits go through apply, the manifest is a
cache rebuilt from the history, the format number, the history command, and restore as a forward unit."""
import hashlib
import importlib
import json
import os
import re
import sys
import unittest
from argparse import Namespace
from unittest import mock

from support import SUMMARY, SCRIPTS, Sandbox, in_layouts, write

ENTRY_NAME = re.compile(r"^\d{8}T\d{6}Z-")


def load(module):
    sys.dont_write_bytecode = True
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return importlib.import_module(module)


def tree_hash(folder):
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        h.update(str(p.relative_to(folder)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


class Flow(Sandbox):
    """Helpers that take a unit all the way through."""

    def adopt(self, name, body="Do the thing.\n"):
        self.add_skill(name, body=body)
        self.stage(f"adopt-{name}", f"fa-{name}", body=body, remove=[name])
        p = self.apply(f"adopt-{name}", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def improve(self, skill, body):
        self.stage(f"improve-{skill}", skill, body=body, remove=[skill], kind="improvement")
        p = self.apply_reviewed(f"improve-{skill}")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def restore(self, entry, skill, side="before", unit=None):
        unit = unit or f"restore-{skill}"
        return self.ok("restore", "--home", self.home, "--live", self.live, "--entry", entry,
                       "--skill", skill, "--side", side, "--id", unit)

    def body_of(self, skill):
        return (self.live / skill / "SKILL.md").read_text()


@in_layouts(".opencode")
class EntryContents(Flow):
    def test_before_and_after_including_a_file_outside_the_skills_folder(self):
        write(self.project / "AGENTS.md", "Use foo for x.\n")
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"],
                   edits={"AGENTS.md": "Use fa-foo for x.\n", "docs/new.md": "new\n"})

        p = self.apply_reviewed("adopt-foo")

        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.only_entry()
        self.assertRegex(entry.name, ENTRY_NAME.pattern + "adopt-foo-[0-9a-f]{8}$")
        self.assertEqual((self.project / "AGENTS.md").read_text(), "Use fa-foo for x.\n")
        self.assertEqual((entry / "before" / "files" / "AGENTS.md").read_text(), "Use foo for x.\n")
        self.assertEqual((entry / "after" / "files" / "AGENTS.md").read_text(), "Use fa-foo for x.\n")
        self.assertFalse((entry / "before" / "files" / "docs" / "new.md").exists())
        self.assertEqual((entry / "after" / "files" / "docs" / "new.md").read_text(), "new\n")
        self.assertTrue((entry / "before" / "skills" / "foo" / "SKILL.md").is_file())
        self.assertTrue((entry / "after" / "skills" / "fa-foo" / "SKILL.md").is_file())
        record = self.record(entry)
        self.assertEqual(record["state"], "complete")
        self.assertEqual({e["path"] for e in record["edits"]}, {"AGENTS.md", "docs/new.md"})
        self.assertIsNone(next(e for e in record["edits"] if e["path"] == "docs/new.md")["before_sha"])
        self.assertEqual(set(record["skills_before"]), {"foo"})
        self.assertEqual(set(record["skills_after"]), {"fa-foo"})

    def test_a_completed_entry_never_changes_afterwards(self):
        first = self.adopt("foo")["entry"]
        before = tree_hash(self.home / "history" / first)

        self.scan("--record")
        self.improve("fa-foo", "Better.\n")
        self.restore(self.entries()[-1].name, "fa-foo")
        self.apply("restore-fa-foo", "--approved-in-chat", "yes")
        self.ok("history", "--home", self.home)

        self.assertEqual(tree_hash(self.home / "history" / first), before)


class Edits(Flow):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")

    def refused(self, edits, needle, chat=True):
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], edits=edits)
        p = (self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
             if chat else self.apply_reviewed("adopt-foo"))
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn(needle, p.stderr)
        self.assertTrue((self.live / "foo").is_dir())
        self.assertEqual(self.entries(), [])

    def test_through_a_linked_folder_out_of_the_project(self):
        (self.root / "outside").mkdir()
        (self.project / "notes").symlink_to(self.root / "outside")
        self.refused({"notes/x.md": "x\n"}, "symbolic link")

    def test_a_staged_edit_that_is_a_link(self):
        stage = self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        (stage / "edits").mkdir()
        (stage / "edits" / "AGENTS.md").symlink_to(self.root)
        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("symbolic link", p.stderr)

    def test_inside_home(self):
        self.refused({f"{self.DOTDIR}/miji/CATALOG.md": "x\n"}, "MIJIDIR")

    def test_through_a_link_into_a_personal_folder(self):
        (self.project / "mine").symlink_to(self.fake_home / ".claude")
        self.refused({"mine/CLAUDE.md": "x\n"}, "symbolic link")

    def test_inside_a_skill_this_unit_removes(self):
        self.refused({f"{self.DOTDIR}/skills/foo/extra.md": "x\n"}, "foo")

    def test_chat_yes_does_not_cover_edits(self):
        write(self.project / "AGENTS.md", "foo\n")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], edits={"AGENTS.md": "fa-foo\n"})

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--edits-approved-in-chat", p.stderr)
        self.assertEqual((self.project / "AGENTS.md").read_text(), "foo\n")

    def test_chat_yes_with_its_own_yes_for_the_edits(self):
        write(self.project / "AGENTS.md", "foo\n")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], edits={"AGENTS.md": "fa-foo\n"})

        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes, update AGENTS.md")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual((self.project / "AGENTS.md").read_text(), "fa-foo\n")
        self.assertEqual(self.record(self.only_entry())["approval"]["edits_quote"], "yes, update AGENTS.md")

    def test_an_edit_not_shown_on_the_page(self):
        write(self.project / "AGENTS.md", "foo\n")
        stage = self.stage("adopt-foo", "fa-foo", remove=["foo"])
        self.review("adopt-foo-diff", "--added", "s", stage / "fa-foo" / "SKILL.md",
                    "--removed", "o", self.live / "foo" / "SKILL.md", *self.unit_doc("adopt-foo"))
        self.feedback("adopt-foo-diff")
        write(stage / "edits" / "AGENTS.md", "fa-foo\n")

        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("AGENTS.md", p.stderr)


class Kinds(Flow):
    def test_kind_must_match_what_the_unit_does(self):
        self.add_skill("foo")
        self.stage("x", "fa-foo", body="Do the thing.\n", remove=["foo"], kind="archive")
        self.assertIn("archive", self.fails("apply", "--home", self.home, "--live", self.live, "--id", "x",
                                            "--approved-in-chat", "yes"))

    def test_a_merge_needs_two_sources(self):
        self.add_skill("foo")
        self.stage("x", "fa-foo", body="Do the thing.\n", remove=["foo"], kind="merge")
        self.assertIn("merge", self.apply_reviewed("x").stderr)

    def test_unknown_kind(self):
        self.add_skill("foo")
        self.stage("x", "fa-foo", remove=["foo"], kind="rollback")
        self.assertIn("kind", self.apply_reviewed("x").stderr)


class ManifestCache(Flow):
    def test_missing_manifest_is_rebuilt_from_history(self):
        self.adopt("foo")
        (self.home / "local" / "manifest.json").unlink()

        self.assertTrue(self.scan()[("live", "fa-foo")]["in_manual"])
        self.assertTrue((self.home / "local" / "manifest.json").is_file())

    def test_stale_manifest_is_rebuilt(self):
        self.adopt("foo")
        manifest = self.home / "local" / "manifest.json"
        data = json.loads(manifest.read_text())
        manifest.write_text(json.dumps({**data, "adopted": {}, "entries": []}))

        self.assertTrue(self.scan()[("live", "fa-foo")]["in_manual"])

    def test_corrupt_manifest_is_rebuilt(self):
        self.adopt("foo")
        (self.home / "local" / "manifest.json").write_text("{nope")

        self.assertTrue(self.scan()[("live", "fa-foo")]["in_manual"])

    def test_in_manual_comes_from_history_not_the_manifest(self):
        self.add_skill("fa-rogue")
        self.scan("--record")
        manifest = self.home / "local" / "manifest.json"
        data = json.loads(manifest.read_text())
        manifest.write_text(json.dumps({**data, "adopted": {"fa-rogue": "x"}}))

        self.assertFalse(self.scan()[("live", "fa-rogue")]["in_manual"])

    def test_an_incomplete_entry_does_not_count(self):
        result = self.adopt("foo")
        record = self.home / "history" / result["entry"] / "ENTRY.json"
        record.write_text(json.dumps({**json.loads(record.read_text()), "state": "started"}))

        self.assertFalse(self.scan()[("live", "fa-foo")]["in_manual"])


class Format(Sandbox):
    def scan_out(self):
        return self.tool("scan", "--home", self.home, "--live", self.live)

    def test_fresh_project_is_fine_and_gets_a_format(self):
        self.assertEqual(self.scan_out().returncode, 0)
        self.assertEqual((self.home / "FORMAT").read_text().strip(), "1")

    def test_older_data_says_to_migrate(self):
        write(self.home / "FORMAT", "0\n")
        self.assertIn("migrate --home", self.fails("scan", "--home", self.home, "--live", self.live))

    def test_newer_data_says_to_update(self):
        write(self.home / "FORMAT", "2\n")
        self.assertIn("update miji", self.fails("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                                                "--no-open").lower())

    def test_unreleased_layout_is_handled_by_hand(self):
        (self.home / "archive").mkdir(parents=True)
        self.assertIn("by hand", self.fails("scan", "--home", self.home, "--live", self.live))
        self.assertFalse((self.home / "FORMAT").exists())

    def test_migrate_with_nothing_to_do(self):
        self.ok("scan", "--home", self.home, "--live", self.live)
        self.assertIn("up to date", self.ok("migrate", "--home", self.home))


class Migrate(Sandbox):
    def test_runs_steps_in_order_after_keeping_the_old_data_in_the_history(self):
        h = load("history")
        write(self.home / "FORMAT", "1\n")
        write(self.home / "CATALOG.md", "old catalog\n")
        seen = []

        def step(home):
            kept = [p for p in (home / "history").rglob("CATALOG.md")]
            seen.append(("step", [p.read_text() for p in kept]))
            (home / "CATALOG.md").write_text("new catalog\n")

        with mock.patch.object(h, "FORMAT", 2), mock.patch.object(h, "MIGRATIONS", {1: step}), \
                mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}):
            h.cmd_migrate(Namespace(home=str(self.home)))

        self.assertEqual(seen, [("step", ["old catalog\n"])])
        self.assertEqual((self.home / "FORMAT").read_text().strip(), "2")
        self.assertEqual((self.home / "CATALOG.md").read_text(), "new catalog\n")
        entry = self.only_entry()
        self.assertEqual(self.record(entry)["kind"], "migration")


class HistoryCommand(Flow):
    def test_lists_newest_first_filters_by_skill_and_shows_one(self):
        a = self.adopt("foo")["entry"]
        b = self.adopt("bar")["entry"]

        listed = self.ok("history", "--home", self.home)["entries"]
        self.assertEqual([e["entry"] for e in listed], [b, a])

        only_foo = self.ok("history", "--home", self.home, "--skill", "fa-foo")["entries"]
        self.assertEqual([e["entry"] for e in only_foo], [a])
        self.assertEqual([e["entry"] for e in self.ok("history", "--home", self.home, "--skill", "foo")["entries"]], [a])

        shown = self.ok("history", "--home", self.home, "--entry", a)
        self.assertEqual(shown["record"]["added"], "fa-foo")
        self.assertIn("before/skills/foo/SKILL.md", shown["files"])
        self.assertIn("after/skills/fa-foo/SKILL.md", shown["files"])

    def test_unknown_entry(self):
        self.fails("history", "--home", self.home, "--entry", "nope")


@in_layouts(".opencode")
class Restore(Flow):
    def test_restores_a_replaced_skill_and_then_the_state_before_that(self):
        self.adopt("a", body="Version one.\n")
        improved = self.improve("fa-a", "Version two.\n")["entry"]

        staged = self.restore(improved, "fa-a")
        self.assertEqual(json.loads((self.home / "staging" / "restore-fa-a" / "UNIT.json").read_text())["kind"],
                         "restore")
        p = self.apply("restore-fa-a", "--approved-in-chat", "yes, bring version one back")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Version one.", self.body_of("fa-a"))
        restored = json.loads(p.stdout)["entry"]

        self.restore(restored, "fa-a", unit="restore-again")
        p = self.apply("restore-again", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Version two.", self.body_of("fa-a"))
        self.assertEqual(len(self.entries()), 4)
        self.assertTrue(staged["staged"].endswith("fa-a"))

    def test_restores_an_archived_skill(self):
        self.adopt("old")
        self.stage("archive-old", remove=["fa-old"])
        self.assertEqual(self.apply_reviewed("archive-old").returncode, 0)
        archived = self.entries()[-1].name

        self.restore(archived, "fa-old")
        p = self.apply("restore-fa-old", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(self.scan()[("live", "fa-old")]["in_manual"])

    def test_restores_a_merged_away_skill(self):
        self.adopt("a")
        self.adopt("b", body="B's own steps.\n")
        self.stage("merge-b-into-a", "fa-a", remove=["fa-a", "fa-b"])
        self.assertEqual(self.apply_reviewed("merge-b-into-a").returncode, 0)
        merged = self.entries()[-1].name

        self.restore(merged, "fa-b")
        p = self.apply("restore-fa-b", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("B's own steps.", self.body_of("fa-b"))

    def test_chat_yes_is_refused_for_anything_but_a_recorded_version(self):
        self.adopt("a", body="Version one.\n")
        improved = self.improve("fa-a", "Version two.\n")["entry"]
        self.restore(improved, "fa-a")
        staged = self.home / "staging" / "restore-fa-a" / "fa-a" / "SKILL.md"
        staged.write_text(staged.read_text() + "A small change.\n")

        p = self.apply("restore-fa-a", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--review", p.stderr)
        self.assertIn("Version two.", self.body_of("fa-a"))

    def test_a_restore_of_a_skill_the_entry_did_not_touch(self):
        entry = self.adopt("a")["entry"]
        self.fails("restore", "--home", self.home, "--live", self.live, "--entry", entry, "--skill", "fa-zzz",
                   "--side", "before", "--id", "r")


if __name__ == "__main__":
    unittest.main()
