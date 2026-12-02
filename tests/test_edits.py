"""What an edit of another project file may touch, checked before anything changes (review items 2, 5, 6, 8, 10)."""
import json
import os
import unittest

from support import Sandbox, in_layouts, write
from test_history import Flow


@in_layouts(".opencode")
class EditGuard(Flow):
    def setUp(self):
        super().setUp()
        self.add_skill("foo")

    def refused(self, edits, needle, live=None):
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], edits=edits)
        p = self.tool("apply", "--home", self.home, "--live", live or self.live, "--id", "adopt-foo",
                      "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn(needle, p.stderr)
        self.assertTrue((self.live / "foo").is_dir())
        self.assertEqual(self.entries(), [])
        return p.stderr

    def test_one_of_mijis_own_skills(self):
        self.add_skill("miji-forge")
        self.refused({f"{self.DOTDIR}/skills/miji-forge/SKILL.md": "x\n"}, "miji's own")
        self.assertIn("Do the thing.", (self.live / "miji-forge" / "SKILL.md").read_text())

    def test_own_skill_through_a_letter_case_variant(self):
        self.add_skill("miji-forge")
        self.refused({f"{self.DOTDIR}/SKILLS/MIJI-FORGE/SKILL.md": "x\n"}, "miji's own")
        self.assertIn("Do the thing.", (self.live / "miji-forge" / "SKILL.md").read_text())

    def test_own_skill_when_live_is_given_through_a_linked_path(self):
        self.add_skill("miji-forge")
        (self.root / "alias").symlink_to(self.root)
        linked_live = self.root / "alias" / "proj" / self.DOTDIR / "skills"
        self.refused({f"{self.DOTDIR}/skills/miji-forge/SKILL.md": "x\n"}, "miji's own", live=linked_live)

    def test_inside_the_skill_this_unit_puts_live(self):
        self.refused({f"{self.DOTDIR}/skills/fa-foo/extra.md": "x\n"}, "fa-foo")

    def test_target_that_is_a_folder(self):
        (self.project / "docs").mkdir()
        self.refused({"docs": "x\n"}, "not a file")

    def test_a_parent_that_is_a_file(self):
        write(self.project / "notes.txt", "x\n")
        self.refused({"notes.txt/more.md": "x\n"}, "notes.txt")

    def test_edits_folder_that_is_a_link(self):
        stage = self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        (self.root / "elsewhere").mkdir()
        (stage / "edits").symlink_to(self.root / "elsewhere")
        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("symbolic link", p.stderr)

    def test_git_hooks_are_refused_not_skipped(self):
        self.refused({".git/hooks/pre-commit": "x\n"}, ".git")

    def test_git_hooks_in_another_letter_case(self):
        self.refused({".GIT/hooks/pre-commit": "x\n"}, ".GIT")

    def test_tool_settings_are_refused(self):
        self.refused({".claude/settings.json": "{}\n"}, "settings")

    def test_another_skills_folder_is_refused(self):
        self.refused({".agents/skills/x/SKILL.md": "x\n"}, ".agents")

    def test_a_file_directly_in_the_skills_folder_is_refused(self):
        self.refused({f"{self.DOTDIR}/skills/README.md": "x\n"}, "skill folder")

    def test_opencode_config(self):
        self.refused({"opencode.json": "{}\n"}, "opencode.json")

    def test_opencode_config_in_a_subfolder(self):
        self.refused({"sub/opencode.jsonc": "{}\n"}, "opencode.jsonc")

    def test_inside_home(self):
        self.refused({f"{self.DOTDIR}/miji/CATALOG.md": "x\n"}, "MIJIDIR")

    def test_dropping_an_executable_bit(self):
        write(self.project / "run.sh", "echo\n").chmod(0o755)
        self.refused({"run.sh": "echo hi\n"}, "executable")
        self.assertTrue(os.access(self.project / "run.sh", os.X_OK))

    def test_a_new_executable_file(self):
        stage = self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"], edits={"new.sh": "x\n"})
        (stage / "edits" / "new.sh").chmod(0o755)
        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("executable", p.stderr)


class EditUnderPersonal(Flow):
    """The personal-folder check on its own: the home folder sits inside the project, with no link in the way."""

    def setUp(self):
        super().setUp()
        self.env = {**self.env, "HOME": str(self.project / "user")}
        (self.project / "user" / ".claude").mkdir(parents=True)
        self.add_skill("foo")

    def test_refused(self):
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"],
                   edits={"user/.claude/CLAUDE.md": "x\n"})
        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("personal folder", p.stderr)
        self.assertFalse((self.project / "user" / ".claude" / "CLAUDE.md").exists())


