"""Family batches, continued: a member's name is rewritten only where it refers to the skill (never in a URL, a
file name, a key or a command line), project files outside skill folders only where the mention is marked as a
skill, every other mention listed as left as is; nothing is written before every member is checked; a batch that
stopped part way is resumed; and the approval is kept in every member's entry."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from argparse import Namespace
from unittest import mock

from support import SCRIPTS, Sandbox, in_layouts, skill_md, write
from test_family import FamilyFlow

CR_SKILL = ("---\nname: code-review\ndescription: Reviews code after lint-pass.\nallowed-tools: Bash(code-review:*)\n---\n\n"
            "# code-review\n\n"
            "See https://github.com/acme/code-review for the docs.\n"
            "Run `npm run code-review` first.\n"
            "Then run /code-review before the diff; the code-review skill checks style with lint-pass.\n"
            "Notes: [notes](code-review.md)\n"
            "```bash\ncode-review --fix\n```\n")
CR_SCRIPT = "import subprocess\nsubprocess.run(['code-review', '--all'])\n"


class References(FamilyFlow):
    MEMBERS = ("lint-pass", "code-review")

    def setUp(self):
        super().setUp()
        write(self.live / "code-review" / "SKILL.md", CR_SKILL)
        write(self.live / "code-review" / "scripts" / "run.py", CR_SCRIPT)
        self.add_skill("lint-pass", body="Called by /code-review.\n")
        write(self.project / "package.json", '{"scripts": {"code-review": "eslint ."}}\n')
        write(self.project / "web" / "style.css", ".code-review { color: red; }\n")
        self.readme = ("[guide](code-review.md)\nUse the code-review skill for reviews.\nRun /code-review.\n"
                       f"Its files: {self.DOTDIR}/skills/code-review/SKILL.md\n")
        write(self.project / "README.md", self.readme)

    def staged_members(self):
        out = self.family(*self.MEMBERS)
        self.overlap()
        return out

    def test_inside_a_member_only_what_is_certainly_the_skill_is_renamed(self):
        self.staged_members()
        text = self.staged("code-review")
        self.assertEqual(text, CR_SKILL.replace("name: code-review", "name: fa-code-review")
                         .replace("# code-review", "# fa-code-review")
                         .replace("Then run /code-review before the diff; the code-review skill",
                                  "Then run /fa-code-review before the diff; the fa-code-review skill"))
        self.assertEqual(self.staged("code-review", "scripts/run.py"), CR_SCRIPT)

    def test_a_project_file_only_in_a_path_into_the_skills_folder(self):
        out = self.staged_members()
        self.assertEqual({e["path"] for e in out["edits"]} & {"package.json", "web/style.css"}, set())
        readme = next(self.home.glob("staging/*/edits/README.md")).read_text()
        self.assertEqual(readme, self.readme.replace("skills/code-review/", "skills/fa-code-review/"))

    def test_every_other_mention_is_listed_by_file_with_its_zone(self):
        out = self.staged_members()
        left = {g["file"]: g for g in out["left_as_is"]}

        for name in ("package.json", "web/style.css", "README.md", "code-review/SKILL.md",
                     "code-review/scripts/run.py"):
            self.assertIn(name, left)
        self.assertIn("Called by /fa-code-review.", self.staged("lint-pass"))  # "called by" invokes it
        skill = left["code-review/SKILL.md"]
        self.assertEqual({(x["line"], x["zone"]) for x in skill["lines"]} >= {(3, "frontmatter"), (9, "prose")}, True)
        self.assertNotIn(2, [x["line"] for x in skill["lines"]])  # the name line is set by the stage
        self.assertEqual(left["README.md"]["lines"][0]["zone"], "project")
        self.assertEqual(out["left_as_is_total"], sum(g["count"] for g in out["left_as_is"]))

    def test_the_page_shows_the_likely_mentions_and_what_is_left_for_a_follow_up(self):
        self.staged_members()
        self.page()

        files = json.loads((self.home / "reviews" / "fam-diff" / "r1.json").read_text())["files"]
        left = (self.home / "staging" / "fam" / "LEFT.md").read_text()
        later = (self.home / "staging" / "fam" / "FOLLOWUP.md").read_text()
        self.assertTrue(any(k.endswith("LEFT.md") for k in files) and any(k.endswith("FOLLOWUP.md") for k in files))
        self.assertIn("Mentions left as they are", left)
        self.assertIn("checks style with lint-pass", left)
        self.assertNotIn("package.json", left)
        self.assertIn("Left for a follow-up", later)
        self.assertIn("description: Reviews code after lint-pass.", later)
        self.assertIn("README.md", later)

    def test_the_left_and_follow_up_pages_are_rebuilt_with_the_page(self):
        self.staged_members()
        md = self.home / "staging" / "fam-fa-code-review" / "fa-code-review" / "SKILL.md"
        md.write_text(md.read_text().replace("checks style with lint-pass", "checks style with fa-lint-pass"))
        self.assertIn("checks style with lint-pass", (self.home / "staging" / "fam" / "LEFT.md").read_text())

        self.page()

        left = (self.home / "staging" / "fam" / "LEFT.md").read_text()
        later = (self.home / "staging" / "fam" / "FOLLOWUP.md").read_text()
        self.assertNotIn("checks style with lint-pass", left)
        self.assertIn("Reviews code after lint-pass", later)
        self.assertIn("README.md", later)

    def test_a_frontmatter_mention_is_left_for_a_follow_up_only_when_marked_as_a_name(self):
        self.add_skill("test", body="Called by /lint-pass.\n")
        write(self.live / "lint-pass" / "SKILL.md",
              "---\nname: lint-pass\ndescription: A test skill. Run /test first.\n---\n\nUse /test.\n")
        write(self.live / "code" / "SKILL.md", "---\nname: code\ndescription: A test skill.\n---\n\nx\n")
        self.family("lint-pass", "test", batch="t")
        later = (self.home / "staging" / "t" / "FOLLOWUP.md").read_text()
        self.assertIn("Run /test first", later)
        self.assertNotIn("code/SKILL.md", later)
        self.assertNotIn("test/SKILL.md", later)

    def test_a_common_word_does_not_flood_the_output(self):
        write(self.project / "docs" / "many.md", "".join(f"code-review number {i}\n" for i in range(40)))
        out = self.staged_members()
        many = next(g for g in out["left_as_is"] if g["file"] == "docs/many.md")
        self.assertEqual((many["count"], len(many["lines"]), many["more"]), (40, 5, 35))

    def test_git_ignored_and_build_folders_are_skipped_and_counted(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True, env=self.env)
        write(self.project / ".gitignore", "generated/\n")
        for rel in ("generated/a.md", "generated/b.md", "dist/notes.md", "node_modules/x/notes.md"):
            write(self.project / rel, f"See {self.DOTDIR}/skills/code-review/.\n")

        out = self.staged_members()

        files = {e["path"] for e in out["edits"]} | {g["file"] for g in out["left_as_is"]}
        self.assertFalse(any(f.startswith(("generated/", "dist/", "node_modules/")) for f in files), files)
        searched = {x["folder"]: (x["why"], x["files"]) for x in out["not_searched"]}
        self.assertEqual(searched["generated"], ("ignored by git", 2))
        self.assertEqual(searched["dist"], ("build folder", 1))
        self.assertEqual(searched["node_modules"], ("build folder", 1))

    def test_files_too_large_or_not_text_that_name_a_member_are_listed(self):
        write(self.project / "big.md", "x" * 1_100_000 + "\nUse the code-review skill.\n")
        (self.project / "latin1.txt").write_bytes("caf\xe9 code-review\n".encode("latin-1"))
        (self.project / "other.bin").write_bytes(b"\xff\xfe nothing to see\n")

        out = self.staged_members()

        self.assertEqual(sorted(x["file"] for x in out["not_read"]), ["big.md", "latin1.txt"])

    def test_the_batch_applies_what_stage_wrote(self):
        self.staged_members()
        self.approve()
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("https://github.com/acme/code-review", (self.live / "fa-code-review" / "SKILL.md").read_text())

    def test_a_wrong_rewrite_removed_before_the_page_is_accepted(self):
        self.staged_members()
        readme = next(self.home.glob("staging/*/edits/README.md"))
        readme.write_text(self.readme)  # the whole edit undone: it changes nothing now, so it goes
        self.assertIn("changes nothing", self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam",
                                                   "--title", "F", "--summary", "a", "b", "c", "--no-open").stderr)
        readme.unlink()
        self.approve()
        self.assertEqual(self.apply_batch().returncode, 0)

    def test_a_rewrite_the_agent_adds_in_a_skill_is_shown_as_added_and_accepted(self):
        self.staged_members()
        md = self.home / "staging" / "fam-fa-code-review" / "fa-code-review" / "SKILL.md"
        md.write_text(md.read_text().replace("checks style with lint-pass", "checks style with fa-lint-pass"))
        self.approve()

        added = (self.home / "staging" / "fam" / "ADDED.md").read_text()
        self.assertIn("added by the agent", added)
        self.assertIn("fa-lint-pass", added)
        self.assertEqual(self.apply_batch().returncode, 0)

    def test_a_rewrite_the_agent_adds_outside_skills_and_instructions_is_refused(self):
        self.staged_members()
        readme = next(self.home.glob("staging/*/edits/README.md"))
        readme.write_text(readme.read_text().replace("Use the code-review skill", "Use the fa-code-review skill"))
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                      "--summary", "a", "b", "c", "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("README.md", p.stderr)

    def test_a_frontmatter_rewrite_the_agent_adds_is_refused(self):
        self.staged_members()
        md = self.home / "staging" / "fam-fa-code-review" / "fa-code-review" / "SKILL.md"
        md.write_text(md.read_text().replace("after lint-pass", "after fa-lint-pass"))
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                      "--summary", "a", "b", "c", "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("own unit", p.stderr)


class SingleUnitAgrees(Sandbox):
    """The single adoption on a yes reads "only renamed" by the rule itself, with nothing added by hand."""

    def adopt(self, staged_body):
        self.add_skill("foo-bar", body="Docs at https://example.com/foo-bar. Run /foo-bar first. Then foo-bar.\n")
        self.stage("adopt", "fa-foo-bar", body=staged_body, remove=["foo-bar"])
        return self.apply("adopt", "--approved-in-chat", "yes")

    def test_a_url_rewritten_is_more_than_a_rename(self):
        p = self.adopt("Docs at https://example.com/fa-foo-bar. Run /fa-foo-bar first. Then foo-bar.\n")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SKILL.md", p.stderr)

    def test_a_rewrite_added_by_hand_is_more_than_a_rename_on_a_yes(self):
        p = self.adopt("Docs at https://example.com/foo-bar. Run /fa-foo-bar first. Then fa-foo-bar.\n")
        self.assertNotEqual(p.returncode, 0)

    def test_the_command_rewritten_is_a_rename(self):
        p = self.adopt("Docs at https://example.com/foo-bar. Run /fa-foo-bar first. Then foo-bar.\n")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_an_extra_file_is_more_than_a_rename(self):
        self.add_skill("foo-bar", body="Run /foo-bar.\n")
        stage = self.stage("adopt", "fa-foo-bar", body="Run /foo-bar.\n", remove=["foo-bar"])
        write(stage / "fa-foo-bar" / "notes.md", "extra\n")
        p = self.apply("adopt", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("notes.md", p.stderr)


class NoNameLine(FamilyFlow):
    MEMBERS = ("alpha-one", "beta-two")

    def test_a_member_without_a_name_line_is_staged_and_applied(self):
        write(self.live / "alpha-one" / "SKILL.md", "---\ndescription: First.\n---\n\nCalls beta-two.\n")
        write(self.live / "beta-two" / "SKILL.md", "Calls alpha-one. No frontmatter at all.\n")
        self.family(*self.MEMBERS)
        self.overlap()
        self.approve()

        p = self.apply_batch()

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("name: fa-beta-two", (self.live / "fa-beta-two" / "SKILL.md").read_text())

    def test_the_page_is_refused_for_a_member_changed_after_staging(self):
        for name, other in self.MEMBERS, self.MEMBERS[::-1]:
            self.add_skill(name, body=f"Calls {other}.\n")
        self.family(*self.MEMBERS)
        self.overlap()
        md = self.home / "staging" / "fam-fa-beta-two" / "fa-beta-two" / "SKILL.md"
        md.write_text(md.read_text() + "One more rule.\n")

        out = self.fails("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                         "--summary", "a", "b", "c", "--no-open")

        self.assertIn("own unit", out)
        self.assertFalse((self.home / "reviews" / "fam-diff").exists())


class NothingWrittenBeforeEveryMemberIsChecked(FamilyFlow):
    MEMBERS = ("alpha-one", "beta-two", "gamma-three")

    def test_a_link_in_the_third_member(self):
        for name in self.MEMBERS:
            self.add_skill(name, body="Calls alpha-one, beta-two and gamma-three.\n")
        (self.live / "gamma-three" / "elsewhere").symlink_to(self.root)

        self.assertIn("symbolic link", self.family_fails(*self.MEMBERS))

        staging = self.home / "staging"
        self.assertFalse(staging.exists() and any(p.name != ".gitignore" for p in staging.iterdir()))
        (self.live / "gamma-three" / "elsewhere").unlink()
        self.family(*self.MEMBERS)


class CleanedUpAfterAFailedStage(FamilyFlow):
    def staging_left(self):
        root = self.home / "staging"
        return sorted(d.name for d in root.iterdir() if d.name.startswith("fam")) if root.is_dir() else []

    def test_a_refusal_after_writing_leaves_nothing_staged(self):
        md = self.live / "fa-ship" / "SKILL.md"
        md.write_text(md.read_text() + "Changed by hand.\n")  # an edit to it is refused until it is observed

        out = self.family_fails("plan", "code-review")

        self.assertIn("observe", out)
        self.assertEqual(self.staging_left(), [])

    def test_the_rename_check_runs_at_the_end_of_the_stage(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPTS))
        import batch as bt
        import family as fm
        a = Namespace(home=str(self.home), live=str(self.live), batch="fam", skill=["plan", "code-review"])
        with mock.patch.object(bt, "check_renames_only", side_effect=SystemExit("not only renamed")) as check, \
                mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}):
            with self.assertRaises(SystemExit):
                fm.cmd_family_stage(a)
        self.assertTrue(check.called)
        self.assertEqual(self.staging_left(), [])


class Resume(FamilyFlow):
    MEMBERS = ("alpha-one", "beta-two", "gamma-three")

    def setUp(self):
        super().setUp()
        for name in self.MEMBERS:
            self.add_skill(name, body="Calls alpha-one, beta-two and gamma-three.\n")
        self.family(*self.MEMBERS)
        self.overlap()
        self.approve()

    def apply_in_process_failing_on(self, nth):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPTS))
        import apply as ap
        import batch as bt
        real, calls = ap.commit, []

        def commit(*args, **kwargs):
            calls.append(1)
            if len(calls) == nth:
                raise SystemExit("disk full")
            return real(*args, **kwargs)

        a = Namespace(home=str(self.home), live=str(self.live), batch="fam", review="fam-diff",
                      approved_in_chat=None, standing=False, edits_approved_in_chat=None, risk=None,
                      risk_acknowledged=None, id=None)
        with mock.patch.object(ap, "commit", commit), mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}):
            with self.assertRaises(SystemExit) as stopped:
                bt.apply_batch(a, self.home, self.live.resolve(), self.project)
        return str(stopped.exception.code)

    def apply_in_process_failing_at_step(self, member, step):
        """apply --batch in this process, with one member's step `step` (apply.STEPS) failing as a disk would."""
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPTS))
        import apply as ap
        import batch as bt
        real = ap.do_step

        def do_step(name, plan, *rest):
            if plan["id"] == member and ap.STEPS.index(name) == step:
                raise OSError("injected failure")
            return real(name, plan, *rest)

        a = Namespace(home=str(self.home), live=str(self.live), batch="fam", review="fam-diff",
                      approved_in_chat=None, standing=False, edits_approved_in_chat=None, risk=None,
                      risk_acknowledged=None, id=None)
        with mock.patch.object(ap, "do_step", do_step), mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}):
            with self.assertRaises(SystemExit) as stopped:
                bt.apply_batch(a, self.home, self.live.resolve(), self.project)
        return str(stopped.exception.code)

    def test_a_member_stopped_before_anything_moved_is_retried_at_once(self):
        message = self.apply_in_process_failing_at_step("fam-fa-beta-two", 0)

        self.assertIn("run the same", message)
        p = self.apply_batch()  # straight away, in the same second
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([r["added"] for r in json.loads(p.stdout)["applied"]], ["fa-beta-two", "fa-gamma-three"])
        retried = json.loads(p.stdout)["applied"][0]["approval"]
        self.assertIn("retry_of", retried)

    def test_a_member_stopped_after_its_first_step_says_how_to_finish(self):
        message = self.apply_in_process_failing_at_step("fam-fa-beta-two", 2)

        self.assertNotIn("run the same", message)
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        for needle in ("fam-fa-beta-two", "before/", "by hand", "family stage"):
            self.assertIn(needle, p.stderr)
        self.assertNotIn("No staging folder", p.stderr)

    def test_a_batch_stopped_at_its_second_member_has_the_first_on_the_page(self):
        message = self.apply_in_process_failing_on(2)

        self.assertIn("disk full", message)
        page = (self.home / "CATALOG.md").read_text(encoding="utf-8")
        self.assertIn("### fa-alpha-one\n", page)
        self.assertNotIn("### fa-beta-two\n", page)

    def test_a_render_failure_on_a_stopped_batch_is_reported_and_the_stop_stands(self):
        (self.home / "CATALOG.md").unlink()  # written by the adoption the family set-up made
        (self.home / "CATALOG.md").mkdir()

        message = self.apply_in_process_failing_on(2)

        self.assertIn("disk full", message)
        self.assertIn("The catalog was not written", message)
        self.assertIn("apply --batch", message)
        applied = [self.record(e) for e in self.entries() if self.record(e).get("batch") == "fam"]
        self.assertEqual([(r["added"], r["state"]) for r in applied], [("fa-alpha-one", "complete")])

    def test_malformed_notes_on_a_stopped_batch_are_reported_and_the_stop_stands(self):
        # Arrange: notes that cannot be read, and the stop message as the batch makes it before any render
        (self.home / "catalog-notes.json").write_text("{not json", encoding="utf-8")
        sys.path.insert(0, str(SCRIPTS))
        import batch as bt
        made, real = [], bt.stopped
        spy = lambda *args: made.append(real(*args)) or made[-1]

        # Act
        with mock.patch.object(bt, "stopped", spy):
            message = self.apply_in_process_failing_on(2)

        # Assert: the same stop, a string (exit status 1), then the render error on a line of its own
        self.assertEqual(len(made), 1)
        stop, _, rest = message.partition("\n" + "The catalog was not written")
        self.assertEqual(stop, made[0])
        self.assertIn("disk full", stop)
        self.assertIn("catalog-notes.json", rest)
        applied = [self.record(e) for e in self.entries() if self.record(e).get("batch") == "fam"]
        self.assertEqual([(r["added"], r["state"]) for r in applied], [("fa-alpha-one", "complete")])

    def test_members_applied_under_another_approval_are_not_skipped(self):
        self.apply_in_process_failing_on(2)
        entry = next(e for e in self.entries() if self.record(e).get("id") == "fam-fa-alpha-one")
        record = self.record(entry)
        record["approval"]["nonce"] = "another-page"
        (entry / "ENTRY.json").write_text(json.dumps(record))

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fam-fa-alpha-one", p.stderr)

    def test_a_stopped_batch_says_what_is_live_and_resumes(self):
        message = self.apply_in_process_failing_on(3)

        self.assertIn("fa-alpha-one", message)
        self.assertIn("fa-beta-two", message)
        self.assertIn("disk full", message)
        self.assertIn("apply --batch", message)
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([r["added"] for r in json.loads(p.stdout)["applied"]], ["fa-gamma-three"])
        self.assertEqual(json.loads(p.stdout)["skipped"], ["fam-fa-alpha-one", "fam-fa-beta-two"])
        batch_entries = [e for e in self.entries() if self.record(e).get("batch") == "fam"]
        self.assertEqual(len(batch_entries), 3)
        self.assertFalse((self.home / "staging" / "fam").exists())
        self.assertFalse((self.home / "reviews" / "fam-diff").exists())

    def test_every_members_entry_holds_the_approval(self):
        self.assertEqual(self.apply_batch().returncode, 0)
        for entry in (e for e in self.entries() if self.record(e).get("batch") == "fam"):
            self.assertTrue((entry / "reviews" / "fam-diff" / "r1.json").is_file(), entry)
            self.assertTrue((entry / "reviews" / "fam-diff" / "r1.feedback.txt").is_file(), entry)
            self.assertTrue((entry / "batch" / "BATCH.json").is_file(), entry)


