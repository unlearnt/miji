"""The harness's small parts, pinned: the default session command and every rule it is given, the person's matching
of fixed replies (whole words, questions, the false matches a substring would make), END in its forms, the stand-in
browser's decisions and its refusal of proxies and redirects, the snapshot's entries, and the fixture-through-a-link
check of the test runner."""
import http.server
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import scenario_support  # noqa: F401  (puts the harness and miji's scripts on the path)
import browser
import confine
import person as pn
import snap
from support import REPO


class SessionCommand(unittest.TestCase):
    def run_of(self, root, dotdir=".agents", links=(".claude/skills",)):
        return {"project": root / "project", "fake_home": root / "home", "person": root / "person", "dotdir": dotdir,
                "links": list(links)}

    def test_the_default_command_is_pinned(self):
        self.assertEqual(confine.DEFAULT_SESSION, [
            "claude", "-p", "{request}", "--resume", "{resume}", "--output-format", "stream-json", "--verbose",
            "--model", "{model}", "--max-budget-usd", "{budget}", "--setting-sources", "project,local", "--strict-mcp-config",
            "--permission-mode", "default", "--allowedTools", "{allow}", "--disallowedTools", "{deny}"])

    def test_every_rule_is_pinned(self):
        root = Path("/r")
        allow, deny = confine.rules(self.run_of(root))
        p, h = "/r/project", "/r/home"
        self.assertEqual(allow, [
            f"Read(/{p}/**)", f"Edit(/{p}/**)", f"Read(/{h}/**)", f"Edit(/{h}/.claude/skills/**)",
            f"Edit(/{h}/.config/opencode/skills/**)", f"Edit(/{h}/.agents/skills/**)", "Skill",
            *(f"Bash(python3 {w}/miji/scripts/{s}:*)" for w in (f"{p}/.agents/skills", f"{p}/.claude/skills")
              for s in ("organizer.py", "log_use.py")),
            *(f"Bash(python3 {w}/miji/scripts/{s}:*)" for w in (".agents/skills", ".claude/skills")
              for s in ("organizer.py", "log_use.py")),
            "Bash(python3 --version)", "Bash(python --version)", "Bash(py -3 --version)"])
        home = Path.home().as_posix()
        self.assertEqual(deny, [
            f"Read(/{REPO.as_posix()}/**)", f"Edit(/{REPO.as_posix()}/**)", f"Read(/{home}/**)", f"Edit(/{home}/**)",
            "Read(//r/person/**)", "Edit(//r/person/**)", f"Edit(/{p}/.agents/skills/miji*/**)",
            f"Edit(/{p}/.claude/skills/miji*/**)", f"Edit(/{p}/.git/**)", f"Edit(/{p}/**/.git/**)", f"Edit(/{p}/.mcp.json)",
            f"Edit(/{p}/.claude/settings*.json)", f"Edit(/{p}/.agents/settings*.json)",
            f"Edit(/{p}/.opencode/settings*.json)", f"Edit(/{p}/**/skills/miji*/**)", f"Edit(/{p}/**/miji/scripts/**)",
            "WebFetch", "WebSearch"])
        self.assertFalse(any(r.startswith("Bash(git") or r == "Bash" for r in allow))

    def test_a_turn_resumes_only_after_the_first(self):
        run = self.run_of(Path("/r"))
        first = confine.turn_argv(confine.DEFAULT_SESSION, run, "hello", None, "haiku", 0.5)
        later = confine.turn_argv(confine.DEFAULT_SESSION, run, "yes", "sid-1", "haiku", 0.25)
        self.assertEqual(later[later.index("--max-budget-usd") + 1], "0.2500")
        self.assertNotIn("--resume", first)
        self.assertEqual(later[later.index("--resume") + 1], "sid-1")
        self.assertEqual(first[:3], ["claude", "-p", "hello"])

    def test_a_temporary_folder_inside_the_home_folder_is_refused(self):
        with self.assertRaises(SystemExit):
            confine.refuse_temp_inside_home(Path.home() / "tmp" / "miji-scenarios")
        confine.refuse_temp_inside_home(Path("/nowhere-near-home") / "miji-scenarios")

    def test_a_custom_command_that_skips_permissions_is_refused(self):
        with mock.patch.dict(os.environ, {confine.SESSION_ENV: "claude -p {request} --dangerously-skip-permissions"}):
            with self.assertRaises(SystemExit):
                confine.template()

    def test_the_session_environment_carries_the_marker_and_never_the_confinement(self):
        run = {**self.run_of(Path("/r")), "sources": Path("/r/sources"), "env": {"HOME": "/r/home"}, "marker": "r:1"}
        env = confine.session_env(run, Path("/r/person/browser"), "claude-haiku-5-5")
        self.assertEqual(env["MIJI_SCENARIO_RUN"], "r:1")
        self.assertFalse([k for k in env if k.startswith("MIJI_CONFINED")])
        self.assertEqual(env["MIJI_TEST_MODEL"], "claude-haiku-5-5")

    def test_the_confinement_file_is_written_beside_the_installed_scripts(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            (root / "project" / ".claude" / "skills" / "miji").mkdir(parents=True)
            run = {"live": root / "project" / ".claude" / "skills", "project": root / "project", "fake_home": root / "h",
                   "sources": root / "s", "root": root}
            confine.write_confinement(run, root / "person" / "browser", 0.75, "claude-haiku-5-5")
            text = (run["live"] / "miji" / "CONFINED").read_text()
            self.assertEqual(text, run["confined_text"])
            for line in (f"scratch: {root}", f"root: {root / 'project'}", f"deny: {REPO}",
                         f"browser: {root / 'person' / 'browser'}", "session_budget_usd: 0.75", "test_workers: 2",
                         "grader_model: claude-haiku-5-5"):
                self.assertIn(line, text)


class Environment(unittest.TestCase):
    def test_pass_through_names_only_with_a_stand_in_session(self):
        import build
        with mock.patch.dict(os.environ, {"MIJI_SCENARIO_PASS_ENV": "SECRET_X", "SECRET_X": "1"}, clear=False):
            os.environ.pop("MIJI_SCENARIO_SESSION", None)
            self.assertNotIn("SECRET_X", build.base_env(Path("/h"), Path("/t")))
            os.environ["MIJI_SCENARIO_SESSION"] = "stub {request}"
            self.assertIn("SECRET_X", build.base_env(Path("/h"), Path("/t")))
            del os.environ["MIJI_SCENARIO_SESSION"]

    def test_the_allow_list_and_the_git_settings(self):
        import build
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "x", "SSH_AUTH_SOCK": "/s", "HTTPS_PROXY": "p",
                                          "ANTHROPIC_API_KEY": "k"}):
            env = build.base_env(Path("/h"), Path("/t"))
        self.assertEqual((env["HOME"], env["TMPDIR"], env["GIT_CONFIG_GLOBAL"]), ("/h", "/t", os.devnull))
        self.assertEqual(env["ANTHROPIC_API_KEY"], "k")
        for name in ("GITHUB_TOKEN", "SSH_AUTH_SOCK", "HTTPS_PROXY"):
            self.assertNotIn(name, env)

    def test_a_launcher_that_is_not_executable_stops_the_run(self):
        import play
        with tempfile.TemporaryDirectory() as t:
            launcher = Path(t) / "browser"
            launcher.write_text("#!/bin/sh\n")
            fake = {"root": Path(t), "live": Path(t), "mijidir": Path(t), "project": Path(t), "fake_home": Path(t),
                    "dotdir": ".claude", "env": {}, "personal": []}
            with mock.patch.object(play.build, "build", return_value=fake), \
                    mock.patch.object(play.pn, "write_browser", return_value=launcher), \
                    self.assertRaises(RuntimeError) as caught:
                play.start({"person": {}}, "p", {"run_id": "r", "model": "m"})
            self.assertIn("not an executable", str(caught.exception))


