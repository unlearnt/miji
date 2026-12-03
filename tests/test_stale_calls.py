"""A staged copy made before another unit renamed a skill it calls still calls the old name. It is refused, when its
page is built and at apply, with a remedy that works: running `stage` again remakes a copy nobody changed with the
call rewritten to the name live now (a copy changed by hand is refused and named, as before); a family member, by
abandoning each unit of the batch and staging the family again. A call to a name that is gone with nothing live in
its place is listed, not refused. A staged skill with no record of when it was staged is never refused for this."""
import json

from support import SUMMARY, Sandbox, skill_md, write

ASK = "Run /tdd first.\n"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("tdd", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")

    def overlap(self, stage):
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def chat_adopt(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.overlap(stage)
        p = self.apply(f"adopt-{skill}", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

    def stage_ask(self):
        return self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--inbox",
                       "--skill", "fa-ask")

    def staged_ask(self):
        write(self.root / "src" / "ask" / "SKILL.md", skill_md("ask", ASK))
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / "ask", "--origin", "local")
        self.stage_ask()
        stage = self.home / "staging" / "adopt-ask"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "inbox": ["fa-ask"]}))
        self.overlap(stage)
        return stage / "fa-ask" / "SKILL.md"


class Single(Base):
    def test_a_copy_staged_before_the_rename_is_refused_and_staging_again_remakes_it(self):
        md = self.staged_ask()
        self.chat_adopt("tdd")  # tdd -> fa-tdd, after adopt-ask was staged
        p = self.apply("adopt-ask", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("tdd (now fa-tdd)", p.stderr)
        self.assertIn("stage --home MIJIDIR --live LIVE --id adopt-ask --inbox --skill fa-ask", p.stderr)
        self.assertFalse((self.live / "fa-ask").exists())
        out = self.stage_ask()  # the remedy
        self.assertTrue(out["copied"])
        self.assertIn("Run /fa-tdd first.", md.read_text())
        p = self.apply("adopt-ask", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /fa-tdd first.", (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_the_page_is_refused_too(self):
        self.staged_ask()
        self.chat_adopt("tdd")
        out = self.fails("review", "--home", self.home, "--id", "adopt-ask-diff", "--title", "T",
                         "--summary", *SUMMARY, "--no-open", *self.unit_doc("adopt-ask"))
        self.assertIn("tdd (now fa-tdd)", out)

    def test_a_copy_changed_by_hand_is_refused_and_named_when_staged_again(self):
        md = self.staged_ask()
        md.write_text(md.read_text() + "The agent's line.\n")
        self.chat_adopt("tdd")
        out = self.fails("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--inbox",
                         "--skill", "fa-ask")
        self.assertIn("differs", out)
        self.assertIn("The agent's line.", md.read_text())

    def test_a_call_to_a_name_gone_with_nothing_in_its_place_is_listed_not_refused(self):
        self.chat_adopt("tdd")
        self.stage("arch", remove=["fa-tdd"])
        unit = self.home / "staging" / "arch" / "UNIT.json"
        unit.write_text(json.dumps({**json.loads(unit.read_text()), "accepted_callers": [
            {"name": "fa-tdd", "reason": "Nothing calls it any more in this project."}]}))
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.staged_ask()
        p = self.apply("adopt-ask", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /tdd first.", (self.live / "fa-ask" / "SKILL.md").read_text())


class Family(Base):
    def test_a_member_staged_before_the_rename_is_refused_and_staging_the_family_anew_works(self):
        write(self.root / "src" / "ask" / "SKILL.md", skill_md("ask", "Run /tdd first.\nThen run /bbb.\n"))
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / "ask", "--origin", "local")
        self.add_skill("bbb", body="Called by /ask.\n")
        cmd = ("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam", "--skill", "fa-ask",
               "--skill", "bbb")
        self.ok(*cmd)
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))
        self.chat_adopt("tdd")
        page = ("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", *SUMMARY, "--no-open")
        out = self.fails(*page)
        self.assertIn("tdd (now fa-tdd)", out)
        self.assertIn("family stage --home MIJIDIR --live LIVE --batch fam --skill fa-ask --skill bbb", out)
        for unit in ("fam-fa-ask", "fam-fa-bbb", "fam"):
            self.assertIn(f"abandon --home MIJIDIR --live LIVE --id {unit} --approved-in-chat", out)
            self.ok("abandon", "--home", self.home, "--live", self.live, "--id", unit, "--approved-in-chat", "yes")
        self.ok(*cmd)
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))
        self.ok(*page)
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /fa-tdd first", (self.live / "fa-ask" / "SKILL.md").read_text())


class NoRecord(Base):
    """A staged skill with no record of when it was staged (an improvement staged from live, a merge staged by hand)
    is not checked for calls renamed since: a line the person kept in the live skill does not block its next
    improvement."""

    def test_an_improvement_keeping_a_line_the_person_accepted_is_not_refused(self):
        self.add_skill("ask", body="Do ask.\n")
        self.chat_adopt("ask")
        self.chat_adopt("tdd")
        md = self.live / "fa-ask" / "SKILL.md"  # the person keeps an old call in the live skill
        md.write_text(md.read_text() + ASK)
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-ask")
        stage = self.stage("imp-ask", "fa-ask", body="Do ask.\n" + ASK + "Better.\n", remove=["fa-ask"],
                           kind="improvement")
        self.assertTrue((stage / "fa-ask" / "SKILL.md").is_file())
        p = self.tool("review", "--home", self.home, "--id", "imp-ask-diff", "--title", "T", "--summary", *SUMMARY,
                      "--no-open", *self.unit_doc("imp-ask"))
        self.assertNotIn("tdd (now", p.stderr)
        p = self.apply_reviewed("imp-ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /tdd first.", (self.live / "fa-ask" / "SKILL.md").read_text())


if __name__ == "__main__":
    import unittest
    unittest.main()
