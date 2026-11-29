"""The loop's bookkeeping in ordinary use: an unfinished judge run never blocks, a stale verifier record can be
renewed, `not-fixed` follows every case that names an observation, a work folder is checked before it is copied
back, a machine that cannot start sessions has a way through, and a damaged record is refused cleanly."""
import json
import os
import shlex
import shutil
import sys

from runner_support import GOOD, UNIT
from support import write
from test_loop import QUESTION, SPEC, STILL_BAD, YES, LoopFlow

FIXED = {"old": ["bad"], "new": ["good"]}
REASON = "The person accepts this for the reason they gave in chat."


class DeadEnds(LoopFlow):
    def set_unit(self, **extra):
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def finished(self, rounds=2, *extra):
        self.start(rounds, *extra)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()

    def applied(self):
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.record(self.entries()[-1])

    def test_an_abandoned_judge_run_is_recorded_and_never_blocks(self):
        self.finished()
        folder = self.home / "local" / "jobs" / "judge"
        self.run_test("--set", "visible", "--emit-jobs", folder)
        shutil.rmtree(folder)
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertIn("1 judge run(s) started and not finished", (self.home / "staging" / UNIT / "VERIFY.md").read_text())
        self.applied()

    def test_an_answered_comment_on_the_spec_is_read_again_not_a_dead_end(self):
        self.finished()
        self.assertEqual(self.verify(UNIT).returncode, 0)
        self.assertIn("nothing", self.verify(UNIT).stderr)
        write(self.home / "staging" / UNIT / "SPEC.md", SPEC + "\nA comment from the diff page, answered.\n")
        self.assertEqual(self.verify(UNIT).returncode, 0)  # the reader judges against the spec the person approves
        self.applied()

    def test_a_changed_part_for_the_optimizer_renews_the_record_for_the_same_round(self):
        self.finished()
        self.assertEqual(self.verify(UNIT).returncode, 0)
        write(self.home / "staging" / UNIT / "SPEC.md", SPEC.replace("names the order", "names the order plainly"))
        self.assertEqual(self.verify(UNIT).returncode, 0)
        data = json.loads((self.home / "staging" / UNIT / "VERIFY.json").read_text())
        self.assertEqual(data["consultations"], 2)
        self.applied()

    def test_an_unrecorded_change_cannot_be_verified(self):
        self.finished()
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "late\n")
        self.assertIn("loop round", self.verify(UNIT).stderr)

    def test_another_model_inside_the_loop_is_refused(self):
        self.finished()
        self.assertIn("agreed", self.verify(UNIT, "--model", "sonnet").stderr)

    def test_a_new_budget_cannot_change_the_model(self):
        self.start(1)
        self.one_round()
        out = self.loop_fails("start", "--rounds", "3", "--model", "sonnet", "--approved-in-chat", YES,
                              "--question", QUESTION)
        self.assertIn("model", out)

    def test_the_brief_says_to_read_nothing_else_and_gives_the_last_kinds(self):
        self.start(3)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_fail={"general": "names a tool"})
        self.one_round()
        self.verify(UNIT)
        brief = self.loop("brief")["brief"]
        self.assertIn("Read nothing outside this folder", brief)
        self.assertIn("too-specific", brief)
        self.assertNotIn("names a tool", brief)

    def test_a_damaged_record_is_refused_cleanly(self):
        self.start()
        path = self.home / "staging" / UNIT / "LOOP.json"
        good = json.loads(path.read_text())
        for change in (lambda d: d["budgets"][0].pop("question"), lambda d: d["entries"][0].pop("n"),
                       lambda d: d["entries"][0]["judged"].append({"at": "x"}),
                       lambda d: d.update(verifications=[{"n": 0}])):
            data = json.loads(json.dumps(good))
            change(data)
            path.write_text(json.dumps(data))
            for cmd in ("status", "brief"):
                with self.subTest(cmd=cmd):
                    self.assertIn("loop record", self.loop_fails(cmd))

    def test_an_unknown_observation_is_refused_by_case_add(self):
        case = {"id": "c9", "job": "write", "request": "case:c9 x", "observation": "abcdef0123",
                "checklist": [{"id": "f1", "text": "x", "kind": "fact"}]}
        self.assertIn("abcdef0123", self.loop_fails("case", "add", "--file", write(self.root / "c9.json", json.dumps(case))))

    def test_a_lost_loop_record_does_not_open_the_held_out_rows(self):
        self.start()
        stage = self.home / "staging" / UNIT
        shutil.move(stage / "LOOP.json", self.root / "LOOP.json")
        out = self.fails_test("--set", "all", "--show-held-out")
        self.assertIn("LOOP.json", out)

    def test_held_out_rows_shown_to_the_agent_are_counted_on_the_page(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.run_test("--show-held-out")
        self.verify(UNIT)
        self.assertIn("Held-out rows were printed to the agent 1 time(s)",
                      (self.home / "staging" / UNIT / "VERIFY.md").read_text())


class Observations(LoopFlow):
    def note(self):
        logger = self.install_miji()
        self.agree_to_logging()
        self.run_script(logger, "fa-foo", "--note", "Step two leaves the order unclear.")
        return self.ok("observations", "--home", self.home)["skills"]["fa-foo"]["observations"][0]["id"]

    def test_not_fixed_follows_cases_naming_an_observation_even_before_addresses(self):
        oid = self.note()
        self.case("o1", observation=oid)
        self.configure(answers={"c1": GOOD, "c2": GOOD, "c3": GOOD, "o1": STILL_BAD})
        self.assertEqual(json.loads(self.verify(UNIT).stdout), {"verdict": "fail", "kinds": {"not-fixed": 1}})

    def test_addresses_naming_an_observation_whose_case_fails_is_refused(self):
        oid = self.note()
        self.case("o1", observation=oid)
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "addresses": [oid],
                                    "accepted_losses": [{"case": "verify:not-fixed", "reason": REASON}]}))
        self.configure(answers={"c1": GOOD, "c2": GOOD, "c3": GOOD, "o1": STILL_BAD})
        self.verify(UNIT)
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertIn(oid, p.stderr)
        self.assertIn("addresses", p.stderr)


