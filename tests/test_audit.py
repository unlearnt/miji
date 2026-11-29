"""Changes from the audit of the first real trial: short pages that say what is approved, one adoption on a yes
only with overlap evidence, risks acknowledged by name, page times recorded, merge specs that account for what
they absorb, no chat approval of edits into the manual, catalog facts from the tool, and records without
absolute paths."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from support import SUMMARY, TOOL, write
from test_history import Flow


def json_files(folder):
    return [p for p in folder.rglob("*.json") if p.is_file()]


class Summary(Flow):
    def test_a_page_needs_three_plain_lines_saying_what_is_approved(self):
        doc = write(self.root / "spec.md", "spec\n")
        base = ("review", "--home", self.home, "--id", "u-spec", "--title", "t", "--no-open", "--doc", "S", doc)
        self.assertIn("--summary", self.fails(*base))
        self.assertIn("summary", self.fails(*base, "--summary", "What changes: x", " ", "Look at: z"))
        self.ok(*base, "--summary", *SUMMARY)
        page = (self.home / "reviews" / "u-spec" / "r1.html").read_text()
        self.assertIn(SUMMARY[0], page)


class MergeSpec(Flow):
    def merge(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        self.stage("merge", "fa-a", remove=["fa-a", "b"], kind="merge")
        return write(self.home / "staging" / "merge" / "SPEC.md", "# Spec\n")

    def build(self, spec):
        return self.tool("review", "--home", self.home, "--id", "merge-spec", "--title", "t", "--no-open",
                         "--summary", *SUMMARY, "--doc", "Spec", spec)

    def test_a_merge_spec_page_needs_an_accounting_table_for_each_skill_it_absorbs(self):
        spec = self.merge()
        p = self.build(spec)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-a", p.stderr)
        self.assertIn("b", p.stderr)
        table = "| Job or rule | Status |\n| --- | --- |\n| {r} | kept (in Steps) |\n"
        write(spec, "# Spec\n\n## Absorbed: fa-a\n\n" + table.format(r="answer") + "\n## Absorbed: b\n\nnothing\n")
        p = self.build(spec)
        self.assertIn("b", p.stderr)
        write(spec, "# Spec\n\n## Absorbed: fa-a\n\n" + table.format(r="answer") + "\n## Absorbed: b\n\n"
              + table.format(r="ask first").replace("kept (in Steps)", "contradicts: \"keep it\" (the person)"))
        self.assertEqual(self.build(spec).returncode, 0)

    def test_scan_reports_whether_a_skill_can_be_brought_in_by_the_model(self):
        write(self.live / "manual-only" / "SKILL.md",
              "---\nname: manual-only\ndescription: x\ndisable-model-invocation: true\n---\nbody\n")
        self.add_skill("normal")
        skills = self.scan()
        self.assertTrue(skills[("live", "manual-only")]["disable_model_invocation"])
        self.assertFalse(skills[("live", "normal")]["disable_model_invocation"])


class ChatAdoption(Flow):
    def staged(self, overlap=True):
        self.add_skill("foo")
        self.add_skill("bar")
        self.add_skill("baz")
        return self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], overlap=overlap)

    def chat(self, *extra):
        return self.apply("adopt-foo", "--approved-in-chat", "yes", *extra)

    def test_an_adoption_on_a_yes_needs_overlap_evidence_which_the_entry_keeps(self):
        stage = self.staged(overlap=False)
        self.assertIn("OVERLAP.json", self.chat().stderr)
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": "bar", "verdict": "distinct", "evidence": "bar formats dates; foo does the thing"}]}))
        self.assertIn("two", self.chat().stderr)
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": "bar", "verdict": "distinct", "evidence": "bar formats dates"},
            {"skill": "baz", "verdict": "adjacent", "evidence": "baz also does things"}]}))
        self.assertIn("full path", self.chat().stderr)
        evidence = [{"skill": "bar", "verdict": "distinct", "evidence": "bar formats dates"},
                    {"skill": "baz", "verdict": "distinct", "evidence": "baz sends mail"}]
        write(stage / "OVERLAP.json", json.dumps({"closest": evidence}))
        p = self.chat()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.record(self.only_entry())["approval"]["overlap"], evidence)

    def test_a_risk_is_acknowledged_by_name_and_kept_in_the_entry(self):
        self.staged()
        self.assertIn("--risk", self.chat("--risk-acknowledged", "fine, adopt it").stderr)
        p = self.chat("--risk", "deletes tmp/ without asking", "--risk-acknowledged", "fine, adopt it as it is")
        self.assertEqual(p.returncode, 0, p.stderr)
        approval = self.record(self.only_entry())["approval"]
        self.assertEqual((approval["risk"], approval["risk_acknowledged"]),
                         ("deletes tmp/ without asking", "fine, adopt it as it is"))

    def test_a_risk_flag_needs_the_chat_route(self):
        self.staged()
        p = self.apply("adopt-foo", "--review", "adopt-foo-diff", "--risk", "x", "--risk-acknowledged", "y")
        self.assertIn("--approved-in-chat", p.stderr)

    def test_edits_into_a_manual_skill_cannot_be_approved_in_chat(self):
        self.adopt("bar")
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"],
                   edits={".claude/skills/fa-bar/SKILL.md": (self.live / "fa-bar" / "SKILL.md").read_text() + "x\n"})
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertIn("page", p.stderr)
        self.assertTrue((self.live / "foo").is_dir())


class PageTimes(Flow):
    def test_how_long_a_page_was_open_is_recorded_and_copied_into_the_entry(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])
        self.approve_spec("adopt-foo")
        stage = self.home / "staging" / "adopt-foo"
        cmd = [sys.executable, str(TOOL), "review", "--home", str(self.home), "--id", "adopt-foo-diff", "--title", "t",
               "--no-open", "--wait", "--timeout", "30", "--summary", *SUMMARY, "--doc", "Unit", str(stage / "UNIT.json"),
               "--diff", "SKILL.md", str(self.live / "foo" / "SKILL.md"), str(stage / "fa-foo" / "SKILL.md")]
        proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.kill)
        line = proc.stdout.readline()
        url = line[line.index("http://"):].strip()
        urllib.request.urlopen(url, timeout=10).read()
        time.sleep(1.2)
        body = f"MIJI REVIEW adopt-foo-diff round 1 nonce {self.nonce('adopt-foo-diff')}\nDECISION: approved\n"
        urllib.request.urlopen(urllib.request.Request(url + "feedback", data=body.encode(), method="POST"), timeout=10)
        proc.communicate(timeout=30)
        record = json.loads((self.home / "reviews" / "adopt-foo-diff" / "r1.json").read_text())
        self.assertTrue(record["served_at"] and record["answered_at"])

        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")

        self.assertEqual(p.returncode, 0, p.stderr)
        times = [json.loads(l) for l in (self.home / "local" / "page-times.jsonl").read_text().splitlines()]
        self.assertGreaterEqual(times[-1]["seconds"]["adopt-foo-diff"], 1)
        self.assertIsNone(times[-1]["seconds"]["adopt-foo-spec"])
        self.assertNotIn("page_seconds", (self.only_entry() / "ENTRY.json").read_text())


class Grace(Flow):
    def test_the_list_stays_up_briefly_after_the_last_answer(self):
        (self.home / "staging" / "a").mkdir(parents=True)
        doc = write(self.root / "d.md", "x\n")
        self.ok("review", "--home", self.home, "--id", "a-spec", "--title", "t", "--no-open", "--summary", *SUMMARY,
                "--doc", "D", doc)
        proc = subprocess.Popen([sys.executable, str(TOOL), "reviews", "--home", str(self.home), "--no-open", "--wait",
                                 "--timeout", "30", "--grace", "3"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(proc.kill)
        line = proc.stdout.readline()
        url = line[line.index("http://"):].strip()
        body = f"MIJI REVIEW a-spec round 1 nonce {self.nonce('a-spec')}\nDECISION: approved\n"
        urllib.request.urlopen(urllib.request.Request(url + "a-spec/feedback", data=body.encode(), method="POST"))
        self.assertIn("Decisions waiting", urllib.request.urlopen(url, timeout=5).read().decode())
        started = time.monotonic()
        proc.communicate(timeout=20)
        self.assertLess(time.monotonic() - started, 10)


class CatalogData(Flow):
    def test_the_facts_for_each_manual_skill_with_stale_names(self):
        self.adopt("foo")
        self.adopt("gone")
        self.stage("archive-gone", remove=["fa-gone"])
        self.assertEqual(self.apply_reviewed("archive-gone").returncode, 0)
        self.adopt("bar", body="Hand over to fa-foo, then to fa-gone, as foo used to do.\n")

        out = self.ok("catalog-data", "--home", self.home, "--live", self.live)

        bar = next(s for s in out["skills"] if s["name"] == "fa-bar")
        self.assertEqual(bar["from"], ["bar"])
        self.assertTrue(bar["entry"] and bar["last_changed"])
        self.assertEqual(bar["mentions"], ["fa-foo"])
        # "foo" is a plain word there, not marked as a name, so it is not taken for the old skill
        self.assertEqual(bar["possibly_stale"], ["fa-gone"])
        self.assertEqual(sorted(s["name"] for s in out["skills"]), ["fa-bar", "fa-foo"])


class Records(Flow):
    def test_no_record_holds_an_absolute_path_and_edits_are_kept_once(self):
        self.add_skill("tool", root=self.personal)
        self.ok("transfer", "--home", self.home, "--source", "tool")
        write(self.project / "AGENTS.md", "Use tool.\n")
        self.stage("adopt-tool", "fa-tool", inbox=["fa-tool"], body="Do the thing.\n",
                   edits={"AGENTS.md": "Use fa-tool.\n"})
        self.assertEqual(self.apply_reviewed("adopt-tool").returncode, 0)
        self.improve("fa-tool", "Do it better.\n")
        size = sum(p.stat().st_size for p in (self.home / "history").rglob("*") if p.is_file())
        if os.environ.get("MIJI_SIZE_REPORT"):
            write(Path(os.environ["MIJI_SIZE_REPORT"]), f"{size}\n")

        for path in json_files(self.home / "history"):
            text = path.read_text()
            for absolute in (str(self.fake_home), str(self.project), str(self.root)):
                self.assertNotIn(absolute, text, path)
        for entry in self.entries():
            self.assertFalse((entry / "unit" / "edits").exists(), entry)


if __name__ == "__main__":
    import unittest
    unittest.main()