class TwoMembers(FamilyFlow):
    MEMBERS = ("alpha-one", "beta-two")

    def setUp(self):
        super().setUp()
        for name, other in (self.MEMBERS, self.MEMBERS[::-1]):
            self.add_skill(name, body=f"Calls {other}.\n")
        self.family(*self.MEMBERS)
        self.overlap()


class Approval(TwoMembers):
    def test_not_approved_is_refused(self):
        self.page()
        self.feedback("fam-diff", decision="changes")
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not approved", p.stderr)
        self.assertTrue((self.live / "alpha-one").is_dir())

    def test_a_member_of_another_kind_or_batch_is_refused(self):
        self.approve()
        path = self.home / "staging" / "fam-fa-beta-two" / "UNIT.json"
        unit = json.loads(path.read_text())
        for bad in ({**unit, "kind": "merge", "remove": ["beta-two", "other"]}, {**unit, "batch": "other"}):
            with self.subTest(bad=bad):
                path.write_text(json.dumps(bad))
                p = self.apply_batch()
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("a member of fam", p.stderr)
                self.assertTrue((self.live / "alpha-one").is_dir())

    def test_a_member_under_another_name_is_refused(self):
        self.approve()
        stage = self.home / "staging" / "fam-fa-beta-two"
        (stage / "fa-beta-two").rename(stage / "fa-beta-2")
        md = stage / "fa-beta-2" / "SKILL.md"
        md.write_text(md.read_text().replace("name: fa-beta-two", "name: fa-beta-2"))
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("own unit", p.stderr)
        self.assertTrue((self.live / "alpha-one").is_dir())


