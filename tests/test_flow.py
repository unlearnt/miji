"""The flow map (ADR 0007): MIJIDIR/flow.json, its commands, what scan and catalog-data report from it, and the
gates in apply: a new skill placed first, and no stage left with two skills without the person's reason."""
import json

from support import Sandbox, in_layouts, write

REASON = "We keep both because the team is mid-migration."
QUESTION = "Do these stages fit how you work?"
WORDS = "yes, change the stages like that"


class FlowFlow(Sandbox):
    def flow_args(self, args):
        cut = 2 if args[0] == "stage" else 1  # `flow stage add ...`, `flow place ...`
        asked = ("--question", QUESTION) if args[0] == "stage" and "--question" not in args else ()
        return ("flow", *args[:cut], "--home", self.home, "--live", self.live, *args[cut:], *asked)

    def flow(self, *args):
        return self.ok(*self.flow_args(args))

    def flow_fails(self, *args):
        return self.fails(*self.flow_args(args))

    def add_stage(self, sid, name=None, does="Something happens here."):
        return self.flow("stage", "add", "--id", sid, "--name", name or sid.title(), "--does", does,
                         "--approved-in-chat", "yes, those stages")

    def three_stages(self):
        for sid in ("plan", "build", "review"):
            self.add_stage(sid)

    def place(self, skill, stage):
        return self.flow("place", "--skill", skill, "--stage", stage)

    def show(self):
        return self.flow("show")

    def record(self):
        return json.loads((self.home / "flow.json").read_text())


