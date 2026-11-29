"""Last review before a real trial: catalog names marked as names only, reasons in any script, denied skill
calls, the pending-decisions page reading the disk, abandoned units, page times kept local, and the lows."""
import json
import socket
import subprocess
import sys
import time
import urllib.request

from runner_support import GOOD, GRADER_STUB, SESSION_STUB, UNIT, RunnerFlow, shlex
import organizer  # noqa: E402
import results  # noqa: E402
import runner  # noqa: E402
import sessions  # noqa: E402
from support import SUMMARY, TOOL, write
from test_history import Flow


class CatalogNames(Flow):
    def test_only_names_marked_as_names_count_and_evals_are_skipped(self):
        self.adopt("lint", body="Do the lint job, then make a plan.\n")
        self.add_skill("plan")
        write(self.live / "fa-lint" / "evals" / "jobs.json", json.dumps([{"name": "x", "from": "old-tool"}]))
        self.adopt("notes", body="Hand over to `plan`, or /lint, or the lint skill.\n")

        skills = {s["name"]: s for s in self.ok("catalog-data", "--home", self.home, "--live", self.live)["skills"]}

        self.assertEqual((skills["fa-lint"]["mentions"], skills["fa-lint"]["possibly_stale"]), ([], []))
        self.assertEqual(skills["fa-notes"]["mentions"], ["plan"])
        self.assertEqual(skills["fa-notes"]["possibly_stale"], ["lint"])

    def test_the_accepted_risk_is_in_the_catalog_facts(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--risk", "deletes tmp/ without asking",
                       "--risk-acknowledged", "fine, keep it as it is")
        self.assertEqual(p.returncode, 0, p.stderr)
        facts = self.ok("catalog-data", "--home", self.home, "--live", self.live)["skills"][0]
        self.assertEqual(facts["risk"], "deletes tmp/ without asking")


class Reasons(RunnerFlow):
    def test_reasons_without_spaces_need_six_characters(self):
        for text, ok in (("这个请求现在不在范围内", True), ("この依頼は今は対象外です", True), ("好的", False),
                         ("The person said no tool works here.", True), ("a a aaaaaaaaaaaaa", False)):
            with self.subTest(text=text):
                self.assertEqual(results.real_reason(text), ok)


class Denials(RunnerFlow):
    def test_a_denied_skill_or_pathless_call_is_errored_but_not_bash(self):
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, denials={
            "c1": [{"tool_name": "Skill", "tool_input": {"skill": "fa-foo"}}],
            "c2": [{"tool_name": "WebFetch", "tool_input": {"url": "https://x"}}],
            "c3": [{"tool_name": "Bash", "tool_input": {"command": "ls"}}]})
        rows = self.rows(self.run_test())
        self.assertEqual([rows[c]["status"] for c in ("c1", "c2", "c3")], ["errored", "errored", "pass"])
        self.assertIn("tool calls denied", (self.home / "staging" / UNIT / "RESULTS.md").read_text())


