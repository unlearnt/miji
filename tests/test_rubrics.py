"""The two rubrics (ADR 0005): editable Markdown files in MIJIDIR, created from the base that ships with miji the
first time they are needed, each a table a script parses: `rubric show` validates and prints one as JSON with a
hash, and refuses a malformed edit with a message naming the line."""
import json

from support import REPO, Sandbox, in_layouts, write

ACCEPTANCE = "rubric-accepting-skill-changes.md"
SELECTION = "rubric-selecting-outside-skills.md"
ASSETS = REPO / "skills" / "miji" / "assets"


@in_layouts(".opencode")
class Rubrics(Sandbox):
    def show(self, kind):
        return self.ok("rubric", "show", "--kind", kind, "--home", self.home)

    def test_the_acceptance_rubric_is_created_from_the_base_the_first_time(self):
        out = self.show("acceptance")
        path = self.home / ACCEPTANCE
        self.assertEqual(path.read_text(), (ASSETS / ACCEPTANCE).read_text())
        self.assertTrue(out["created"])
        self.assertEqual(out["kind"], "acceptance")
        ids = [r["id"] for r in out["lines"]]
        self.assertEqual(len(ids), 5)
        kinds = {r["kind"] for r in out["lines"]}
        self.assertEqual(kinds, {"special-case", "too-specific", "dropped-behaviour", "grew-without-reason", "shape"})
        self.assertRegex(out["hash"], r"^[0-9a-f]{16}$")
        self.assertFalse(self.show("acceptance")["created"])

    def test_the_selection_rubric_is_created_with_weights_and_how_to_score(self):
        out = self.show("selection")
        self.assertTrue((self.home / SELECTION).is_file())
        ids = {c["id"] for c in out["criteria"]}
        self.assertEqual(ids, {"stars", "last-update", "license", "publisher", "fit", "size", "risk"})
        for c in out["criteria"]:
            self.assertIsInstance(c["weight"], int)
            self.assertTrue(c["criterion"] and c["how_to_score"])

    def test_a_team_line_is_read_and_changes_the_hash(self):
        first = self.show("acceptance")
        path = self.home / ACCEPTANCE
        path.write_text(path.read_text().rstrip("\n") +
                        "\n| no-network | team-rule | No skill in this project ever calls the network. |\n")
        second = self.show("acceptance")
        self.assertEqual(second["lines"][-1], {"id": "no-network", "kind": "team-rule",
                                               "line": "No skill in this project ever calls the network."})
        self.assertNotEqual(first["hash"], second["hash"])

    def test_prose_around_the_table_does_not_change_the_hash(self):
        first = self.show("acceptance")
        path = self.home / ACCEPTANCE
        path.write_text(path.read_text() + "\nA note of our own below the table.\n")
        self.assertEqual(self.show("acceptance")["hash"], first["hash"])

    def test_an_edited_weight_is_read(self):
        self.show("selection")
        path = self.home / SELECTION
        text = path.read_text()
        row = next(l for l in text.splitlines() if l.startswith("| stars |"))
        cells = row.split("|")
        cells[3] = " 9 "
        path.write_text(text.replace(row, "|".join(cells)))
        stars = next(c for c in self.show("selection")["criteria"] if c["id"] == "stars")
        self.assertEqual(stars["weight"], 9)

    def test_a_malformed_edit_is_refused_with_its_line(self):
        self.show("acceptance")
        self.show("selection")
        acc, sel = (self.home / ACCEPTANCE).read_text(), (self.home / SELECTION).read_text()
        bad = [
            (ACCEPTANCE, acc + "| Bad Id | shape | x |\n", "id"),
            (ACCEPTANCE, acc + "| principle | shape | twice |\n", "twice"),
            (ACCEPTANCE, acc + "| extra | not-a-kind | x |\n", "kind"),
            (ACCEPTANCE, acc + "| empty | shape |  |\n", "empty"),
            (ACCEPTANCE, acc + "| cells | shape | a | b |\n", "cells"),
            (ACCEPTANCE, acc.replace("| id | kind | line |", "| id | line |"), "columns"),
            (ACCEPTANCE, "# Nothing here\n", "table"),
            (ACCEPTANCE, acc + "\n| id | kind | line |\n| --- | --- | --- |\n| x | shape | y |\n", "one table"),
            (SELECTION, sel + "| odd | Odd | many | 0 none; 5 all |\n", "weight"),
            (SELECTION, sel + "| neg | Neg | -1 | 0 none; 5 all |\n", "weight"),
        ]
        for name, text, word in bad:
            with self.subTest(name=name, word=word):
                write(self.home / name, text)
                kind = "acceptance" if name == ACCEPTANCE else "selection"
                out = self.fails("rubric", "show", "--kind", kind, "--home", self.home)
                self.assertIn(name, out)
                self.assertIn(word, out.lower())
        write(self.home / ACCEPTANCE, acc)
        write(self.home / SELECTION, sel)

    def test_all_weights_zero_is_refused(self):
        self.show("selection")
        path = self.home / SELECTION
        lines = []
        for l in path.read_text().splitlines():
            cells = l.split("|")
            if l.startswith("| ") and len(cells) == 6 and cells[3].strip().isdigit():
                cells[3] = " 0 "
            lines.append("|".join(cells))
        path.write_text("\n".join(lines) + "\n")
        self.assertIn("weight", self.fails("rubric", "show", "--kind", "selection", "--home", self.home).lower())

    def test_an_escaped_bar_stays_in_the_line(self):
        self.show("acceptance")
        path = self.home / ACCEPTANCE
        path.write_text(path.read_text() + "| pipes | team-rule | Never pipe a \\| into sh. |\n")
        self.assertEqual(self.show("acceptance")["lines"][-1]["line"], "Never pipe a | into sh.")

    def test_the_output_is_json_and_names_the_file(self):
        out = self.show("acceptance")
        self.assertEqual(out["file"], str(self.home / ACCEPTANCE))
        json.dumps(out)


