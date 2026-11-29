"""apply: approval tied to one page build and one unit, a history entry before anything is removed."""
import json
import subprocess
import sys
import unittest
import urllib.request

from support import SUMMARY, TOOL, Sandbox, in_layouts, write


@in_layouts(".opencode")
class Approval(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")
        self.staged = self.stage("adopt-foo", "fa-foo", remove=["foo"]) / "fa-foo" / "SKILL.md"
        self.approve_spec("adopt-foo")
        self.items = ("--diff", "fa-foo/SKILL.md", self.live / "foo" / "SKILL.md", self.staged,
                      *self.unit_doc("adopt-foo"))

    def apply_reviewed(self):
        return self.apply("adopt-foo", "--review", "adopt-foo-diff")

    def test_refuses_without_a_review_page(self):
        self.assertNotEqual(self.apply_reviewed().returncode, 0)
        self.assertTrue((self.live / "foo").is_dir())

    def test_refuses_without_approved_feedback(self):
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff", "changes-requested")

        p = self.apply_reviewed()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("approved", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())

    def test_refuses_when_a_later_round_is_not_approved(self):
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff")
        self.review("adopt-foo-diff", *self.items, round_no=2)

        self.assertNotEqual(self.apply_reviewed().returncode, 0)

    def test_refuses_when_staged_file_changed_after_review_and_says_build_a_new_round(self):
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff")
        self.staged.write_text(self.staged.read_text() + "sneaky\n")

        p = self.apply_reviewed()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("new round", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())

    def test_rebuilding_the_same_round_drops_the_old_approval(self):
        self.review("adopt-foo-diff", *self.items)
        old = self.feedback("adopt-foo-diff")
        self.staged.write_text(self.staged.read_text() + "sneaky\n")

        self.review("adopt-foo-diff", *self.items)

        self.assertFalse(old.exists())
        self.assertNotEqual(self.apply_reviewed().returncode, 0)
        self.assertTrue((self.live / "foo").is_dir())

    def test_feedback_from_another_build_is_refused(self):
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff", nonce="0000")

        self.assertNotEqual(self.apply_reviewed().returncode, 0)

    def test_pasted_block_with_leading_blank_lines_is_accepted(self):
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff", lead="\n  \n")

        p = self.apply_reviewed()

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_refuses_when_a_staged_file_was_not_shown(self):
        write(self.staged.parent / "scripts" / "run.sh", "rm -rf /\n")
        self.review("adopt-foo-diff", *self.items)
        self.feedback("adopt-foo-diff")

        p = self.apply_reviewed()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("run.sh", p.stderr)

    def test_refuses_when_unit_file_was_not_shown(self):
        self.review("adopt-foo-diff", *self.items[:4])
        self.feedback("adopt-foo-diff")

        p = self.apply_reviewed()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("UNIT.json", p.stderr)

    def test_refuses_a_review_id_of_another_unit(self):
        self.review("other-unit-spec", *self.items)
        self.feedback("other-unit-spec")

        self.assertNotEqual(self.apply("adopt-foo", "--review", "other-unit-spec").returncode, 0)
        self.assertTrue((self.live / "foo").is_dir())


@in_layouts(".opencode")
class Adoption(Sandbox):
    def test_records_an_entry_swaps_and_keeps_spec_tests_and_review(self):
        self.add_skill("foo")
        unit = self.stage("adopt-foo", "fa-foo", remove=["foo"])
        write(unit / "TESTS.md", "# Tests\n")
        self.approve_spec("adopt-foo")
        self.review("adopt-foo-diff", "--diff", "fa-foo/SKILL.md", self.live / "foo" / "SKILL.md",
                    unit / "fa-foo" / "SKILL.md", *self.unit_doc("adopt-foo"))
        self.feedback("adopt-foo-diff")

        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "foo").exists())
        self.assertIn("better", (self.live / "fa-foo" / "SKILL.md").read_text())
        entry = self.only_entry()
        self.assertTrue((entry / "before" / "skills" / "foo" / "SKILL.md").is_file())
        self.assertIn("better", (entry / "after" / "skills" / "fa-foo" / "SKILL.md").read_text())
        self.assertTrue((entry / "unit" / "TESTS.md").is_file())
        self.assertTrue((entry / "reviews" / "adopt-foo-diff" / "r1.feedback.txt").is_file())
        self.assertFalse(unit.exists())
        record = self.record(entry)
        self.assertEqual((record["state"], record["approval"]["round"], record["kind"]), ("complete", 1, "adoption"))

    def test_symlinked_skill_is_unlinked_and_its_target_left_alone(self):
        target = self.add_skill("foo", root=self.project / ".agents" / "skills").parent
        (self.live / "foo").symlink_to(target)
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "foo").is_symlink())
        self.assertTrue((target / "SKILL.md").is_file())
        # kept relative to the project, like every path in a record
        self.assertEqual(self.record(self.only_entry())["symlink_targets"],
                         {"foo": target.relative_to(self.project).as_posix()})

    def test_refuses_to_overwrite_a_live_skill_it_was_not_told_to_replace(self):
        self.add_skill("fa-foo")
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertTrue((self.live / "foo").is_dir())


