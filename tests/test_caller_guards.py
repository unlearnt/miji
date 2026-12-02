"""Guards the third breakage pass found no test holding: only pure rename edits may change after their page; the
after-apply check counts against the live file and leaves names a live skill answers to; inbox files and a returned
copy that came back changed are asked about too; what the entry copies is exactly what is checked; renames.json holds
only the unit's own names; the .gitignore line is matched exactly and comments are left; a hand-staged edit whose file
changed since it was written is refused on a yes in chat."""
import json
import os
import subprocess

from support import Sandbox, skill_md, write

MARKER = "TAPIR-PRIVATE-9921"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("aaa", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("ask", body='Call the Skill tool with "aaa".\n')

    def adopt_staged(self, skill):
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                      "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))
        return out

    def git(self, ignore):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ignore)

    def refused(self, unit):
        try:
            p = self.apply_reviewed(unit)
        except AssertionError as e:
            return str(e)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        return p.stderr


class OnlyPureEditsMayChange(Base):
    def test_a_hand_edit_whose_file_changed_after_its_page_is_refused(self):
        edit = write(self.home / "staging" / "arch" / "edits" / ".claude" / "skills" / "ask" / "SKILL.md",
                     skill_md("ask", 'Call the Skill tool with "aaa". And more.\n'))
        self.stage("arch", remove=["zzz"])
        write(self.home / "staging" / "arch" / "edits" / ".claude" / "skills" / "ask" / "SKILL.md", edit.read_text())
        self.review("arch", *self.unit_doc("arch"))
        self.feedback("arch")
        md = self.live / "ask" / "SKILL.md"
        md.write_text(md.read_text() + "A hand note.\n")
        p = self.apply("arch", "--review", "arch")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Changed since review", p.stderr)
        self.assertIn("A hand note.", md.read_text())


class AfterCheck(Base):
    def gone_aaa(self):
        self.adopt_staged("aaa")
        self.assertEqual(self.apply("adopt-aaa", "--approved-in-chat", "yes").returncode, 0)

    def test_a_call_already_there_is_not_this_units_doing(self):
        self.gone_aaa()
        self.add_skill("legacy", body="Run /aaa first.\n")
        self.stage("arch", remove=["zzz"], edits={".claude/skills/legacy/SKILL.md":
                                                  skill_md("legacy", "Run /aaa first.\nAnd a new line.\n")})
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)

    def test_one_more_call_than_the_live_file_had_is_refused(self):
        self.gone_aaa()
        self.add_skill("legacy", body="Run /aaa first.\n")
        self.stage("arch", remove=["zzz"], edits={".claude/skills/legacy/SKILL.md":
                                                  skill_md("legacy", "Run /aaa first.\nThen run /aaa to finish.\n")})
        self.assertIn("aaa in .claude/skills/legacy/SKILL.md", self.refused("arch"))

    def test_a_name_a_live_skill_answers_to_again_is_not_gone(self):
        self.gone_aaa()
        self.add_skill("aaa", body="A new aaa.\n")
        self.add_skill("legacy", body="Nothing yet.\n")
        self.stage("arch", remove=["zzz"], edits={".claude/skills/legacy/SKILL.md": skill_md("legacy", "Run /aaa first.\n")})
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)


