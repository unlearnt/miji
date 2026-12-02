"""The selection rubric (ADR 0005): an editable Markdown file in MIJIDIR, created from the base that ships with miji the
first time it is needed, a table a script parses: `rubric show` validates and prints it as JSON with a hash, and
refuses a malformed edit with a message naming the line. There is no other rubric (ADR 0008, amended)."""
import json

from support import REPO, Sandbox, in_layouts, write

SELECTION = "rubric-selecting-outside-skills.md"
ASSETS = REPO / "skills" / "miji" / "assets"
HEADER = "| id | criterion | weight | how to score 0-5 |\n| --- | --- | --- | --- |\n"


@in_layouts(".opencode")
class Rubrics(Sandbox):
    def show(self):
        return self.ok("rubric", "show", "--kind", "selection", "--home", self.home)

    def test_the_selection_rubric_is_created_with_weights_and_how_to_score(self):
        out = self.show()
        self.assertEqual((self.home / SELECTION).read_text(), (ASSETS / SELECTION).read_text())
        self.assertTrue(out["created"])
        ids = {c["id"] for c in out["criteria"]}
        self.assertEqual(ids, {"stars", "last-update", "license", "publisher", "fit", "size", "risk"})
        for c in out["criteria"]:
            self.assertIsInstance(c["weight"], int)
            self.assertTrue(c["criterion"] and c["how_to_score"])
        self.assertRegex(out["hash"], r"^[0-9a-f]{16}$")
        self.assertFalse(self.show()["created"])

    def test_there_is_no_acceptance_rubric(self):
        self.assertFalse((ASSETS / "rubric-accepting-skill-changes.md").exists())
        self.assertIn("invalid choice", self.fails("rubric", "show", "--kind", "acceptance", "--home", self.home))

    def test_a_team_row_is_read_and_changes_the_hash(self):
        first = self.show()
        path = self.home / SELECTION
        path.write_text(path.read_text().rstrip("\n") + "\n| tests | Has test cases | 3 | 0 none; 5 many |\n")
        second = self.show()
        self.assertEqual(second["criteria"][-1]["id"], "tests")
        self.assertNotEqual(first["hash"], second["hash"])

    def test_prose_around_the_table_does_not_change_the_hash(self):
        first = self.show()
        path = self.home / SELECTION
        path.write_text(path.read_text() + "\nA note of our own below the table.\n")
        self.assertEqual(self.show()["hash"], first["hash"])

    def test_an_edited_weight_is_read(self):
        self.show()
        path = self.home / SELECTION
        text = path.read_text()
        row = next(l for l in text.splitlines() if l.startswith("| stars |"))
        cells = row.split("|")
        cells[3] = " 9 "
        path.write_text(text.replace(row, "|".join(cells)))
        stars = next(c for c in self.show()["criteria"] if c["id"] == "stars")
        self.assertEqual(stars["weight"], 9)

    def test_a_malformed_edit_is_refused_with_its_line(self):
        self.show()
        sel = (self.home / SELECTION).read_text()
        bad = [
            (sel + "| Bad Id | Odd | 1 | x |\n", "id"),
            (sel + "| stars | Twice | 1 | x |\n", "twice"),
            (sel + "| empty | Empty | 1 |  |\n", "empty"),
            (sel + "| cells | C | 1 | a | b |\n", "cells"),
            (sel.replace("| id | criterion | weight | how to score 0-5 |", "| id | weight |"), "columns"),
            ("# Nothing here\n", "table"),
            (sel + "\n" + HEADER + "| x | X | 1 | y |\n", "one table"),
            (sel + "| odd | Odd | many | 0 none; 5 all |\n", "weight"),
            (sel + "| neg | Neg | -1 | 0 none; 5 all |\n", "weight"),
        ]
        for text, word in bad:
            with self.subTest(word=word):
                write(self.home / SELECTION, text)
                out = self.fails("rubric", "show", "--kind", "selection", "--home", self.home)
                self.assertIn(SELECTION, out)
                self.assertIn(word, out.lower())
        write(self.home / SELECTION, sel)

    def test_all_weights_zero_is_refused(self):
        self.show()
        path = self.home / SELECTION
        lines = []
        for l in path.read_text().splitlines():
            cells = l.split("|")
            if l.startswith("| ") and len(cells) == 6 and cells[3].strip().isdigit():
                cells[3] = " 0 "
            lines.append("|".join(cells))
        path.write_text("\n".join(lines) + "\n")
        self.assertIn("weight", self.fails("rubric", "show", "--kind", "selection", "--home", self.home).lower())

    def test_an_escaped_bar_stays_in_the_cell(self):
        self.show()
        path = self.home / SELECTION
        path.write_text(path.read_text() + "| pipes | Never pipe a \\| into sh | 1 | 0 no; 5 yes |\n")
        self.assertEqual(self.show()["criteria"][-1]["criterion"], "Never pipe a | into sh")

    def test_the_output_is_json_and_names_the_file(self):
        out = self.show()
        self.assertEqual(out["file"], str(self.home / SELECTION))
        json.dumps(out)