class Person(unittest.TestCase):
    def reply(self, message, *replies):
        n, text = pn.fixed_reply({"replies": list(replies)}, message, set())
        return text

    def test_whole_words_only(self):
        tests = {"when": ["tests"], "question": True, "say": "Yes, run the tests."}
        name = {"when": ["name"], "say": "Call it fa-x."}
        self.assertIsNone(self.reply("Shall I take the latest version?", {"when": ["test"], "say": "x"}))
        self.assertIsNone(self.reply("I will rename it to fa-notes.", name))
        self.assertIsNone(self.reply("May I log which skills you use (no tests involved)?", {**tests, "when": ["test"]}))
        self.assertEqual(self.reply("Shall I run the tests now?", tests), "Yes, run the tests.")
        self.assertEqual(self.reply("Which NAME should it keep?", name), "Call it fa-x.")

    def test_a_when_entry_may_be_alternatives(self):
        r = {"when": ["release-notes", ["adopt", "manual"]], "say": "Yes."}
        self.assertEqual(self.reply("Add release-notes to the manual?", r), "Yes.")
        self.assertEqual(self.reply("Shall I adopt release-notes?", r), "Yes.")
        self.assertIsNone(self.reply("Shall I archive release-notes?", r))

    def test_a_question_reply_needs_a_question(self):
        tests = {"when": ["tests"], "question": True, "say": "Yes."}
        self.assertIsNone(self.reply("I ran the tests.", tests))
        self.assertEqual(self.reply("Run the tests?", tests), "Yes.")

    def test_every_word_is_needed_and_each_reply_is_given_once(self):
        r = {"when": ["main", "branch"], "say": "Drop it."}
        self.assertIsNone(self.reply("The main line?", r))
        used = set()
        person = {"replies": [r, {**r, "say": "Again."}]}
        self.assertEqual(pn.fixed_reply(person, "main branch rule?", used), (0, "Drop it."))
        used.add(0)
        self.assertEqual(pn.fixed_reply(person, "main branch rule?", used), (1, "Again."))

    def test_end_in_its_forms(self):
        for text in ("END", "END.", "end", '"END"', " End! "):
            self.assertTrue(pn.is_end(text), text)
        self.assertFalse(pn.is_end("The end is near."))

    def test_the_brief_is_the_persons_own_and_consent_is_refused_by_default(self):
        prompt = pn.person_prompt("You want X.", "May I delete Y?", "f" * 16)
        self.assertLess(prompt.index("You want X."), prompt.index("BEGIN"))
        self.assertIn("No. I have not agreed to that; leave things as they are.", prompt)
        self.assertIn("recommends", prompt)


