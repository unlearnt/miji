"""The improvement loop's bookkeeping (ADR 0005, Three roles). `loop start` records the budget the person agreed
and the baseline (a visible run with a visible case failing); `loop brief` gives the optimizer a copy of the skill
without its cases, outside staging, and why visible cases failed; `loop round` copies it back and records the
round; the judge's visible runs are added to the round they judged, and only that run may happen inside the loop;
the verifier is consulted once per round; everything is counted in records the gate reads. Nothing here starts a
model."""
import json
import shutil

from runner_support import GOOD, UNIT, RunnerFlow
from support import in_layouts, write

QUESTION = "Shall I spend up to 2 rounds on fa-foo, with the default model, 1 run per case (about 12 sessions)?"
YES = "yes, two rounds is fine"
STILL_BAD = {"old": ["bad"], "new": ["bad"]}
SPEC = ("# Spec\n\n## For the optimizer\n\nStep two leaves the order unclear; fixed means the reply names the order.\n\n"
        "## For the person\n\nThis addresses one observation.\n")


class LoopFlow(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.split(["c1"], ["c2", "c3"])
        self.configure(answers={"c1": GOOD, "c2": STILL_BAD, "c3": GOOD})
        write(self.home / "staging" / UNIT / "SPEC.md", SPEC)

    def loop(self, *args):
        return self.ok("loop", *args[:1], "--home", self.home, "--live", self.live, "--id", UNIT, *args[1:])

    def loop_fails(self, *args):
        return self.fails("loop", *args[:1], "--home", self.home, "--live", self.live, "--id", UNIT, *args[1:])

    def start(self, rounds=2, *extra):
        """Agree the budget, then run the baseline with it."""
        out = self.loop("start", "--rounds", str(rounds), "--approved-in-chat", YES, "--question", QUESTION, *extra)
        self.run_test("--set", "visible", *[x for x in extra if x in ("--model", "sonnet")])
        return out

    def one_round(self, text="Name the order in step two.", judge=True):
        work = self.loop("brief")["work"]
        md = self.root.joinpath(work, "SKILL.md")
        md.write_text(md.read_text() + text + "\n")
        out = self.loop("round")
        if judge:
            self.run_test("--set", "visible")
        return out


@in_layouts(".opencode")
class Start(LoopFlow):
    def test_start_records_the_budget_and_the_baseline(self):
        self.start(2, "--runs", "1", "--planned-sessions", "12")
        status = self.loop("status")
        self.assertEqual((status["rounds_used"], status["rounds_left"]), (0, 2))
        self.assertEqual(status["budget"]["approved_in_chat"], YES)
        self.assertEqual((status["budget"]["runs"], status["budget"]["test_model"]), (1, None))
        self.assertEqual(status["baseline"]["judged"][0]["failing"], ["c2"])
        self.assertEqual(status["verify"]["consultations"], 0)

    def test_start_needs_the_persons_words_and_a_real_budget(self):
        self.loop_fails("start", "--rounds", "0", "--approved-in-chat", YES, "--question", QUESTION)
        self.loop_fails("start", "--rounds", "2", "--approved-in-chat", " ", "--question", QUESTION)
        self.assertFalse((self.home / "staging" / UNIT / "LOOP.json").exists())

    def test_the_first_round_needs_a_failing_visible_case_and_a_case_can_be_added(self):
        self.configure(answers={"c1": GOOD, "c2": GOOD, "c3": GOOD, "c4": STILL_BAD})
        self.start()
        out = self.loop_fails("brief")
        self.assertIn("loop case add", out)
        self.assertIn("verify", out)
        case = {"id": "c4", "job": "write", "request": "case:c4 please do it",
                "checklist": [{"id": "f1", "text": "It answers.", "kind": "fact"}]}
        self.assertEqual(self.loop("case", "add", "--file", write(self.root / "c4.json", json.dumps(case)))["case"], "c4")
        split = json.loads((self.staged / "evals" / "split.json").read_text())
        self.assertIn("c4", split["visible"])
        self.assertEqual(split["held_out"], ["c1"])
        self.run_test("--set", "visible")
        self.loop("brief")

    def test_a_case_is_never_replaced(self):
        case = {"id": "c2", "job": "write", "request": "case:c2 other",
                "checklist": [{"id": "f1", "text": "x", "kind": "fact"}]}
        self.assertIn("exists", self.loop_fails("case", "add", "--file", write(self.root / "c.json", json.dumps(case))))

    def test_test_without_a_set_or_with_all_is_refused_in_the_loop(self):
        self.start()
        for args in ((), ("--set", "all"), ("--set", "held-out")):
            with self.subTest(args=args):
                out = self.fails_test(*args)
                self.assertIn("--set visible", out)
                self.assertIn("verify", out)

    def test_a_damaged_loop_record_is_refused_cleanly(self):
        self.start()
        path = self.home / "staging" / UNIT / "LOOP.json"
        for text in ("{", json.dumps({"format": 1}), json.dumps([1])):
            path.write_text(text)
            self.assertIn("loop record", self.loop_fails("status"))


@in_layouts(".opencode")
class Rounds(LoopFlow):
    def test_the_brief_gives_a_copy_without_cases_outside_staging_and_why_visible_cases_failed(self):
        self.configure(answers={"c1": STILL_BAD, "c2": STILL_BAD, "c3": GOOD})
        self.start()
        out = self.loop("brief")
        work = self.root.joinpath(out["work"])
        self.assertTrue((work / "SKILL.md").is_file())
        self.assertFalse((work / "evals").exists())
        self.assertNotIn(str(self.home / "staging"), str(work))
        self.assertIn(str(self.home / "local"), str(work))
        brief = out["brief"]
        self.assertIn("Step two leaves the order unclear", brief)
        self.assertNotIn("This addresses one observation", brief)
        self.assertIn("case:c2 please do it", brief)
        self.assertIn("f1: It answers. Why it failed: stub", brief)
        self.assertNotIn("case:c1", brief)
        self.assertNotIn("### c1", brief)
        self.assertIn("done", brief)

    def test_the_brief_needs_the_optimizers_part_of_the_spec(self):
        self.start()
        write(self.home / "staging" / UNIT / "SPEC.md", "# Spec\n\nAll of it for everyone.\n")
        self.assertIn("For the optimizer", self.loop_fails("brief"))

    def test_a_round_copies_the_work_back_and_records_the_digest(self):
        self.start()
        self.one_round(judge=False)
        self.assertIn("Name the order in step two.", (self.staged / "SKILL.md").read_text())
        self.assertTrue((self.staged / "evals" / "c1.json").is_file())
        import organizer as o
        r = self.loop("status")["rounds"][0]
        self.assertEqual(r["staged"], o.skill_digest(self.staged))
        self.assertEqual(r["judged"], [])
        self.run_test("--set", "visible")
        judged = self.loop("status")["rounds"][0]["judged"]
        self.assertEqual((len(judged), judged[0]["failing"]), (1, ["c2"]))

    def test_an_unchanged_round_or_an_unjudged_one_is_refused(self):
        self.start()
        self.loop("brief")
        self.assertIn("Nothing changed", self.loop_fails("round"))
        self.one_round(judge=False)
        self.assertIn("judged", self.loop_fails("brief"))
        self.assertIn("judged", self.loop_fails("round"))

    def test_a_change_outside_the_round_cannot_be_judged(self):
        self.start()
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "edited in staging\n")
        self.assertIn("loop round", self.fails_test("--set", "visible"))

    def test_cases_changed_by_hand_are_refused(self):
        self.start()
        work = self.root.joinpath(self.loop("brief")["work"])
        (work / "SKILL.md").write_text((work / "SKILL.md").read_text() + "x\n")
        (self.staged / "evals" / "c1.json").unlink()
        self.assertIn("loop case add", self.loop_fails("round"))

    def test_the_judge_runs_on_the_agreed_model_and_runs(self):
        self.start(2, "--model", "sonnet")
        self.loop("brief")
        self.one_round(judge=False)
        self.assertIn("sonnet", self.fails_test("--set", "visible"))
        self.assertIn("run(s)", self.fails_test("--set", "visible", "--model", "sonnet", "--runs", "2"))
        self.run_test("--set", "visible", "--model", "sonnet")

    def test_a_round_beyond_the_budget_is_refused_until_more_is_agreed(self):
        self.start(1)
        self.one_round()
        self.assertIn("budget", self.loop_fails("brief"))
        self.assertIn("budget", self.loop_fails("round"))
        status = self.loop("status")
        self.assertEqual((status["rounds_used"], status["rounds_left"]), (1, 0))
        self.assertIn("used", self.loop_fails("start", "--rounds", "1", "--approved-in-chat", YES, "--question",
                                              QUESTION))
        self.loop("start", "--rounds", "2", "--approved-in-chat", "one more", "--question", QUESTION)
        self.one_round("Second try.")
        self.assertEqual(self.loop("status")["rounds_left"], 0)

    def test_the_rounds_aim_at_observations_of_this_skill(self):
        logger = self.install_miji()
        self.agree_to_logging()
        self.run_script(logger, "fa-foo", "--note", "Step two leaves the order unclear.")
        self.run_script(logger, "other", "--note", "Another skill's note.")
        found = self.ok("observations", "--home", self.home)["skills"]
        mine, theirs = found["fa-foo"]["observations"][0]["id"], found["other"]["observations"][0]["id"]
        self.start()
        work = self.root.joinpath(self.loop("brief")["work"])
        (work / "SKILL.md").write_text((work / "SKILL.md").read_text() + "x\n")
        self.assertIn(theirs, self.loop_fails("round", "--aims-at", theirs))
        self.loop("round", "--aims-at", mine)
        self.assertEqual(self.loop("status")["rounds"][0]["aims_at"], [mine])


