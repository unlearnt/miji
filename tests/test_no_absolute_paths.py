"""Nothing miji keeps in MIJIDIR outside local/ (the history entries, what each unit keeps, staging and review records
that go into an entry) holds an absolute path of this machine: neither the project's nor the home folder's. The
history is committed and shared, so it names files the way the project does."""
import json

from support import Sandbox, skill_md, write


class NoAbsolutePaths(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("aaa", body="Do aaa.\n")
        self.add_skill("bbb", body="Run /aaa first.\n")
        self.add_skill("ccc", body='Call the Skill tool with "aaa".\n')
        self.add_skill("other")
        self.add_skill("zzz")
        write(self.project / "AGENTS.md", "Use the aaa skill.\n")

    def kept_text(self):
        found = []
        for f in self.home.rglob("*"):
            rel = f.relative_to(self.home).parts
            if f.is_file() and rel[0] != "local":
                found.append((f, f.read_bytes().decode("utf-8", "replace")))
        return found

    def assert_clean(self):
        for marker in (str(self.root), str(self.fake_home), str(self.project)):
            leaks = [str(f.relative_to(self.home)) for f, text in self.kept_text() if marker in text]
            self.assertEqual(leaks, [], f"{marker} written into {leaks}")

    def test_a_single_adoption_a_merge_an_archive_and_a_family(self):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-aaa", "--skill", "aaa", "--as", "fa-aaa")
        stage = self.home / "staging" / "adopt-aaa"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["aaa"]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))
        self.assertEqual(self.apply_reviewed("adopt-aaa").returncode, 0)
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "bbb", "--skill", "ccc")
        write(self.home / "staging" / "fam" / "OVERLAP.json", json.dumps({"members": {m: {"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]} for m in ("fa-bbb", "fa-ccc")}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                "--summary", "a", "b", "c", "--no-open")
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.add_skill("ddd")
        self.stage("merge", "fa-aaa", body="Do aaa and ddd.\n", remove=["fa-aaa", "ddd"])
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", "merge")
        self.assertEqual(self.apply_reviewed("merge").returncode, 0)
        self.stage("arch", remove=["other"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        self.assert_clean()

    def transfer_and_adopt(self, source, name, *origin):
        """A local transfer into the inbox, its origin record shown on a page, then adopted with a yes in chat."""
        self.ok("transfer", "--home", self.home, "--source", source, *origin)
        record = self.home / "inbox" / f"fa-{name}.origin.json"
        self.review(f"show-{name}", "--doc", "Origin", record)
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{name}", "--inbox",
                "--skill", f"fa-{name}")
        stage = self.home / "staging" / f"adopt-{name}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "inbox": [f"fa-{name}"]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))
        p = self.apply(f"adopt-{name}", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.ok("catalog-data", "--home", self.home, "--live", self.live)

    def test_local_transfers_from_outside_and_inside_the_project(self):
        # Arrange: a personal skill, a folder elsewhere on the machine, and a skill in another folder of the project
        write(self.personal / "tdd" / "SKILL.md", skill_md("tdd", "Test first.\n"))
        write(self.root / "elsewhere" / "lint" / "SKILL.md", skill_md("lint", "Lint it.\n"))
        write(self.project / ".agents" / "skills" / "mine" / "SKILL.md", skill_md("mine", "Mine.\n"))

        # Act
        self.transfer_and_adopt("tdd", "tdd")
        self.transfer_and_adopt(self.root / "elsewhere" / "lint", "lint", "--origin", "local")
        self.transfer_and_adopt(self.project / ".agents" / "skills" / "mine", "mine")

        # Assert
        kept = {e.name: self.record(e) for e in self.entries()}
        self.assertEqual(len(kept), 3)
        records = [json.loads(p.read_text()) for p in self.home.glob("history/*/before/inbox/*.origin.json")]
        by_name = {r.get("folder_name") or r.get("source"): r for r in records}
        self.assertEqual(by_name["tdd"]["place"], "a personal skills folder")
        self.assertEqual(by_name["lint"]["place"], "a folder outside the project")
        self.assertEqual(by_name[".agents/skills/mine"]["is_local"], True)
        self.assert_clean()
        found = self.ok("origins", "--home", self.home, "--live", self.live)["skills"]
        self.assertEqual(found["fa-mine"][0]["folder"], ".agents/skills/mine")
        self.assertEqual(found["fa-tdd"][0]["place"], "a personal skills folder")
        checked = self.ok("updates", "check", "--home", self.home, "--live", self.live)["local"]
        self.assertEqual({r["skill"]: r["status"] for r in checked},
                         {"fa-tdd": "unchanged", "fa-lint": "unchanged", "fa-mine": "unchanged"})

    def test_an_origin_given_as_text_that_names_a_folder_here_is_refused(self):
        # Arrange
        write(self.root / "elsewhere" / "lint" / "SKILL.md", skill_md("lint", "Lint it.\n"))

        # Act
        p = self.tool("transfer", "--home", self.home, "--source", self.root / "elsewhere" / "lint",
                      "--origin", f"copied from {self.fake_home}/Downloads/lint")

        # Assert
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.home / "inbox").exists())
        self.assert_clean()
