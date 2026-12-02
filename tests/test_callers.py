"""A unit that takes a skill's name away leaves nothing calling that name: every certain reference to it (the rule
in renames.py) in a skill in LIVE, the manual's or a pending one, or in an instructions file, is rewritten by the
unit's edits or accepted by the person by name. Checked when the review page is built and again by `apply`;
likely mentions and files no unit may edit are listed, never refused."""
import json

from support import SUMMARY, Sandbox, in_layouts, write

FULL = "Ask one question at a time until the plan holds.\n"
SHORTCUT = 'Call the Skill tool with "interview".\n'
ACCEPT = [{"name": "quiz-me", "reason": "Nobody uses the pricing skill any more."}]


class Callers(Sandbox):
    def set_unit(self, unit, **extra):
        path = self.home / "staging" / unit / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def pricing(self, rel=None):
        return rel or f"{self.DOTDIR}/skills/pricing/SKILL.md"

    def refused(self, unit):
        """The message that stopped the unit: at its page, or at `apply`. Nothing of it was applied."""
        try:
            p = self.apply_reviewed(unit)
        except AssertionError as e:
            return str(e)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        return p.stderr


@in_layouts(".agents")
class ArchiveOfAShortcut(Callers):
    def setUp(self):
        super().setUp()
        self.add_skill("interview", body=FULL)
        self.add_skill("quiz-me", body=SHORTCUT)
        self.add_skill("pricing", body="Run /quiz-me first, then list the prices.\n")
        self.stage("arch", remove=["quiz-me"])

    def test_refused_while_a_pending_skill_still_calls_it(self):
        out = self.refused("arch")

        self.assertIn(f"{self.pricing()} line 8", out)
        self.assertIn("quiz-me (gone)", out)
        self.assertIn("accepted_callers", out)
        self.assertTrue((self.live / "quiz-me").is_dir())

    def test_apply_refuses_a_caller_that_appeared_after_the_page(self):
        edit = write(self.home / "staging" / "arch" / "edits" / self.pricing(),
                     (self.live / "pricing" / "SKILL.md").read_text().replace("/quiz-me", "/interview"))
        self.review("arch", *self.unit_doc("arch"), "--diff", "pricing", self.live / "pricing" / "SKILL.md", edit)
        self.feedback("arch")
        self.add_skill("later", body="Run /quiz-me first.\n")

        p = self.apply("arch", "--review", "arch")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn(f"{self.DOTDIR}/skills/later/SKILL.md line 8", p.stderr)
        self.assertTrue((self.live / "quiz-me").is_dir())

    def test_the_review_page_is_refused_too(self):
        p = self.tool("review", "--home", self.home, "--id", "arch", "--title", "Archive", "--summary", *SUMMARY,
                      "--no-open", *self.unit_doc("arch"))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(self.pricing(), p.stderr)
        self.assertFalse((self.home / "reviews" / "arch").exists())

    def test_passes_with_an_edit_that_calls_the_skill_it_called(self):
        write(self.home / "staging" / "arch" / "edits" / self.pricing(),
              (self.live / "pricing" / "SKILL.md").read_text().replace("/quiz-me", "/interview"))

        p = self.apply_reviewed("arch")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "quiz-me").exists())
        self.assertIn("Run /interview first", (self.live / "pricing" / "SKILL.md").read_text())
        self.assertNotIn("callers", json.loads(p.stdout))

    def test_passes_when_the_person_accepts_the_name(self):
        self.set_unit("arch", accepted_callers=ACCEPT)

        p = self.apply_reviewed("arch")

        self.assertEqual(p.returncode, 0, p.stderr)
        record = self.record(self.only_entry())
        self.assertEqual(record["callers"]["accepted"], ACCEPT)
        self.assertIn("Run /quiz-me first", (self.live / "pricing" / "SKILL.md").read_text())

    def test_accepting_a_name_the_unit_does_not_take_away_is_refused(self):
        self.set_unit("arch", accepted_callers=[*ACCEPT, {"name": "interview", "reason": "It stays as it is."}])
        out = self.refused("arch")
        self.assertIn("interview", out)
        self.assertIn("does not take away", out)

    def test_an_acceptance_without_the_persons_reason_is_refused(self):
        self.set_unit("arch", accepted_callers=[{"name": "quiz-me", "reason": "ok"}])
        self.assertIn("accepted_callers", self.refused("arch"))

    def test_a_likely_mention_does_not_block(self):
        (self.live / "pricing" / "SKILL.md").write_text("---\nname: pricing\ndescription: Prices.\n---\n\n"
                                                         "Then quiz-me runs, by Skill(quiz-me).\n")
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_an_instructions_file_is_checked(self):
        write(self.project / "AGENTS.md", "Use /quiz-me to start.\n")
        self.assertIn("AGENTS.md line 1", self.refused("arch"))

    def test_a_file_no_unit_may_edit_is_listed_not_refused(self):
        self.set_unit("arch", accepted_callers=ACCEPT)
        write(self.project / ".claude" / "CLAUDE.md", "Use /quiz-me to start.\n")

        p = self.apply_reviewed("arch")

        self.assertEqual(p.returncode, 0, p.stderr)
        left = self.record(self.only_entry())["callers"]["left"]
        self.assertEqual([(x["file"], x["line"]) for x in left], [(".claude/CLAUDE.md", 1)])

    def test_a_git_ignored_pending_caller_is_listed_not_refused(self):
        import subprocess
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", f"{self.DOTDIR}/skills/pricing/\n")

        p = self.apply_reviewed("arch")

        self.assertEqual(p.returncode, 0, p.stderr)
        left = self.record(self.only_entry())["callers"]["left"]
        self.assertEqual([(x["file"], x["line"]) for x in left], [(self.pricing(), 8)])
        self.assertIn("ignored by git", left[0]["why"])

    def test_a_skill_this_unit_also_removes_is_not_a_caller(self):
        self.stage("both", remove=["quiz-me", "pricing"])
        p = self.apply_reviewed("both")
        self.assertEqual(p.returncode, 0, p.stderr)


