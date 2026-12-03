"""A caller edit is a set of rewrites, not a frozen copy of a file. Units staged side by side that share a caller each
keep the others' rewrites: at apply, a pure rename edit whose base has changed is recomputed against the live file;
any other edit whose base changed is refused. Staging again always starts from the live file. After the edits, no
file the unit writes may gain a call to a name the history says is gone."""
import itertools
import json

from support import Sandbox, skill_md, write

CALLER = ('Call the Skill tool with "aaa".\nCall the Skill tool with "bbb".\nCall the Skill tool with "ccc".\n')


class Shared(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("aaa", "bbb", "ccc", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("ask", body=CALLER)

    def adopt_staged(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [  # two skills no other unit here renames
            {"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in ("other", "zzz")]}))

    def chat(self, skill):
        return self.apply(f"adopt-{skill}", "--approved-in-chat", "yes")

    def caller(self):
        return (self.live / "ask" / "SKILL.md").read_text()

    def assert_all_renamed(self, *skills):
        text = self.caller()
        for s in skills:
            self.assertIn(f'"fa-{s}"', text)
            self.assertNotIn(f'"{s}"', text)

    def staged_edit(self, skill):
        return self.home / "staging" / f"adopt-{skill}" / "edits" / ".claude" / "skills" / "ask" / "SKILL.md"


class TwoUnits(Shared):
    def test_on_pages_the_second_keeps_the_firsts_rewrite(self):
        self.adopt_staged("aaa")
        self.adopt_staged("bbb")
        self.assertEqual(self.apply_reviewed("adopt-aaa").returncode, 0)
        p = self.apply_reviewed("adopt-bbb")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_all_renamed("aaa", "bbb")

    def test_pages_built_before_either_applies(self):
        self.adopt_staged("aaa")
        self.adopt_staged("bbb")
        for unit in ("adopt-aaa", "adopt-bbb"):
            self.approve_spec(unit)
            stage = self.home / "staging" / unit
            skill = unit[len("adopt-"):]
            items = [*self.unit_doc(unit), "--diff", "ask", self.live / "ask" / "SKILL.md", self.staged_edit(skill),
                     *[x for f in sorted((stage / f"fa-{skill}").rglob("*")) if f.is_file()
                       for x in ("--added", f.name, f)],
                     *[x for f in sorted((self.live / skill).rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]]
            self.review(f"{unit}-diff", *items)
            self.feedback(f"{unit}-diff")
        for unit in ("adopt-aaa", "adopt-bbb"):
            p = self.apply(unit, "--review", f"{unit}-diff")
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_all_renamed("aaa", "bbb")
        record = self.record(self.entries()[-1])
        entry = self.entries()[-1]
        after = (entry / "after" / "files" / ".claude" / "skills" / "ask" / "SKILL.md").read_text()
        self.assertEqual(after, self.caller())  # the entry holds what was really written

    def test_in_chat_the_second_applies_too(self):
        self.adopt_staged("aaa")
        self.adopt_staged("bbb")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.chat("bbb")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_all_renamed("aaa", "bbb")

    def test_staging_again_starts_from_the_live_file(self):
        self.adopt_staged("bbb")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.adopt_staged("bbb")
        staged = self.staged_edit("bbb").read_text()
        self.assertIn('"fa-aaa"', staged)
        self.assertIn('"fa-bbb"', staged)

    def test_a_hand_change_between_stage_and_apply_is_kept(self):
        self.adopt_staged("aaa")
        md = self.live / "ask" / "SKILL.md"
        md.write_text(md.read_text() + "A hand note.\n")
        p = self.chat("aaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("A hand note.", self.caller())
        self.assert_all_renamed("aaa")

    def test_an_edit_beyond_the_rewrites_whose_base_changed_is_refused(self):
        self.adopt_staged("aaa")
        self.adopt_staged("bbb")
        edit = self.staged_edit("bbb")
        edit.write_text(edit.read_text() + "An extra line.\n")
        self.assertEqual(self.chat("aaa").returncode, 0)
        before = self.caller()
        p = self.apply("adopt-bbb", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to the edit")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("stage", p.stderr)
        self.assertEqual(self.caller(), before)


class ThreeUnits(Shared):
    def test_every_order(self):
        for order in itertools.permutations(("aaa", "bbb", "ccc")):
            with self.subTest(order=order):
                self.setUp()
                for s in ("aaa", "bbb", "ccc"):
                    self.adopt_staged(s)
                for s in order:
                    p = self.chat(s)
                    self.assertEqual(p.returncode, 0, p.stderr)
                self.assert_all_renamed("aaa", "bbb", "ccc")


class AfterCheck(Shared):
    def test_an_edit_may_not_bring_back_a_call_to_a_name_a_unit_took_away(self):
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.stage("arch", remove=["zzz"], edits={".claude/skills/ask/SKILL.md": skill_md("ask", CALLER)})
        try:
            p = self.apply_reviewed("arch")
            out = p.stderr
            self.assertNotEqual(p.returncode, 0)
        except AssertionError as e:
            out = str(e)
        self.assertIn("aaa", out)
        self.assertIn('"fa-aaa"', self.caller())

    def test_an_edit_that_changes_nothing_is_refused(self):
        self.stage("arch", remove=["other"],
                   edits={".claude/skills/ask/SKILL.md": (self.live / "ask" / "SKILL.md").read_text()})
        try:
            p = self.apply_reviewed("arch")
            out = p.stderr
        except AssertionError as e:
            out = str(e)
        self.assertIn("changes nothing", out)


class CallerMoved(Shared):
    def test_a_caller_adopted_after_staging_is_followed_to_its_new_name(self):
        self.adopt_staged("aaa")
        self.adopt_staged("ask")
        self.assertEqual(self.chat("ask").returncode, 0)  # the caller itself is renamed first
        p = self.chat("aaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (self.live / "fa-ask" / "SKILL.md").read_text()
        self.assertIn('"fa-aaa"', text)
        self.assertNotIn('"aaa"', text)

    def test_a_caller_archived_after_staging_drops_the_edit(self):
        self.adopt_staged("aaa")
        self.stage("arch", remove=["ask"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        p = self.chat("aaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.entries()[-1])["edits"], [])

    def test_on_a_page_the_edit_moves_with_its_caller(self):
        self.adopt_staged("aaa")
        self.adopt_staged("ask")
        self.assertEqual(self.chat("ask").returncode, 0)
        self.adopt_staged("aaa")  # stage again before the page: the edit now follows fa-ask
        self.assertFalse(self.staged_edit("aaa").exists())
        p = self.apply_reviewed("adopt-aaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())


class StaleCopy(Shared):
    """The skill being adopted is itself a caller another unit rewrote after it was staged."""

    def test_an_untouched_staged_copy_is_made_again_from_the_live_skill(self):
        self.adopt_staged("aaa")
        self.adopt_staged("ask")
        self.assertEqual(self.chat("aaa").returncode, 0)  # rewrites the live ask, after ask was staged
        p = self.chat("ask")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (self.live / "fa-ask" / "SKILL.md").read_text()
        self.assertIn('"fa-aaa"', text)
        self.assertNotIn('"aaa"', text)

    def test_a_staged_copy_changed_by_hand_is_refused_not_overwritten(self):
        self.adopt_staged("aaa")
        self.adopt_staged("ask")
        md = self.home / "staging" / "adopt-ask" / "fa-ask" / "SKILL.md"
        md.write_text(md.read_text() + "A rule of the agent's.\n")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.apply("adopt-ask", "--review", "adopt-ask-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("A rule of the agent's.", md.read_text())

    def test_in_a_family_too(self):
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "ask", "--skill", "bbb")
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in ("fa-ask", "fa-bbb")}}))
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", "a", "b", "c", "--no-open")
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (self.live / "fa-ask" / "SKILL.md").read_text()
        self.assertIn('"fa-aaa"', text)
        self.assertIn('"fa-bbb"', text)


class PagesAndBatches(Shared):
    """The page and batch routes behave as the chat route does."""

    def family(self, *names, batch="fam"):
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", batch,
                *[x for n in names for x in ("--skill", n)])
        write(self.home / "staging" / batch / "OVERLAP.json", json.dumps({"members": {f"fa-{m}": {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in names}}))

    def batch_page(self, batch="fam"):
        self.ok("review", "--home", self.home, "--id", f"{batch}-diff", "--batch", batch, "--title", "F",
                "--summary", "a", "b", "c", "--no-open")
        self.feedback(f"{batch}-diff")

    def apply_batch(self, batch="fam"):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--batch", batch, "--review", f"{batch}-diff")

    def test_a_single_units_page_follows_a_caller_renamed_since_staging(self):
        self.adopt_staged("aaa")
        self.adopt_staged("ask")
        self.assertEqual(self.chat("ask").returncode, 0)
        self.review("adopt-aaa-diff", *self.unit_doc("adopt-aaa"))  # review adds every staged edit itself
        record = json.loads((self.home / "reviews" / "adopt-aaa-diff" / "r1.json").read_text())
        self.assertTrue(any(k.endswith("edits/.claude/skills/fa-ask/SKILL.md") for k in record["files"]), record["files"])
        p = self.apply_reviewed("adopt-aaa")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())

    def test_a_family_page_drops_an_edit_whose_caller_was_archived(self):
        self.family("aaa", "bbb")
        self.stage("arch", remove=["ask"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.batch_page()
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_family_approved_then_a_single_unit_applied_to_a_shared_caller(self):
        self.family("aaa", "bbb")
        self.batch_page()
        self.adopt_staged("ccc")
        self.assertEqual(self.chat("ccc").returncode, 0)
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_all_renamed("aaa", "bbb", "ccc")

    def test_a_single_unit_then_a_family_page_built_after(self):
        self.family("aaa", "bbb")
        self.adopt_staged("ccc")
        self.assertEqual(self.chat("ccc").returncode, 0)
        self.batch_page()
        self.assertEqual(self.apply_batch().returncode, 0)
        self.assert_all_renamed("aaa", "bbb", "ccc")

    def test_the_named_remedy_works_for_a_hand_changed_rename_edit(self):
        self.adopt_staged("aaa")
        self.adopt_staged("bbb")
        edit = self.staged_edit("bbb")
        edit.write_text(edit.read_text() + "An extra line.\n")
        self.assertEqual(self.chat("aaa").returncode, 0)
        p = self.apply("adopt-bbb", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("callers --id adopt-bbb", p.stderr)
        self.assertIn("Remove it from edits/", p.stderr)
        edit.unlink()  # the remedy: callers --id leaves an edit holding a hand change as it is
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-bbb")
        p = self.chat("bbb")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assert_all_renamed("aaa", "bbb")

    def test_stage_again_works_after_the_source_changed(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.chat("aaa").returncode, 0)
        self.adopt_staged("ask")  # the live ask changed since: its untouched copy is made again, not refused
        self.assertIn('"fa-aaa"', (self.home / "staging" / "adopt-ask" / "fa-ask" / "SKILL.md").read_text())
