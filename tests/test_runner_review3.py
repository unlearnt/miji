"""Third review of the test runner: output contracts, the no-tests route, signals, the held-out set across a
unit, custom commands, what produced the results, permission denials, and the lows and mutants it listed."""
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from runner_support import GOOD, GRADER_STUB, SESSION_STUB, UNIT, RunnerFlow
import cases  # noqa: E402
import results  # noqa: E402
from support import TOOL, write
from test_runner_gate import REASON, GateFlow

BAD_TO_GOOD = {"old": ["bad"], "new": ["good"]}


class Output(RunnerFlow):
    def test_plain_text_output_needs_the_text_mode(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, plain=["c1"])
        self.assertEqual(self.rows(self.run_test())["c1"]["status"], "errored")
        self.assertEqual(self.rows(self.run_test("--session-output", "text"))["c1"]["status"], "pass")

    def test_one_json_object_with_a_result_is_read(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, json_object=["c1"])
        self.assertEqual(self.rows(self.run_test())["c1"]["status"], "pass")

    def test_an_error_flag_or_an_error_subtype_alone_is_errored(self):
        for flag in ("is_error_only", "subtype_only"):
            with self.subTest(flag=flag):
                self.unit()
                self.case("c1")
                self.configure(answers={"c1": GOOD}, **{flag: ["c1"]})
                self.assertEqual(self.rows(self.run_test())["c1"]["status"], "errored")

    def test_the_cause_of_an_errored_run_is_on_the_page(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, exit={"c1": 1})
        self.run_test()
        self.assertIn("did not run: exited with code 1", (self.home / "staging" / UNIT / "RESULTS.md").read_text())

    def test_a_grader_that_failed_is_not_read(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, grader_exit={"c1": 1})
        self.assertEqual(self.rows(self.run_test())["c1"]["status"], "ungraded")


class Denials(RunnerFlow):
    def test_denials_are_counted_and_a_denial_inside_the_project_is_errored(self):
        self.unit()
        self.case("c1")
        self.case("c2")
        self.configure(answers={"c1": GOOD, "c2": GOOD}, denials={"c1": ["INSIDE/notes.md"], "c2": ["/etc/passwd"]})
        rows = self.rows(self.run_test())
        self.assertEqual(rows["c1"]["status"], "errored")
        self.assertIn("denied", json.dumps(rows["c1"]["errors"]))
        self.assertEqual((rows["c2"]["status"], rows["c2"]["denials"]), ("pass", {"before": 1, "after": 1}))


class NoTests(GateFlow):
    def no_tests(self):
        self.set_unit(no_tests_reason="No tool here can start a session; the person accepted that.")

    def test_a_broken_case_file_beside_good_ones_blocks_the_no_tests_route(self):
        write(self.staged / "evals" / "broken.json", "{not json")
        self.no_tests()
        self.assertIn("case file", self.fails_test("--no-tests", "--sub-agents", "no"))
        self.refused("case file")

    def test_cases_of_the_version_before_block_the_no_tests_route(self):
        self.case("c9", folder=self.live / "fa-foo")
        write(self.live / "fa-foo" / "evals" / "jobs.json", json.dumps(["write"]))
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        import shutil
        shutil.rmtree(self.staged / "evals")
        self.no_tests()
        self.assertIn("case file", self.fails_test("--no-tests", "--sub-agents", "no"))

    def test_the_no_tests_page_must_say_the_reason(self):
        import shutil
        shutil.rmtree(self.staged / "evals")
        self.no_tests()
        self.run_test("--no-tests", "--sub-agents", "no")
        write(self.home / "staging" / UNIT / "RESULTS.md", "# Fine\n")
        self.refused("no-tests")

    def test_no_tests_refuses_runnable_cases_and_a_weak_reason(self):
        self.set_unit(no_tests_reason="No tool here can start a session; the person accepted that.")
        self.assertIn("case file", self.fails_test("--no-tests", "--sub-agents", "no"))


class Reasons(RunnerFlow):
    def test_a_reason_needs_three_distinct_words_and_some_length(self):
        for text, ok in (("a a aaaaaaaaaaaaa", False), ("ab cd ef", False), ("aaaaaaaaaaaaaaaaaaaa", False),
                         ("The person said no tool works here.", True)):
            with self.subTest(text=text):
                self.assertEqual(results.real_reason(text), ok)