class WorkFolder(LoopFlow):
    def work(self):
        self.start()
        return self.root.joinpath(self.loop("brief")["work"])

    def refused_and_intact(self, word):
        before = {p.relative_to(self.staged).as_posix(): p.read_bytes() for p in self.staged.rglob("*") if p.is_file()}
        self.assertIn(word, self.loop_fails("round"))
        after = {p.relative_to(self.staged).as_posix(): p.read_bytes() for p in self.staged.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_a_work_folder_without_skill_md_is_refused(self):
        (self.work() / "SKILL.md").unlink()
        self.refused_and_intact("SKILL.md")

    def test_a_work_folder_with_another_name_is_refused(self):
        md = self.work() / "SKILL.md"
        md.write_text(md.read_text().replace("name: fa-foo", "name: fa-other"))
        self.refused_and_intact("name")

    def test_skipped_entries_and_cases_in_the_work_folder_are_refused(self):
        work = self.work()
        (work / "SKILL.md").write_text((work / "SKILL.md").read_text() + "x\n")
        for name, word in ((".git", ".git"), ("node_modules", "node_modules"), ("Evals", "evals"), ("evals", "evals")):
            with self.subTest(name=name):
                write(work / name / "x.json", "{}")
                self.refused_and_intact(word)
                shutil.rmtree(work / name)

    def test_links_in_or_as_the_work_folder_are_refused(self):
        work = self.work()
        (work / "SKILL.md").write_text((work / "SKILL.md").read_text() + "x\n")
        os.symlink(self.root, work / "out")
        self.refused_and_intact("link")
        (work / "out").unlink()
        shutil.rmtree(work)
        os.symlink(self.staged, work)
        self.refused_and_intact("link")
        self.assertTrue((self.staged / "SKILL.md").is_file())


class NoSessions(LoopFlow):
    def test_can_run_reports_the_routes_and_starts_nothing(self):
        out = self.ok("test", "--home", self.home, "--live", self.live, "--can-run", "--i-own-this-command")
        self.assertTrue(out["direct"])
        self.env["MIJI_TEST_SESSION"] = shlex.join(["no-such-session-here", "{request}"])
        out = self.ok("test", "--home", self.home, "--live", self.live, "--can-run", "--i-own-this-command")
        self.assertFalse(out["direct"])
        self.assertIn("sub-agents", out["sub_agents"])
        self.assertEqual(self.calls(), [])

    def test_cases_that_cannot_run_here_are_kept_and_go_through_not_verified(self):
        self.env["MIJI_TEST_SESSION"] = shlex.join(["no-such-session-here", "{request}"])
        self.env["MIJI_TEST_GRADER"] = shlex.join(["no-such-reader-here", "{request}"])
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()),
                                    "no_tests_reason": "No tool here can start a session; the person accepted that."}))
        self.run_test("--no-tests", "--sub-agents", "no")
        results = (self.home / "staging" / UNIT / "RESULTS.md").read_text()
        self.assertIn("3 test case(s), not run on this machine", results)
        self.assertEqual(json.loads(self.verify(UNIT).stdout), {"verdict": "fail", "kinds": {"not-verified": 2}})
        path.write_text(json.dumps({**json.loads(path.read_text()),
                                    "accepted_losses": [{"case": "verify:not-verified", "reason": REASON}]}))
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)