@in_layouts(".agents")
class Stages(FlowFlow):
    def test_no_flow_shows_none(self):
        self.assertFalse(self.show()["exists"])

    def test_stages_in_order_with_moves_renames_and_removal(self):
        self.three_stages()
        self.flow("stage", "move", "--id", "review", "--first", "--approved-in-chat", WORDS)
        self.flow("stage", "move", "--id", "plan", "--after", "build", "--approved-in-chat", WORDS)
        self.flow("stage", "rename", "--id", "build", "--name", "Implement", "--approved-in-chat",
                  "yes, call building Implement")
        self.flow("stage", "add", "--id", "ship", "--name", "Ship", "--does", "Release it.", "--after", "review",
                  "--approved-in-chat", WORDS)
        self.flow("stage", "remove", "--id", "plan", "--approved-in-chat", "yes, drop the plan stage")

        stages = self.show()["stages"]

        self.assertEqual([s["id"] for s in stages], ["review", "ship", "build"])
        self.assertEqual(stages[2]["name"], "Implement")
        self.assertEqual(self.record()["confirmed"], {"question": QUESTION, "answer": "yes, drop the plan stage"})

    def test_each_stage_keeps_the_words_that_changed_it(self):
        self.three_stages()
        self.flow("stage", "rename", "--id", "build", "--name", "Implement", "--approved-in-chat",
                  "yes, call building Implement")
        self.add_stage("ship")

        confirmed = {s["id"]: s["confirmed"]["answer"] for s in self.record()["stages"]}

        self.assertEqual(confirmed["build"], "yes, call building Implement")
        self.assertEqual(confirmed["plan"], "yes, those stages")

    def test_a_rename_that_changes_nothing_keeps_the_words(self):
        self.three_stages()
        out = self.flow_fails("stage", "rename", "--id", "build", "--name", "Build", "--approved-in-chat",
                              "keep it exactly as it is")
        self.assertIn("nothing", out)
        self.assertEqual(self.record()["stages"][1]["confirmed"]["answer"], "yes, those stages")

    def test_stage_changes_need_the_persons_answer_to_the_question_asked(self):
        out = self.fails("flow", "stage", "add", "--home", self.home, "--live", self.live, "--id", "plan",
                         "--name", "Plan", "--does", "Plan it.", "--question", QUESTION)
        self.assertIn("approved-in-chat", out)
        self.assertIn("approved", self.flow_fails("stage", "add", "--id", "plan", "--name", "Plan", "--does", "x",
                                                  "--approved-in-chat", "  "))
        self.assertIn("question", self.fails("flow", "stage", "add", "--home", self.home, "--live", self.live,
                                             "--id", "plan", "--name", "Plan", "--does", "x",
                                             "--approved-in-chat", "yes"))
        self.assertIn("question", self.flow_fails("stage", "add", "--id", "plan", "--name", "Plan", "--does", "x",
                                                  "--approved-in-chat", "yes", "--question", " "))
        self.assertFalse((self.home / "flow.json").exists())

    def test_a_plain_yes_to_the_question_is_an_answer(self):
        self.flow("stage", "add", "--id", "plan", "--name", "Plan", "--does", "x", "--approved-in-chat", "yes")
        self.assertEqual(self.record()["stages"][0]["confirmed"], {"question": QUESTION, "answer": "yes"})

    def test_refusals(self):
        self.three_stages()
        self.add_skill("foo")
        self.place("foo", "plan")
        cases = [(("stage", "add", "--id", "plan", "--name", "P", "--does", "x", "--approved-in-chat", WORDS), "exists"),
                 (("stage", "add", "--id", "Bad Id", "--name", "P", "--does", "x", "--approved-in-chat", WORDS), "id"),
                 (("stage", "add", "--id", "support", "--name", "P", "--does", "x", "--approved-in-chat", WORDS),
                  "support"),
                 (("stage", "add", "--id", "x", "--name", "P", "--does", "two\nlines", "--approved-in-chat", WORDS),
                  "one line"),
                 (("stage", "remove", "--id", "plan", "--approved-in-chat", WORDS), "foo"),
                 (("stage", "remove", "--id", "nope", "--approved-in-chat", WORDS), "nope"),
                 (("stage", "move", "--id", "plan", "--after", "plan", "--approved-in-chat", WORDS), "itself"),
                 (("place", "--skill", "ghost", "--stage", "plan"), "ghost"),
                 (("place", "--skill", "foo", "--stage", "nowhere"), "nowhere"),
                 (("place", "--skill", "miji", "--stage", "plan"), "miji")]
        self.add_skill("miji")
        for args, needle in cases:
            with self.subTest(args=args):
                self.assertIn(needle, self.flow_fails(*args))

    def test_a_broken_record_is_refused_on_read(self):
        self.three_stages()
        for bad in ({"stages": "x"}, {**self.record(), "places": {"foo": "nowhere"}},
                    {**self.record(), "keep_two": {"plan": "ok"}},
                    {**self.record(), "keep_two": {"plan": REASON}},
                    {**self.record(), "keep_two": {"plan": {"reason": REASON, "skills": ["a"]}}},
                    {**self.record(), "extra": 1},
                    {**self.record(), "stages": self.record()["stages"] * 2}):
            with self.subTest(bad=bad):
                (self.home / "flow.json").write_text(json.dumps(bad))
                self.assertIn("flow.json", self.flow_fails("show"))


