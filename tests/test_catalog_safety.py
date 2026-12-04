"""The catalog page is written in place of whatever stands at MIJIDIR/CATALOG.md, never through a link to somewhere
else; and a name taken from the file system is shown on one line, so it cannot add a heading, a line or a column.
The page does not depend on what is installed on this machine; a page that cannot be written leaves no temporary
file and says what to do; the notes are never read through a link."""
import json
import os
import sys
import unittest

from support import SCRIPTS, write
from test_catalog_render import Catalog

sys.path.insert(0, str(SCRIPTS))
import catalog_page as cp  # noqa: E402

OUTSIDE_TEXT = b"A file outside the project.\n"
HEADINGS = ["# Skills catalog", "## Not described yet", "## Pending", "## miji's own tools"]


class NotThroughALink(Catalog):
    def setUp(self):
        super().setUp()
        self.outside = write(self.root / "outside.md", OUTSIDE_TEXT.decode())
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "CATALOG.md").symlink_to(self.outside)

    def assert_written_in_place(self):
        self.assertEqual(self.outside.read_bytes(), OUTSIDE_TEXT)
        page = self.home / "CATALOG.md"
        self.assertFalse(page.is_symlink())
        self.assertTrue(page.is_file())
        self.assertIn("# Skills catalog", page.read_text(encoding="utf-8"))

    def test_the_catalog_command_replaces_the_link(self):
        self.render()
        self.assert_written_in_place()

    def test_a_note_replaces_the_link(self):
        self.note("--groups", "Build")
        self.assert_written_in_place()

    def test_an_applied_unit_replaces_the_link(self):
        self.adopt("foo", "Do foo.\n")
        self.assert_written_in_place()


class OneLineNames(Catalog):
    def lines_of(self, page):
        return page.split("\n")

    def assert_headings_unchanged(self, page):
        self.assertEqual([x for x in self.lines_of(page) if x.startswith("#") and not x.startswith("###")],
                         HEADINGS)

    def test_a_pending_folder_name_with_line_breaks_stays_on_its_line(self):
        self.adopt("foo", "Do foo.\n")
        self.add_skill("evil\n## Injected heading\n- x", name="evil")  # added after, so no overlap names it
        self.render()
        page = self.page()
        self.assertFalse([x for x in self.lines_of(page) if x.startswith(("## Injected", "- x"))])
        self.assert_headings_unchanged(page)

    def test_a_folder_name_in_another_skills_folder_stays_on_its_line(self):
        other = self.project / ".agents" / "skills" / "evil\n## Injected heading\n- x"
        write(other / "SKILL.md", "---\ndescription: No name, so the folder name is shown.\n---\n\nDo it.\n")
        self.adopt("foo", "Do foo.\n")
        page = self.page()
        self.assertFalse([x for x in self.lines_of(page) if x.startswith(("## Injected", "- x"))])
        self.assertEqual([x for x in self.lines_of(page) if x.startswith("#") and not x.startswith("###")],
                         [*HEADINGS[:-1], "## Not managed here", HEADINGS[-1]])

    def test_a_file_name_with_a_line_break_stays_on_the_includes_line(self):
        write(self.live / "foo" / "references" / "a\n# big.md", "Big.\n")
        self.adopt("foo", "Do foo.\n")
        page = self.page()
        self.assertFalse([x for x in self.lines_of(page) if x.startswith("# big")])
        self.assert_headings_unchanged(page)

    def test_a_skill_name_with_a_bar_adds_no_column_to_the_flow_table(self):
        stage = {"name": "Build", "does": "Write it", "skills": ["fa-a|b", "fa-c"], "keep_two": None}
        flow = {"stages": [stage], "support": ["x\n## y"]}
        table = cp.flow_section(flow)[0]
        row = next(x for x in table.split("\n") if x.startswith("| Build"))
        self.assertEqual(row.replace("\\|", "").count("|"), 4)
        self.assertFalse([x for x in table.split("\n") if x.startswith("## y")])

    def test_no_bar_in_a_cell_is_left_able_to_end_it(self):
        for name in ("a\\|b", "a|b", "a\\\\b"):
            text = cp.cell(name)
            ends = [i for i, ch in enumerate(text)
                    if ch == "|" and (len(text[:i]) - len(text[:i].rstrip("\\"))) % 2 == 0]
            self.assertEqual(ends, [], f"{name!r} -> {text!r}")