class PendingPage(Flow):
    def build(self, rid, round_no=1):
        write(self.home / "staging" / rid.rsplit("-", 1)[0] / "UNIT.json", json.dumps({"kind": "adoption"}))
        doc = write(self.root / f"{rid}.md", f"text {round_no}\n")
        self.ok("review", "--home", self.home, "--id", rid, "--round", round_no, "--title", "t", "--no-open",
                "--summary", *SUMMARY, "--doc", "D", doc)

    def start(self):
        self.proc = subprocess.Popen([sys.executable, str(TOOL), "reviews", "--home", str(self.home), "--no-open",
                                      "--wait", "--timeout", "30", "--grace", "1"], env=self.env,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.proc.kill)
        line = self.proc.stdout.readline()
        self.url = line[line.index("http://"):].strip()

    def post(self, rid, n=1):
        body = f"MIJI REVIEW {rid} round {n} nonce {self.nonce(rid, n)}\nDECISION: approved\n".encode()
        try:
            return urllib.request.urlopen(urllib.request.Request(self.url + f"{rid}/feedback", data=body), timeout=10).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_an_answer_on_disk_and_a_rebuilt_round_are_seen(self):
        self.build("a-spec")
        self.build("b-spec")
        self.start()
        self.feedback("b-spec")
        self.assertEqual(json.loads(urllib.request.urlopen(self.url + "status").read())["b-spec"], "approved")
        self.build("a-spec", round_no=2)
        self.assertIn("text 2", urllib.request.urlopen(self.url + "a-spec/").read().decode())
        self.assertEqual(self.post("a-spec", 2), 204)
        out, _ = self.proc.communicate(timeout=20)
        self.assertIn("0 reviews still waiting", out)

    def test_idle_connections_do_not_stall_the_page(self):
        self.build("a-spec")
        self.start()
        host, port = self.url.split("//")[1].split("/")[0].split(":")
        idle = [socket.create_connection((host, int(port))) for _ in range(3)]
        self.addCleanup(lambda: [s.close() for s in idle])
        started = time.monotonic()
        urllib.request.urlopen(self.url, timeout=10).read()
        self.assertLess(time.monotonic() - started, 2)

    def test_reviews_of_an_abandoned_unit_are_leftovers_not_waiting(self):
        self.build("a-spec")
        doc = write(self.root / "x.md", "x\n")
        self.ok("review", "--home", self.home, "--id", "gone-spec", "--title", "t", "--no-open", "--summary", *SUMMARY,
                "--doc", "D", doc)
        self.ok("reviews", "--home", self.home, "--no-open")
        html = (self.home / "reviews" / "index.html").read_text()
        data = json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])
        self.assertEqual([r["review"] for r in data["waiting"]], ["a-spec"])
        self.assertEqual(data["leftovers"], ["gone-spec"])
        self.assertTrue(data["written"])
        self.assertEqual(self.ok("scan", "--home", self.home, "--live", self.live)["counts"]["reviews_waiting"], 1)

    def test_a_plain_unit_review_takes_its_kind_from_the_unit(self):
        write(self.home / "staging" / "adopt-x" / "UNIT.json", json.dumps({"kind": "adoption"}))
        doc = write(self.root / "x.md", "x\n")
        self.ok("review", "--home", self.home, "--id", "adopt-x", "--title", "t", "--no-open", "--summary", *SUMMARY,
                "--doc", "D", doc)
        self.ok("reviews", "--home", self.home, "--no-open")
        html = (self.home / "reviews" / "index.html").read_text()
        self.assertIn('"kind": "adoption"', html)


class PageTimesStayLocal(Flow):
    def test_page_times_are_written_atomically_and_never_into_the_history(self):
        record = write(self.root / "r1.json", json.dumps({"nonce": "n"}))
        replaced = []
        real = organizer.os.replace
        organizer.os.replace = lambda a, b: (replaced.append(b), real(a, b))
        try:
            organizer.note_times(record, "2026-01-01T00:00:00.000000Z", "2026-01-01T00:00:05.000000Z")
        finally:
            organizer.os.replace = real
        self.assertEqual(replaced, [record])
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])
        self.assertEqual(self.apply_reviewed("adopt-foo").returncode, 0)
        self.assertNotIn("page_seconds", (self.only_entry() / "ENTRY.json").read_text())
        times = (self.home / "local" / "page-times.jsonl").read_text()
        self.assertIn("adopt-foo-diff", times)


class Commands(RunnerFlow):
    def test_short_context_flags_only_for_claude_and_the_equals_form(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.set_session(["sh", "-c", f'{shlex.quote(sys.executable)} {shlex.quote(SESSION_STUB)} "$0"', "{request}"])
        self.run_test()
        for argv, why in ((["claude", "-p", "{request}", "-c"], "earlier context"),
                          ([sys.executable, SESSION_STUB, "{request}", "--resume=abc"], "earlier context"),
                          ([sys.executable, SESSION_STUB, "{request}", "--dangerously-load-development-channels"],
                           "permission checks")):
            with self.subTest(argv=argv):
                self.set_session(argv)
                self.assertIn(why, self.fails_test())

    def test_empty_text_output_is_errored(self):
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD}, no_result=["c1"], plain=[])
        self.set_session(["sh", "-c", "exit 0", "{request}"])
        self.assertEqual(self.rows(self.run_test("--session-output", "text"))["c1"]["status"], "errored")

    def test_the_runner_registers_its_cleanup_on_exit(self):
        registered = []
        real = runner.atexit.register
        runner.atexit.register = registered.append
        try:
            runner.drive({"workers": 1}, {"runs": [], "grades": [], "selected": [], "sides": []})
        finally:
            runner.atexit.register = real
        self.assertIn(sessions.stop_all, registered)


class Stamping(RunnerFlow):
    def test_stamping_the_usage_line_does_not_invalidate_results(self):
        self.install_miji()
        self.adopt("bar")  # a skill outside the unit, which stamping changes too
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD})
        self.run_test()
        self.ok("stamp", "--live", self.live)
        self.assertIn("<!-- miji:log -->", (self.live / "fa-bar" / "SKILL.md").read_text())
        self.assertEqual(self.run_test("--plan")["before_from_cache"], 1)  # the plan writes nothing
        p = self.apply_reviewed(UNIT, tests_reason=False)
        self.assertEqual(p.returncode, 0, p.stderr)


