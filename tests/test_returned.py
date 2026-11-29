"""Skills that come back (ADR 0007): a tool regenerates a skill miji merged away, archived or renamed. Unchanged,
it is archived again on a yes or under a standing answer; changed, it is an update, diffed against the version
that was removed."""
import json

from support import Sandbox, in_layouts, write

WORDS = "yes, remove those again every time they come back"
QUESTION = "Should copies that come back unchanged be removed without asking?"


class ReturnedFlow(Sandbox):
    def archive(self, name, body="Do the thing.\n"):
        self.add_skill(name, body=body)
        self.stage(f"archive-{name}", remove=[name])
        p = self.apply_reviewed(f"archive-{name}")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)["entry"]

    def stage_again(self, *names, unit="again", returned=True):
        stage = self.stage(unit, remove=list(names))
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, **({"returned": True} if returned else {})}))
        return stage

    def skills(self):
        return {s["folder"]: s for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]
                if s["where"] == "live" and s.get("status") != "removed"}

    def standing(self, *args):
        asked = ("--question", QUESTION) if args[0] == "add" else ()
        return self.ok("standing", args[0], "--home", self.home, "--live", self.live, *args[1:], *asked)


@in_layouts(".agents")
class Detection(ReturnedFlow):
    def test_an_archived_skill_back_unchanged(self):
        entry = self.archive("gen")
        self.add_skill("gen")

        out = self.ok("scan", "--home", self.home, "--live", self.live)
        gen = next(s for s in out["skills"] if s["folder"] == "gen" and s["status"] != "removed")

        self.assertEqual(gen["returned"], {"entry": entry, "decision": "archived", "unchanged": True})
        self.assertEqual(out["counts"]["returned"], 1)

    def test_a_merged_skill_back_changed(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        self.stage("merge", "fa-a", remove=["fa-a", "b"])
        entry = json.loads(self.apply_reviewed("merge").stdout)["entry"]
        self.add_skill("b", body="A newer version.\n")

        self.assertEqual(self.skills()["b"]["returned"],
                         {"entry": entry, "decision": "merged into fa-a", "unchanged": False})

    def test_a_renamed_skill_back_is_reported_with_its_new_name(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.add_skill("foo")

        self.assertEqual(self.skills()["foo"]["returned"]["decision"], "adopted as fa-foo")

    def test_a_skill_never_removed_is_not_returned(self):
        self.add_skill("new")
        self.assertIsNone(self.skills()["new"].get("returned"))
        self.assertEqual(self.ok("scan", "--home", self.home, "--live", self.live)["counts"]["returned"], 0)


@in_layouts(".agents")
class AgainOnAYes(ReturnedFlow):
    def test_unchanged_is_archived_again_on_a_yes_and_the_entry_says_it_repeats(self):
        first = self.archive("gen")
        self.add_skill("gen")
        self.stage_again("gen")

        p = self.apply("again", "--approved-in-chat", "yes, remove it")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.live / "gen").exists())
        approval = json.loads(p.stdout)["approval"]
        self.assertEqual(approval["kind"], "chat")
        self.assertEqual(approval["returned"], [{"skill": "gen", "entry": first, "decision": "archived"}])
        self.assertIn(first, approval["repeats"])

    def test_a_changed_one_is_refused(self):
        self.archive("gen")
        self.add_skill("gen", body="Changed by its tool.\n")
        self.stage_again("gen")

        p = self.apply("again", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed", p.stderr)
        self.assertIn("original-diff", p.stderr)
        self.assertTrue((self.live / "gen").is_dir())

    def test_one_not_actually_returned_is_refused(self):
        self.archive("gen")
        self.add_skill("gen")
        self.add_skill("other")
        self.stage_again("gen", "other")

        p = self.apply("again", "--approved-in-chat", "yes")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("other", p.stderr)
        self.assertTrue((self.live / "gen").is_dir())

    def test_without_the_returned_mark_an_archive_still_needs_its_page(self):
        self.archive("gen")
        self.add_skill("gen")
        self.stage_again("gen", returned=False)
        self.assertNotEqual(self.apply("again", "--approved-in-chat", "yes").returncode, 0)

    def test_the_mark_on_any_other_kind_is_refused(self):
        self.add_skill("foo")
        stage = self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        spec = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**spec, "returned": True}))
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("returned", p.stderr)