@in_layouts(".opencode")
class OtherLayout(TwoMembers):
    def test_applied(self):
        self.approve()
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-beta-two").is_dir())


class LinkedDotFolder(FamilyFlow):
    MEMBERS = ("alpha-one", "beta-two")

    def test_applied_when_the_dot_folder_is_a_link(self):
        real = self.root / "dotfiles" / "claude"
        real.parent.mkdir()
        shutil.move(str(self.project / self.DOTDIR), str(real))
        (self.project / self.DOTDIR).symlink_to(real)
        for name, other in (self.MEMBERS, self.MEMBERS[::-1]):
            self.add_skill(name, body=f"Calls {other}.\n")
        self.family(*self.MEMBERS)
        self.overlap()
        self.approve()

        p = self.apply_batch()

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-alpha-one").is_dir())


class SourceGoneAfterAStop(TwoMembers):
    def test_a_source_without_its_skill_md_is_refused_cleanly(self):
        self.approve()
        (self.live / "beta-two" / "SKILL.md").unlink()  # a removal that stopped part way

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("beta-two", p.stderr)
        self.assertTrue((self.live / "alpha-one").is_dir())


class LeftAsIsBudget(Sandbox):
    """The lines shown of what is left go to likely references first, across every file."""

    def test_likely_lines_are_shown_before_unlikely_ones(self):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPTS))
        import family as fm
        left = [{"file": f"docs/{i:02}.md", "line": n, "text": "a plan", "zone": "project", "likely": False}
                for i in range(30) for n in range(1, 6)]
        left += [{"file": f"skills/s{i}/SKILL.md", "line": 1, "text": "`plan`", "zone": "prose", "likely": True}
                 for i in range(50)]
        left += [{"file": "AGENTS.md", "line": n, "text": "/plan", "zone": "prose", "likely": True} for n in range(30)]

        out = {g["file"]: g for g in fm.grouped(left)}

        self.assertEqual(len(out["AGENTS.md"]["lines"]), 5)
        self.assertTrue(all(len(out[f"skills/s{i}/SKILL.md"]["lines"]) == 1 for i in range(50)))
        self.assertEqual(sum(len(g["lines"]) for g in out.values()), fm.LEFT_LINES_IN_ALL)
        self.assertEqual(out["AGENTS.md"]["more"], 25)