class RubricEdges(Sandbox):
    def show_fails(self, kind="acceptance"):
        return self.fails("rubric", "show", "--kind", kind, "--home", self.home)

    def base(self, kind="acceptance"):
        self.ok("rubric", "show", "--kind", kind, "--home", self.home)
        return self.home / (ACCEPTANCE if kind == "acceptance" else SELECTION)

    def test_odd_weights_are_refused_cleanly(self):
        path = self.base("selection")
        text = path.read_text()
        for weight in ("²", "11", "1.5", "٣"):
            with self.subTest(weight=weight):
                path.write_text(text + f"| odd | Odd | {weight} | 0 none; 5 all |\n")
                self.assertIn("weight", self.show_fails("selection"))

    def test_line_numbers_count_from_the_first_line_even_after_a_bom(self):
        rows = "| id | kind | line |\n| --- | --- | --- |\n| ok | shape | fine |\n| Bad | shape | x |\n"
        (self.home).mkdir(parents=True, exist_ok=True)
        (self.home / ACCEPTANCE).write_bytes(("﻿" + rows).encode())
        self.assertIn("line 4", self.show_fails())

    def test_a_line_separator_or_form_feed_does_not_split_a_row(self):
        path = self.base()
        path.write_text(path.read_text() + "| odd | team-rule | one two\fthree |\n")
        line = self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)["lines"][-1]["line"]
        self.assertNotIn(" ", line)
        self.assertIn("one", line)
        self.assertIn("three", line)

    def test_bytes_that_are_not_utf8_are_refused(self):
        path = self.base()
        path.write_bytes(path.read_bytes() + b"| bad | shape | \xff\xfe |\n")
        self.assertIn("UTF-8", self.show_fails())

    def test_no_rows_and_a_missing_separator_are_refused(self):
        path = self.base()
        path.write_text("| id | kind | line |\n| --- | --- | --- |\n")
        self.assertIn("no rows", self.show_fails())
        path.write_text("| id | kind | line |\n| ok | shape | fine |\n")
        self.assertIn("separator", self.show_fails())

    def test_a_rubric_that_is_a_link_is_refused(self):
        target = write(self.root / "elsewhere.md", (ASSETS / ACCEPTANCE).read_text())
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / ACCEPTANCE).symlink_to(target)
        self.assertIn("plain file", self.show_fails())

    def test_the_hash_covers_each_line_text_and_kind(self):
        path = self.base()
        first = self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)["hash"]
        path.write_text(path.read_text().replace("rather than adding a special case", "rather than a special case"))
        second = self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)["hash"]
        path.write_text(path.read_text().replace("| principle | special-case |", "| principle | team-rule |"))
        third = self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)["hash"]
        self.assertEqual(len({first, second, third}), 3)
