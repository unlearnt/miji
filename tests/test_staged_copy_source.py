"""The content of a skill being adopted is what the person approves. A staged copy is made again from its live source
only when the source differs from what it was at staging by the rule's rewrites of names that units renamed since,
and nothing else; any other change is refused on every route (chat, page, batch, stage again), nothing written. The
exemption from "changed since the page" covers exactly those files. Edits to callers keep their own behaviour."""
import json

from support import SUMMARY, Sandbox, skill_md, write

ASK = 'Call the Skill tool with "aaa".\n'


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("aaa", "bbb", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("ask", body=ASK)
        write(self.live / "ask" / "references" / "notes.md", "Some notes.\n")

    def adopt_staged(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def approve_page(self, skill):
        unit = f"adopt-{skill}"
        stage = self.home / "staging" / unit
        self.approve_spec(unit)
        self.review(f"{unit}-diff", *self.unit_doc(unit),
                    *[x for f in sorted((stage / f"fa-{skill}").rglob("*")) if f.is_file() for x in ("--added", f.name, f)],
                    *[x for f in sorted((self.live / skill).rglob("*")) if f.is_file() for x in ("--removed", f.name, f)])
        self.feedback(f"{unit}-diff")

    def chat(self, skill):
        return self.apply(f"adopt-{skill}", "--approved-in-chat", "yes")

    def page_apply(self, skill):
        return self.apply(f"adopt-{skill}", "--review", f"adopt-{skill}-diff")

    def family(self, *names):
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                *[x for n in names for x in ("--skill", n)])
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {f"fa-{m}": {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in names}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", *SUMMARY, "--no-open")
        self.feedback("fam-diff")

    def apply_batch(self):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")

    def hand_change(self, rel="SKILL.md"):
        f = self.live / "ask" / rel
        f.write_text(f.read_text() + "A line nobody saw.\n")


class Refused(Base):
    def test_a_hand_change_after_the_page_is_refused_for_a_single_adoption(self):
        self.adopt_staged("ask")
        self.approve_page("ask")
        self.hand_change()
        p = self.page_apply("ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed since it was staged", p.stderr)
        self.assertFalse((self.live / "fa-ask").exists())

    def test_a_hand_change_after_the_batch_page_is_refused_for_a_member(self):
        self.family("ask", "bbb")
        self.hand_change()
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed since it was staged", p.stderr)
        self.assertFalse((self.live / "fa-ask").exists())

    def test_a_hand_change_together_with_a_rule_rewrite_is_refused(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.hand_change()
        p = self.chat("ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed since it was staged", p.stderr)

    def test_a_changed_file_other_than_skill_md_is_refused(self):
        self.adopt_staged("ask")
        self.hand_change("references/notes.md")
        p = self.chat("ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed since it was staged", p.stderr)

    def test_staging_again_is_refused_too_and_names_what_works(self):
        self.adopt_staged("ask")
        self.hand_change()
        p = self.tool("stage", "--home", self.home, "--live", self.live, "--id", "adopt-ask", "--skill", "ask",
                      "--as", "fa-ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--id adopt-ask --approved-in-chat", p.stderr)


class Accepted(Base):
    """A rule rewrite alone, made by a unit applied after staging, on each route."""

    def test_in_chat(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.chat("ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_on_a_page_approved_before(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.approve_page("ask")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.page_apply("ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_in_a_batch_approved_before(self):
        self.family("ask", "bbb")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_a_tampered_renames_record_in_a_batch_is_refused(self):
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "aaa", "--skill", "bbb")
        path = self.home / "staging" / "fam-fa-bbb" / "callers" / "renames.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "other": "fa-other"}))
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {f"fa-{m}": {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in ("aaa", "bbb")}}))
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                      "--summary", *SUMMARY, "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("other", p.stderr)


class Chains(Base):
    """A name renamed and then renamed or merged again: the rewrite goes to the name that is live now."""

    def test_rename_then_rename(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)  # aaa -> fa-aaa
        self.stage("again", "fa-aaa2", body="Do aaa.\n", remove=["fa-aaa", "bbb"])  # a merge under a new name
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "again")
        self.assertEqual(self.apply_reviewed("again").returncode, 0)  # fa-aaa -> fa-aaa2
        p = self.chat("ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa2"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_rename_then_merge(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.add_skill("fa-big")
        self.stage("merge", "fa-big", body="Do big and aaa.\n", remove=["fa-big", "fa-aaa"])
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "merge")
        self.assertEqual(self.apply_reviewed("merge").returncode, 0)  # fa-aaa merged into fa-big
        p = self.chat("ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-big"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_a_chain_ending_in_an_archive_is_refused_naming_the_name_gone(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.stage("arch", remove=["fa-aaa"])
        unit = self.home / "staging" / "arch" / "UNIT.json"
        unit.write_text(json.dumps({**json.loads(unit.read_text()), "accepted_callers": [
            {"name": "fa-aaa", "reason": "The ask skill will be changed by hand later."}]}))
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        p = self.chat("ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-aaa is gone", p.stderr)


class Unheld(Base):
    def test_a_rename_completed_before_staging_is_not_applied_again(self):
        self.adopt_staged("bbb")
        self.assertEqual(self.chat("bbb").returncode, 0)  # bbb -> fa-bbb, before ask is staged
        md = self.live / "ask" / "SKILL.md"
        md.write_text(md.read_text() + "Run /bbb first.\n")  # a call left to the old name, there at staging
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.chat("ask")
        self.assertNotIn("changed since it was staged", p.stderr)

    def test_a_staged_copy_the_agent_changed_is_never_overwritten(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        copy = self.home / "staging" / "adopt-ask" / "fa-ask" / "SKILL.md"
        copy.write_text(copy.read_text() + "A rule of the agent's.\n")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.chat("ask")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("A rule of the agent's.", copy.read_text())

    def test_refresh_copy_names_exactly_the_files_that_differ(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import caller_edits as ce
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)  # rewrites ask/SKILL.md, not references/notes.md
        self.assertEqual(ce.refresh_copy(self.home / "staging" / "adopt-ask"), {"SKILL.md"})
