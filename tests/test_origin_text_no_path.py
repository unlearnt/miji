"""An origin given as free text (`transfer --origin <text>`) is saved as typed, into the origin record, the history
entry and the catalog page, all committed. So a text that holds a path on this machine is refused when it is given:
the home folder, the project, `~/` or `~\\`, or a path under /Users/, /home/ or a drive letter. URLs, slash commands
and plain words are kept unchanged. The refusal never echoes the path."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from support import SCRIPTS, Sandbox

sys.path.insert(0, str(SCRIPTS))
import transfer as tr  # noqa: E402

FIXED_PREFIXES = ("/Users/someone/skills/tdd", "see /home/someone/skills", "C:\\Users\\someone\\skills",
                  "copied from D:/someone/skills")
ACCEPTED = ("https://github.com/example/skills/tree/main/tdd at abc123, MIT", "/plugin install foo",
            "my personal skills folder", "a teammate's zip file, 2026-11", "https://example.com/home/Users/x")


class Refused(Sandbox):
    def refused_forms(self):
        return (f"{self.fake_home}/.claude/skills/tdd", f"copied from {self.project}/vendor/tdd",
                "~/.claude/skills/tdd", "~\\skills\\tdd", *FIXED_PREFIXES)

    def transfer(self, origin):
        return self.tool("transfer", "--home", self.home, "--source", self.root / "elsewhere" / "tdd",
                         "--origin", origin)

    def setUp(self):
        super().setUp()
        self.add_skill("tdd", root=self.root / "elsewhere", body="Test first.\n")

    def test_each_form_is_refused_and_nothing_is_written(self):
        for text in self.refused_forms():
            with self.subTest(text):
                # Act
                p = self.transfer(text)

                # Assert
                self.assertNotEqual(p.returncode, 0)
                self.assertNotIn("Traceback", p.stderr)
                self.assertIn("A path on this machine is not kept in the project", p.stderr)
                self.assertIn("miji-transfer", p.stderr)
                self.assertNotIn(text, p.stderr)
                written = sorted(f.relative_to(self.home).as_posix() for f in self.home.rglob("*"))
                self.assertLessEqual(set(written), {"FORMAT"}, written)  # stamped by every writing command

    def test_the_other_forms_are_kept_as_typed(self):
        for i, text in enumerate(ACCEPTED):
            with self.subTest(text):
                # Act
                out = self.ok("transfer", "--home", self.home, "--source", self.root / "elsewhere" / "tdd",
                              "--origin", text, "--as", f"tdd{i}")

                # Assert
                record = json.loads((self.home / "inbox" / f"fa-tdd{i}.origin.json").read_text())
                self.assertEqual((out["origin"]["origin"], record["origin"]), (text, text))


class TheCheck(unittest.TestCase):
    """The one check, on the text alone: the home folder and the project as they are on this machine."""
    HOME = "/var/someone-home"
    PROJECT = Path("/srv/work/proj")

    def problem(self, text):
        with mock.patch.dict(os.environ, {"HOME": self.HOME}):
            return tr.machine_path_in(text, self.PROJECT)

    def test_refused(self):
        for text in (f"{self.HOME}/skills/x", f"in {self.PROJECT}/vendor", "~/x", "~\\x", *FIXED_PREFIXES):
            with self.subTest(text):
                self.assertTrue(self.problem(text))

    def test_accepted(self):
        for text in ACCEPTED:
            with self.subTest(text):
                self.assertFalse(self.problem(text))