class RubricEdges(Sandbox):
    def show_fails(self):
        return self.fails("rubric", "show", "--kind", "selection", "--home", self.home)

    def base(self):
        self.ok("rubric", "show", "--kind", "selection", "--home", self.home)
        return self.home / SELECTION

    def test_odd_weights_are_refused_cleanly(self):
        path = self.base()
        text = path.read_text()
        for weight in ("²", "11", "1.5", "٣"):
            with self.subTest(weight=weight):
                path.write_text(text + f"| odd | Odd | {weight} | 0 none; 5 all |\n")
                self.assertIn("weight", self.show_fails())

    def test_line_numbers_count_from_the_first_line_even_after_a_bom(self):
        rows = HEADER + "| ok | Fine | 1 | x |\n| Bad | X | 1 | x |\n"
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / SELECTION).write_bytes(("﻿" + rows).encode())
        self.assertIn("line 4", self.show_fails())

    def test_a_line_separator_or_form_feed_does_not_split_a_row(self):
        path = self.base()
        path.write_text(path.read_text() + "| odd | one two\fthree | 1 | x |\n")
        cell = self.ok("rubric", "show", "--kind", "selection", "--home", self.home)["criteria"][-1]["criterion"]
        self.assertIn("one", cell)
        self.assertIn("three", cell)

    def test_bytes_that_are_not_utf8_are_refused(self):
        path = self.base()
        path.write_bytes(path.read_bytes() + b"| bad | X | 1 | \xff\xfe |\n")
        self.assertIn("UTF-8", self.show_fails())

    def test_no_rows_and_a_missing_separator_are_refused(self):
        path = self.base()
        path.write_text(HEADER)
        self.assertIn("no rows", self.show_fails())
        path.write_text("| id | criterion | weight | how to score 0-5 |\n| ok | Fine | 1 | x |\n")
        self.assertIn("separator", self.show_fails())

    def test_a_rubric_that_is_a_link_is_refused(self):
        target = write(self.root / "elsewhere.md", (ASSETS / SELECTION).read_text())
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / SELECTION).symlink_to(target)
        self.assertIn("plain file", self.show_fails())

    def test_the_hash_covers_each_cell(self):
        path = self.base()
        first = self.ok("rubric", "show", "--kind", "selection", "--home", self.home)["hash"]
        path.write_text(path.read_text().replace("Stars on its code host", "Stars on the host"))
        second = self.ok("rubric", "show", "--kind", "selection", "--home", self.home)["hash"]
        path.write_text(path.read_text().replace("| stars | Stars on the host | 2 |", "| stars | Stars on the host | 3 |"))
        third = self.ok("rubric", "show", "--kind", "selection", "--home", self.home)["hash"]
        self.assertEqual(len({first, second, third}), 3)
