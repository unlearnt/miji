"""Targets (ADR 0002): one manual in one skills folder, served to other tools as targets. Which tools exist is data
(assets/tools.json); which ones a project uses is MIJIDIR/targets.json. A native target records the choice and does
nothing else; a linked one is a relative link from the tool's own folder to the skills folder, made only inside the
project and never over a real folder, a plain file or another link; a rendered one is not built and is refused."""
import json
import os
import shutil
import subprocess

from support import Sandbox, in_layouts, write

KNOWN = ("claude-code", "opencode")


class TargetFlow(Sandbox):
    def target(self, *args):
        return self.ok("target", args[0], "--home", self.home, "--live", self.live, *args[1:])

    def target_fails(self, *args):
        return self.fails("target", args[0], "--home", self.home, "--live", self.live, *args[1:])

    def chosen(self):
        return json.loads((self.home / "targets.json").read_text())

    def listed(self):
        return {t["tool"]: t for t in self.target("list")["targets"]}

    def checked(self):
        return {t["tool"]: t for t in self.target("check")["targets"]}

    def link_at(self, rel):
        return self.project / rel


class Native(TargetFlow):
    """The manual in .claude/skills: both shipped tools read it."""

    def test_a_native_target_records_the_choice_and_creates_nothing(self):
        before = sorted(p.name for p in self.project.iterdir())
        out = self.target("add", "opencode")
        self.assertEqual(out["kind"], "native")
        self.assertEqual(self.chosen()["targets"], [{"tool": "opencode"}])
        self.assertEqual(sorted(p.name for p in self.project.iterdir()), before)
        self.assertFalse((self.project / ".opencode").exists())

    def test_list_explains_what_can_override_a_manual_skill_from_the_data(self):
        self.target("add", "opencode")
        self.target("add", "claude-code")
        found = self.listed()
        self.assertEqual({t: found[t]["serves"] for t in KNOWN}, {"claude-code": "native", "opencode": "native"})
        opencode = " ".join(found["opencode"]["overridden_by"])
        for place in (".agents/skills", "~/.agents/skills", "~/.config/opencode/skills", ".opencode/skills", "opencode.json"):
            self.assertIn(place, opencode)
        self.assertNotIn("~/.claude/skills", opencode)
        self.assertIn("~/.claude/skills", " ".join(found["claude-code"]["overridden_by"]))
        self.assertEqual(found["opencode"]["call"], "@<name>")

    def test_list_reads_no_personal_folder(self):
        self.personal.chmod(0)
        self.addCleanup(self.personal.chmod, 0o755)
        self.target("add", "claude-code")
        self.assertEqual(self.listed()["claude-code"]["serves"], "native")

    def test_list_and_check_create_nothing_where_miji_never_ran(self):
        self.assertEqual(self.target("check"), {"targets": [], "ok": True})
        self.assertEqual(self.target("list")["targets"], [])
        self.assertFalse(self.home.exists())

    def test_a_declared_tool_reading_the_manuals_folder_is_native(self):
        self.assertEqual(self.target("add", "my-tool", "--folder", f"{self.DOTDIR}/skills")["kind"], "native")
        self.assertEqual(self.chosen()["targets"], [{"tool": "my-tool", "folder": f"{self.DOTDIR}/skills"}])

    def test_adding_twice_changes_nothing_and_removing_a_native_target_only_drops_the_record(self):
        self.target("add", "opencode")
        self.assertTrue(self.target("add", "opencode")["already"])
        self.assertEqual(len(self.chosen()["targets"]), 1)
        self.target("remove", "opencode")
        self.assertEqual(self.chosen()["targets"], [])
        self.assertIn("not a target", self.target_fails("remove", "opencode"))


CLAUDE_WINS = ["~/.claude/skills (personal)", "enterprise (managed) skills (other)"]
OPENCODE_WINS = {
    ".claude": ["~/.agents/skills (personal)", ".agents/skills (project)", "~/.config/opencode/skills (personal)",
                ".opencode/skills (project)", "entries in the skills array of opencode.json (other)"],
    ".agents": ["~/.config/opencode/skills (personal)", ".opencode/skills (project)",
                "entries in the skills array of opencode.json (other)"],
    ".opencode": ["entries in the skills array of opencode.json (other)"]}