class NoCommentOpener(Catalog):
    """Free text shown on the page (an origin given as text, a license line, a risk note, the flow's text, and every
    note) has its `<` escaped, so an unclosed
    `<!--` in it cannot hide the rest of the rendered page."""
    OPENER = "<!-- x"

    def test_an_origin_given_as_text_opens_no_comment(self):
        # Arrange
        from test_origins import OriginsFlow
        self.add_skill("baz", root=self.home / "inbox", body="Do baz.\n")
        write(self.home / "inbox" / "baz.origin.json", json.dumps({"origin": self.OPENER, "is_local": False}))
        OriginsFlow.adopt_item(self, "baz")

        # Act
        self.render()

        # Assert
        self.assertNotIn("<!--", self.page())
        self.assertIn("installed from &lt;!-- x", self.page())

    def test_notes_open_no_comment(self):
        # Arrange
        self.adopt("foo", "Do foo.\n")
        self.adopt("bar", "Do bar.\n")
        self.add_skill("linked", body="Do linked.\n")

        # Act
        self.note("--skill", "fa-foo", "--for", self.OPENER, "--say", self.OPENER, "--group", self.OPENER)
        self.note("--overlap", "fa-foo", "fa-bar", "--reason", self.OPENER)
        self.note("--not-adopted", "linked", "--reason", self.OPENER)
        self.note("--pending", "zzz", "--checked", self.OPENER)

        # Assert
        page = self.page()
        self.assertNotIn("<!--", page)
        self.assertIn("## &lt;!-- x\n### fa-foo\n- **For:** &lt;!-- x\n- **Use it by saying:** &lt;!-- x\n", page)

    def test_a_license_line_opens_no_comment(self):
        # Arrange: an inbox item taken from a source whose license file starts with an opener
        from test_origins import OriginsFlow
        self.add_skill("baz", root=self.home / "inbox", body="Do baz.\n")
        origin = {"origin": "source", "source": "demo", "address": "https://example.com/demo.git",
                  "path": "skills/baz", "commit": "a" * 40, "license": "LICENSE", "license_line": self.OPENER,
                  "is_local": False}
        write(self.home / "inbox" / "baz.origin.json", json.dumps(origin))
        OriginsFlow.adopt_item(self, "baz")

        # Act
        self.render()

        # Assert
        self.assertNotIn("<!--", self.page())
        self.assertIn("first line of the license file: &lt;!-- x", self.page())

    def test_a_risk_note_opens_no_comment(self):
        # Arrange / Act
        self.adopt("foo", "Do foo.\n", "--risk", self.OPENER, "--risk-acknowledged", "fine")
        self.render()

        # Assert
        self.assertNotIn("<!--", self.page())
        self.assertIn("- **Note:** &lt;!-- x", self.entry_of("fa-foo"))

    def test_the_flow_text_opens_no_comment(self):
        # Arrange: every text of the flow table holds an opener
        stage = {"name": self.OPENER, "does": self.OPENER, "skills": ["fa-foo"],
                 "keep_two": {"reason": self.OPENER, "skills": ["fa-foo", "fa-bar"]}}
        flow = {"stages": [stage], "support": [self.OPENER]}

        # Act
        table = cp.flow_section(flow)[0]

        # Assert
        self.assertNotIn("<!--", table)
        self.assertIn('| &lt;!-- x | &lt;!-- x | fa-foo (kept together: "&lt;!-- x") |', table)
        self.assertIn("Support: &lt;!-- x", table)


class SameOnEveryMachine(Catalog):
    def with_path(self, path):
        self.env = {**self.env, "PATH": path}

    def test_an_installed_program_named_in_a_code_span_does_not_change_the_page(self):
        # Arrange: a word in a code span that counts only where a program of that name is installed
        self.adopt("foo", "First run `zzprog the thing` here.\n")
        bare = self.env.get("PATH", os.defpath)
        bin_dir = write(self.root / "bin" / "zzprog", "#!/bin/sh\n").parent
        (bin_dir / "zzprog").chmod(0o755)

        # Act
        pages, data = [], []
        for path in (bare, f"{bin_dir}{os.pathsep}{bare}"):
            self.with_path(path)
            self.render()
            pages.append((self.home / "CATALOG.md").read_bytes())
            data.append(self.ok("catalog-data", "--home", self.home, "--live", self.live)["requires"])

        # Assert: the page is the same bytes; catalog-data still reports what this machine has
        self.assertEqual(pages[0], pages[1])
        self.assertNotIn(b"zzprog", pages[0])
        self.assertNotIn("zzprog", data[0])
        self.assertEqual(data[1]["zzprog"], {"skills": ["fa-foo"], "installed": True})