class SplitAndGate(LoopFlow):
    def test_every_case_an_observation_case_says_nothing_was_held_out(self):
        for cid, oid in (("o1", "aaaa1111"), ("o2", "bbbb2222"), ("o3", "cccc3333")):
            self.case(cid, observation=oid)
        for cid in ("c1", "c2", "c3"):
            (self.staged / "evals" / f"{cid}.json").unlink()
        (self.staged / "evals" / "split.json").unlink()
        self.run_test("--split")
        self.configure(answers={c: GOOD for c in ("o1", "o2", "o3")})
        self.verify(UNIT)
        self.assertIn("No case was held out", (self.home / "staging" / UNIT / "VERIFY.md").read_text())

    def test_the_gate_compares_the_visible_runs(self):
        import verify_gate as vg
        stage = self.home / "staging" / UNIT
        self.start()
        import loop
        kept = loop.summary(stage)
        data = json.loads((stage / "RESULTS.json").read_text())
        data["visible_runs"] = kept["visible_runs"] + 1
        (stage / "RESULTS.json").write_text(json.dumps(data))
        with self.assertRaises(SystemExit) as e:
            vg.check_loop({"stage": stage, "no_tests_reason": None}, {"loop": kept, "consultations": 0}, "again")
        self.assertIn("visible run", str(e.exception.code))

    def test_loop_json_must_be_on_the_page(self):
        self.start(2)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.one_round()
        self.verify(UNIT)
        self.approve_spec(UNIT)
        stage = self.home / "staging" / UNIT
        items = [*self.unit_doc(UNIT), "--doc", "R", stage / "RESULTS.md", "--doc", "V", stage / "VERIFY.md"]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review(f"{UNIT}-diff", *items)
        self.feedback(f"{UNIT}-diff")
        self.assertIn("LOOP.json", self.apply(UNIT, "--review", f"{UNIT}-diff").stderr)

    def test_the_gate_compares_the_rubric_lines(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.verify(UNIT)
        path = self.home / "staging" / UNIT / "VERIFY.json"
        data = json.loads(path.read_text())
        data["rubric_lines"][0]["line"] = "Anything goes."
        path.write_text(json.dumps(data))
        from verify_page import markdown
        (path.parent / "VERIFY.md").write_text(markdown(data))
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertIn("does not match what it records", p.stderr)