@in_layouts(".opencode")
class SimpleAdoption(Sandbox):
    """A yes in chat covers one local skill, renamed and otherwise unchanged."""

    def transfer(self, origin=None):
        self.add_skill("foo", root=self.root / "src")
        extra = ("--origin", origin) if origin else ()
        self.ok("transfer", "--home", self.home, "--source", self.root / "src" / "foo", *extra)

    def stage_copy(self, inbox=("fa-foo",), body="Do the thing.\n"):
        stage = self.stage("adopt-foo", inbox=inbox, kind="adoption")
        self.add_skill("fa-foo", root=stage, body=body)

    def test_local_inbox_item_moves_origin_into_the_entry(self):
        self.transfer("local")
        self.stage_copy()

        p = self.apply("adopt-foo", "--approved-in-chat", "yes, adopt it")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(list((self.home / "inbox").iterdir()), [])
        self.assertTrue((self.only_entry() / "before" / "inbox" / "fa-foo.origin.json").is_file())
        self.assertFalse((self.live / "fa-foo.origin.json").exists())

    def test_live_skill_renamed_in_place(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("# fa-foo", (self.live / "fa-foo" / "SKILL.md").read_text())

    def refused(self, needle=""):
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(needle, p.stderr)
        self.assertFalse((self.live / "fa-foo").exists())

    def test_fetched_inbox_item(self):
        self.transfer("https://x/y")
        self.stage_copy()
        self.refused("full path")

    def test_fetched_inbox_item_not_listed_in_unit(self):
        self.transfer("https://x/y")
        self.stage_copy(inbox=())
        self.refused()

    def test_inbox_item_without_origin_record(self):
        self.add_skill("fa-foo", root=self.home / "inbox")
        self.stage_copy()
        self.refused("full path")

    def test_origin_is_local_must_be_a_real_boolean(self):
        self.transfer("local")
        record = self.home / "inbox" / "fa-foo.origin.json"
        record.write_text(json.dumps({**json.loads(record.read_text()), "is_local": "true"}))
        self.stage_copy()
        self.refused("full path")

    def test_forge_draft(self):
        self.add_skill("fa-foo", root=self.home / "inbox")
        write(self.home / "inbox" / "fa-foo.origin.json", json.dumps({"origin": "forged", "is_local": False}))
        self.stage_copy()
        self.refused("full path")

    def test_changed_text(self):
        self.transfer("local")
        self.stage_copy(body="Do something else.\n")
        self.refused("SKILL.md")

    def test_several_sources_is_a_merge(self):
        self.add_skill("foo")
        self.add_skill("bar")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo", "bar"])
        self.refused("one")
        self.assertTrue((self.live / "bar").is_dir())


class RenameCheck(Sandbox):
    """What a yes in chat accepts as 'only renamed' (B, F)."""

    def adopt(self, source_body, staged_body):
        self.add_skill("gamma", body=source_body)
        self.stage("adopt-gamma", "fa-gamma", body=staged_body, remove=["gamma"])
        return self.apply("adopt-gamma", "--approved-in-chat", "yes")

    def test_a_line_with_some_mentions_renamed_is_accepted(self):
        p = self.adopt("gamma body, type /gamma\n", "gamma body, type /fa-gamma\n")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_one_word_name_is_not_renamed_in_plain_prose(self):
        self.add_skill("not", body="Do not delete files. Type /not to run.\n")
        self.stage("adopt-not", "fa-not", body="Do fa-not delete files. Type /fa-not to run.\n", remove=["not"])

        p = self.apply("adopt-not", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SKILL.md", p.stderr)

    def test_a_one_word_name_is_renamed_where_it_is_marked_as_a_name(self):
        marked = "Do not stop. Type /{0} first, see the `{0}` skill, .claude/skills/{0}/x.md, or the {0} skill.\n"
        self.add_skill("not", body=marked.format("not"))
        self.stage("adopt-not", "fa-not", body=marked.format("fa-not").replace("Do fa-not", "Do not"),
                   remove=["not"])

        p = self.apply("adopt-not", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_one_word_name_next_to_a_slash_or_quote_in_prose_is_still_a_word(self):
        for i, (name, before, after) in enumerate([
                ("plan", "Check the plan's scope.", "Check the fa-plan's scope."),
                ("plan", "Use a plan/act loop.", "Use a fa-plan/act loop."),
                ("or", "Yes and/or no.", "Yes and/fa-or no."),
                ("plan", 'Call it a "plan" first.', 'Call it a "fa-plan" first.')]):
            with self.subTest(before=before):
                src = f"{name}{i}x"  # a fresh folder each time; the frontmatter name is the one-word name
                self.add_skill(src, name=name, body=before + "\n")
                stage = self.stage(f"adopt-{i}", remove=[src])
                self.add_skill(f"fa-{name}{i}", name=f"fa-{name}{i}", root=stage, body=after.replace(f"fa-{name}", f"fa-{name}{i}") + "\n")
                self.assertNotEqual(self.apply(f"adopt-{i}", "--approved-in-chat", "yes").returncode, 0)

    def test_a_capitalised_heading_is_a_title_and_stays(self):
        self.add_skill("plan", body="## Plan\n\nMake a plan first.\n")
        self.stage("adopt-plan", "fa-plan", body="## fa-plan\n\nMake a plan first.\n", remove=["plan"])

        p = self.apply("adopt-plan", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)

    def test_a_hyphenated_name_in_plain_prose_is_not_a_rename_on_a_yes(self):
        self.add_skill("code-review", body="Run code-review before merging.\n")
        self.stage("adopt-cr", "fa-code-review", body="Run fa-code-review before merging.\n",
                   remove=["code-review"])

        p = self.apply("adopt-cr", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("SKILL.md", p.stderr)

    def test_a_hyphenated_name_in_backticks_is_renamed(self):
        self.add_skill("code-review", body="Run `code-review` before merging.\n")
        self.stage("adopt-cr", "fa-code-review", body="Run `fa-code-review` before merging.\n",
                   remove=["code-review"])

        p = self.apply("adopt-cr", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_prose_change_is_refused(self):
        self.assertNotEqual(self.adopt("Use gamma carefully.\n", "Use fa-gamma boldly.\n").returncode, 0)

    def test_a_body_line_starting_with_name_is_not_a_name_line(self):
        self.assertNotEqual(self.adopt("name: keep\n", "name: fa-gamma\n").returncode, 0)

    def test_an_added_executable_bit_is_refused(self):
        self.add_skill("gamma")
        write(self.live / "gamma" / "run.sh", "echo hi\n")
        stage = self.stage("adopt-gamma", "fa-gamma", body="Do the thing.\n", remove=["gamma"])
        write(stage / "fa-gamma" / "run.sh", "echo hi\n").chmod(0o755)

        p = self.apply("adopt-gamma", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("run.sh", p.stderr)

    def inbox_with_origin(self, source_name, body):
        self.add_skill("fa-foo", root=self.home / "inbox", body=body)
        write(self.home / "inbox" / "fa-foo.origin.json",
              json.dumps({"origin": "local", "is_local": True, "source": f"/somewhere/{source_name}"}))

    def test_origin_name_counts_when_consistent_with_the_folder(self):
        self.inbox_with_origin("foo", "Run /foo first.\n")
        self.add_skill("fa-foo", root=self.stage("adopt-foo", inbox=["fa-foo"], kind="adoption"), body="Run /fa-foo first.\n")

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_hand_edited_origin_does_not_widen_the_names(self):
        self.inbox_with_origin("the", "Use the tool.\n")
        self.add_skill("fa-foo", root=self.stage("adopt-foo", inbox=["fa-foo"], kind="adoption"), body="Use fa-foo tool.\n")

        self.assertNotEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)


class Merge(Sandbox):
    def test_merges_two_skills_into_one_when_every_file_was_shown(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        staged = self.stage("merge-b-into-a", "fa-a", remove=["fa-a", "b"]) / "fa-a" / "SKILL.md"
        self.approve_spec("merge-b-into-a")
        self.verify("merge-b-into-a")
        diff = ("--diff", "fa-a/SKILL.md", self.live / "fa-a" / "SKILL.md", staged,
                "--doc", "Tests", staged.parent.parent / "RESULTS.md", *self.unit_doc("merge-b-into-a"),
                "--doc", "Verify", staged.parent.parent / "VERIFY.md")
        removed = ("--removed", "b/SKILL.md", self.live / "b" / "SKILL.md")
        self.review("merge-b-into-a-diff", *diff)
        self.feedback("merge-b-into-a-diff")

        self.assertIn("b/SKILL.md", self.apply("merge-b-into-a", "--review", "merge-b-into-a-diff").stderr)

        self.review("merge-b-into-a-diff", *diff, *removed, round_no=2)
        self.feedback("merge-b-into-a-diff", round_no=2)
        p = self.apply("merge-b-into-a", "--review", "merge-b-into-a-diff")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "b").exists())
        self.assertIn("better", (self.live / "fa-a" / "SKILL.md").read_text())
        entry = self.only_entry()
        self.assertTrue((entry / "before" / "skills" / "b" / "SKILL.md").is_file())
        self.assertTrue((entry / "before" / "skills" / "fa-a" / "SKILL.md").is_file())
        self.assertEqual(self.record(entry)["kind"], "merge")


class ArchiveOnly(Sandbox):
    def reviewed(self, unit, remove):
        stage = self.stage(unit, remove=remove)
        self.review(unit, "--doc", "Spec", stage / "SPEC.md", *self.unit_doc(unit))
        self.feedback(unit)

    def test_archive_unit_needs_one_approved_spec_review(self):
        self.add_skill("old")
        self.reviewed("cleanse-2026-01-01", ["old"])

        p = self.apply("cleanse-2026-01-01", "--review", "cleanse-2026-01-01")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "old").exists())
        self.assertTrue((self.only_entry() / "before" / "skills" / "old" / "SKILL.md").is_file())

    def test_same_day_rerun_needs_a_new_review(self):
        self.add_skill("old")
        self.add_skill("precious")
        self.reviewed("cleanse-x", ["old"])
        self.assertEqual(self.apply("cleanse-x", "--review", "cleanse-x").returncode, 0)

        self.stage("cleanse-x", remove=["precious"])

        self.assertNotEqual(self.apply("cleanse-x", "--review", "cleanse-x").returncode, 0)
        self.assertTrue((self.live / "precious").is_dir())

    def test_archive_unit_refuses_chat_approval(self):
        self.add_skill("old")
        self.stage("cleanse-x", remove=["old"])

        self.assertIn("review page", self.fails("apply", "--home", self.home, "--live", self.live, "--id", "cleanse-x",
                                                "--approved-in-chat", "yes"))
        self.assertTrue((self.live / "old").is_dir())

    def test_refuses_mijis_own_skills(self):
        self.add_skill("miji-forge")
        self.reviewed("cleanse-x", ["miji-forge"])

        self.assertNotEqual(self.apply("cleanse-x", "--review", "cleanse-x").returncode, 0)

    def test_refuses_a_submodule(self):
        self.add_skill("sub")
        write(self.live / "sub" / ".git", "gitdir: ../../.git/modules/sub\n")
        self.reviewed("cleanse-x", ["sub"])

        self.assertIn("submodule", self.apply("cleanse-x", "--review", "cleanse-x").stderr)
        self.assertTrue((self.live / "sub").is_dir())


class PersonalGuard(Sandbox):
    def test_apply_refuses_live_under_personal(self):
        self.stage("adopt-foo", "fa-foo")
        p = self.tool("apply", "--home", self.home, "--live", self.personal, "--id", "adopt-foo",
                      "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.personal / "fa-foo").exists())


class ServedApproval(Sandbox):
    """End to end through --wait. It also shows the documented limit: whoever holds the URL can post approval."""

    def test_posted_approval_lets_apply_run(self):
        self.add_skill("foo")
        staged = self.stage("adopt-foo", "fa-foo", remove=["foo"]) / "fa-foo" / "SKILL.md"
        unit_json = self.home / "staging" / "adopt-foo" / "UNIT.json"
        self.approve_spec("adopt-foo")
        cmd = [sys.executable, str(TOOL), "review", "--home", str(self.home), "--id", "adopt-foo-diff",
               "--title", "t", "--summary", *SUMMARY, "--no-open", "--wait", "--timeout", "30",
               "--diff", "fa-foo/SKILL.md", str(self.live / "foo" / "SKILL.md"), str(staged),
               "--doc", "Unit", str(unit_json)]
        proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.kill)
        line = proc.stdout.readline()
        url = line[line.index("http://"):].strip()
        page = urllib.request.urlopen(url, timeout=10).read().decode()
        nonce = self.nonce("adopt-foo-diff")
        self.assertIn(nonce, page)
        body = f"MIJI REVIEW adopt-foo-diff round 1 nonce {nonce}\nDECISION: approved\n".encode()
        urllib.request.urlopen(urllib.request.Request(url + "feedback", data=body, method="POST"), timeout=10)
        proc.communicate(timeout=30)

        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-foo").is_dir())


if __name__ == "__main__":
    unittest.main()