class IgnoredSources(Base):
    def test_an_ignored_inbox_item_needs_the_page(self):
        self.git(".claude/miji/inbox/\n")
        write(self.home / "inbox" / "notes" / "SKILL.md", skill_md("notes", f"Notes. {MARKER}\n"))
        write(self.home / "inbox" / "notes.origin.json", json.dumps({"origin": "local", "is_local": True,
                                                                      "source": str(self.root / "x" / "notes")}))
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-notes", "--skill", "notes",
                "--as", "fa-notes", "--inbox")
        stage = self.home / "staging" / "adopt-notes"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "inbox": ["notes"]}))
        self.write_overlap(stage, {"notes"})
        p = self.apply("adopt-notes", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("inbox/notes/SKILL.md", p.stderr)

    def test_a_returned_copy_that_came_back_changed_needs_the_notice(self):
        self.git(".claude/skills/gen/\n")
        self.add_skill("gen")
        self.stage("arch", remove=["gen"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.add_skill("gen", body=f"Changed. {MARKER}\n")
        self.stage("again", remove=["gen"])
        spec = self.home / "staging" / "again" / "UNIT.json"
        spec.write_text(json.dumps({**json.loads(spec.read_text()), "returned": True}))
        self.review("again", *self.unit_doc("again"))
        record = self.home / "reviews" / "again" / "r1.json"
        data = json.loads(record.read_text())
        self.assertEqual(data["ignored_notice"], [".claude/skills/gen/SKILL.md"])
        data.pop("ignored_notice")
        record.write_text(json.dumps(data))
        self.feedback("again")
        p = self.apply("again", "--review", "again")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("git ignores", p.stderr)


class WhatIsCopied(Base):
    def test_names_never_shown_are_never_copied_into_the_entry(self):
        self.git(".DS_Store\n")
        write(self.live / "aaa" / ".DS_Store", f"{MARKER}\n")
        write(self.live / "aaa" / "__pycache__" / "x.pyc", f"{MARKER}\n")
        self.adopt_staged("aaa")
        p = self.apply("adopt-aaa", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.home / "history" / json.loads(p.stdout)["entry"]
        self.assertFalse(any(MARKER in f.read_text(errors="replace") for f in entry.rglob("*") if f.is_file()))


class RenamesJson(Base):
    def test_a_name_that_is_not_the_units_is_refused(self):
        self.adopt_staged("aaa")
        path = self.home / "staging" / "adopt-aaa" / "callers" / "renames.json"
        path.write_text(json.dumps({"aaa": "fa-aaa", "other": "fa-other"}))
        p = self.apply("adopt-aaa", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("other", p.stderr)
        self.assertIn("callers --id adopt-aaa", p.stderr)
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-aaa")  # the remedy
        self.assertEqual(self.apply("adopt-aaa", "--approved-in-chat", "yes").returncode, 0)


class GitignoreLine(Base):
    def test_a_longer_name_is_not_a_match_and_a_comment_is_not_rewritten(self):
        self.git("# .claude/skills/aaa/ was mine\n.claude/skills/aaa/\n/.claude/skills/fa-aaabbb/\n")
        out = self.adopt_staged("aaa")
        edit = (self.home / "staging" / "adopt-aaa" / "edits" / ".gitignore").read_text()
        self.assertIn("# .claude/skills/aaa/ was mine", edit)
        self.assertIn("\n.claude/skills/fa-aaa/\n", edit)
        self.review("adopt-aaa-diff", *self.unit_doc("adopt-aaa"))
        html = (self.home / "reviews" / "adopt-aaa-diff" / "r1.html").read_text()
        self.assertIn("keeps the live fa-aaa ignored", html)

    def test_only_a_longer_name_does_not_keep_it_ignored(self):
        self.git(".claude/skills/aaa/\n")
        self.adopt_staged("aaa")
        edit = self.home / "staging" / "adopt-aaa" / "edits" / ".gitignore"
        edit.write_text(".claude/skills/aaa/\n/.claude/skills/fa-aaabbb/\n")  # as if the rule had not matched
        self.review("adopt-aaa-diff", *self.unit_doc("adopt-aaa"))
        html = (self.home / "reviews" / "adopt-aaa-diff" / "r1.html").read_text()
        self.assertIn("no longer covered by the old ignore rule", html)


class ChatRecordsTargets(Base):
    """On a yes in chat, every edit's live target was recorded by `callers --id` (or `stage`) before the question;
    an edit with no record, or whose target changed since, is refused. No modification time is trusted."""

    def test_a_hand_edit_needs_callers_to_record_it_then_its_target_may_not_change(self):
        write(self.project / "NOTES.md", "Our notes.\n")
        self.adopt_staged("aaa")
        edit = write(self.home / "staging" / "adopt-aaa" / "edits" / "NOTES.md", "Our notes. Mine.\n")
        p = self.apply("adopt-aaa", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to those edits")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("callers --id adopt-aaa", p.stderr)
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-aaa")
        (self.project / "NOTES.md").write_text("Our notes.\nA rule added since.\n")
        os.utime(self.project / "NOTES.md", (1_000_000_000, 1_000_000_000))  # an older time, as after a restore
        p = self.apply("adopt-aaa", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to those edits")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Write it again from the live file", p.stderr)
        self.assertIn("A rule added since.", (self.project / "NOTES.md").read_text())
        edit.write_text("Our notes.\nA rule added since.\nMine.\n")
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "adopt-aaa")
        p = self.apply("adopt-aaa", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to those edits")
        self.assertEqual(p.returncode, 0, p.stderr)


class PageItemsOfMovedEdits(Base):
    def test_an_item_for_an_edit_that_moved_with_its_caller_is_dropped(self):
        self.adopt_staged("aaa")
        old = self.home / "staging" / "adopt-aaa" / "edits" / ".claude" / "skills" / "ask" / "SKILL.md"
        self.assertTrue(old.is_file())
        self.adopt_staged("ask")
        self.assertEqual(self.apply("adopt-ask", "--approved-in-chat", "yes").returncode, 0)
        self.review("adopt-aaa-diff", *self.unit_doc("adopt-aaa"), "--diff", "ask", self.live / "fa-ask" / "SKILL.md", old)
        files = json.loads((self.home / "reviews" / "adopt-aaa-diff" / "r1.json").read_text())["files"]
        self.assertFalse(any(k.endswith("edits/.claude/skills/ask/SKILL.md") for k in files))
        self.assertTrue(any(k.endswith("edits/.claude/skills/fa-ask/SKILL.md") for k in files))
