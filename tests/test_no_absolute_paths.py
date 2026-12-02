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
