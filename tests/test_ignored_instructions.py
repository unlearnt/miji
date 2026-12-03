"""An instructions file at a known place for the layout (the project's top, or a tool's own folder) is looked at for
callers even when git ignores it, or the folder it is in: listed by its path and line numbers only, never its text.
Other folders git ignores are still not searched."""
import json
import subprocess

from support import Sandbox, write

CALL = "Use /quiz-me to start.\n"


class IgnoredFolder(Sandbox):
    DOTDIR = ".agents"

    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ".claude/\nprivate/\n")
        for name in ("quiz-me", "other", "zzz"):
            self.add_skill(name)
        write(self.project / ".claude" / "CLAUDE.md", "# Notes\n" + CALL)
        write(self.project / "private" / "CLAUDE.md", CALL)

    def stage(self):
        out = self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-quiz-me", "--skill", "quiz-me",
                      "--as", "fa-quiz-me")
        stage = self.home / "staging" / "adopt-quiz-me"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["quiz-me"]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))
        return out

    def test_listed_by_its_lines_only(self):
        out = self.stage()
        listed = [x for x in out["not_changed"] if x["path"] == ".claude/CLAUDE.md"]
        self.assertEqual([x["lines"] for x in listed], [[2]])
        self.assertIn("ignored by git", listed[0]["why"])
        self.assertNotIn("private/CLAUDE.md", json.dumps(out["not_changed"]))  # not a known place: not searched
        self.assertNotIn("Use /quiz-me", json.dumps(out))

    def test_the_entry_keeps_the_lines_and_never_the_text(self):
        self.stage()
        p = self.apply("adopt-quiz-me", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        left = self.record(self.only_entry())["callers"]["left"]
        self.assertEqual([(x["file"], x["line"]) for x in left], [(".claude/CLAUDE.md", 2)])
        self.assertNotIn("text", left[0])