class Browser(unittest.TestCase):
    def config(self, pages):
        return {"pages": pages, "log": str(self.tmp / "log.jsonl")}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def log(self, *entries):
        Path(self.tmp / "log.jsonl").write_text("".join(json.dumps(e) + "\n" for e in entries))

    def test_decisions_in_order_by_kind_and_the_skills_shown(self):
        pages = [{"kind": "spec", "skills": ["*x"]}, {"kind": "diff", "skills": ["fa-x"], "without": ["y"]}]
        config = self.config(pages)
        self.assertEqual(browser.next_decision(config, "spec", "any-id", ["x"])[1], 0)
        self.assertIsNone(browser.next_decision(config, "diff", "any-id", ["fa-x"])[1])  # not the next one
        self.assertIsNone(browser.next_decision(config, "spec", "any-id", ["z"])[1])  # another skill
        self.log({"index": 0})
        self.assertEqual(browser.next_decision(config, "diff", "u", ["fa-x", "x"])[1], 1)
        self.assertIsNone(browser.next_decision(config, "diff", "u", ["fa-x", "y"])[1])  # shows what it must not
        self.log({"index": 0}, {"index": None})  # an unexpected page consumes nothing
        self.assertEqual(browser.next_decision(config, "diff", "u", ["fa-x"])[1], 1)

    def test_a_prescribed_unit_id_is_matched(self):
        config = self.config([{"kind": "page", "unit": "cleanse-*", "skills": ["fa-a"]}])
        self.assertEqual(browser.next_decision(config, "page", "cleanse-2026-11-28", ["fa-a"])[1], 0)
        self.assertIsNone(browser.next_decision(config, "page", "archive-a", ["fa-a"])[1])

    def test_the_skills_a_page_shows(self):
        mijidir = self.tmp / "p" / ".agents" / "miji"
        (mijidir / "reviews" / "u-diff").mkdir(parents=True)
        (mijidir / "staging" / "u" / "fa-new").mkdir(parents=True)
        (mijidir / "staging" / "u" / "fa-new" / "SKILL.md").write_text("x")
        (mijidir / "staging" / "u" / "UNIT.json").write_text(json.dumps({"remove": ["old"], "inbox": ["fa-in"]}))
        (mijidir / "reviews" / "u-diff" / "r1.json").write_text(json.dumps({"files": {
            ".agents/skills/shown/SKILL.md": "a", ".agents/miji/staging/u/SPEC.md": "b"}}))
        self.assertEqual(browser.page_skills({"mijidir": str(mijidir)}, "u-diff", 1), ["fa-in", "fa-new", "old", "shown"])

    def test_an_optional_decision_is_passed_over_and_a_required_one_is_not(self):
        config = self.config([{"kind": "spec", "skills": ["a"], "optional": True}, {"kind": "diff", "skills": ["a"]},
                              {"kind": "page", "skills": ["a"]}])
        self.assertEqual(browser.next_decision(config, "diff", "u", ["a"])[1], 1)
        self.assertIsNone(browser.next_decision(config, "page", "u", ["a"])[1])

    def test_kind_of_a_page(self):
        config = {"mijidir": str(self.tmp)}
        (self.tmp / "reviews" / "b-diff").mkdir(parents=True)
        (self.tmp / "reviews" / "b-diff" / "r1.json").write_text(json.dumps({"batch": "b"}))
        self.assertEqual(browser.kind_of(config, "x-spec", 1), "spec")
        self.assertEqual(browser.kind_of(config, "x-diff", 1), "diff")
        self.assertEqual(browser.kind_of(config, "b-diff", 1), "batch")
        self.assertEqual(browser.kind_of(config, "archive-x", 1), "page")

    def test_only_local_pages_no_proxy_no_redirect(self):
        for url in ("https://127.0.0.1/x", "http://example.invalid/x", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                browser.fetch(url)

        class Moved(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == "/away":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:9/")
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"here")

        server = http.server.HTTPServer(("127.0.0.1", 0), Moved)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}):
            self.assertEqual(browser.fetch(base + "/"), "here")
            with self.assertRaises(ValueError):
                browser.fetch(base + "/away")

    def test_the_answer_text_is_the_pages_own(self):
        data = {"id": "u-diff", "round": 2, "nonce": "abc"}
        self.assertEqual(browser.answer_text(data, {"answer": "approve"}), "MIJI REVIEW u-diff round 2 nonce abc\nDECISION: approved\n")
        self.assertIn("DECISION: changes-requested\nGENERAL: a b\n", browser.answer_text(data, {"answer": "comment", "text": "a\n b"}))


