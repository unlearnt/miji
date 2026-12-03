"""A refusal for a staged copy whose source changed names a remedy that exists with the commands there are, and
following it works."""
import json
import re

from support import SUMMARY, Sandbox, write

CMD = ("family", "stage")


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("other", "zzz"):
            self.add_skill(name)
        self.add_skill("ask", body="Ask, then run /bbb.\n")
        self.add_skill("bbb", body="Called by /ask.\n")
        self.add_skill("caller", body="Run /bbb first.\n")

    def family(self, *names):
        names = names or ("ask", "bbb")
        return self.ok(*CMD, "--home", self.home, "--live", self.live, "--batch", "fam",
                       *[x for n in names for x in ("--skill", n)])

    def family_fails(self):
        return self.fails(*CMD, "--home", self.home, "--live", self.live, "--batch", "fam", "--skill", "ask",
                          "--skill", "bbb")

    def abandon_as_named(self, out):
        """Run each `abandon` the message names, with the person's words."""
        ids = re.findall(r"abandon --home MIJIDIR --live LIVE --id (\S+) --approved-in-chat", out)
        self.assertTrue(ids, out)
        for unit in ids:
            self.ok("abandon", "--home", self.home, "--live", self.live, "--id", unit, "--approved-in-chat", "yes")


class FamilyChanged(Base):
    """A member's source changed by hand after the page: the refusal names abandoning each unit of the batch and
    staging the family again, and following it ends in a successful apply."""

    def overlap(self):
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))

    def page(self):
        return self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                       "--summary", *SUMMARY, "--no-open")

    def apply_batch(self):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")

    def test_the_remedy_named_leads_to_an_apply(self):
        self.family()
        self.overlap()
        self.page()
        self.feedback("fam-diff")
        md = self.live / "ask" / "SKILL.md"
        md.write_text(md.read_text() + "A line written by hand.\n")
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        for unit in ("fam-fa-ask", "fam-fa-bbb", "fam"):
            self.assertIn(f"abandon --home MIJIDIR --live LIVE --id {unit} --approved-in-chat", p.stderr)
        self.assertIn("family stage --home MIJIDIR --live LIVE --batch fam --skill ask --skill bbb", p.stderr)
        self.abandon_as_named(p.stderr)
        self.assertFalse((self.home / "staging" / "fam").exists())
        self.family()
        self.overlap()
        self.page()
        self.feedback("fam-diff")
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("A line written by hand.", (self.live / "fa-ask" / "SKILL.md").read_text())
        self.assertIn("/fa-bbb", (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_a_family_staged_twice_under_one_id_is_refused(self):
        self.family()
        self.assertIn("exists already", self.family_fails())


class SingleAdoption(Base):
    def test_a_source_changed_after_staging_names_an_abandon_that_works(self):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                "--as", "fa-ask")
        md = self.live / "ask" / "SKILL.md"
        md.write_text(md.read_text() + "A line nobody saw.\n")
        out = self.fails("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                         "--as", "fa-ask")
        self.abandon_as_named(out)
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                "--as", "fa-ask")


if __name__ == "__main__":
    import unittest
    unittest.main()