class PageCannotBeWritten(Catalog):
    def setUp(self):
        super().setUp()
        (self.home / "CATALOG.md").mkdir(parents=True)

    def assert_no_temporary_file(self):
        self.assertEqual(sorted(p.name for p in self.home.glob("*.tmp")), [])
        self.assertEqual(sorted(p.name for p in self.home.glob(".*.tmp")), [])

    def assert_says_what_to_do(self, text):
        self.assertNotIn("Traceback", text)
        self.assertIn(str(self.home / "CATALOG.md"), text)
        self.assertEqual(text.count("run `catalog`"), 1, text)

    def test_the_catalog_command_stops_with_one_sentence(self):
        out = self.fails("catalog", "--home", self.home, "--live", self.live)
        self.assert_says_what_to_do(out)
        self.assert_no_temporary_file()

    def test_a_note_is_kept_and_the_failure_reported(self):
        out = self.note("--groups", "Build")
        self.assert_says_what_to_do(out["error"])
        self.assertEqual(json.loads((self.home / "catalog-notes.json").read_text())["groups"], ["Build"])
        self.assert_no_temporary_file()

    def test_an_applied_unit_succeeds_and_reports_it(self):
        out = self.adopt("foo", "Do foo.\n")
        self.assert_says_what_to_do(out["catalog"]["error"])
        self.assertEqual(self.record(self.only_entry())["state"], "complete")
        self.assert_no_temporary_file()


@unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root writes into a read-only folder")
class MijidirCannotBeWritten(Catalog):
    def test_the_catalog_command_stops_with_one_sentence(self):
        # Arrange: a MIJIDIR in use, then made read-only
        self.adopt("foo", "Do foo.\n")
        before = sorted(p.name for p in self.home.iterdir())
        self.home.chmod(0o555)
        self.addCleanup(self.home.chmod, 0o755)

        # Act
        out = self.fails("catalog", "--home", self.home, "--live", self.live)

        # Assert
        self.assertIn(str(self.home / "CATALOG.md"), out)
        self.assertEqual(out.count("run `catalog`"), 1, out)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), before)


class NotesNotReadThroughALink(Catalog):
    SECRET = "Text from a notes file outside the project"

    def link_notes(self):
        notes = {"format": 1, "skills": {"fa-foo": {"for": self.SECRET, "say": "x", "group": "G", "entry": "e"}},
                 "groups": [self.SECRET]}
        outside = write(self.root / "outside-notes.json", json.dumps(notes))
        (self.home / "catalog-notes.json").symlink_to(outside)

    def assert_not_on_page(self):
        page = self.home / "CATALOG.md"
        self.assertFalse(page.exists() and self.SECRET in page.read_text(encoding="utf-8"))

    def test_the_catalog_command_stops(self):
        self.adopt("foo", "Do foo.\n")
        self.link_notes()
        out = self.fails("catalog", "--home", self.home, "--live", self.live)
        self.assertIn("catalog-notes.json", out)
        self.assertIn("link", out)
        self.assert_not_on_page()

    def test_a_note_stops(self):
        self.adopt("foo", "Do foo.\n")
        self.link_notes()
        out = self.note_fails("--groups", "Build")
        self.assertIn("catalog-notes.json", out)
        self.assertIn("link", out)
        self.assert_not_on_page()

    def test_an_applied_unit_succeeds_and_reports_it(self):
        self.home.mkdir(parents=True)
        self.link_notes()
        out = self.adopt("foo", "Do foo.\n")
        self.assertIn("catalog-notes.json", out["catalog"]["error"])
        self.assertIn("link", out["catalog"]["error"])
        self.assertEqual(self.record(self.only_entry())["state"], "complete")
        self.assert_not_on_page()


class WhatToRunAgain(unittest.TestCase):
    """A file in MIJIDIR that cannot be saved names the command that writes it again: `catalog` for the page, the
    same `catalog-note` for the notes."""
    def message(self, name, fail):
        import tempfile
        from pathlib import Path
        from unittest import mock
        import catalog_notes as cn
        with tempfile.TemporaryDirectory() as d, mock.patch.object(*fail, side_effect=OSError(13, "denied")):
            with self.assertRaises(SystemExit) as stopped:
                cn.replace_file(Path(d), name, "text\n")
        return str(stopped.exception.code)

    def test_each_file_names_its_own_command(self):
        import catalog_notes as cn
        for fail in ((cn.tempfile, "mkstemp"), (cn.os, "replace")):
            with self.subTest(fail[1]):
                page, notes = self.message(cp.CATALOG_FILE, fail), self.message(cn.NOTES_FILE, fail)
                self.assertIn("run `catalog` to write it", page)
                self.assertNotIn("run `catalog`", notes)
                self.assertIn("run the same `catalog-note` command again", notes)