@in_layouts(".agents")
class Standing(ReturnedFlow):
    def test_add_list_and_remove(self):
        self.archive("gen")
        self.archive("gen2")

        self.standing("add", "--skill", "gen", "--skill", "gen2", "--approved-in-chat", WORDS)
        listed = self.standing("list")["answers"]
        self.standing("remove", "--skill", "gen2")

        self.assertEqual(listed[0]["skills"], ["gen", "gen2"])
        self.assertEqual(listed[0]["approved_in_chat"], WORDS)
        self.assertEqual(listed[0]["question"], QUESTION)

    def test_a_plain_yes_to_the_question_is_an_answer(self):
        self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", "yes")
        self.assertEqual(self.standing("list")["answers"][0]["approved_in_chat"], "yes")
        self.assertEqual(self.standing("list")["answers"][0]["skills"], ["gen"])
        self.assertTrue((self.home / "standing.json").is_file())

    def test_refusals(self):
        self.archive("gen")
        self.add_skill("miji")
        for args, needle in ((("add", "--skill", "gen", "--approved-in-chat", " ", "--question", QUESTION), "answer"),
                             (("add", "--skill", "gen", "--approved-in-chat", "yes", "--question", " "), "question"),
                             (("add", "--skill", "never", "--approved-in-chat", WORDS, "--question", QUESTION), "never"),
                             (("add", "--skill", "miji", "--approved-in-chat", WORDS, "--question", QUESTION), "miji"),
                             (("remove", "--skill", "gen"), "gen")):
            with self.subTest(args=args):
                self.assertIn(needle, self.fails("standing", args[0], "--home", self.home, "--live", self.live,
                                                 *args[1:]))

    def test_a_broken_record_is_refused(self):
        write(self.home / "standing.json", json.dumps({"answers": [{"skills": ["Bad Name"]}]}))
        self.assertIn("standing.json", self.fails("standing", "list", "--home", self.home, "--live", self.live))

    def test_applied_with_no_question_and_the_entry_names_the_answer(self):
        self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen")
        self.stage_again("gen")

        p = self.apply("again", "--standing")

        self.assertEqual(p.returncode, 0, p.stderr)
        approval = json.loads(p.stdout)["approval"]
        self.assertEqual(approval["kind"], "standing")
        self.assertEqual([x["approved_in_chat"] for x in approval["answers"]], [WORDS])
        self.assertFalse((self.live / "gen").exists())

    def test_never_for_a_changed_skill(self):
        self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen", body="Changed by its tool.\n")
        self.stage_again("gen")

        p = self.apply("again", "--standing")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changed", p.stderr)
        self.assertTrue((self.live / "gen").is_dir())

    def test_never_for_a_skill_it_does_not_cover(self):
        self.archive("gen")
        self.archive("gen2")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen")
        self.add_skill("gen2")
        self.stage_again("gen", "gen2")

        p = self.apply("again", "--standing")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("gen2", p.stderr)


class OriginalDiffOfAReturnedSkill(ReturnedFlow):
    def test_diffs_the_returned_skill_against_the_version_removed(self):
        self.archive("gen", body="Old line.\n")
        self.add_skill("gen", body="New line.\n")

        out = self.ok("original-diff", "--home", self.home, "--live", self.live, "--returned", "gen")

        self.assertIn("-Old line.", out)
        self.assertIn("+New line.", out)

    def test_refuses_a_skill_that_did_not_come_back(self):
        self.add_skill("fresh")
        self.assertIn("fresh", self.fails("original-diff", "--home", self.home, "--live", self.live,
                                          "--returned", "fresh"))


def stamped(text, name, dotdir):
    """SKILL.md text with the usage-logging line `stamp` writes put after its frontmatter."""
    from test_history import load
    line = load("organizer").log_line(name, f"{dotdir}/skills/miji/scripts/log_use.py")
    head, _, rest = text.partition("\n---\n")
    return f"{head}\n---\n{line}\n{rest}"


