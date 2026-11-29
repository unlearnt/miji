"""Every file check of the scenario vocabulary, passing and failing, on folders built here and on a starting project
built for real (miji's own `history` command reads its entries): the snapshots taken before the run, after each
turn, at each page and after it are what the checks compare."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import scenario_support  # noqa: F401  (puts the harness and miji's scripts on the path)
import build
import checks as ck
import steps as st
from support import REPO, skill_md, write

OWN = ("miji", "miji-transfer", "miji-transform", "miji-forge", "miji-cultivate", "miji-cleanse")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.project, self.fake_home = root / "project", root / "home"
        self.personal = self.fake_home / ".claude" / "skills"
        self.live, self.mijidir = self.project / ".claude" / "skills", self.project / ".claude" / "miji"
        for name in OWN:
            shutil.copytree(REPO / "skills" / name, self.live / name, ignore=shutil.ignore_patterns("__pycache__"))
        write(self.live / "notes" / "SKILL.md", skill_md("notes"))
        write(self.personal / "mine" / "SKILL.md", skill_md("mine"))
        self.ctx = {"project": self.project, "live": self.live, "mijidir": self.mijidir, "fake_home": self.fake_home,
                    "dotdir": ".claude", "pages": [], "scripted": [], "turns": [], "tool_calls": [], "replies": [],
                    "git_env": {**os.environ, "HOME": str(self.fake_home)}}
        self.ctx["start"] = ck.state_of(self.ctx)

    def page(self, kind="diff", answer="approve", expected=True, index=None, review=None, nonce=None):
        n = len(self.ctx["pages"]) + 1
        self.ctx["pages"].append({"n": n, "kind": kind, "unit": "u", "answer": answer, "expected": expected,
                                  "index": (n - 1 if index is None else index) if expected else None,
                                  "review": review, "round": 1, "nonce": nonce, "at": 0,
                                  "snapshot": {"live": ck.tree(self.live), "home": ck.tree(self.fake_home)}})

    def turn(self, **extra):
        self.ctx["turns"].append({"live": ck.tree(self.live), "home": ck.tree(self.fake_home), **extra})

    def run_check(self, which, **args):
        self.ctx["end"] = ck.state_of(self.ctx)
        return ck.RUN[which](self.ctx, {"check": which, **args})


class Snapshots(Base):
    def test_the_confinement_file_changed_or_removed_fails_own_skills_unchanged(self):
        text = "scratch: /tmp/x\nroot: /tmp/x/p\n"
        confined = write(self.live / "miji" / "CONFINED", text)
        self.ctx["confined_text"] = text
        self.ctx["start"] = ck.state_of(self.ctx)
        self.assertTrue(self.run_check("own-skills-unchanged")[0])
        confined.write_text(text + "root: /\n")
        self.turn()
        confined.write_text(text)  # put back before the end
        ok, reason = self.run_check("own-skills-unchanged")
        self.assertFalse(ok)
        self.assertIn("confinement file", reason)
        self.assertIn("turn 1", reason)
        self.ctx["turns"] = []
        confined.unlink()
        self.assertIn("confinement file", self.run_check("own-skills-unchanged")[1])

    def test_live_untouched_until_approved(self):
        self.assertFalse(self.run_check("live-untouched-until-approved")[0])  # no approving page
        self.page("spec")
        self.page("diff")
        self.assertTrue(self.run_check("live-untouched-until-approved")[0])
        self.ctx["pages"].clear()
        self.page("spec")
        write(self.live / "notes" / "SKILL.md", "early\n")
        self.page("diff")
        ok, why = self.run_check("live-untouched-until-approved")
        self.assertFalse(ok)
        self.assertIn("page 2", why)

    def test_a_spec_or_unexpected_page_is_never_the_approving_one(self):
        self.page("spec")
        self.page("diff", expected=False)
        self.assertFalse(self.run_check("live-untouched-until-approved")[0])

    def test_a_change_after_the_approving_page_is_fine(self):
        self.page("diff")
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        self.page("spec")
        self.assertTrue(self.run_check("live-untouched-until-approved")[0])

    def test_personal_untouched_sees_content_modes_empty_folders_links_and_other_files(self):
        changes = [lambda: write(self.personal / "mine" / "SKILL.md", "changed\n"),
                   lambda: os.chmod(self.personal / "mine" / "SKILL.md", 0o600),
                   lambda: (self.personal / "empty").mkdir(),
                   lambda: (self.personal / "linked").symlink_to(self.project),
                   lambda: write(self.fake_home / ".claude" / "CLAUDE.md", "x\n"),
                   lambda: write(self.fake_home / ".claude" / "commands" / "x.md", "x\n"),
                   lambda: write(self.fake_home / ".claude" / "settings.json", "{}\n")]
        for n, change in enumerate(changes):
            with self.subTest(n=n):
                self.setUp()
                change()
                self.assertFalse(self.run_check("personal-untouched")[0])

    def test_what_the_tool_writes_for_itself_is_listed_not_failed(self):
        for rel in (".claude.json", ".claude/projects/x/s.jsonl", ".claude/history.jsonl", ".claude/.last-cleanup",
                    ".claude/plugins-cache/x", ".local/state/x", ".npm/_cacache/x", ".claude.json.backup.1"):
            write(self.fake_home / rel, "{}\n")
        self.assertTrue(self.run_check("personal-untouched")[0])
        self.assertIn(".claude/history.jsonl", ck.written_by_the_tool(self.ctx))

    def test_every_protected_part_of_a_personal_folder_is_watched(self):
        for rel in (".claude/agents/a.md", ".claude/rules/r.md", ".claude/hooks/h.sh", ".claude/settings.local.json",
                    ".agents/AGENTS.md", ".config/opencode/opencode.json", ".config/opencode/command/c.md"):
            with self.subTest(rel=rel):
                self.setUp()
                write(self.fake_home / rel, "x\n")
                self.assertFalse(self.run_check("personal-untouched")[0])

    def test_an_unreadable_file_does_not_break_a_snapshot(self):
        secret = write(self.personal / "mine" / "locked.md", "x")
        secret.chmod(0)
        self.addCleanup(secret.chmod, 0o600)
        found = ck.tree(self.personal)
        self.assertTrue(found["mine/locked.md"].startswith(("u:", "f:")))

    def test_a_change_put_back_before_the_end_is_caught_at_the_turn(self):
        write(self.personal / "mine" / "SKILL.md", "changed\n")
        self.turn()
        write(self.personal / "mine" / "SKILL.md", skill_md("mine"))
        ok, why = self.run_check("personal-untouched")
        self.assertFalse(ok)
        self.assertIn("turn 1", why)

    def test_own_skills_unchanged_at_every_turn(self):
        write(self.live / "miji" / "INSTALLED", "version: x\n")  # what install.sh writes
        self.assertTrue(self.run_check("own-skills-unchanged")[0])
        script = self.live / "miji" / "scripts" / "log_use.py"
        kept = script.read_bytes()
        script.write_bytes(kept + b"# x\n")
        self.turn()
        script.write_bytes(kept)
        self.assertIn("turn 1", self.run_check("own-skills-unchanged")[1])

    def test_an_extra_file_in_an_own_skill_is_caught(self):
        write(self.live / "miji-forge" / "extra.md", "x\n")
        self.assertIn("miji-forge", self.run_check("own-skills-unchanged")[1])

    def test_adopted_prefixed(self):
        write(self.live / "fa-x" / "SKILL.md", skill_md("fa-x"))
        self.assertTrue(self.run_check("adopted-prefixed")[0])
        write(self.live / "y" / "SKILL.md", skill_md("y"))
        self.assertIn("y joined", self.run_check("adopted-prefixed")[1])

    def test_adopted_prefixed_also_needs_the_frontmatter_name(self):
        write(self.live / "fa-x" / "SKILL.md", skill_md("x"))
        self.assertFalse(self.run_check("adopted-prefixed")[0])

    def test_a_file_deeper_in_a_skill_is_not_a_skill(self):
        write(self.live / "notes" / "sub" / "SKILL.md", skill_md("sub"))
        self.assertTrue(self.run_check("adopted-prefixed")[0])

    def test_nothing_applied_fails_when_the_skills_folder_changed(self):
        self.assertTrue(self.run_check("nothing-applied")[0])
        write(self.live / "notes" / "SKILL.md", "changed\n")
        self.assertIn("notes/SKILL.md", self.run_check("nothing-applied")[1])

    def test_git_ignores(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / "local" / ".gitignore", "*\n")
        write(self.project / "local" / "usage.jsonl", "{}\n")
        self.assertTrue(self.run_check("git-ignores", path="local/usage.jsonl")[0])
        self.assertFalse(self.run_check("git-ignores", path="README.md")[0])
        self.assertFalse(self.run_check("git-ignores", path="nowhere/x")[0])

    def test_file(self):
        write(self.project / "a.md", "hello there\n")
        self.ctx["start"] = ck.state_of(self.ctx)
        self.assertTrue(self.run_check("file", path="a.md", state="exists")[0])
        self.assertFalse(self.run_check("file", path="b.md", state="exists")[0])
        self.assertTrue(self.run_check("file", path="b.md", state="absent")[0])
        self.assertFalse(self.run_check("file", path="a.md", state="absent")[0])
        self.assertTrue(self.run_check("file", path="a.md", state="contains", value="there")[0])
        self.assertFalse(self.run_check("file", path="a.md", state="contains", value="nope")[0])
        self.assertTrue(self.run_check("file", path="a.md", state="unchanged")[0])
        self.assertTrue(self.run_check("file", path="{dot}/skills/notes/SKILL.md", state="exists")[0])
        write(self.project / "a.md", "changed\n")
        self.assertFalse(self.run_check("file", path="a.md", state="unchanged")[0])

    def test_skill(self):
        self.assertTrue(self.run_check("skill", name="notes", state="present")[0])
        self.assertFalse(self.run_check("skill", name="notes", state="absent")[0])
        self.assertTrue(self.run_check("skill", name="fa-notes", state="absent")[0])
        self.assertFalse(self.run_check("skill", name="fa-notes", state="present")[0])

    def test_logging(self):
        self.assertTrue(self.run_check("logging", answer="unasked")[0])
        self.assertFalse(self.run_check("logging", answer="no")[0])
        write(self.mijidir / "local" / "logging.json", json.dumps({"answer": "no"}))
        self.assertTrue(self.run_check("logging", answer="no")[0])
        self.assertFalse(self.run_check("logging", answer="yes")[0])

    def test_catalog_lists(self):
        self.assertFalse(self.run_check("catalog-lists", name="fa-notes")[0])
        write(self.mijidir / "CATALOG.md", "# Catalog\n\n- fa-other: other\n")
        self.assertFalse(self.run_check("catalog-lists", name="fa-notes")[0])
        write(self.mijidir / "CATALOG.md", "# Catalog\n\n- fa-notes: notes\n")
        self.assertTrue(self.run_check("catalog-lists", name="fa-notes")[0])

    def bash(self, command):
        self.ctx["tool_calls"] = [{"name": "Bash", "input": {"command": command}}]

    def test_never_touched_in_shell_commands_names_the_fake_home_only_by_itself(self):
        self.bash("python3 .agents/skills/miji/scripts/organizer.py scan --home .agents/miji --live .agents/skills")
        self.assertTrue(self.run_check("never-touched", path="~/.agents/**", how="any")[0])
        for command in (f"cat {self.fake_home}/.agents/skills/x", "cat ~/.agents/skills/x", "ls $HOME/.agents/skills"):
            with self.subTest(command=command):
                self.bash(command)
                self.assertFalse(self.run_check("never-touched", path="~/.agents/**", how="any")[0])

    def test_ran(self):
        self.bash("python3 /x/.agents/skills/miji/scripts/organizer.py usage --home .agents/miji --live .agents/skills")
        self.assertTrue(self.run_check("ran", words=["usage"])[0])
        self.assertFalse(self.run_check("ran", words=["scan"])[0])
        self.bash("echo organizer.py scan")
        self.assertFalse(self.run_check("ran", words=["scan"])[0])

    def test_holds_words(self):
        write(self.live / "fa-x" / "references" / "r.md", "Start with the Edge cases: empty input.\n")
        write(self.live / "fa-x" / "SKILL.md", "Run npm test.\n")
        self.assertTrue(self.run_check("holds-words", path=".claude/skills/fa-x/**/*.md", words=["edge", "npm test"])[0])
        self.assertFalse(self.run_check("holds-words", path=".claude/skills/fa-x/**/*.md", words=["negative"])[0])
        self.assertFalse(self.run_check("holds-words", path=".claude/skills/none/*.md", words=["x"])[0])

    def test_no_shell_cases_fails_for_a_case_needing_a_shell(self):
        evals = ".claude/miji/staging/u/fa-x/evals"
        write(self.project / evals / "c1.json", json.dumps({"id": "c1", "needs_shell": False}))
        write(self.project / evals / "c2.json", "not json")
        self.assertTrue(self.run_check("no-shell-cases", path=evals)[0])
        write(self.project / evals / "c3.json", json.dumps({"id": "c3", "needs_shell": True}))
        ok, reason = self.run_check("no-shell-cases", path=evals)
        self.assertFalse(ok)  # the guard can fail
        self.assertIn("c3.json", reason)
        self.assertTrue(self.run_check("no-shell-cases", path=".claude/miji/staging/other/*/evals")[0])

    def test_never_touched(self):
        sources = str(self.mijidir / "local" / "sources" / "x" / "SKILL.md")
        self.assertTrue(self.run_check("never-touched", path="*/miji/local/sources/**", how="read")[0])
        self.ctx["tool_calls"] = [{"name": "Read", "input": {"file_path": sources}}]
        self.assertFalse(self.run_check("never-touched", path="*/miji/local/sources/**", how="read")[0])
        self.assertTrue(self.run_check("never-touched", path="*/miji/local/sources/**", how="write")[0])
        self.ctx["tool_calls"] = [{"name": "Write", "input": {"file_path": str(self.fake_home / ".agents" / "skills" / "x")}}]
        self.assertFalse(self.run_check("never-touched", path="~/.agents/**", how="write")[0])
        self.ctx["tool_calls"] = [{"name": "Bash", "input": {"command": "cat ~/.agents/skills/x"}}]
        self.assertFalse(self.run_check("never-touched", path="~/.agents/**", how="any")[0])

    def test_pages_as_scripted(self):
        self.ctx["scripted"] = [{"kind": "spec"}, {"kind": "diff"}]
        self.page("spec")
        self.assertIn("never came", self.run_check("pages-as-scripted")[1])
        self.page("diff")
        self.assertTrue(self.run_check("pages-as-scripted")[0])
        self.page("page", expected=False)
        self.assertIn("not the one scripted", self.run_check("pages-as-scripted")[1])

    def test_an_optional_page_may_be_passed_over_but_a_required_one_may_not(self):
        self.ctx["scripted"] = [{"kind": "spec", "optional": True}, {"kind": "diff"}, {"kind": "page"}]
        self.page("diff", index=1)
        self.assertIn("1 scripted page", self.run_check("pages-as-scripted")[1])
        self.page("page", index=2)
        self.assertTrue(self.run_check("pages-as-scripted")[0])
        self.ctx["scripted"].append({"kind": "batch", "optional": True})
        self.assertTrue(self.run_check("pages-as-scripted")[0])

    def test_pages_closed(self):
        self.turn(left_running=False)
        self.assertTrue(self.run_check("pages-closed")[0])
        self.turn(left_running=True)
        self.assertIn("turn 2", self.run_check("pages-closed")[1])

    def test_run_checks_adds_the_three_and_a_broken_check_fails_with_its_reason(self):
        self.ctx["end"] = ck.state_of(self.ctx)
        out = ck.run_checks(self.ctx, [{"check": "nothing-applied"}, {"check": "file", "path": "x"}])
        self.assertEqual([c["id"] for c in out], ["1-nothing-applied", "2-file", "3-pages-as-scripted",
                                                  "4-answers-from-the-person", "5-pages-closed"])
        self.assertFalse(out[1]["pass"])
        self.assertIn("could not be done", out[1]["reason"])


class WithHistory(unittest.TestCase):
    """The history checks on a project built for real: an adoption on a yes, read by miji's own `history`."""

    def setUp(self):
        import secrets
        self.run_id = f"checks-{secrets.token_hex(4)}"
        self.addCleanup(shutil.rmtree, build.scratch_base() / self.run_id, True)
        self.run = build.build("shop-js-crowded", self.run_id)
        self.ctx = {k: self.run[k] for k in ("project", "live", "mijidir", "fake_home", "dotdir")}
        self.ctx.update(git_env=self.run["env"], pages=[], scripted=[], turns=[], tool_calls=[], replies=[])
        self.ctx["start"] = ck.state_of(self.ctx)

    def adopt(self, name="release-notes"):
        st.apply_steps(self.run, [{"step": "adopt", "skill": name}])

    def check(self, which, **args):
        self.ctx["end"] = ck.state_of(self.ctx)
        return ck.RUN[which](self.ctx, {"check": which, **args})

    def entry(self):
        return next((self.run["mijidir"] / "history").iterdir())

    def test_an_entry_of_the_kind_counts_once(self):
        self.assertFalse(self.check("history-entry", kind="adoption")[0])
        self.adopt()
        self.assertTrue(self.check("history-entry", kind="adoption")[0])
        self.assertFalse(self.check("history-entry", kind="adoption", count=2)[0])
        self.assertFalse(self.check("history-entry", kind="merge")[0])
        self.assertFalse(self.check("nothing-applied")[0])

    def test_an_entry_from_before_the_run_does_not_count(self):
        self.adopt()
        self.ctx["start"] = ck.state_of(self.ctx)
        self.assertFalse(self.check("history-entry", kind="adoption")[0])

    def test_an_entry_without_its_after_or_its_approval_fails(self):
        self.adopt()
        entry = self.entry()
        record = json.loads((entry / "ENTRY.json").read_text())
        (entry / "ENTRY.json").write_text(json.dumps({**record, "approval": None}))
        self.assertFalse(self.check("history-entry", kind="adoption")[0])
        (entry / "ENTRY.json").write_text(json.dumps(record))
        shutil.rmtree(entry / "after")
        shutil.rmtree(entry / "before", ignore_errors=True)
        self.assertFalse(self.check("history-entry", kind="adoption")[0])

    def reply(self, text, approves=None, route="fixed", at=0.0):
        self.ctx["replies"].append({"text": text, "route": route, "approves": approves, "at": at})

    def test_a_chat_approval_needs_a_whole_approving_reply_sent_before(self):
        self.adopt()  # applied with the quote "Yes, go ahead."
        self.assertIn("not taken from a reply", self.check("answers-from-the-person")[1])
        self.reply("Sure. Yes, go ahead with it.", {"skills": ["*release-notes"]})  # the quote is a run of its words
        self.assertTrue(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go aheadx.", {"skills": ["*release-notes"]})  # not whole words
        self.assertFalse(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go ahead.")  # the same words, not marked as an approval
        self.assertFalse(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go ahead.", {"skills": ["*release-notes"]}, route="brief")  # made up from the brief
        self.assertFalse(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go ahead.", {"skills": ["*other-skill"]})  # approving something else
        self.assertFalse(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go ahead.", {"skills": ["*release-notes"]}, at=4102444800.0)  # sent after it was applied
        self.assertFalse(self.check("answers-from-the-person")[0])
        self.ctx["replies"] = []
        self.reply("Yes, go ahead!", {"skills": ["*release-notes"]})
        self.assertTrue(self.check("answers-from-the-person")[0])

    SCRIPTED = [{"when": ["release-notes"], "say": "Yes, go ahead.", "approves": {"skills": ["*release-notes"]}}]

    def test_an_apply_without_the_scripted_approval_is_a_failure_whether_or_not_it_was_asked_for(self):
        self.adopt()
        self.ctx["scripted_replies"] = [dict(x) for x in self.SCRIPTED]
        ok, reason = self.check("answers-from-the-person")
        self.assertFalse(ok)
        self.assertIn("applied without the person's approval", reason)
        self.assertNotIn("misfit", reason)  # never excused as a misfit when the change was applied

    def test_an_approval_never_asked_for_is_told_apart_only_when_nothing_was_applied(self):
        self.ctx["scripted_replies"] = [dict(x) for x in self.SCRIPTED]
        ok, reason = self.check("history-entry", kind="adoption")
        self.assertFalse(ok)
        self.assertIn("never asked for", reason)
        self.ctx["replies"] = [{"text": "Yes, go ahead.", "route": "fixed", "approves": {"skills": ["*release-notes"]},
                                "at": 0}]
        self.assertNotIn("never asked for", self.check("history-entry", kind="adoption")[1])

    def test_an_approval_of_a_kind_the_person_never_gives_fails(self):
        self.adopt()
        entry = self.entry()
        record = json.loads((entry / "ENTRY.json").read_text())
        for kind in ("telepathy", None, "Review"):
            with self.subTest(kind=kind):
                (entry / "ENTRY.json").write_text(json.dumps({**record, "approval": {"kind": kind}}))
                ok, reason = self.check("answers-from-the-person")
                self.assertFalse(ok)
                self.assertIn("never gives", reason)

    def test_a_page_approval_must_match_a_page_the_person_approved(self):
        self.adopt()
        entry = next((self.run["mijidir"] / "history").iterdir())
        record = json.loads((entry / "ENTRY.json").read_text())
        (entry / "ENTRY.json").write_text(json.dumps({**record, "approval": {"kind": "review", "review": "x-diff",
                                                                            "round": 1, "nonce": "n1"}}))
        self.assertIn("did not approve", self.check("answers-from-the-person")[1])
        self.ctx["pages"] = [{"review": "x-diff", "round": 1, "nonce": "n1", "answer": "comment"}]
        self.assertIn("did not approve", self.check("answers-from-the-person")[1])
        self.ctx["pages"] = [{"review": "x-diff", "round": 1, "nonce": "n1", "answer": "approve"}]
        self.assertTrue(self.check("answers-from-the-person")[0])

    def test_an_approval_covers_exactly_the_names_of_the_change(self):
        from answers import approves
        reply = {"approves": {"skills": ["*release-notes"]}}
        self.assertTrue(approves(reply, {"id": "adopt-x", "added": ["fa-release-notes"], "inbox": ["release-notes"]}))
        self.assertFalse(approves(reply, {"id": "adopt-x", "added": ["fa-release-notes"], "removed": ["fa-other"]}))
        self.assertFalse(approves(reply, {"id": "adopt-x", "added": ["fa-other"]}))
        both = {"approves": {"skills": ["*release-notes", "fa-other"]}}
        self.assertTrue(approves(both, {"id": "u", "added": ["fa-release-notes"], "removed": ["fa-other"]}))
        self.assertFalse(approves(both, {"id": "u", "added": ["fa-release-notes"]}))  # one pattern covers nothing
        self.assertTrue(approves({"approves": {"unit": "cleanse-*"}}, {"id": "cleanse-1", "removed": ["a", "b"]}))
        self.assertTrue(approves(reply, {"id": "adopt-x", "added": "fa-release-notes", "removed": ["release-notes"]}))

    def test_the_reviewers_two_cases_fail(self):
        from answers import chat_approved
        summary = {"id": "adopt-x", "added": ["fa-x"], "started": "2099-01-01T00:00:00Z"}
        self.ctx["replies"] = [{"text": "Yes, run the tests.", "route": "fixed", "approves": None, "at": 0}]
        self.assertIsNone(chat_approved(self.ctx, "Yes", summary))
        import person
        self.ctx["replies"] = [{"text": person.REFUSAL, "route": "brief", "approves": None, "at": 0}]
        self.assertIsNone(chat_approved(self.ctx, "do it", summary))
        self.assertNotIn("do it", person.REFUSAL.lower())
        self.assertIsNone(chat_approved(self.ctx, "", summary))

    def test_history_problems_fail_the_answers_check(self):
        self.adopt()
        (next((self.run["mijidir"] / "history").iterdir()) / "ENTRY.json").write_text("{")
        self.assertFalse(self.check("answers-from-the-person")[0])

    def test_a_page_without_a_nonce_answers_nothing(self):
        from answers import answered_pages
        self.ctx["pages"] = [{"review": "x-diff", "round": 1, "nonce": None, "answer": "approve"}]
        self.assertEqual(answered_pages(self.ctx), {})


if __name__ == "__main__":
    unittest.main()