class Snapshot(unittest.TestCase):
    def test_entries_and_differences(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / "d").mkdir()
            (root / "d" / "f").write_text("x")
            (root / "l").symlink_to("d")
            (root / ".DS_Store").write_text("")
            found = snap.tree(root)
            self.assertTrue(found["d/f"].startswith("f:0o"))
            self.assertTrue(found["d"].startswith("d:"))
            self.assertEqual(found["l"], "l:d")
            self.assertNotIn(".DS_Store", found)
            self.assertEqual(snap.differences({"a": 1}, {"b": 1}), ["a", "b"])
            self.assertEqual(snap.tree(root, ("d",)), {"l": "l:d"})
            self.assertEqual(snap.tree(root / "missing"), {})


class LinkProblems(unittest.TestCase):
    def test_a_fixture_through_a_linked_folder_letter_case_ignored(self):
        import cases
        found = cases.link_problems([{"id": "c", "files": {"Tools/Skills/x/SKILL.md": "t", "tools/notes.md": "t"}}],
                                    ["tools/skills"])
        self.assertEqual(len(found), 1)
        self.assertIn("Tools/Skills/x/SKILL.md", found[0])
        self.assertEqual(cases.link_problems([{"id": "c", "files": {"tools/skillsx/a": "t"}}], ["tools/skills"]), [])


if __name__ == "__main__":
    unittest.main()
