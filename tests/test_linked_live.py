"""A skills folder that is itself a link is never LIVE, wherever it leads: inside the project (a linked target) or
outside it (to a dotfiles folder). Only a dot folder linked outside the project is allowed, so a project whose
`.agents` is a link to dotfiles has one MIJIDIR, never a second one beside `.claude/skills`. Also the guards of the
comparison itself: a link above the project (as /tmp is on macOS) is not refused, and letter case alone is not a link."""
import shutil
import sys
from pathlib import Path
from unittest import mock

from support import SCRIPTS, Sandbox, skill_md, write

sys.path.insert(0, str(SCRIPTS))


class DotFolderLinkedOutside(Sandbox):
    DOTDIR = ".agents"

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.project / ".agents")
        self.dotfiles = self.root / "dotfiles" / "agents"
        write(self.dotfiles / "skills" / "foo" / "SKILL.md", skill_md("foo"))
        (self.project / ".agents").symlink_to(self.dotfiles)

    def test_the_dot_folder_linked_outside_is_still_live(self):
        self.ok("scan", "--home", self.home, "--live", self.live)
        self.assertTrue((self.dotfiles / "miji").is_dir())

    def test_a_linked_target_beside_it_is_refused_and_no_second_mijidir_is_made(self):
        self.ok("target", "add", "claude-code", "--home", self.home, "--live", self.live)
        link = self.project / ".claude" / "skills"
        self.assertTrue(link.is_symlink())
        out = self.fails("scan", "--home", self.project / ".claude" / "miji", "--live", link)
        self.assertIn("link", out)
        self.assertIn(str(self.project / ".agents" / "skills"), out)
        self.assertNotIn("first_run", out)
        self.assertFalse((self.project / ".claude" / "miji").exists())


class BothLinkedToOneOutsideFolder(Sandbox):
    def test_each_skills_folder_that_is_a_link_is_refused(self):
        outside = self.root / "shared" / "skills"
        write(outside / "foo" / "SKILL.md", skill_md("foo"))
        self.live.rmdir()
        self.live.symlink_to(outside)
        (self.project / ".agents").mkdir()
        (self.project / ".agents" / "skills").symlink_to(outside)
        for dotdir in (".claude", ".agents"):
            with self.subTest(dotdir=dotdir):
                live, home = self.project / dotdir / "skills", self.project / dotdir / "miji"
                out = self.fails("scan", "--home", home, "--live", live)
                self.assertIn("link", out)
                self.assertIn("outside the project", out)
                self.assertFalse(home.exists())
        self.assertFalse((outside.parent / "miji").exists())


class TheComparisonItself(Sandbox):
    def test_a_link_above_the_project_is_not_refused(self):
        real = self.root / "real-parent"
        real.mkdir()
        shutil.move(str(self.project), str(real / "proj"))
        alias = self.root / "alias"
        alias.symlink_to(real)
        project = alias / "proj"
        out = self.ok("scan", "--home", project / ".claude" / "miji", "--live", project / ".claude" / "skills", cwd=self.root)
        self.assertIn("counts", out)

    def test_letter_case_alone_is_not_a_link(self):
        import organizer as o
        write(self.live / "foo" / "SKILL.md", skill_md("foo"))
        real_resolve = Path.resolve

        def upper_dot_folder(p, *a, **k):  # as a case-insensitive disk may report the real path
            found = real_resolve(p, *a, **k)
            return Path(str(found).replace("/.claude/skills", "/.CLAUDE/skills"))

        with mock.patch.object(Path, "resolve", upper_dot_folder):
            self.assertIsNone(o.linked_away(self.live))


if __name__ == "__main__":
    import unittest
    unittest.main()