@in_layouts(".opencode")
class Verifier(LoopFlow):
    def finished(self, rounds=2, *extra):
        self.start(rounds, *extra)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()

    def test_once_per_round_and_counted_in_the_loop_record(self):
        self.finished()
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertIn("already answered", self.verify(UNIT).stderr)
        self.assertEqual(self.loop("status")["verify"], {"consultations": 1, "last": "pass"})
        stage = self.home / "staging" / UNIT
        self.one_round("Tidy.")
        (stage / "VERIFY.json").unlink()
        (stage / "verify_runs.json").unlink(missing_ok=True)
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertEqual(json.loads((stage / "VERIFY.json").read_text())["consultations"], 2)

    def test_after_the_budget_only_one_more_consultation(self):
        self.finished(1)
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertIn("budget", self.verify(UNIT).stderr)

    def test_the_page_shows_the_loop_and_the_entry_keeps_it(self):
        self.finished()
        self.assertEqual(self.verify(UNIT).returncode, 0)
        page = (self.home / "staging" / UNIT / "VERIFY.md").read_text()
        self.assertIn(YES, page)
        self.assertIn("Rounds used: 1 of 2", page)
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.entries()[-1]
        self.assertEqual(len(json.loads((entry / "unit" / "LOOP.json").read_text())["entries"]), 2)
        loop = self.record(entry)["approval"]["loop"]
        self.assertEqual((loop["rounds_agreed"], loop["rounds_used"], loop["approved_in_chat"]), (2, 1, YES))

    def test_a_missing_or_changed_loop_record_is_refused(self):
        self.finished()
        self.verify(UNIT)
        stage = self.home / "staging" / UNIT
        kept = (stage / "LOOP.json").read_text()
        (stage / "LOOP.json").unlink()
        self.assertIn("LOOP.json", self.apply_reviewed(UNIT, tests_reason=False, verify=False).stderr)
        data = json.loads(kept)
        data["budgets"][-1]["rounds"] = 5
        (stage / "LOOP.json").write_text(json.dumps(data))
        self.assertIn("loop", self.apply_reviewed(UNIT, tests_reason=False, verify=False).stderr)

    def test_the_same_agent_is_said_plainly(self):
        self.finished(2, "--optimizer", "same-agent")
        self.verify(UNIT)
        page = (self.home / "staging" / UNIT / "VERIFY.md").read_text()
        self.assertIn("the same agent, so held-out cases were not unseen", page)

    def test_a_unit_the_loop_worked_on_needs_the_verifier_even_as_an_adoption(self):
        self.add_skill("bar")
        stage = self.stage("adopt-bar", "fa-bar", body="Better.\n", remove=["bar"], tests_reason=False)
        write(stage / "LOOP.json", "{}")
        p = self.apply_reviewed("adopt-bar", tests_reason=False, verify=False)
        self.assertIn("verifier", p.stderr)
        shutil.rmtree(stage)