@in_layouts(".agents")
class TheDecisionIsKept(ReturnedFlow):
    def merge_b_into_a(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        self.stage("merge", "fa-a", remove=["fa-a", "b"])
        return json.loads(self.apply_reviewed("merge").stdout)["entry"]

    def archive_again(self, name, unit):
        self.add_skill(name)
        self.stage_again(name, unit=unit)
        p = self.apply(unit, "--approved-in-chat", "yes, remove it again")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_however_many_times_it_comes_back(self):
        merged = self.merge_b_into_a()
        self.archive_again("b", "again-1")
        self.archive_again("b", "again-2")
        self.add_skill("b")

        self.assertEqual(self.skills()["b"]["returned"],
                         {"entry": merged, "decision": "merged into fa-a", "unchanged": True})
        self.add_skill("b", body="A newer version.\n")
        self.assertEqual(self.skills()["b"]["returned"]["decision"], "merged into fa-a")
        self.stage_again("b", unit="again-3")
        p = self.apply("again-3", "--approved-in-chat", "yes, remove it again")
        self.assertIn("fa-a", p.stderr)

    def test_what_is_true_now_when_the_skill_it_went_into_is_gone(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.stage("archive-fa-foo", remove=["fa-foo"])
        self.assertEqual(self.apply_reviewed("archive-fa-foo").returncode, 0)
        self.add_skill("foo")

        decision = self.skills()["foo"]["returned"]["decision"]

        self.assertIn("adopted as fa-foo", decision)
        self.assertIn("fa-foo is no longer in the manual", decision)

    def test_a_changed_copy_of_an_archived_skill_says_what_to_do(self):
        self.archive("gen")
        self.add_skill("gen", body="Changed by its tool.\n")
        self.stage_again("gen")
        p = self.apply("again", "--approved-in-chat", "yes")
        self.assertIn("which skill", p.stderr)

    def test_a_skill_adopted_from_the_inbox_and_put_live_by_a_tool(self):
        self.add_skill("bar", root=self.home / "inbox")
        write(self.home / "inbox" / "bar.origin.json", json.dumps({"origin": "local", "is_local": True}))
        stage = self.stage("adopt-bar", inbox=["bar"], kind="adoption")
        self.add_skill("fa-bar", root=stage)
        self.write_overlap(stage, {"bar"})
        p = self.apply("adopt-bar", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = json.loads(p.stdout)["entry"]
        self.add_skill("bar")

        self.assertEqual(self.skills()["bar"]["returned"],
                         {"entry": entry, "decision": "adopted as fa-bar", "unchanged": True})

    def test_a_skill_back_in_the_manual_by_a_restore_is_not_returned(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.stage("archive-fa-foo", remove=["fa-foo"])
        archived = json.loads(self.apply_reviewed("archive-fa-foo").stdout)["entry"]
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", archived, "--skill", "fa-foo")
        self.assertEqual(self.apply("restore-fa-foo", "--approved-in-chat", "yes").returncode, 0)

        out = self.fails("standing", "add", "--home", self.home, "--live", self.live, "--skill", "fa-foo",
                         "--approved-in-chat", WORDS, "--question", QUESTION)

        self.assertIn("never taken out", out)


@in_layouts(".agents")
class StandingRoute(ReturnedFlow):
    def test_standing_applies_only_an_archive_marked_returned(self):
        self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen")
        self.stage_again("gen", returned=False)

        p = self.apply("again", "--standing")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("returned", p.stderr)
        self.assertTrue((self.live / "gen").is_dir())

    def test_the_report_names_how_to_undo_the_answer(self):
        self.archive("gen")
        self.standing("add", "--skill", "gen", "--approved-in-chat", WORDS)
        self.add_skill("gen")
        self.stage_again("gen")

        p = self.apply("again", "--standing")

        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)["report"]
        self.assertIn("standing remove", report)
        self.assertIn("--skill gen", report)


class OriginalDiffIgnoresTheLoggingLine(ReturnedFlow):
    def test_a_stamped_copy_reads_as_the_same(self):
        self.archive("gen")
        md = self.add_skill("gen")
        md.write_text(stamped(md.read_text(), "gen", self.DOTDIR))
        self.assertTrue(self.skills()["gen"]["returned"]["unchanged"])

        out = self.ok("original-diff", "--home", self.home, "--live", self.live, "--returned", "gen")

        self.assertIn("same", out)