class AddedRewritesAtApply(TwoMembers):
    def record_file(self):
        return self.home / "reviews" / "fam-diff" / "r1.json"

    def test_a_batch_page_not_built_with_batch_is_refused(self):
        self.approve()
        record = json.loads(self.record_file().read_text())
        record.pop("batch")
        self.record_file().write_text(json.dumps(record))

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--batch", p.stderr)

    def test_added_rewrites_must_be_those_on_the_page(self):
        md = self.home / "staging" / "fam-fa-alpha-one" / "fa-alpha-one" / "SKILL.md"
        md.write_text(md.read_text().replace("Calls beta-two.", "Calls fa-beta-two."))
        self.approve()
        added = self.home / "staging" / "fam" / "ADDED.md"
        self.assertIn("fa-beta-two", added.read_text())
        added.write_text("# Rewrites added by the agent\n\nNone: every rewrite on this page was made by the rule.\n")
        record = json.loads(self.record_file().read_text())  # as a page built over this file would record it
        key = next(k for k in record["files"] if k.endswith("ADDED.md"))
        record["files"][key] = hashlib.sha256(added.read_bytes()).hexdigest()
        self.record_file().write_text(json.dumps(record))

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("ADDED.md", p.stderr)
        self.assertTrue((self.live / "alpha-one").is_dir())