@in_layouts(".opencode")
class EditAllowed(Flow):
    def test_a_neighbour_skill_is_edited_and_its_new_digest_recorded(self):
        self.adopt("bar")
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"],
                   edits={f"{self.DOTDIR}/skills/fa-bar/SKILL.md": "---\nname: fa-bar\ndescription: sharper\n---\n"})

        p = self.apply_reviewed("adopt-foo")

        self.assertEqual(p.returncode, 0, p.stderr)
        record = json.loads(p.stdout)
        self.assertEqual(list(record["touched_after"]), ["fa-bar"])
        self.assertEqual(self.scan()[("live", "fa-bar")]["status"], "unchanged")

    def test_keeps_the_mode_of_the_file_it_replaces(self):
        write(self.project / "run.sh", "echo\n").chmod(0o755)
        self.add_skill("foo")
        stage = self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"],
                           edits={"run.sh": "echo hi\n"})
        (stage / "edits" / "run.sh").chmod(0o755)

        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(os.access(self.project / "run.sh", os.X_OK))

    def test_a_project_that_is_itself_a_skill(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"],
                   edits={"SKILL.md": "---\nname: the-project\n---\n"})

        self.tool("callers", "--home", self.home, "--live", self.live, "--id", "adopt-foo")  # records what the edits were made against
        p = self.apply("adopt-foo", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("the-project", (self.project / "SKILL.md").read_text())


class EditShownOnThePage(Flow):
    """Each half of the must-show rule for edits, tripped on its own."""

    def setUp(self):
        super().setUp()
        self.add_skill("foo")
        write(self.project / "AGENTS.md", "foo\n")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], edits={"AGENTS.md": "fa-foo\n"})
        stage = self.home / "staging" / "adopt-foo"
        self.base = ("--added", "s", stage / "fa-foo" / "SKILL.md", "--removed", "o", self.live / "foo" / "SKILL.md",
                     *self.unit_doc("adopt-foo"))
        self.staged_edit = stage / "edits" / "AGENTS.md"

    def refused_without(self, *shown):
        self.review("adopt-foo-diff", *self.base, *shown)
        self.feedback("adopt-foo-diff")
        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")
        self.assertNotEqual(p.returncode, 0)
        return p.stderr

    def test_staged_edit_not_shown(self):
        self.review("adopt-foo-diff", *self.base, "--doc", "old", self.project / "AGENTS.md")
        self.assertTrue(any(k.endswith("edits/AGENTS.md") for k in self.record_files()))  # review adds it itself
        record = self.home / "reviews" / "adopt-foo-diff" / "r1.json"
        data = json.loads(record.read_text())
        data["files"] = {k: v for k, v in data["files"].items() if not k.endswith("edits/AGENTS.md")}
        record.write_text(json.dumps(data))
        self.feedback("adopt-foo-diff")
        p = self.apply("adopt-foo", "--review", "adopt-foo-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn(str(self.staged_edit), p.stderr)

    def record_files(self):
        return json.loads((self.home / "reviews" / "adopt-foo-diff" / "r1.json").read_text())["files"]

    def test_replaced_file_not_shown(self):
        out = self.refused_without("--doc", "new", self.staged_edit)
        self.assertIn(str(self.project / "AGENTS.md"), out)
        self.assertNotIn(str(self.staged_edit), out)


class ChatFlags(Sandbox):
    def test_edits_yes_needs_the_chat_yes(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])
        out = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "adopt-foo",
                         "--review", "adopt-foo-diff", "--edits-approved-in-chat", "yes")
        self.assertIn("--approved-in-chat", out)


if __name__ == "__main__":
    unittest.main()