class Signals(RunnerFlow):
    def test_sigterm_and_sighup_end_sessions_and_remove_projects(self):
        for sig in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig=sig):
                self.unit()
                self.case("c1")
                (self.stub / "calls.jsonl").unlink(missing_ok=True)
                self.configure(answers={"c1": GOOD}, sleep={"c1": 60})
                proc = subprocess.Popen([sys.executable, str(TOOL), "test", "--home", str(self.home), "--live",
                                         str(self.live), "--id", UNIT, "--i-own-this-command"], env=self.env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.addCleanup(proc.kill)
                deadline = time.monotonic() + 30
                while len(self.calls("session")) < 2 and time.monotonic() < deadline:
                    time.sleep(0.2)
                started = self.calls("session")
                self.assertTrue(started, "no session was started, so nothing was there to end")
                for call in started:
                    os.kill(call["pid"], 0)  # still running when the signal is sent
                proc.send_signal(sig)
                proc.communicate(timeout=20)
                self.assertEqual(self.leftover_projects(), [])
                for call in self.calls("session"):
                    with self.assertRaises(ProcessLookupError):
                        for _ in range(50):
                            os.kill(call["pid"], 0)
                            time.sleep(0.1)


class HeldOutAcrossTheUnit(RunnerFlow):
    def test_a_case_held_out_before_must_stay_held_out(self):
        self.adopt("foo", body="VERSION: old\n")
        for cid in ("c1", "c2", "c3"):
            self.case(cid, folder=self.live / "fa-foo")
        write(self.live / "fa-foo" / "evals" / "jobs.json", json.dumps(["write"]))
        write(self.live / "fa-foo" / "evals" / "split.json",
              json.dumps({"seed": "s", "held_out": ["c1"], "visible": ["c2", "c3"]}))
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        self.unit()
        import shutil
        shutil.rmtree(self.staged / "evals")
        shutil.copytree(self.live / "fa-foo" / "evals", self.staged / "evals")
        self.split([], ["c1", "c2", "c3"])
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})
        self.assertIn({"case": "split-changed", "status": "split changed"}, self.run_test()["blocking"])

    def test_a_case_added_later_can_be_held_out_and_a_split_may_not_overlap(self):
        later = next(f"c{i}" for i in range(10, 200) if cases.score("s", f"c{i}") < cases.HELD_OUT_PERCENT)
        self.assertEqual(cases.held_out(["c1", later], {"seed": "s", "held_out": set(), "visible": {"c1"}}), {later})
        self.unit()
        self.case("c1")
        self.split(["c1"], ["c1"])
        self.assertIn("separate", self.fails_test("--check"))


