"""Checks no earlier test reached: shape refusing a SKILL.md that is a link, transfer refusing one of miji's own
skills reached under another name, and miji's own names refused by observe and never counted in the manual."""
import json

from support import Sandbox, skill_md, write


class ShapeLinkedSkillMd(Sandbox):
    def test_a_skill_md_that_is_a_link_is_not_read(self):
        write(self.root / "private.md", "---\nname: p\ndescription: PRIVATE\n---\n")
        folder = self.root / "repo" / "x"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").symlink_to(self.root / "private.md")

        out = self.fails("shape", "--skill", folder)

        self.assertIn("link", out)
        self.assertNotIn("PRIVATE", out)


class OwnNameUnderAnotherName(Sandbox):
    def test_a_link_named_otherwise_to_a_folder_named_miji_is_refused(self):
        real = self.root / "shared" / "miji"
        write(real / "SKILL.md", skill_md("miji"))
        (self.personal / "notes").symlink_to(real)

        out = self.fails("transfer", "--home", self.home, "--source", "notes")

        self.assertIn("part of miji", out)
        self.assertFalse((self.home / "inbox").exists() and any((self.home / "inbox").iterdir()))


class OwnNamesInTheHistory(Sandbox):
    """A history entry by hand that names one of miji's own skills never puts it in the manual."""

    def setUp(self):
        super().setUp()
        self.add_skill("miji")
        entry = self.home / "history" / "20260101T000000Z-x-00000000"
        write(entry / "ENTRY.json", json.dumps({"format": 1, "kind": "adoption", "state": "complete",
                                                "previous": None, "removed": [], "inbox": [],
                                                "skills_after": {"miji": "0" * 16}}))
        write(self.home / "FORMAT", "1\n")

    def test_scan_does_not_count_it_in_the_manual(self):
        found = self.scan()[("live", "miji")]
        self.assertEqual((found["own"], found["in_manual"]), (True, False))

    def test_observe_refuses_it(self):
        out = self.fails("observe", "--home", self.home, "--live", self.live, "--skill", "miji")
        self.assertIn("miji's own", out)
