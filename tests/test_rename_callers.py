"""Every unit that renames a skill gets its callers rewritten by the script, with the family's rule and zones: a
single adoption as it is staged (`stage --as`), a merge with `callers --id`. The yes in chat covers those rewrites
(the question lists them); any other edit still needs its own yes. A skill git ignores is never adopted, merged or
archived on a yes in chat: its page says at the top that its text goes into the committed history. The page of a unit
that takes a name away shows CALLERS.md first: the likely mentions in callers, then the calls miji does not change."""
import json
import subprocess

from support import SUMMARY, Sandbox, in_layouts, skill_md, write


class Base(Sandbox):
    def stage_cmd(self, unit, skill, *extra):
        return self.ok("stage", "--home", self.home, "--live", self.live, "--id", unit, "--skill", skill, *extra)

    def adopt_staged(self, skill, unit=None):
        unit = unit or f"adopt-{skill}"
        out = self.stage_cmd(unit, skill, "--as", f"fa-{skill}")
        stage = self.home / "staging" / unit
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.write_overlap(stage, {skill})
        return out

    def page_record(self, rid):
        return json.loads((self.home / "reviews" / rid / "r1.json").read_text())

    def git(self, ignore):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ignore)


@in_layouts(".agents")
class SingleAdoption(Base):
    def setUp(self):
        super().setUp()
        self.add_skill("foo", body="Do foo. Run /foo when it changes.\n")
        self.add_skill("pricing", body='Call the Skill tool with "foo".\n')
        self.add_skill("other")
        self.add_skill("fa-ship", body="Ship once you run /foo and it passes.\n")
        self.stage("adopt-ship", "fa-ship", body="Ship once you run /foo and it passes.\n", remove=["fa-ship"])
        self.assertEqual(self.apply("adopt-ship", "--approved-in-chat", "yes").returncode, 0)

    def test_stage_rewrites_the_skill_and_its_callers(self):
        out = self.adopt_staged("foo")

        staged = (self.home / "staging" / "adopt-foo" / "fa-foo" / "SKILL.md").read_text()
        self.assertIn("Run /fa-foo when it changes.", staged)
        self.assertEqual(sorted(e["path"] for e in out["pending_callers"]), [f"{self.DOTDIR}/skills/pricing/SKILL.md"])
        self.assertEqual(sorted(e["path"] for e in out["edits"]), [f"{self.DOTDIR}/skills/fa-ship/SKILL.md"])
        self.assertEqual(out["lines_changed"], 2)
        self.assertEqual([(r["file"], r["line"]) for r in out["rewritten"]], [("fa-foo/SKILL.md", 6), ("fa-foo/SKILL.md", 8)])  # its heading and its call
        self.assertIn('"fa-foo"', (self.home / "staging" / "adopt-foo" / "edits" / self.DOTDIR / "skills" / "pricing"
                                   / "SKILL.md").read_text())

    def test_the_yes_in_chat_covers_the_rewrites_of_callers_even_in_the_manual(self):
        self.adopt_staged("foo")

        p = self.apply("adopt-foo", "--approved-in-chat", "yes, adopt it")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("/fa-foo", (self.live / "fa-ship" / "SKILL.md").read_text())
        self.assertIn('"fa-foo"', (self.live / "pricing" / "SKILL.md").read_text())
        self.assertIn("rewrites", json.loads(p.stdout)["approval"]["edits"])

    def test_any_other_edit_still_needs_its_own_yes(self):
        self.adopt_staged("foo")
        edit = self.home / "staging" / "adopt-foo" / "edits" / self.DOTDIR / "skills" / "pricing" / "SKILL.md"
        edit.write_text(edit.read_text() + "And a new rule.\n")
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--review", p.stderr)  # it edits a skill of the manual beyond the rename: a page

    def test_staging_again_changes_nothing(self):
        self.adopt_staged("foo")
        again = self.stage_cmd("adopt-foo", "foo", "--as", "fa-foo")
        self.assertFalse(again["copied"])

    def test_a_name_ending_in_spec_with_callers(self):
        self.add_skill("to-spec", body="Spec it.\n")
        self.add_skill("talk", body="Then run /to-spec.\n")
        self.adopt_staged("to-spec")
        p = self.apply("adopt-to-spec", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("/fa-to-spec", (self.live / "talk" / "SKILL.md").read_text())


@in_layouts(".agents")
class Merge(Base):
    def setUp(self):
        super().setUp()
        self.add_skill("fa-a")
        self.add_skill("b")
        self.add_skill("pricing", body="Use the b skill for this.\n")
        self.stage("merge", "fa-a", body="Run /b to finish.\n", remove=["fa-a", "b"])

    def test_callers_rewrites_calls_to_the_absorbed_skill_to_the_absorbing_one(self):
        out = self.ok("callers", "--home", self.home, "--live", self.live, "--id", "merge")

        self.assertEqual(out["renamed"], {"b": "fa-a"})
        merged = self.home / "staging" / "merge" / "fa-a" / "SKILL.md"
        self.assertIn("Run /b to finish.", merged.read_text())  # never turned into a call to itself
        self.assertEqual([(x["line"], x.get("in_the_staged_skill")) for x in out["likely_in_callers"]], [(8, True)])
        self.assertEqual([e["path"] for e in out["pending_callers"]], [f"{self.DOTDIR}/skills/pricing/SKILL.md"])
        merged.write_text(merged.read_text().replace("Run /b to finish.", "Finish the job."))
        p = self.apply_reviewed("merge")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("the fa-a skill", (self.live / "pricing" / "SKILL.md").read_text())

    def test_the_refusal_names_the_command(self):
        try:
            self.apply_reviewed("merge")
        except AssertionError as e:
            self.assertIn("callers --id merge", str(e))
        else:
            self.fail("not refused")


class IgnoredSkill(Base):
    def setUp(self):
        super().setUp()
        self.git(".claude/skills/secret/\n")
        self.add_skill("secret", body="Keep this to myself.\n")
        self.add_skill("other")
        self.add_skill("third")

    def test_scan_says_git_ignores_it(self):
        skills = self.scan()
        self.assertTrue(skills[("live", "secret")]["git_ignored"])
        self.assertFalse(skills[("live", "other")]["git_ignored"])

    def test_it_is_never_adopted_on_a_yes_in_chat(self):
        self.adopt_staged("secret")
        p = self.apply("adopt-secret", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("git ignores .claude/skills/secret/SKILL.md", p.stderr)
        self.assertFalse((self.home / "history").exists() and any((self.home / "history").iterdir()))
        self.assertTrue((self.live / "secret").is_dir())

    def test_its_page_says_so_at_the_top_and_then_it_applies(self):
        self.adopt_staged("secret")
        p = self.apply_reviewed("adopt-secret")
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.home / "history" / json.loads(p.stdout)["entry"]
        record = json.loads((entry / "reviews" / "adopt-secret-diff" / "r1.json").read_text())
        self.assertEqual(record["ignored_notice"], [".claude/skills/secret/SKILL.md"])
        html = (entry / "reviews" / "adopt-secret-diff" / "r1.html").read_text()
        self.assertIn("keeps the live fa-secret ignored.", html)
        self.assertIn("secret is ignored by git: approving puts its text into MIJIDIR/history/, which is committed", html)
        self.assertIn("fa-secret", (self.project / ".gitignore").read_text())

    def test_a_page_built_without_the_notice_is_refused(self):
        self.adopt_staged("secret")
        self.approve_spec("adopt-secret")
        stage = self.home / "staging" / "adopt-secret"
        self.review("adopt-secret-diff", *self.unit_doc("adopt-secret"),
                    *[x for f in sorted((stage / "fa-secret").rglob("*")) if f.is_file() for x in ("--added", f.name, f)],
                    *[x for f in sorted((self.live / "secret").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)],
                    "--diff", ".gitignore", self.project / ".gitignore", stage / "edits" / ".gitignore")
        record = self.home / "reviews" / "adopt-secret-diff" / "r1.json"
        data = json.loads(record.read_text())
        data.pop("ignored_notice")
        record.write_text(json.dumps(data))
        self.feedback("adopt-secret-diff")
        p = self.apply("adopt-secret", "--review", "adopt-secret-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("git ignores", p.stderr)

    def test_an_archive_takes_the_page_too(self):
        self.stage("arch", remove=["secret"])
        p = self.apply("arch", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)


@in_layouts(".agents")
class CallersPage(Base):
    def setUp(self):
        super().setUp()
        self.add_skill("quiz-me", body='Call the Skill tool with "interview".\n')
        self.add_skill("pricing", body="Run /quiz-me first. Then quiz-me, by Skill(quiz-me).\n")
        write(self.project / ".claude" / "CLAUDE.md", "Use /quiz-me to start.\n")
        self.stage("arch", remove=["quiz-me"])
        write(self.home / "staging" / "arch" / "edits" / f"{self.DOTDIR}/skills/pricing/SKILL.md",
              (self.live / "pricing" / "SKILL.md").read_text().replace("Run /quiz-me", "Run /interview"))

    def test_callers_md_is_shown_first_with_likely_lines_then_what_miji_does_not_change(self):
        self.review("arch", *self.unit_doc("arch"))
        html = (self.home / "reviews" / "arch" / "r1.html").read_text()
        callers = (self.home / "staging" / "arch" / "CALLERS.md").read_text()
        self.assertLess(callers.index("Likely mentions"), callers.index("not changed by miji"))
        self.assertIn(f"`{self.DOTDIR}/skills/pricing/SKILL.md` line 8", callers)
        self.assertIn("`.claude/CLAUDE.md` line 1", callers)
        self.assertIn("Use /quiz-me to start.", callers)
        self.assertIn("Likely mentions in callers", html)
        record = self.page_record("arch")
        self.assertTrue(next(iter(record["files"])).endswith("arch/CALLERS.md"), record["files"])


MARKER = "OKAPI-PRIVATE-4410"


class IgnoredRoutes(Base):
    """One check where apply copies files into the entry, whatever route the text takes."""

    def history_text(self):
        root = self.home / "history"
        return "\n".join(f.read_text(errors="replace") for f in root.rglob("*") if f.is_file()) if root.is_dir() else ""

    def refused_in_chat_then_named_on_the_page(self, unit, named):
        p = self.apply(unit, "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(named, p.stderr)
        self.assertNotIn(MARKER, self.history_text())
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stderr)
        record = json.loads((self.home / "history" / json.loads(p.stdout)["entry"] / "reviews" / f"{unit}-diff"
                             / "r1.json").read_text()) if (self.home / "history" / json.loads(p.stdout)["entry"]
                                                           / "reviews" / f"{unit}-diff").is_dir() else \
            json.loads((self.home / "history" / json.loads(p.stdout)["entry"] / "reviews" / unit / "r1.json").read_text())
        self.assertIn(named, record["ignored_notice"])

    def test_a_tracked_skill_holding_one_ignored_file(self):
        self.git("*.secret\n")
        self.add_skill("foo")
        self.add_skill("other")
        self.add_skill("third")
        write(self.live / "foo" / "notes.secret", f"{MARKER}\n")
        self.adopt_staged("foo")
        self.refused_in_chat_then_named_on_the_page("adopt-foo", ".claude/skills/foo/notes.secret")

    def test_a_linked_skill_leading_to_an_ignored_folder_staged_with_resolve_link(self):
        self.git("vendor/\n")
        write(self.project / "vendor" / "notes" / "SKILL.md", skill_md("notes", f"Notes. {MARKER}\n"))
        (self.live / "notes").symlink_to(self.project / "vendor" / "notes", target_is_directory=True)
        self.add_skill("other")
        self.add_skill("third")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-notes", "--skill", "notes",
                "--as", "fa-notes", "--resolve-link")
        stage = self.home / "staging" / "adopt-notes"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["notes"]}))
        self.write_overlap(stage, {"notes"})
        self.refused_in_chat_then_named_on_the_page("adopt-notes", "vendor/notes/SKILL.md")

    def test_an_agent_staged_edit_of_an_ignored_instructions_file(self):
        self.git("CLAUDE.local.md\n")
        write(self.project / "CLAUDE.local.md", f"Notes. {MARKER}\n")
        self.add_skill("gone")
        self.stage("arch", remove=["gone"], edits={"CLAUDE.local.md": f"Notes changed. {MARKER}\n"})
        self.review("arch", *self.unit_doc("arch"), "--diff", "local", self.project / "CLAUDE.local.md",
                    self.home / "staging" / "arch" / "edits" / "CLAUDE.local.md")
        record = self.home / "reviews" / "arch" / "r1.json"
        self.assertEqual(json.loads(record.read_text())["ignored_notice"], ["CLAUDE.local.md"])
        data = json.loads(record.read_text())
        data.pop("ignored_notice")
        record.write_text(json.dumps(data))
        self.feedback("arch")
        p = self.apply("arch", "--review", "arch")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Nothing was copied", p.stderr)
        self.assertNotIn(MARKER, self.history_text())
        self.assertFalse((self.home / "history").exists() and any((self.home / "history").iterdir()))

    def test_a_copy_that_came_back_unchanged_needs_no_notice(self):
        self.git(".claude/skills/gen/\n")
        self.add_skill("gen")
        self.stage("arch", remove=["gen"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.add_skill("gen")
        self.stage("again", remove=["gen"])
        spec = self.home / "staging" / "again" / "UNIT.json"
        spec.write_text(json.dumps({**json.loads(spec.read_text()), "returned": True}))
        p = self.apply("again", "--approved-in-chat", "yes, remove it again")
        self.assertEqual(p.returncode, 0, p.stderr)