class GraderBudget(RunnerFlow):
    def test_named_files_first_a_total_budget_and_the_grader_outside_the_project(self):
        self.unit()
        writes = {f"big{i}.txt": "b" * 9000 for i in range(5)}
        writes["named.txt"] = "n" * 9000
        self.case("c1", items=[{"id": "f1", "text": "t", "kind": "fact"},
                               {"id": "made", "text": "t", "kind": "file", "path": "named.txt", "check": "exists"}])
        self.configure(answers={"c1": GOOD}, writes={"c1": {"new": writes, "old": writes}})
        self.run_test()
        call = self.calls("grader")[0]
        self.assertEqual(call["cwd"], str(self.scratch / "grader"))
        prompt = call["prompt"]
        self.assertLessEqual(prompt.count("b") + prompt.count("n" * 100) * 100, sessions.FILES_TOTAL_CHARS + 200)
        self.assertIn("n" * sessions.FILE_CHARS, prompt)


class Merge(RunnerFlow):
    def inbox_merge(self, split=None):
        self.adopt("foo", body="VERSION: old\n")
        self.add_skill("fa-bar", root=self.home / "inbox")
        if split:
            for cid in ("b1", "b2", "b3"):
                self.case(cid, folder=self.home / "inbox" / "fa-bar")
            write(self.home / "inbox" / "fa-bar" / "evals" / "split.json", json.dumps(split))
        self.stage("m", "fa-foo", body="VERSION: new\n", remove=["fa-foo"], inbox=["fa-bar"], kind="merge",
                   tests_reason=False)
        self.staged = self.home / "staging" / "m" / "fa-foo"
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        self.case("c1")
        self.configure(answers={c: GOOD for c in ("c1", "b1", "b2", "b3")})

    def test_an_inbox_source_without_a_case_blocks_the_merge(self):
        self.inbox_merge()
        self.run_test(unit="m")
        self.assertIn("fa-bar", self.apply_reviewed("m", tests_reason=False).stderr)

    def test_a_split_of_an_inbox_source_must_hold(self):
        self.inbox_merge(split={"seed": "s", "held_out": ["b1"], "visible": ["b2", "b3"]})
        import shutil
        shutil.copytree(self.home / "inbox" / "fa-bar" / "evals", self.staged / "evals", dirs_exist_ok=True)
        write(self.staged / "evals" / "jobs.json", json.dumps(["write"]))
        write(self.staged / "evals" / "split.json", json.dumps({"seed": "s", "held_out": [], "visible": ["b1", "b2", "b3", "c1"]}))
        self.assertIn({"case": "split-changed", "status": "split changed"}, self.run_test(unit="m")["blocking"])


class MergeAccounting(Flow):
    def test_apply_checks_the_accounting_and_accepts_sub_headings_but_not_code(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        stage = self.stage("u", "fa-a", remove=["fa-a"], kind="improvement")
        self.approve_spec("u")
        unit = json.loads((stage / "UNIT.json").read_text())
        (stage / "UNIT.json").write_text(json.dumps({**unit, "kind": "merge", "remove": ["fa-a", "b"]}))
        items = [*self.unit_doc("u")]
        items += [x for f in sorted((stage / "fa-a").rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for n in ("fa-a", "b") for f in sorted((self.live / n).rglob("*")) if f.is_file()
                  for x in ("--removed", f"{n} {f.name}", f)]
        self.review("u-diff", *items)
        self.feedback("u-diff")
        p = self.apply("u", "--review", "u-diff")
        self.assertIn("Absorbed", p.stderr)
        import reviews
        table = "| Rule | Status |\n| --- | --- |\n| ask first | kept |\n"
        good = "## Absorbed: b\n\n### Rules\n\n" + table
        self.assertEqual(reviews.accounted(good), {"b": ["| ask first | kept |"]})
        self.assertEqual(reviews.accounted("```\n## Absorbed: b\n\n" + table + "```\n"), {})


class Overlap(Flow):
    def test_two_or_three_closest_are_accepted(self):
        for n in ("bar", "baz", "qux"):
            self.add_skill(n)
        self.add_skill("foo")
        stage = self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        three = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in ("bar", "baz", "qux")]
        write(stage / "OVERLAP.json", json.dumps({"closest": three}))
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    import unittest
    unittest.main()
