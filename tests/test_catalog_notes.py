"""The words only a person-facing writer can supply, kept in MIJIDIR/catalog-notes.json and set with `catalog-note`:
per skill its For line, its Use-it-by-saying line and its group (with the history entry it was written against); the
order of groups; the reason in Overlaps to watch; the reason for an archived or not-adopted skill; the check note of a
pending skill. Input is checked, and the catalog is rendered afterwards."""
import json
import re

from support import write
from test_catalog_render import DATE, Catalog


class Notes(Catalog):
    def notes(self):
        return json.loads((self.home / "catalog-notes.json").read_text(encoding="utf-8"))

    def test_a_note_sets_the_lines_and_group_and_records_its_entry(self):
        out = self.adopt("foo", "Do foo.\n")

        shown = self.note("--skill", "fa-foo", "--for", "does foo for you", "--say", '"do foo", "/fa-foo"',
                          "--group", "Everyday")

        self.assertEqual(shown["needs_lines"], [])
        self.assertEqual(self.notes()["skills"]["fa-foo"], {"for": "does foo for you", "say": '"do foo", "/fa-foo"',
                                                            "group": "Everyday", "entry": out["entry"]})
        self.assertIn("## Everyday\n### fa-foo\n- **For:** does foo for you\n- **Use it by saying:** \"do foo\", "
                      "\"/fa-foo\"\n", self.page())

    def test_groups_follow_the_order_given_then_the_rest(self):
        for name, group in (("aaa", "Writing"), ("bbb", "Building"), ("ccc", "Odd")):
            self.adopt(name, f"Do {name}.\n")
            self.note("--skill", f"fa-{name}", "--for", "x y", "--say", '"x"', "--group", group)
        self.adopt("ddd", "Do ddd.\n")

        self.note("--groups", "Building", "Writing")

        heads = re.findall(r"^## (.+)$", self.page(), re.M)
        self.assertEqual(heads[:4], ["Building", "Writing", "Odd", "Not described yet"])
        self.assertEqual(self.notes()["groups"], ["Building", "Writing"])

    def test_input_is_checked_and_nothing_is_written_on_a_refusal(self):
        self.adopt("foo", "Do foo.\n")
        cases = {"no-such": ("--skill", "fa-nope", "--for", "x", "--say", "y", "--group", "G"),
                 "pending": ("--skill", "zzz", "--for", "x", "--say", "y", "--group", "G"),
                 "two lines": ("--skill", "fa-foo", "--for", "x\ny", "--say", "y", "--group", "G"),
                 "control": ("--skill", "fa-foo", "--for", "x\x07", "--say", "y", "--group", "G"),
                 "too long": ("--skill", "fa-foo", "--for", "x" * 301, "--say", "y", "--group", "G"),
                 "empty": ("--skill", "fa-foo", "--for", " ", "--say", "y", "--group", "G"),
                 "a part missing": ("--skill", "fa-foo", "--for", "x", "--say", "y"),
                 "two at once": ("--skill", "fa-foo", "--for", "x", "--say", "y", "--group", "G", "--groups", "G"),
                 "group twice": ("--groups", "G", "G")}
        for label, args in cases.items():
            with self.subTest(label):
                out = self.note_fails(*args)
                self.assertTrue(out.strip())
        self.assertFalse((self.home / "catalog-notes.json").exists())

    def test_overlaps_and_reasons_for_archived_and_not_adopted_skills(self):
        self.adopt("foo", "Do foo.\n")
        self.adopt("bar", "Do bar.\n")
        self.stage("arch", remove=["other"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.add_skill("linked", body="Do linked.\n")

        self.note("--overlap", "fa-foo", "fa-bar", "--reason", "both touch the build; one is the method")
        self.note("--archived", "other", "--reason", "did not fit this project")
        self.note("--not-adopted", "linked", "--reason", "the person follows its original")
        self.note_fails("--archived", "zzz", "--reason", "never archived")
        self.note_fails("--overlap", "fa-foo", "fa-nope", "--reason", "x y")

        page = self.page()
        self.assertIn("## Overlaps to watch\n- `fa-bar` and `fa-foo`: both touch the build; one is the method\n", page)
        self.assertRegex(page, rf"- `other`: {DATE}, did not fit this project\. Restore from history entry")
        self.assertIn("## Not adopted\n- `linked`: the person follows its original\n", page)
        self.assertNotIn("- `linked`: active", page)  # listed once, under Not adopted

    def test_a_pending_skills_check_note_until_it_changes(self):
        out = self.note("--pending", "zzz", "--checked", "likely simple")

        self.assertNotIn("zzz", out["not_checked"])
        self.assertIn("other", out["not_checked"])
        self.assertRegex(self.page(), rf"- `zzz`: active, in the skills folder · checked {DATE}: likely simple")
        self.add_skill("zzz", body="Do zzz differently.\n")
        self.assertIn("zzz", self.render()["not_checked"])
        self.note_fails("--pending", "nope", "--checked", "likely simple")

    def test_the_placeholder_group_name_is_refused(self):
        self.adopt("foo", "Do foo.\n")
        for args in (("--skill", "fa-foo", "--for", "x", "--say", "y", "--group", "Not described yet"),
                     ("--skill", "fa-foo", "--for", "x", "--say", "y", "--group", "  not DESCRIBED yet "),
                     ("--groups", "Build", "NOT DESCRIBED YET")):
            with self.subTest(args):
                out = self.note_fails(*args)
                self.assertIn("Not described yet", out)
                self.assertEqual(out.strip().count(". "), 0, out)  # one sentence
        self.assertFalse((self.home / "catalog-notes.json").exists())


if __name__ == "__main__":
    import unittest
    unittest.main()