@in_layouts(".agents", ".opencode")
class Overrides(TargetFlow):
    def test_what_wins_over_a_manual_skill_is_listed_exactly_for_each_layout(self):
        self.target("add", "opencode")
        self.target("add", "claude-code")
        found = self.listed()
        self.assertEqual(found["opencode"]["overridden_by"], OPENCODE_WINS[self.DOTDIR])
        self.assertEqual(found["claude-code"]["overridden_by"], CLAUDE_WINS)
        self.assertEqual(found["claude-code"]["kind"], "native" if self.DOTDIR == ".claude" else "linked")


class Linked(TargetFlow):
    """A tool of the project's own, declared by name and folder: linked to the manual in .claude/skills."""

    FOLDER = "tools/mine/skills"

    def test_add_list_check_and_remove_a_linked_target(self):
        out = self.target("add", "mine", "--folder", self.FOLDER)
        link = self.link_at(self.FOLDER)
        self.assertEqual(out["kind"], "linked")
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.readlink(link), os.path.join("..", "..", self.DOTDIR, "skills"))
        self.assertTrue(os.path.samefile(link, self.live))
        self.assertIn("pending", out["note"])
        self.assertEqual(self.listed()["mine"]["serves"], "linked")
        self.assertEqual(self.checked()["mine"]["state"], "linked")
        self.assertTrue(self.target("check")["ok"])
        self.add_skill("fa-a")
        out = self.target("remove", "mine")
        self.assertFalse(link.exists() or link.is_symlink())
        self.assertTrue((self.live / "fa-a" / "SKILL.md").is_file())
        self.assertEqual(self.chosen()["targets"], [])

    def test_link_makes_whatever_the_committed_choice_calls_for(self):
        self.target("add", "mine", "--folder", self.FOLDER)
        link = self.link_at(self.FOLDER)
        link.unlink()  # a fresh clone where links are not stored
        found = self.checked()["mine"]
        self.assertEqual(found["state"], "missing")
        self.assertIn("target link", found["fix"])
        self.assertFalse(self.target("check")["ok"])
        self.assertEqual(self.listed()["mine"]["serves"], "not served")
        self.assertEqual(self.target("link")["made"], [self.FOLDER])
        self.assertTrue(os.path.samefile(link, self.live))
        self.assertEqual(self.target("link")["made"], [])

    def test_check_is_read_only(self):
        self.target("add", "mine", "--folder", self.FOLDER)
        self.link_at(self.FOLDER).unlink()
        before = sorted(str(p) for p in self.project.rglob("*"))
        self.target("check")
        self.assertEqual(sorted(str(p) for p in self.project.rglob("*")), before)

    def test_a_real_folder_is_refused_with_what_is_in_it_and_never_touched(self):
        held = self.add_skill("theirs", root=self.project / "tools" / "mine" / "skills")
        out = self.target_fails("add", "mine", "--folder", self.FOLDER)
        for word in ("real folder", "theirs", "miji-transfer"):
            self.assertIn(word, out)
        self.assertTrue(held.is_file())
        self.assertFalse((self.home / "targets.json").exists())

    def test_a_link_elsewhere_and_a_plain_file_are_refused_and_left(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        link = self.link_at(self.FOLDER)
        link.parent.mkdir(parents=True)
        link.symlink_to(elsewhere)
        self.assertIn("leads to", self.target_fails("add", "mine", "--folder", self.FOLDER))
        self.assertEqual(os.readlink(link), str(elsewhere))
        link.unlink()
        link.write_text("not a link\n")
        self.assertIn("plain file", self.target_fails("add", "mine", "--folder", self.FOLDER))
        self.assertEqual(link.read_text(), "not a link\n")

    def test_folders_outside_the_project_or_not_a_skills_folder_are_refused(self):
        outside = self.root / "out"
        outside.mkdir()
        (self.project / "tools").symlink_to(outside)
        for folder, word in (("../x/skills", "inside the project"), ("/abs/skills", "inside the project"),
                             ("tools/nested", "ending in skills"), ("tools/skills", "leads outside the project"),
                             (f"{self.DOTDIR}/miji/skills", "MIJIDIR"), (f"{self.DOTDIR}/skills/a/skills", "skills folder")):
            with self.subTest(folder=folder):
                self.assertIn(word, self.target_fails("add", "mine", "--folder", folder))
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_folder_reaching_a_personal_folder_is_refused(self):
        (self.project / "tools").symlink_to(self.fake_home / ".claude")
        self.assertIn("personal folder", self.target_fails("add", "mine", "--folder", "tools/skills"))
        self.assertEqual(sorted(p.name for p in self.personal.iterdir()), [])

    def test_a_folder_in_git_or_with_odd_parts_and_a_bad_tool_id_are_refused(self):
        for folder, word in ((".git/skills", ".git"), ("tools/.GIT/skills", ".git"), ("tools /skills", "space"),
                             (" tools/skills", "space"), ("to\nols/skills", "line break"), ("to\x01ols/skills", "control")):
            with self.subTest(folder=folder):
                self.assertIn(word, self.target_fails("add", "mine", "--folder", folder))
        self.assertIn("not a tool id", self.target_fails("add", "Bad_Tool", "--folder", self.FOLDER))
        self.assertFalse((self.home / "targets.json").exists())

    def test_link_makes_nothing_when_any_target_is_in_the_way(self):
        self.target("add", "mine", "--folder", self.FOLDER)
        self.target("add", "other", "--folder", "tools/other/skills")
        self.link_at(self.FOLDER).unlink()
        other = self.link_at("tools/other/skills")
        other.unlink()
        held = self.add_skill("theirs", root=other)
        self.assertIn("real folder", self.target_fails("link"))
        self.assertFalse(self.link_at(self.FOLDER).exists())
        self.assertTrue(held.is_file())

    def test_removing_a_tool_with_no_data_says_what_it_left(self):
        write(self.home / "targets.json", json.dumps({"format": 1, "targets": [{"tool": "gone-tool"}]}))
        self.assertEqual(self.listed()["gone-tool"]["state"], "unknown")
        self.assertIn("nothing on disk was touched", self.target("remove", "gone-tool")["left"])

    def test_a_link_swapped_for_a_folder_while_removing_is_reported_not_a_traceback(self):
        import sys
        from argparse import Namespace
        from unittest import mock
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import target_links as tl
        import targets
        self.target("add", "mine", "--folder", self.FOLDER)
        args = Namespace(home=str(self.home), live=str(self.live), tool="mine")
        with mock.patch.object(tl.os, "unlink", side_effect=PermissionError("denied")):
            out = targets.remove(args)
        self.assertIn("could not be removed", out["left"])
        self.assertTrue(self.link_at(self.FOLDER).is_symlink())

    def test_a_link_replaced_by_a_plain_file_is_left_alone(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import target_links as tl
        path = write(self.project / "tools" / "x" / "skills", "a file a person put here\n")
        self.assertEqual(tl.remove_link(path), "it is no longer a link")
        self.assertTrue(path.is_file())

    def test_a_second_target_naming_the_same_folder_is_refused_naming_the_first(self):
        self.target("add", "mine", "--folder", self.FOLDER)
        for folder in (self.FOLDER, "tools/MINE/skills"):
            with self.subTest(folder=folder):
                out = self.target_fails("add", "theirs", "--folder", folder)
                self.assertIn("mine", out)
                self.assertIn(self.FOLDER, out)
        self.assertEqual([t["tool"] for t in self.chosen()["targets"]], ["mine"])

    def test_rendered_and_unknown_tools_and_a_folder_for_a_known_tool_are_refused(self):
        self.assertIn("not built", self.target_fails("add", "mine", "--folder", self.FOLDER, "--rendered"))
        out = self.target_fails("add", "nobody")
        for name in KNOWN:
            self.assertIn(name, out)
        self.assertIn("documentation", self.target_fails("add", "opencode", "--folder", self.FOLDER))
        self.assertFalse((self.home / "targets.json").exists())

    def test_removal_never_touches_a_real_folder_or_another_link(self):
        self.target("add", "mine", "--folder", self.FOLDER)
        link = self.link_at(self.FOLDER)
        link.unlink()
        held = self.add_skill("theirs", root=link)
        out = self.target("remove", "mine")
        self.assertIn("real folder", out["left"])
        self.assertTrue(held.is_file())
        shutil.rmtree(link)
        self.target("add", "mine", "--folder", self.FOLDER)
        link.unlink()
        link.symlink_to(self.root)
        self.assertIn("leads to", self.target("remove", "mine")["left"])
        self.assertTrue(link.is_symlink())

    def test_a_link_that_cannot_be_made_stops_without_copying(self):
        (self.project / "tools").mkdir()
        (self.project / "tools").chmod(0o555)
        self.addCleanup((self.project / "tools").chmod, 0o755)
        out = self.target_fails("add", "mine", "--folder", self.FOLDER)
        self.assertIn("could not be made", out)
        self.assertIn("nothing was copied", out)
        self.assertFalse(self.link_at(self.FOLDER).exists())
        self.assertFalse((self.home / "targets.json").exists())


class Git(TargetFlow):
    FOLDER = "tools/mine/skills"

    def git(self, *args, cwd=None):
        p = subprocess.run(["git", *args], cwd=cwd or self.project, capture_output=True, text=True, env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def committed(self):
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.add_skill("fa-a")
        out = self.target("add", "mine", "--folder", self.FOLDER)
        self.git("add", "-A")
        self.git("commit", "-qm", "manual and target")
        return out

    def test_where_git_stores_links_the_output_says_to_commit_it_and_a_clone_has_it(self):
        out = self.committed()
        self.assertIn("commit", out["git"])
        self.assertIn(self.FOLDER, self.git("ls-files", "-s", self.FOLDER))
        clone = self.root / "clone"
        self.git("clone", "-q", str(self.project), str(clone), cwd=self.root)
        self.assertTrue((clone / self.FOLDER).is_symlink())
        self.assertTrue(os.path.samefile(clone / self.FOLDER, clone / self.DOTDIR / "skills"))

    def test_a_clone_that_makes_no_links_gets_a_plain_file_and_check_says_what_to_do(self):
        self.committed()
        clone = self.root / "clone"
        self.git("-c", "core.symlinks=false", "clone", "-q", str(self.project), str(clone), cwd=self.root)
        p = self.tool("target", "check", "--home", clone / self.DOTDIR / "miji", "--live", clone / self.DOTDIR / "skills")
        found = {t["tool"]: t for t in json.loads(p.stdout)["targets"]}["mine"]
        self.assertEqual(found["state"], "plain-file")
        for word in ("core.symlinks", "Developer Mode", "checkout", "nothing else"):
            self.assertIn(word, found["fix"])
        self.assertNotIn("skip-worktree", json.dumps(found))

    def test_git_stores_links_says_where_git_makes_links(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import target_links as tl
        self.assertIsNone(tl.git_stores_links(self.project))
        self.git("init", "-q")
        self.assertTrue(tl.git_stores_links(self.project))
        self.git("config", "core.symlinks", "false")
        self.assertFalse(tl.git_stores_links(self.project))
        self.assertIn("core.symlinks is false", tl.git_note(self.project, self.FOLDER))

    def test_outside_git_the_output_says_the_link_is_on_this_machine_only(self):
        self.assertIn("not in a git repository", self.target("add", "mine", "--folder", self.FOLDER)["git"])


class Damaged(TargetFlow):
    def test_a_damaged_targets_file_is_refused_cleanly(self):
        for text in ("{", json.dumps({"format": 9, "targets": []}), json.dumps({"format": 1, "targets": [{"x": 1}]}),
                     json.dumps({"format": 1, "targets": [{"tool": "mine", "folder": "../out/skills"}]})):
            with self.subTest(text=text):
                write(self.home / "targets.json", text)
                for cmd in ("list", "check", "link"):
                    self.assertIn("targets.json", self.target_fails(cmd))
                self.assertIn("targets.json", self.target_fails("add", "opencode"))

    def test_a_damaged_data_file_is_refused_cleanly(self):
        import sys
        from unittest import mock
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import targets
        bad = self.root / "tools.json"
        for text in ("[", json.dumps({"format": 1, "tools": {"x": {"name": "X"}}}),
                     json.dumps({"format": 1, "tools": {"Bad Id": {}}}), json.dumps({"format": 2, "tools": {}})):
            with self.subTest(text=text):
                bad.write_text(text)
                with mock.patch.object(targets, "TOOLS_DATA", bad), self.assertRaises(SystemExit) as caught:
                    targets.load_tools()
                self.assertIn("tools.json", str(caught.exception))

    def load_with(self, change):
        import copy
        import sys
        from unittest import mock
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import targets
        data = json.loads(targets.TOOLS_DATA.read_text())
        changed = copy.deepcopy(data)
        change(changed["tools"])
        bad = write(self.root / "tools.json", json.dumps(changed))
        with mock.patch.object(targets, "TOOLS_DATA", bad), self.assertRaises(SystemExit) as caught:
            targets.load_tools()
        return str(caught.exception)

    def test_each_check_of_the_data_file_refuses(self):
        self.assertIn("holding its folder", self.load_with(lambda t: t["opencode"].update(folder="x/skills")))
        self.assertIn("precedence", self.load_with(lambda t: t["opencode"]["precedence"].reverse()))
        self.assertIn("notes", self.load_with(lambda t: t["opencode"].update(notes="one line")))

    def test_each_check_of_targets_json_refuses(self):
        for targets in ([{"tool": "opencode", "folder": "tools/skills"}], [{"tool": "opencode"}, {"tool": "opencode"}],
                        [{"tool": "Bad Id"}]):
            with self.subTest(targets=targets):
                write(self.home / "targets.json", json.dumps({"format": 1, "targets": targets}))
                self.assertIn("targets.json", self.target_fails("list"))
        write(self.home / "targets.json", json.dumps({"format": True, "targets": []}))
        self.assertIn("format", self.target_fails("check"))

    def test_the_shipped_data_names_only_the_documented_tools(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import targets
        self.assertEqual(sorted(targets.load_tools()), sorted(KNOWN))


@in_layouts(".opencode")
class LinkedKnownTool(TargetFlow):
    """The manual in .agents/skills (and .opencode/skills): Claude Code does not read it, so it is linked."""

    DOTDIR = ".agents"

    def test_claude_code_is_linked_and_opencode_is_native(self):
        self.assertEqual(self.target("add", "opencode")["kind"], "native")
        out = self.target("add", "claude-code")
        self.assertEqual(out["kind"], "linked")
        link = self.project / ".claude" / "skills"
        self.assertEqual(os.readlink(link), os.path.join("..", self.DOTDIR, "skills"))
        self.assertIn("~/.claude/skills", " ".join(self.listed()["claude-code"]["overridden_by"]))
        self.target("remove", "claude-code")
        self.assertFalse(link.is_symlink())
        self.assertTrue((self.project / ".claude").is_dir())

    def test_a_dot_folder_that_is_a_link_is_reported_as_it_is(self):
        if self.DOTDIR != ".agents":
            self.skipTest("one layout is enough")
        (self.project / ".claude").symlink_to(".agents")
        out = self.target("add", "claude-code")
        self.assertFalse(out["made"])
        self.assertIn("did not make", out["above"])
        found = self.listed()["claude-code"]
        self.assertEqual((found["state"], found["serves"]), ("linked-above", "linked"))
        self.assertIn(".claude", found["note"])
        self.assertTrue(self.target("check")["ok"])
        self.assertIn("will not remove", self.target("remove", "claude-code")["left"])
        self.assertTrue((self.project / ".claude").is_symlink())

    def test_a_real_claude_skills_folder_is_refused(self):
        self.add_skill("old", root=self.project / ".claude" / "skills")
        self.assertIn("miji-transfer", self.target_fails("add", "claude-code"))
        self.assertTrue((self.project / ".claude" / "skills" / "old" / "SKILL.md").is_file())


if __name__ == "__main__":
    import unittest
    unittest.main()