@in_layouts(".agents")
class Show(FlowFlow):
    def setUp(self):
        super().setUp()
        self.three_stages()
        for name in ("a", "b", "c", "d"):
            self.add_skill(name)
        self.add_skill("fa-x", root=self.home / "inbox")

    def test_duplicates_gaps_unplaced_and_support(self):
        self.place("a", "plan")
        self.place("b", "plan")
        self.place("c", "build")
        self.place("d", "support")

        out = self.show()

        self.assertEqual(out["duplicates"], [{"stage": "plan", "skills": ["a", "b"]}])
        self.assertEqual(out["gaps"], ["review"])
        self.assertEqual(out["unplaced"], ["fa-x"])
        self.assertEqual(out["support"], ["d"])

    def test_keep_two_records_the_reason_and_ends_the_duplicate(self):
        self.place("a", "plan")
        self.place("b", "plan")

        self.flow("keep-two", "--stage", "plan", "--reason", REASON)

        self.assertEqual(self.show()["duplicates"], [])
        self.assertEqual(self.record()["keep_two"], {"plan": {"reason": REASON, "skills": ["a", "b"]}})

    def test_keep_two_needs_a_real_reason_a_stage_and_two_skills(self):
        self.place("a", "plan")
        self.place("b", "plan")
        self.assertIn("reason", self.flow_fails("keep-two", "--stage", "plan", "--reason", "ok"))
        self.assertIn("nope", self.flow_fails("keep-two", "--stage", "nope", "--reason", REASON))
        self.assertIn("two", self.flow_fails("keep-two", "--stage", "build", "--reason", REASON))

    def test_a_third_skill_on_a_kept_stage_is_a_duplicate_again(self):
        self.place("a", "plan")
        self.place("b", "plan")
        self.flow("keep-two", "--stage", "plan", "--reason", REASON)
        self.place("c", "plan")
        self.assertEqual(self.show()["duplicates"], [{"stage": "plan", "skills": ["a", "b", "c"]}])

    def test_scan_counts_the_flow_and_gives_each_skill_its_stage(self):
        self.place("a", "plan")
        self.place("b", "plan")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        self.assertEqual(out["counts"]["flow"], {"unplaced": 3, "duplicates": 1, "gaps": 2})
        stage = {s["folder"]: s.get("stage") for s in out["skills"]}
        self.assertEqual((stage["a"], stage["c"], stage["fa-x"]), ("plan", None, None))

    def test_scan_without_a_flow(self):
        (self.home / "flow.json").unlink()
        self.assertIsNone(self.ok("scan", "--home", self.home, "--live", self.live)["counts"]["flow"])

    def test_catalog_data_carries_the_flow(self):
        self.place("a", "plan")
        out = self.ok("catalog-data", "--home", self.home, "--live", self.live)
        self.assertEqual([s["id"] for s in out["flow"]["stages"]], ["plan", "build", "review"])
        self.assertEqual(out["flow"]["stages"][0]["skills"], ["a"])


