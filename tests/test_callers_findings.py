"""The review's findings on the callers check, each pinned: acceptance only on a page; a caller is git-ignored only when
its SKILL.md is; the exemption for returned skills rests on the history; a git-ignored caller's text reaches neither
the history nor a page; what miji does not change is on the page; a git-ignored instructions file and another tool's
skills folder are listed; and the parts the breakage pass found untested."""
import json
import subprocess

from support import SUMMARY, Sandbox, skill_md, write

ACCEPT = [{"name": "quiz-me", "reason": "Nobody uses the pricing skill any more."}]
MARKER = "ZEBRA-PRIVATE-7731"


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("interview", body="Ask one question at a time.\n")
        self.add_skill("quiz-me", body='Call the Skill tool with "interview".\n')

    def set_unit(self, unit, **extra):
        path = self.home / "staging" / unit / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def refused(self, unit):
        try:
            p = self.apply_reviewed(unit)
        except AssertionError as e:
            return str(e)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        return p.stderr

    def git(self, ignore):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ignore)

    def history_and_pages(self):
        return "\n".join(f.read_text(errors="replace") for root in (self.home / "history", self.home / "reviews")
                         if root.is_dir() for f in root.rglob("*") if f.is_file())


class Acceptance(Base):
    def test_accepted_callers_need_the_page_not_a_yes_in_chat(self):
        self.add_skill("pricing", body="Run /quiz-me first.\n")
        self.stage("arch", remove=["quiz-me"])
        self.set_unit("arch", accepted_callers=ACCEPT)
        p = self.apply("arch", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("accepted_callers", p.stderr)
        self.assertTrue((self.live / "quiz-me").is_dir())


class IgnoredInside(Base):
    def test_an_ignored_file_inside_a_tracked_caller_does_not_hide_the_call(self):
        self.git("*.tmp\n")
        self.add_skill("pricing", body="Run /quiz-me first.\n")
        write(self.live / "pricing" / "notes.tmp", "scratch\n")
        self.stage("arch", remove=["quiz-me"])
        self.assertIn("pricing/SKILL.md line 8", self.refused("arch"))


class ReturnedExemption(Base):
    def test_an_archive_marked_returned_that_never_came_back_gets_the_check(self):
        self.add_skill("pricing", body="Run /quiz-me first.\n")
        self.stage("arch", remove=["quiz-me"])
        self.set_unit("arch", returned=True)
        self.assertIn("pricing/SKILL.md line 8", self.refused("arch"))


class IgnoredText(Base):
    def test_a_git_ignored_callers_text_reaches_neither_the_history_nor_a_page(self):
        self.git(".claude/skills/pricing/\nCLAUDE.local.md\n")
        self.add_skill("pricing", body=f"Run /quiz-me first. {MARKER}\n")
        write(self.project / "CLAUDE.local.md", f"Use /quiz-me to start. {MARKER}\n")
        self.stage("arch", remove=["quiz-me"])

        p = self.apply_reviewed("arch")

        self.assertEqual(p.returncode, 0, p.stderr)
        left = self.record(self.only_entry())["callers"]["left"]
        self.assertEqual(sorted((x["file"], x["line"]) for x in left),
                         [(".claude/skills/pricing/SKILL.md", 8), ("CLAUDE.local.md", 1)])
        self.assertTrue(all("text" not in x for x in left))
        self.assertNotIn(MARKER, self.history_and_pages())
        self.assertNotIn(MARKER, (self.only_entry() / "unit" / "CALLERS.md").read_text())


class Listed(Base):
    def test_a_tool_folder_alone_is_listed_without_any_acceptance(self):
        write(self.project / ".claude" / "CLAUDE.md", "Use /quiz-me to start.\n")
        self.stage("arch", remove=["quiz-me"])
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("accepted", self.record(self.only_entry())["callers"])

    def test_another_tools_skills_folder_is_listed(self):
        write(self.project / ".agents" / "skills" / "x" / "SKILL.md", skill_md("x", "Run /quiz-me first.\n"))
        self.stage("arch", remove=["quiz-me"])
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stderr)
        left = self.record(self.only_entry())["callers"]["left"]
        self.assertEqual([(x["file"], x["line"]) for x in left], [(".agents/skills/x/SKILL.md", 8)])
        self.assertIn("another tool", left[0]["why"])

    def test_a_project_file_is_never_a_caller(self):
        write(self.project / "README.md", "Run /quiz-me first.\n")
        self.stage("arch", remove=["quiz-me"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)


class Untested(Base):
    def test_the_frontmatter_name_is_a_name_that_goes(self):
        write(self.live / "quiz-me" / "SKILL.md", skill_md("quiz-me-skill", 'Call the Skill tool with "interview".\n'))
        self.add_skill("pricing", body="Use the quiz-me-skill skill first.\n")
        self.stage("arch", remove=["quiz-me"])
        self.assertIn("quiz-me-skill (gone)", self.refused("arch"))

    def test_a_sibling_path_counts_only_at_its_exact_depth(self):
        write(self.live / "pricing" / "SKILL.md", skill_md("pricing"))
        write(self.live / "pricing" / "references" / "a.md", "Read ../quiz-me/SKILL.md.\n")
        self.stage("arch", remove=["quiz-me"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.add_skill("quiz-me", body="x\n")
        write(self.live / "pricing" / "references" / "a.md", "Read ../../quiz-me/SKILL.md.\n")
        self.stage("arch2", remove=["quiz-me"])
        self.assertIn("pricing/references/a.md line 1", self.refused("arch2"))

    def test_a_refusal_names_thirty_lines_and_counts_the_rest(self):
        self.add_skill("pricing", body="".join("Run /quiz-me first.\n" for _ in range(35)))
        self.stage("arch", remove=["quiz-me"])
        out = self.refused("arch")
        self.assertEqual(out.count("(quiz-me)\n"), 30)
        self.assertIn("and 5 more", out)

    def test_a_pending_caller_changed_by_hand_still_reads_as_changed_after_a_unit_edits_it(self):
        self.add_skill("foo")
        self.add_skill("other")
        self.add_skill("pricing", body="Run /foo first.\n")
        self.ok("scan", "--home", self.home, "--live", self.live, "--record")
        md = self.live / "pricing" / "SKILL.md"
        md.write_text(md.read_text() + "A hand change.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-foo", "--skill", "foo", "--as", "fa-foo")
        write(self.home / "staging" / "adopt-foo" / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["foo"]}))
        self.write_overlap(self.home / "staging" / "adopt-foo", {"foo"})
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.assertEqual(self.scan()[("live", "pricing")]["status"], "changed")

    def test_a_caller_rewritten_then_archived_comes_back_as_its_tool_wrote_it_and_reads_unchanged(self):
        self.add_skill("foo")
        self.add_skill("other")
        original = skill_md("pricing", "Run /foo first.\n")
        write(self.live / "pricing" / "SKILL.md", original)
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-foo", "--skill", "foo", "--as", "fa-foo")
        write(self.home / "staging" / "adopt-foo" / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["foo"]}))
        self.write_overlap(self.home / "staging" / "adopt-foo", {"foo"})
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.stage("arch", remove=["pricing"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        write(self.live / "pricing" / "SKILL.md", original)  # its tool puts back its own text
        self.assertTrue(self.scan()[("live", "pricing")]["returned"]["unchanged"])


class BreakagePassTwo(Base):
    """The gates the second breakage pass found untested."""

    def adopt_staged(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.write_overlap(stage, {skill})
        return stage

    def test_a_units_page_without_callers_md_is_refused(self):
        self.add_skill("pricing", body="Use /quiz-me to start.\n")
        self.stage("arch", remove=["quiz-me"], edits={".claude/skills/pricing/SKILL.md":
                                                      skill_md("pricing", "Use /interview to start.\n")})
        self.review("arch", *self.unit_doc("arch"), "--diff", "p", self.live / "pricing" / "SKILL.md",
                    self.home / "staging" / "arch" / "edits" / ".claude" / "skills" / "pricing" / "SKILL.md")
        record = self.home / "reviews" / "arch" / "r1.json"
        data = json.loads(record.read_text())
        data["files"] = {k: v for k, v in data["files"].items() if not k.endswith("CALLERS.md")}
        record.write_text(json.dumps(data))
        self.feedback("arch")
        p = self.apply("arch", "--review", "arch")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("CALLERS.md", p.stderr)

    def test_any_other_edit_of_a_pending_caller_needs_its_own_yes(self):
        self.add_skill("other")
        self.add_skill("pricing", body='Call the Skill tool with "quiz-me".\n')
        self.adopt_staged("quiz-me")
        edit = self.home / "staging" / "adopt-quiz-me" / "edits" / ".claude" / "skills" / "pricing" / "SKILL.md"
        edit.write_text(edit.read_text() + "One more rule.\n")
        p = self.apply("adopt-quiz-me", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--edits-approved-in-chat", p.stderr)
        p = self.apply("adopt-quiz-me", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes to that edit")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_an_ignored_skill_whose_ignore_rule_is_not_a_skills_path_is_said_to_be_uncovered(self):
        self.git("quiz-me/\n")
        self.add_skill("other")
        self.adopt_staged("quiz-me")
        self.approve_spec("adopt-quiz-me")
        p = self.apply_reviewed("adopt-quiz-me")
        self.assertEqual(p.returncode, 0, p.stderr)
        html = next((self.home / "history").rglob("adopt-quiz-me-diff/r1.html")).read_text()
        self.assertIn("the live fa-quiz-me is no longer covered by the old ignore rule.", html)

    def test_the_returned_chat_route_knows_the_version_a_caller_edit_replaced(self):
        self.add_skill("foo")
        self.add_skill("other")
        original = skill_md("pricing", "Run /foo first.\n")
        write(self.live / "pricing" / "SKILL.md", original)
        self.adopt_staged("foo")
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.stage("arch", remove=["pricing"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        write(self.live / "pricing" / "SKILL.md", original)
        self.stage("again", remove=["pricing"])
        self.set_unit("again", returned=True)
        p = self.apply("again", "--approved-in-chat", "yes, remove it again")
        self.assertEqual(p.returncode, 0, p.stderr)
