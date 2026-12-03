"""A skill staged (`stage`, `stage --inbox`, `family stage`) has its certain references to names the history says
were renamed or merged away rewritten to the name live now, reported under `rewritten`; a chain that ends where
nothing is live is left and listed."""
import json

from support import SUMMARY, Sandbox, skill_md, write

ASK = 'Call the Skill tool with "aaa".\n'


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("aaa", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.chat_adopt("aaa")  # aaa -> fa-aaa

    def chat_adopt(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.overlap(stage)
        self.assertEqual(self.apply(f"adopt-{skill}", "--approved-in-chat", "yes").returncode, 0)

    def overlap(self, stage):
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def transfer(self, name, body):
        write(self.root / "src" / name / "SKILL.md", skill_md(name, body))
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / name, "--origin", "local")

    def stage_inbox(self, name):
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{name}", "--inbox",
                      "--skill", f"fa-{name}")
        stage = self.home / "staging" / f"adopt-{name}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "inbox": [f"fa-{name}"]}))
        self.overlap(stage)
        return out


class Single(Base):
    def test_an_inbox_item_calling_a_renamed_skill_is_rewritten_and_adopted_in_chat(self):
        self.transfer("ask", ASK)
        out = self.stage_inbox("ask")
        self.assertIn('Call the Skill tool with "fa-aaa".', [x["after"] for x in out["rewritten"]])
        p = self.apply("adopt-ask", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_a_live_pending_skill_staged_with_a_call_left_to_an_old_name(self):
        self.add_skill("late", body="Run /aaa first.\n")  # written after aaa was adopted
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-late", "--skill", "late",
                      "--as", "fa-late")
        self.assertIn("Run /fa-aaa first.", [x["after"] for x in out["rewritten"]])
        stage = self.home / "staging" / "adopt-late"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["late"]}))
        self.overlap(stage)
        p = self.apply("adopt-late", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_chain_ending_where_nothing_is_live_is_left_and_listed(self):
        self.stage("arch", remove=["fa-aaa"])
        unit = self.home / "staging" / "arch" / "UNIT.json"
        unit.write_text(json.dumps({**json.loads(unit.read_text()), "accepted_callers": [
            {"name": "fa-aaa", "reason": "Nothing calls it any more in this project."}]}))
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.transfer("ask", ASK)
        out = self.stage_inbox("ask")
        self.assertEqual([(x["name"], x["line"]) for x in out["calls_to_gone"]], [("aaa", 8)])
        self.assertIn(ASK.strip(), (self.home / "staging" / "adopt-ask" / "fa-ask" / "SKILL.md").read_text())

    def test_staging_again_changes_nothing(self):
        self.transfer("ask", ASK)
        self.stage_inbox("ask")
        out = self.stage_inbox("ask")
        self.assertFalse(out["copied"])


class Family(Base):
    def test_a_member_from_the_inbox_calling_a_renamed_skill(self):
        self.transfer("ask", ASK + "Then run /bbb.\n")
        self.add_skill("bbb", body="Called by /ask.\n")
        out = self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                      "--skill", "fa-ask", "--skill", "bbb")
        ask = next(m for m in out["members"] if m["from"] == "fa-ask")
        self.assertIn('Call the Skill tool with "fa-aaa".', [x["after"] for x in ask["rewritten"]])
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", *SUMMARY, "--no-open")
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())