@in_layouts(".agents")
class ApplyGates(FlowFlow):
    def setUp(self):
        super().setUp()
        self.three_stages()

    def adopt(self, name, *extra):
        self.add_skill(name)
        self.stage(f"adopt-{name}", f"fa-{name}", body="Do the thing.\n", remove=[name])
        return self.apply(f"adopt-{name}", "--approved-in-chat", "yes", *extra)

    def test_an_unplaced_adoption_is_refused_once_a_flow_exists(self):
        p = self.adopt("foo")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("place it first", p.stderr)
        self.assertFalse((self.live / "fa-foo").exists())

    def test_an_improvement_of_an_unplaced_skill_is_refused(self):
        (self.home / "flow.json").rename(self.home / "flow.off")
        self.assertEqual(self.adopt("foo").returncode, 0)
        (self.home / "flow.off").rename(self.home / "flow.json")
        self.stage("improve-foo", "fa-foo", body="Better.\n", remove=["fa-foo"], kind="improvement")

        p = self.apply_reviewed("improve-foo")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("place it first", p.stderr)

    def test_a_restore_into_the_manual_is_placed_first(self):
        self.add_skill("foo")
        self.place("foo", "build")
        self.assertEqual(self.adopt_placed("foo").returncode, 0)
        self.stage("archive-foo", remove=["fa-foo"])
        archived = json.loads(self.apply_reviewed("archive-foo").stdout)["entry"]
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", archived, "--skill", "fa-foo",
                "--id", "restore-foo")

        p = self.apply("restore-foo", "--approved-in-chat", "yes, bring it back")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("place it first", p.stderr)
        self.place("fa-foo", "build")
        p = self.apply("restore-foo", "--approved-in-chat", "yes, bring it back")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_the_units_own_sources_are_not_a_duplicate(self):
        self.manual_on_plan()
        self.add_skill("b")
        self.place("b", "plan")
        self.place("fa-first", "plan")
        self.stage("merge", "fa-first", remove=["fa-first", "b"])

        p = self.apply_reviewed("merge")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record()["places"], {"fa-first": "plan"})

    def test_without_a_flow_nothing_is_asked(self):
        (self.home / "flow.json").unlink()
        self.assertEqual(self.adopt("foo").returncode, 0)

    def test_a_renamed_skill_keeps_its_place(self):
        self.add_skill("foo")
        self.place("foo", "build")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record()["places"], {"fa-foo": "build"})
        self.assertEqual(json.loads(p.stdout)["flow_stage"], "build")

    def test_a_merge_and_an_improvement_need_their_result_placed(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        self.stage("merge", "fa-new", remove=["fa-a", "b"])
        p = self.apply_reviewed("merge")
        self.assertIn("place it first", p.stderr)

        self.place("fa-new", "plan")  # a staged skill may be placed
        p = self.apply_reviewed("merge")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record()["places"], {"fa-new": "plan"})

    def test_an_archive_drops_its_skills_off_the_map(self):
        self.add_skill("old")
        self.place("old", "plan")
        self.stage("archive-old", remove=["old"])
        self.assertEqual(self.apply_reviewed("archive-old").returncode, 0)
        self.assertEqual(self.record()["places"], {})

    def manual_on_plan(self):
        self.add_skill("first")
        self.place("first", "plan")
        self.assertEqual(self.adopt_placed("first").returncode, 0)

    def adopt_placed(self, name):
        self.stage(f"adopt-{name}", f"fa-{name}", body="Do the thing.\n", remove=[name])
        return self.apply(f"adopt-{name}", "--approved-in-chat", "yes")

    def test_a_second_skill_on_a_stage_is_refused_without_a_reason(self):
        self.manual_on_plan()
        self.add_skill("second")
        self.place("second", "plan")

        p = self.adopt_placed("second")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-first", p.stderr)
        self.assertIn("keep-two", p.stderr)

    def test_a_second_skill_is_accepted_with_a_recorded_reason(self):
        self.manual_on_plan()
        self.add_skill("second")
        self.place("second", "plan")
        self.flow("keep-two", "--stage", "plan", "--reason", REASON)
        self.assertEqual(self.adopt_placed("second").returncode, 0)

    def test_a_second_skill_is_accepted_with_keeps_two_on_its_page(self):
        self.manual_on_plan()
        self.add_skill("second")
        self.place("second", "plan")
        stage = self.stage("adopt-second", "fa-second", body="Do the thing.\n", remove=["second"])
        unit = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**unit, "keeps_two": {"plan": REASON}}))

        refused = self.apply("adopt-second", "--approved-in-chat", "yes")
        self.assertIn("page", refused.stderr)
        p = self.apply_reviewed("adopt-second")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record()["keep_two"], {"plan": {"reason": REASON, "skills": ["fa-first", "fa-second"]}})

    def test_keeps_two_must_name_the_stage_and_a_real_reason(self):
        self.manual_on_plan()
        self.add_skill("second")
        self.place("second", "plan")
        stage = self.stage("adopt-second", "fa-second", body="Do the thing.\n", remove=["second"])
        unit = json.loads((stage / "UNIT.json").read_text())
        for bad in ({"build": REASON}, {"plan": "ok"}, REASON):
            with self.subTest(bad=bad):
                (stage / "UNIT.json").write_text(json.dumps({**unit, "keeps_two": bad}))
                p = self.apply_reviewed("adopt-second")
                self.assertNotEqual(p.returncode, 0)
                self.assertNotIn("Traceback", p.stderr)
                self.assertIn("keeps_two", p.stderr)
                self.assertFalse((self.live / "fa-second").exists())

    def test_a_support_skill_is_never_a_duplicate(self):
        for name in ("u1", "u2"):
            self.add_skill(name)
            self.place(name, "support")
            self.assertEqual(self.adopt_placed(name).returncode, 0)

    def keeps_two(self, stage, keeps):
        unit = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**unit, "keeps_two": keeps}))

    def test_a_third_skill_needs_a_new_reason(self):
        self.manual_on_plan()
        for name in ("second", "third"):
            self.add_skill(name)
        self.place("second", "plan")
        self.flow("keep-two", "--stage", "plan", "--reason", REASON)
        self.assertEqual(self.adopt_placed("second").returncode, 0)
        self.place("third", "plan")

        p = self.adopt_placed("third")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("keep-two", p.stderr)
        self.assertFalse((self.live / "fa-third").exists())

    def test_a_new_pair_after_the_first_was_dissolved_needs_a_new_reason(self):
        self.manual_on_plan()
        self.add_skill("second")
        self.place("second", "plan")
        self.flow("keep-two", "--stage", "plan", "--reason", REASON)
        self.assertEqual(self.adopt_placed("second").returncode, 0)
        self.stage("archive-second", remove=["fa-second"])
        self.assertEqual(self.apply_reviewed("archive-second").returncode, 0)
        self.assertEqual(self.record()["keep_two"], {})
        self.add_skill("third")
        self.place("third", "plan")

        p = self.adopt_placed("third")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("keep-two", p.stderr)

    def test_keeps_two_on_a_unit_that_makes_no_duplicate_is_not_recorded(self):
        self.add_skill("first")
        self.place("first", "plan")
        stage = self.stage("adopt-first", "fa-first", body="Do the thing.\n", remove=["first"])
        self.keeps_two(stage, {"plan": REASON})
        self.assertEqual(self.apply_reviewed("adopt-first").returncode, 0)
        self.assertEqual(self.record()["keep_two"], {})
        self.add_skill("second")
        self.place("second", "plan")

        p = self.adopt_placed("second")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("keep-two", p.stderr)

    def test_keeps_two_for_support_is_refused_before_anything_changes(self):
        self.add_skill("u1")
        self.place("u1", "support")
        stage = self.stage("adopt-u1", "fa-u1", body="Do the thing.\n", remove=["u1"])
        self.keeps_two(stage, {"support": REASON})

        p = self.apply_reviewed("adopt-u1")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("support", p.stderr)
        self.assertNotIn("nothing was changed", p.stderr)
        self.assertTrue((self.live / "u1").is_dir())
        self.assertEqual(self.entries(), [])


