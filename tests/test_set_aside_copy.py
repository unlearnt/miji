"""`stage` making an untouched staged copy again puts the old one aside as `.<name>.before` until the new one is in
place. Killed part way, it leaves that folder: `stage`, `review` and `apply` then say what it is and name the remedy
(abandon the unit, then stage again). Nothing is removed on their own."""
import json
import shutil

from support import SUMMARY, Sandbox, write


class SetAside(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("ask", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                "--as", "fa-ask")
        self.unit = self.home / "staging" / "adopt-ask"
        write(self.unit / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["ask"]}))
        write(self.unit / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def killed(self, after_copy):
        """As a `stage` killed after setting the copy aside (and, with after_copy, after making the new one)."""
        aside = self.unit / ".fa-ask.before"
        if after_copy:
            shutil.copytree(self.unit / "fa-ask", aside)
        else:
            (self.unit / "fa-ask").rename(aside)
        return aside

    def says_plainly(self, out):
        self.assertIn(".fa-ask.before", out)
        self.assertIn("set aside", out)
        self.assertIn("abandon --home MIJIDIR --live LIVE --id adopt-ask --approved-in-chat", out)
        self.assertNotIn("must be a valid", out)
        self.assertNotIn("more than one skill folder", out)

    def test_apply_names_it(self):
        for after_copy in (True, False):
            with self.subTest(after_copy=after_copy):
                aside = self.killed(after_copy)
                p = self.apply("adopt-ask", "--approved-in-chat", "yes")
                self.assertNotEqual(p.returncode, 0)
                self.says_plainly(p.stderr)
                self.assertTrue(aside.is_dir())
                self.assertTrue((self.live / "ask").is_dir())
                if after_copy:
                    shutil.rmtree(aside)
                else:
                    aside.rename(self.unit / "fa-ask")

    def test_review_names_it(self):
        aside = self.killed(after_copy=True)
        out = self.fails("review", "--home", self.home, "--id", "adopt-ask-diff", "--title", "T", "--summary",
                         *SUMMARY, "--no-open", *self.unit_doc("adopt-ask"))
        self.says_plainly(out)
        self.assertTrue(aside.is_dir())

    def test_stage_names_it(self):
        aside = self.killed(after_copy=False)
        out = self.fails("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                         "--as", "fa-ask")
        self.says_plainly(out)
        self.assertTrue(aside.is_dir())
        self.assertFalse((self.unit / "fa-ask").exists())

    def test_the_remedy_works(self):
        self.killed(after_copy=False)
        self.ok("abandon", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--approved-in-chat", "yes")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                "--as", "fa-ask")
        self.assertTrue((self.unit / "fa-ask" / "SKILL.md").is_file())


if __name__ == "__main__":
    import unittest
    unittest.main()
