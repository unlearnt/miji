"""The test runner's safety: what a case may plant, what a session command may do, where scratch projects live
and how they go away, and the sub-agent route. Stub sessions only."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from runner_support import GOOD, SESSION_STUB, RunnerFlow, shlex  # puts the scripts on the path
import sessions  # noqa: E402
from support import SCRIPTS, TOOL, write


class CasePaths(RunnerFlow):
    def test_a_case_may_not_plant_tool_files_or_odd_paths(self):
        self.unit()
        planted = {".mcp.json": "{}", "sub/.claude/skills/evil/SKILL.md": "x", "sub/.claude/settings.json": "{}",
                   "CLAUDE.md": "x", "docs/AGENTS.md": "x", ".": "x", "a": "x", "a/b": "x", "n\u0000ul": "x",
                   "x/../y": "x", ".opencode/opencode.json": "{}"}
        self.case("c1", files=planted)
        self.case("c2", items=[{"id": "f", "text": "t", "kind": "file", "path": ".", "check": "exists"}])
        out = self.fails_test("--check")
        for words in (".mcp.json", "sub/.claude/skills", "settings.json", "CLAUDE.md", "AGENTS.md", "'.'",
                      "cannot be inside it", "forward slashes", "x/../y", "opencode.json"):
            self.assertIn(words, out)

    def test_ids_are_skill_name_words_and_reserved_names_are_refused(self):
        self.unit()
        for n, cid in enumerate(("fitted-to-tests", "..", "-rf", "Upper")):
            write(self.staged / "evals" / f"x{n}.json", json.dumps(
                {"id": cid, "job": "write", "request": "case:x do", "checklist": [{"id": "f", "text": "t", "kind": "fact"}]}))
        out = self.fails_test("--check")
        self.assertEqual(out.count("must be lowercase words"), 4)

    def test_a_request_that_looks_like_an_option_is_refused(self):
        self.unit()
        write(self.staged / "evals" / "c1.json", json.dumps(
            {"id": "c1", "job": "write", "request": "--add-dir /", "checklist": [{"id": "f", "text": "t", "kind": "fact"}]}))
        self.assertIn("starts with '-'", self.fails_test("--check"))

    def test_a_staged_edit_to_a_neighbour_is_seen_only_after(self):
        self.add_skill("neighbour")
        self.unit()
        write(self.home / "staging" / "improve-foo" / "edits" / ".claude" / "skills" / "neighbour" / "extra.md", "x\n")
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        seen = {c["version"]: ".claude/skills/neighbour/extra.md" in c["files"] for c in self.calls("session")}
        self.assertEqual(seen, {"old": False, "new": True})

    def test_a_staged_edit_into_a_neighbours_evals_does_not_break_the_run(self):
        self.add_skill("neighbour")
        self.unit()
        write(self.home / "staging" / "improve-foo" / "edits" / ".claude" / "skills" / "neighbour" / "evals" / "x.json", "{}")
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.assertEqual(self.rows(self.run_test())["c1"]["status"], "pass")


class Commands(RunnerFlow):
    def refused(self, argv, *extra, who="MIJI_TEST_SESSION"):
        self.env[who] = shlex.join(argv)
        return self.fails_test(*extra)

    def test_a_command_that_skips_permission_checks_is_refused_even_when_owned(self):
        self.unit()
        self.case("c1")
        for extra in (["--dangerously-skip-permissions"], ["--permission-mode", "bypassPermissions"],
                      ["--allow-dangerously-skip-permissions"]):
            with self.subTest(extra=extra):
                self.assertIn("permission checks", self.refused([sys.executable, SESSION_STUB, "{request}", *extra],
                                                                "--i-own-this-command"))
        self.set_session([sys.executable, SESSION_STUB, "{request}"])
        self.assertIn("permission checks", self.refused([sys.executable, SESSION_STUB, "{request}",
                                                         "--dangerously-skip-permissions"], who="MIJI_TEST_GRADER"))
        self.assertEqual(self.calls(), [])

    def test_every_custom_command_needs_the_owner_flag_widening_or_not(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        for extra in ([], ["--permission-mode", "acceptEdits"], ["--allowedTools", "{allow}", "Bash"],
                      ["--add-dir", "/"]):
            with self.subTest(extra=extra):
                self.set_session([sys.executable, SESSION_STUB, "{request}", *extra])
                out = self.fails("test", "--home", self.home, "--live", self.live, "--id", "improve-foo")
                self.assertIn("--i-own-this-command", out)
        self.set_session([sys.executable, SESSION_STUB, "{request}", "--add-dir", "/"])
        self.run_test()

    def test_a_template_without_the_request_is_refused(self):
        self.unit()
        self.case("c1")
        self.assertIn("{request}", self.refused([sys.executable, SESSION_STUB, "case:c1"]))

    def test_the_default_command(self):
        for shell in (False, True):
            values = sessions.session_values("hi", "m", shell, "/tmp/scratch/p1", "/work/proj")
            argv = sessions.fill(sessions.DEFAULT_SESSION, values)
            self.assertFalse([t for t in argv if any(f in t for f in sessions.NEVER)], argv)
            self.assertEqual(argv[argv.index("--setting-sources") + 1], "project,local")
            self.assertIn("--strict-mcp-config", argv)
            allow = argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")]
            deny = argv[argv.index("--disallowedTools") + 1:]
            self.assertEqual(allow[:2], ["Read(//tmp/scratch/p1/**)", "Edit(//tmp/scratch/p1/**)"])
            # a skill with allowed-tools in its frontmatter loads only when the Skill tool is allowed
            self.assertIn("Skill", allow)
            self.assertTrue({"Read(//work/proj/**)", "Edit(//work/proj/**)", "Read(~/**)", "Edit(~/**)"} <= set(deny))
            self.assertEqual(("Bash" in allow, "Bash" in deny), (shell, not shell))
        self.assertIn("Skill", sessions.grader_values("p", "m")["deny"])  # the grader gets no tools at all
        self.assertIsNone(sessions.grader_values("p", "m")["allow"])
        self.assertNotIn("--model", sessions.fill(sessions.DEFAULT_SESSION,
                                                  sessions.session_values("hi", None, False, "/a", "/b")))
        with self.assertRaises(SystemExit):
            sessions.fill(["x", "{request}"], {"request": "-rf"})

    def test_shell_only_with_both_the_case_flag_and_allow_shell(self):
        self.set_session([sys.executable, SESSION_STUB, "{request}", "--allowedTools", "{allow}",
                          "--disallowedTools", "{deny}"])
        self.unit()
        self.case("c1", needs_shell=True)
        self.case("c2")
        self.configure(answers={"c1": GOOD, "c2": GOOD})
        self.assertIn("--allow-shell", self.fails_test())
        self.run_test("--allow-shell")
        for call in self.calls("session"):
            argv = call["argv"]
            allow = argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")]
            deny = argv[argv.index("--disallowedTools") + 1:]
            self.assertEqual(("Bash" in allow, "Bash" in deny), (call["case"] == "c1", call["case"] == "c2"))
            self.assertIn(f"Read(/{call['cwd']}/**)", allow)

    def test_the_default_command_is_refused_for_another_layout(self):
        self.unit()
        self.case("c1")
        del self.env["MIJI_TEST_SESSION"]
        moved = self.project / ".opencode"
        (self.project / ".claude").rename(moved)
        out = self.fails("test", "--home", moved / "miji", "--live", moved / "skills", "--id", "improve-foo",
                         "--i-own-this-command")
        self.assertIn("--session-command", out)


class Scratch(RunnerFlow):
    def test_raw_results_stay_local_and_scratch_projects_are_private_and_removed(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"]}})
        self.run_test()
        local = self.home / "local"
        self.assertEqual((local / ".gitignore").read_text(), "*\n")
        self.assertTrue(any("ANSWER" in p.read_text() for p in local.rglob("*.txt")))
        for p in (p for p in (self.home / "staging").rglob("*") if p.is_file()):
            self.assertNotIn("ANSWER", p.read_text(), p)
        for call in self.calls("session"):
            self.assertFalse(call["cwd"].startswith(str(self.project)))
            self.assertEqual(call["mode"] & 0o077, 0)
            self.assertFalse([f for f in call["files"] if "/evals/" in f])
        self.assertEqual(self.leftover_projects(), [])

    def test_keep_scratch_keeps_only_runs_that_did_not_pass(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": {"old": ["good"], "new": ["bad"]}})
        self.run_test("--keep-scratch")
        self.assertEqual(len(self.leftover_projects()), 2)
        self.run_test("--clean")
        self.assertEqual(self.leftover_projects(), [])

    def test_links_in_a_skill_are_left_out(self):
        outside = write(self.root / "outside" / "secret.txt", "secret\n")
        self.add_skill("linky")
        (self.live / "linky" / "shared").symlink_to(outside.parent)
        (self.live / "linky" / "dangling").symlink_to(self.root / "nowhere")
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        table = self.run_test()
        self.assertEqual(table["skipped_links"], ["linky/dangling", "linky/shared"])
        self.assertFalse([f for c in self.calls("session") for f in c["files"] if "secret" in f])

    def test_an_interrupted_run_ends_its_sessions_and_removes_its_projects(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, sleep={"c1": 60})
        proc = subprocess.Popen([sys.executable, str(TOOL), "test", "--home", str(self.home), "--live", str(self.live),
                                 "--id", "improve-foo", *self.OWNED], env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, preexec_fn=sigint_as_at_a_terminal)
        self.addCleanup(proc.kill)
        deadline = time.monotonic() + 30
        while len(self.calls("session")) < 2 and time.monotonic() < deadline:
            time.sleep(0.2)
        # without this the test passes when the run never started a session at all
        started = self.calls("session")
        self.assertTrue(started, "no session was started, so nothing was interrupted")
        for call in started:
            os.kill(call["pid"], 0)  # still running when the run is interrupted
        proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=20)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.leftover_projects(), [])
        for call in self.calls("session"):
            with self.assertRaises(ProcessLookupError):
                for _ in range(50):
                    os.kill(call["pid"], 0)
                    time.sleep(0.1)
        self.assertFalse((self.home / "staging" / "improve-foo" / "RESULTS.json").exists())


class Jobs(RunnerFlow):
    def mixed(self):
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.split([], ["c1", "c2", "c3"])
        self.configure(answers={"c1": GOOD, "c2": {"old": ["bad"], "new": ["good"]},
                                "c3": {"old": ["good"], "new": ["bad", "good"]}})

    def test_emit_and_collect_give_the_same_table_and_say_who_ran_them(self):
        self.mixed()
        direct = self.run_test()
        shutil.rmtree(self.stub / "counts")
        out = self.by_jobs(self.home / "local" / "jobs" / "one")
        for key in ("cases", "counts", "blocking", "coverage"):
            self.assertEqual(out[key], direct[key], key)
        self.assertEqual((out["mode"], out["before_from_cache"]), ("sub-agents", 0))
        self.assertIn("sub-agents", (self.home / "staging" / "improve-foo" / "RESULTS.md").read_text())

    def test_the_jobs_folder_is_a_folder_of_its_own_inside_local_jobs(self):
        self.unit()
        self.case("c1")
        for folder in (self.root / "elsewhere", self.home / "local", self.home / "local" / "jobs"):
            with self.subTest(folder=folder):
                self.assertIn("local", self.fails_test("--emit-jobs", folder))

    def test_a_run_is_not_overwritten_and_a_changed_unit_or_a_cleaned_project_is_refused(self):
        self.unit()
        self.case("c1", items=[{"id": "f", "text": "t", "kind": "file", "path": "x.txt", "check": "absent"}])
        folder = self.home / "local" / "jobs" / "one"
        self.run_test("--emit-jobs", folder)
        self.assertIn("already holds a run", self.fails_test("--emit-jobs", folder))
        self.run_test("--clean")
        for result in (folder / "jobs").glob("*.json"):
            write(folder / "results" / (result.stem + ".txt"), "ANSWER good for c1")
        self.assertIn("is gone", self.fails_test("--collect", folder))
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "more\n")
        self.assertIn("changed since", self.fails_test("--collect", folder))

    def test_collect_without_an_id_says_so(self):
        self.unit()
        out = self.fails("test", "--home", self.home, "--live", self.live, "--collect", self.home / "local" / "jobs" / "x")
        self.assertIn("--id", out)

    def test_an_empty_result_is_errored(self):
        self.unit()
        self.case("c1")
        folder = self.home / "local" / "jobs" / "one"
        self.run_test("--emit-jobs", folder)
        for job in (folder / "jobs").glob("*.json"):
            write(folder / "results" / (job.stem + ".txt"), "")
        out = self.run_test("--collect", folder)
        self.assertEqual(self.rows(out)["c1"]["status"], "errored")

    def test_results_from_sub_agents_are_not_reused_by_a_direct_run(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.by_jobs(self.home / "local" / "jobs" / "one")
        self.assertEqual(self.run_test()["before_from_cache"], 0)


if __name__ == "__main__":
    import unittest
    unittest.main()


def sigint_as_at_a_terminal():
    """Ctrl-C reaches the tool as it does at a terminal. A suite started in the background (`run.py &`) inherits
    SIGINT ignored, and Python keeps it ignored, so the interruption this test sends would never arrive."""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class StopRace(unittest.TestCase):
    """A session started while the run is being interrupted is ended too, not waited for: under load, the
    interruption can land between a session starting and its being listed as running."""

    def setUp(self):
        self.s = sessions
        self.addCleanup(sessions.STOPPED.clear)

    def test_a_session_started_after_the_stop_is_ended_at_once(self):
        self.s.stop_all()
        started = time.monotonic()
        out = self.s.call([sys.executable, "-c", "import time; time.sleep(30)"], cwd=str(SCRIPTS), timeout=60)
        self.assertLess(time.monotonic() - started, 10)
        self.assertIsNotNone(out[2])

    def test_one_already_starting_when_the_stop_comes_is_ended(self):
        real_popen = self.s.subprocess.Popen

        def popen_then_stop(*args, **kwargs):
            p = real_popen(*args, **kwargs)
            self.s.stop_all()  # the interruption lands before the session is listed as running
            return p

        started = time.monotonic()
        with mock.patch.object(self.s.subprocess, "Popen", popen_then_stop):
            self.s.call([sys.executable, "-c", "import time; time.sleep(30)"], cwd=str(SCRIPTS), timeout=60)
        self.assertLess(time.monotonic() - started, 10)