@in_layouts(".agents")
class PlaceGate(FlowFlow):
    def setUp(self):
        super().setUp()
        self.three_stages()
        for name in ("a", "b"):
            self.add_skill(name)
            self.place(name, "build" if name == "a" else "review")
            self.stage(f"adopt-{name}", f"fa-{name}", body="Do the thing.\n", remove=[name])
            self.assertEqual(self.apply(f"adopt-{name}", "--approved-in-chat", "yes").returncode, 0)

    def test_placing_a_manual_skill_beside_another_needs_a_reason(self):
        out = self.flow_fails("place", "--skill", "fa-b", "--stage", "build")
        self.assertIn("fa-a", out)
        self.assertIn("`flow keep-two --stage build --skill fa-b --reason \"<their reason>\"`", out)
        self.assertNotIn("keeps_two", out)
        self.assertEqual(self.record()["places"]["fa-b"], "review")

    def test_with_a_reason_covering_both_it_is_placed(self):
        self.flow("keep-two", "--stage", "build", "--skill", "fa-b", "--reason", REASON)
        self.place("fa-b", "build")
        self.assertEqual(self.show()["duplicates"], [])

    def test_a_pending_skill_may_be_placed_anywhere(self):
        self.add_skill("c")
        self.place("c", "build")
        self.assertEqual(self.show()["duplicates"], [{"stage": "build", "skills": ["c", "fa-a"]}])


@in_layouts(".agents")
class StalePlaces(FlowFlow):
    def setUp(self):
        super().setUp()
        self.three_stages()
        self.add_skill("a")
        self.place("a", "build")
        self.stage("adopt-a", "fa-a", body="Do the thing.\n", remove=["a"])
        self.assertEqual(self.apply("adopt-a", "--approved-in-chat", "yes").returncode, 0)

    def test_a_skill_removed_by_hand_and_observed_drops_off_the_map(self):
        import shutil
        shutil.rmtree(self.live / "fa-a")
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-a")
        self.assertEqual(self.record()["places"], {})
        self.flow("stage", "remove", "--id", "build", "--approved-in-chat", "yes, drop the build stage")

    def test_a_gone_skill_does_not_block_removing_its_stage(self):
        self.place("fa-a", "review")
        self.add_skill("tmp")
        self.place("tmp", "build")
        import shutil
        shutil.rmtree(self.live / "tmp")  # an abandoned pending skill

        self.flow("stage", "remove", "--id", "build", "--approved-in-chat", "yes, drop the build stage")

        self.assertNotIn("tmp", self.record()["places"])