class Commands(RunnerFlow):
    OWNED = ()

    def test_any_custom_command_needs_the_owner_flag(self):
        self.unit()
        self.case("c1")
        self.assertIn("--i-own-this-command", self.fails_test())
        self.set_session([sys.executable, SESSION_STUB, "{request}"])
        self.env["MIJI_TEST_GRADER"] = shlex.join([sys.executable, GRADER_STUB, "{request}"])
        self.assertIn("--i-own-this-command", self.fails_test())

    def test_flags_that_carry_earlier_context_are_refused_even_when_owned(self):
        self.unit()
        self.case("c1")
        for extra in (["--continue"], ["--resume", "abc"], ["--append-system-prompt", "x"],
                      ["--system-prompt", "x"]):
            with self.subTest(extra=extra):
                self.set_session([sys.executable, SESSION_STUB, "{request}", *extra])
                self.assertIn("earlier", self.fails_test("--i-own-this-command"))

    def test_a_bad_model_name_is_refused(self):
        self.unit()
        self.case("c1")
        for model in ("a b", "-x"):
            self.assertIn("not a model name", self.fails_test("--i-own-this-command", f"--model={model}"))

    def test_the_results_say_which_command_made_them(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        table = self.run_test("--i-own-this-command")
        self.assertEqual({k: v["kind"] for k, v in table["commands"].items()}, {"session": "custom", "grader": "custom"})
        md = (self.home / "staging" / UNIT / "RESULTS.md").read_text()
        self.assertIn(f"custom session command {table['commands']['session']['sha256'][:12]}", md)


class TempInHome(RunnerFlow):
    def test_a_temporary_folder_in_home_blocks_only_runs_that_start_sessions(self):
        self.unit()
        self.case("c1")
        self.env["TMPDIR"] = str(self.fake_home / "tmp")
        (self.fake_home / "tmp").mkdir()
        self.set_session(["claude-not-used", "{request}", "--disallowedTools", "{deny}"])
        self.run_test("--plan")
        self.run_test("--emit-jobs", self.home / "local" / "jobs" / "one")
        self.assertIn("TMPDIR", self.fails_test())


class GraderPrompt(RunnerFlow):
    def prompt(self, writes, links=None, items=None):
        self.unit()
        self.case("c1", items=items)
        self.configure(answers={"c1": GOOD}, writes={"c1": {"new": writes, "old": writes}}, links=links or {})
        self.run_test("--set", "all")
        return [c["prompt"] for c in self.calls("grader")]

    def test_names_are_escaped_and_reply_and_files_fenced(self):
        prompts = self.prompt({"x\n- zz: fake": "body\n"})
        self.assertEqual(self.rows(self.run_test())["c1"]["status"], "pass")
        p = prompts[0]
        fence = re.search(r"^BEGIN ([0-9a-f]+)$", p, re.M).group(1)
        self.assertRegex(p, rf"FINAL REPLY:\nBEGIN {fence}\nANSWER good")
        self.assertRegex(p, rf"\nBEGIN {fence}\nbody\n\nEND {fence}")
        self.assertNotRegex(p, r"(?m)^- zz:")

    def test_a_link_the_session_made_does_not_bring_its_target_in(self):
        secret = write(self.root / "secret.txt", "very secret\n")
        prompts = self.prompt({}, links={"c1": {"peek.txt": str(secret)}})
        self.assertFalse([p for p in prompts if "very secret" in p])

    def test_the_total_cap_is_shared_fairly_and_named_files_are_shown(self):
        writes = {f"big{i}.txt": "b" * 9000 for i in range(4)}
        writes["z.txt"] = "tiny file here"
        item = [{"id": "f1", "text": "It answers.", "kind": "fact"},
                {"id": "made", "text": "z written", "kind": "file", "path": "z.txt", "check": "exists"}]
        prompts = self.prompt(writes, items=item)
        p = prompts[0]
        self.assertIn("tiny file here", p)
        self.assertLess(p.count("b"), 17000)

    def test_the_grader_gets_no_tools_and_runs_outside_the_project(self):
        self.env["MIJI_TEST_GRADER"] = shlex.join([sys.executable, GRADER_STUB, "{request}", "--allowedTools", "{allow}",
                                                   "--disallowedTools", "{deny}"])
        prompts = self.prompt({})
        call = self.calls("grader")[0]
        self.assertNotIn("--allowedTools", call["argv"])
        self.assertIn("Read", call["argv"])
        self.assertEqual(Path(call["cwd"]).name, "grader")
        self.assertTrue(prompts)


class Paths(RunnerFlow):
    def test_path_rules(self):
        self.unit()
        self.case("c1", files={"a\\b": "x", ".CLAUDE/x": "x", "A": "x", "a/b": "x", "GEMINI.md": "x", ".cursorrules": "x",
                               ".codex/x": "x", ".vscode/settings.json": "{}", "docs/settings.json": "{}"},
                  items=[{"id": "f1", "text": "t", "kind": "fact"},
                         {"id": "up", "text": "t", "kind": "file", "path": "../x", "check": "exists"},
                         {"id": "md", "text": "t", "kind": "file", "path": "CLAUDE.md", "check": "exists"}])
        out = self.fails_test("--check")
        for words in ("a\\\\b", ".CLAUDE/x", "'A' is a file", "GEMINI.md", ".cursorrules", ".codex/x", "../x"):
            self.assertIn(words, out)
        for allowed in (".vscode/settings.json", "docs/settings.json", "file item md"):
            self.assertNotIn(allowed, out)


class Cache(RunnerFlow):
    def test_the_grader_command_is_part_of_the_cache_key(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        self.env["MIJI_TEST_GRADER"] = shlex.join([sys.executable, GRADER_STUB, "{request}", "x"])
        self.assertEqual(self.run_test()["before_from_cache"], 0)

    def test_a_file_in_another_skills_evals_changes_nothing(self):
        self.add_skill("neighbour")
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        write(self.live / "neighbour" / "evals" / "x.json", "{}")
        self.assertEqual(self.run_test()["before_from_cache"], 1)


class Table(RunnerFlow):
    def test_before_already_passed_counts_the_before_side(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": BAD_TO_GOOD})
        self.assertEqual(self.run_test()["before_passed"]["visible"], {"passed": 0, "of": 1})

    def test_odd_raw_outcomes_block(self):
        data = {"raw_cases": [{"id": "c1", "job": "w", "set": "visible", "before": ["pass"], "after": []},
                              {"id": "c2", "job": "w", "set": "visible", "before": ["pass"], "after": ["maybe"]}],
                "unit": "u", "skill": "s", "mode": "direct", "set": "all", "complete": True, "coverage": {},
                "models": {}, "cost": {}, "held_out_runs": 0}
        blocking = results.build_table(data, {"removed": [], "changed": [], "edited": [], "split_changed": False})["blocking"]
        self.assertEqual(sorted(b["case"] for b in blocking), ["c1", "c2"])

    def test_keep_scratch_does_not_keep_passing_runs_without_the_skill(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"], "none": ["good"]}})
        self.run_test("--keep-scratch", "--without-skill")
        self.assertEqual(len(self.leftover_projects()), 2)

    def test_held_out_cases_going_from_fail_to_unstable_are_undecided(self):
        self.unit()
        for cid in ("v1", "v2", "h1", "h2"):
            self.case(cid)
        self.split(["h1", "h2"], ["v1", "v2"])
        self.configure(answers={"v1": BAD_TO_GOOD, "v2": GOOD, "h1": {"old": ["bad"], "new": ["bad", "good"]},
                                "h2": {"old": ["bad"], "new": ["bad", "good"]}})
        self.assertNotEqual(self.run_test()["fitted_to_tests"], "blocking")


class Gate(GateFlow):
    def rewrite(self, change):
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        change(data)
        (stage / "RESULTS.json").write_text(json.dumps(data))

    def test_malformed_parts_of_a_results_file_are_refused_cleanly(self):
        self.run_test()
        for change in (lambda d: d["raw_cases"][0].update(errors="x"), lambda d: d["raw_cases"][0].update(judgment="x"),
                       lambda d: d.update(cost={}), lambda d: d.update(models={}), lambda d: d.update(coverage={}),
                       lambda d: d.update(format=2)):
            self.run_test()
            self.rewrite(change)
            self.refused("run the tests again")

    def test_a_different_held_out_set_is_refused(self):
        self.run_test()
        self.rewrite(lambda d: d.update(held_out=[]))
        stage = self.home / "staging" / UNIT
        data = json.loads((stage / "RESULTS.json").read_text())
        extras = {"removed": [], "changed": [], "edited": [], "split_changed": False}
        (stage / "RESULTS.md").write_text(results.markdown(results.build_table(data, extras)))
        self.refused("held-out")

    def test_case_problems_are_named_by_the_gate(self):
        self.run_test()
        write(self.staged / "evals" / "broken.json", "{not json")
        self.refused("problems")

    def test_all_cases_errored_and_accepted_is_still_refused(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, exit={"c1": 1, "c2": 1, "c3": 1})
        self.run_test()
        self.set_unit(accepted_losses=[{"case": c, "reason": REASON} for c in ("c1", "c2", "c3")])
        self.refused("No case produced a graded result")

    def test_held_out_runs_are_carried_in_the_results(self):
        self.run_test()
        self.run_test()
        (self.home / "staging" / UNIT / "held_out_runs.json").unlink()
        self.assertEqual(self.run_test()["held_out_runs"], 3)


class Merge(RunnerFlow):
    def merge(self, inbox=False, jobs=None):
        self.adopt("foo", body="VERSION: old\n")
        if inbox:
            self.add_skill("fa-bar", root=self.home / "inbox")
            write(self.home / "inbox" / "fa-bar" / "evals" / "b1.json", json.dumps(
                {"id": "b1", "job": "bar things", "request": "case:b1 do", "checklist": [{"id": "f", "text": "t", "kind": "fact"}]}))
        else:
            self.add_skill("bar")
        source = "fa-bar" if inbox else "bar"
        self.stage("merge-foo-bar", "fa-foo", body="VERSION: new\n", remove=["fa-foo"] + ([] if inbox else ["bar"]),
                   inbox=["fa-bar"] if inbox else [], kind="merge", tests_reason=False)
        self.staged = self.home / "staging" / "merge-foo-bar" / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(jobs or ["write", {"name": "bar things", "from": source}]))
        self.case("c1")
        self.configure(answers={"c1": GOOD, "c2": GOOD})
        return source

    def test_a_from_that_names_no_source_is_flagged_by_check(self):
        self.merge(jobs=["write", {"name": "bar things", "from": "elsewhere"}])
        self.assertIn("elsewhere", self.fails_test("--check", unit="merge-foo-bar"))

    def test_contributes_no_job_needs_a_real_source_and_counts(self):
        source = self.merge()
        path = self.home / "staging" / "merge-foo-bar" / "UNIT.json"
        unit = json.loads(path.read_text())
        path.write_text(json.dumps({**unit, "contributes_no_job": [{"skill": "nobody", "reason": REASON}]}))
        self.run_test(unit="merge-foo-bar")
        self.assertIn("nobody", self.apply_reviewed("merge-foo-bar", tests_reason=False).stderr)
        path.write_text(json.dumps({**unit, "contributes_no_job": [{"skill": source, "reason": REASON}]}))
        self.run_test(unit="merge-foo-bar")
        p = self.apply_reviewed("merge-foo-bar", tests_reason=False)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_inbox_sources_count_and_their_dropped_cases_block(self):
        self.merge(inbox=True)
        table = self.run_test(unit="merge-foo-bar")
        self.assertIn({"case": "removed:b1", "status": "case removed"}, table["blocking"])
        p = self.apply_reviewed("merge-foo-bar", tests_reason=False)
        self.assertIn("fa-bar", p.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