@in_layouts(".agents")
class Merge(Callers):
    def setUp(self):
        super().setUp()
        self.add_skill("fa-a")
        self.add_skill("b")
        self.add_skill("pricing", body="Use the b skill for this.\n")

    def test_a_caller_of_the_absorbed_skill_is_refused_then_passes_with_an_edit(self):
        self.stage("merge", "fa-a", remove=["fa-a", "b"])
        out = self.refused("merge")
        self.assertIn(self.pricing(), out)
        self.assertIn("b (now fa-a)", out)  # the skill it went into, the name to call instead

        write(self.home / "staging" / "merge" / "edits" / self.pricing(),
              (self.live / "pricing" / "SKILL.md").read_text().replace("the b skill", "the fa-a skill"))
        p = self.apply_reviewed("merge")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_staged_skill_itself_may_not_call_a_vanished_name(self):
        (self.live / "pricing").rename(self.root / "pricing")
        self.stage("merge", "fa-a", body="Then run /b to finish.\n", remove=["fa-a", "b"])
        self.assertIn("staging/merge/fa-a/SKILL.md", self.refused("merge"))


@in_layouts(".agents")
class RenameOnAYes(Callers):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")
        self.add_skill("other")
        self.add_skill("pricing", body="Run /foo first.\n")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

    def test_a_pending_caller_is_refused_with_the_new_name(self):
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(self.pricing(), p.stderr)
        self.assertIn("fa-foo", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())

    def test_passes_with_the_edit_and_its_own_yes(self):
        write(self.home / "staging" / "adopt-foo" / "edits" / self.pricing(),
              (self.live / "pricing" / "SKILL.md").read_text().replace("/foo", "/fa-foo"))
        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes, that edit")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("/fa-foo", (self.live / "pricing" / "SKILL.md").read_text())


class ReturnedArchive(Callers):
    def test_archiving_a_returned_copy_again_is_not_held_up_by_its_callers(self):
        self.add_skill("gen")
        self.stage("arch-gen", remove=["gen"])
        self.assertEqual(self.apply_reviewed("arch-gen").returncode, 0)
        self.add_skill("gen")
        self.add_skill("pricing", body="Run /gen first.\n")
        self.stage("again", remove=["gen"])
        self.set_unit("again", returned=True)

        p = self.apply("again", "--approved-in-chat", "yes, remove it again")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "gen").exists())
