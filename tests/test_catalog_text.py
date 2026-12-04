"""The skill text no longer has the agent write the catalog: the agent sets its words with `catalog-note`, never
edits CATALOG.md, and is told a hand edit is overwritten. Nothing reads CATALOG.md as a source of facts."""
import re
import unittest

from support import REPO, SCRIPTS

SKILLS = REPO / "skills"
RECORDS = SKILLS / "miji" / "references" / "records.md"
SECTION_WORDS_BEFORE = 767  # "The catalog" in records.md when the agent wrote the page by hand
BY_HAND = re.compile(r"(?i)update (the|its) catalog|catalog entr|update only the entries|to the catalog's|"
                     r"in the catalog's|why in the catalog|a note in the catalog|list them in the catalog|"
                     r"in the catalog or|answer from `?MIJIDIR/CATALOG\.md|"
                     r"list (it|the skill) under \"not adopted\"")


def catalog_section():
    return RECORDS.read_text(encoding="utf-8").split("## The catalog\n")[1].split("\n## Changelog")[0]


class Text(unittest.TestCase):
    def test_the_catalog_section_has_the_script_write_the_page(self):
        section = catalog_section()
        self.assertIn("PY TOOL catalog-note", section)
        self.assertIn("never edit", section)
        self.assertIn("overwritten", section)
        self.assertLess(len(section.split()), SECTION_WORDS_BEFORE)

    def test_no_skill_text_has_the_catalog_written_by_hand(self):
        found = [(str(p.relative_to(SKILLS)), m.group(0)) for p in SKILLS.rglob("*.md")
                 for m in BY_HAND.finditer(p.read_text(encoding="utf-8"))]
        self.assertEqual(found, [])

    def test_no_script_but_the_renderer_names_the_catalog_file(self):
        found = [p.name for p in SCRIPTS.glob("*.py") if "CATALOG.md" in p.read_text(encoding="utf-8")]
        self.assertEqual(found, ["catalog_page.py"])


if __name__ == "__main__":
    unittest.main()
