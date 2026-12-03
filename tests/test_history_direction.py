"""The history's renames are accepted in one direction only: a staged line holds the source line, or the rule's
rewrite of it to the name live now. A line changed by hand from the live name back to the old one is more than a
rename, on a yes in chat, on a source skill's rename-only page and in a family. And the rename-only page shows, as a
diff, every staged file that differs from the original, so a history rewrite outside SKILL.md is seen."""
import json

from support import SUMMARY, Sandbox, skill_md, write

ORIGIN = {"origin": "source", "source": "demo", "address": "https://example.com/demo.git", "path": "skills/alpha",
          "commit": "a" * 40, "license": "LICENSE", "license_line": "MIT License", "is_local": False}
DETAIL = "references/detail.md"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("tdd", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.chat_adopt("tdd")  # tdd -> fa-tdd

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


class Chat(Base):
    def stage_late(self):
        self.add_skill("late", body="Run /fa-tdd first.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-late", "--skill", "late",
                "--as", "fa-late")
        stage = self.home / "staging" / "adopt-late"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["late"]}))
        self.overlap(stage)
        return stage / "fa-late" / "SKILL.md"

    def test_a_line_changed_back_to_the_old_name_is_more_than_a_rename(self):
        md = self.stage_late()
        md.write_text(md.read_text().replace("/fa-tdd", "/tdd"))
        p = self.apply("adopt-late", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("differ from", p.stderr)
        self.assertIn("SKILL.md", p.stderr)
        self.assertTrue((self.live / "late").is_dir())

    def test_the_forward_rewrite_is_still_only_a_rename(self):
        self.add_skill("late", body="Run /tdd first.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-late", "--skill", "late",
                "--as", "fa-late")
        stage = self.home / "staging" / "adopt-late"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["late"]}))
        self.overlap(stage)
        p = self.apply("adopt-late", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /fa-tdd first.", (self.live / "fa-late" / "SKILL.md").read_text())

    def test_the_rewrite_put_back_to_the_source_line_is_still_only_a_rename(self):
        self.add_skill("late", body="Run /tdd first.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-late", "--skill", "late",
                "--as", "fa-late")
        stage = self.home / "staging" / "adopt-late"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["late"]}))
        self.overlap(stage)
        md = stage / "fa-late" / "SKILL.md"
        md.write_text(md.read_text().replace("/fa-tdd", "/tdd"))
        p = self.apply("adopt-late", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)


class Page(Base):
    """A skill fetched from a source, staged as fa-alpha, on its rename-only page."""

    def stage_alpha(self, detail="Run /tdd first.\n"):
        inbox = self.home / "inbox" / "alpha"
        write(inbox / "SKILL.md", skill_md("alpha", "Use the alpha skill.\n"))
        write(inbox / DETAIL, detail)
        write(self.home / "inbox" / "alpha.origin.json", json.dumps(ORIGIN))
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-alpha", "--inbox", "--skill", "alpha",
                "--as", "fa-alpha")
        self.stage_dir = self.home / "staging" / "adopt-alpha"
        write(self.stage_dir / "UNIT.json", json.dumps({"kind": "adoption", "inbox": ["alpha"]}))
        self.overlap(self.stage_dir)
        self.staged_dir = self.stage_dir / "fa-alpha"

    def page(self, round_no=1, detail_diff=True):
        original = self.home / "inbox" / "alpha"
        items = [*self.unit_doc("adopt-alpha"), "--doc", "Origin", self.home / "inbox" / "alpha.origin.json",
                 "--doc", "Overlap", self.stage_dir / "OVERLAP.json",
                 "--diff", "SKILL.md as staged", original / "SKILL.md", self.staged_dir / "SKILL.md"]
        items += ["--diff", "detail as staged", original / DETAIL, self.staged_dir / DETAIL] if detail_diff else []
        items += [x for f in sorted(original.rglob("*")) if f.is_file() for x in ("--added", f"original {f.name}", f)]
        self.review("adopt-alpha-diff", *items, round_no=round_no)
        self.feedback("adopt-alpha-diff", round_no=round_no)
        return self.apply("adopt-alpha", "--review", "adopt-alpha-diff")

    def test_the_history_rewrite_outside_skill_md_must_be_shown_as_a_diff(self):
        self.stage_alpha()
        self.assertIn("Run /fa-tdd first.", (self.staged_dir / DETAIL).read_text())
        p = self.page(detail_diff=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(DETAIL, p.stderr)
        self.assertIn("diff", p.stderr)
        self.assertFalse((self.live / "fa-alpha").exists())
        p = self.page(round_no=2)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Run /fa-tdd first.", (self.live / "fa-alpha" / DETAIL).read_text())

    def test_a_line_changed_back_on_the_page_takes_the_spec_review(self):
        self.stage_alpha("Run /fa-tdd first.\n")
        write(self.staged_dir / DETAIL, "Run /tdd first.\n")
        p = self.page()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("spec review", p.stderr)

    def test_a_line_changed_back_after_approval_is_refused(self):
        self.stage_alpha("Run /fa-tdd first.\n")
        original = self.home / "inbox" / "alpha"
        items = [*self.unit_doc("adopt-alpha"), "--doc", "Origin", self.home / "inbox" / "alpha.origin.json",
                 "--doc", "Overlap", self.stage_dir / "OVERLAP.json",
                 "--diff", "SKILL.md as staged", original / "SKILL.md", self.staged_dir / "SKILL.md"]
        items += [x for f in sorted(original.rglob("*")) if f.is_file() for x in ("--added", f"original {f.name}", f)]
        self.review("adopt-alpha-diff", *items)
        self.feedback("adopt-alpha-diff")
        write(self.staged_dir / DETAIL, "Run /tdd first.\n")
        p = self.apply("adopt-alpha", "--review", "adopt-alpha-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("changed since it was staged", p.stderr)
        self.assertFalse((self.live / "fa-alpha").exists())


class Family(Base):
    def test_a_member_line_changed_back_is_refused(self):
        self.add_skill("ask", body="Run /fa-tdd first, then /bbb.\n")
        self.add_skill("bbb", body="Called by /ask.\n")
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "ask", "--skill", "bbb")
        md = self.home / "staging" / "fam-fa-ask" / "fa-ask" / "SKILL.md"
        md.write_text(md.read_text().replace("/fa-tdd", "/tdd"))
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}
            for m in ("fa-ask", "fa-bbb")}}))
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                      "--summary", *SUMMARY, "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fam-fa-ask", p.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
