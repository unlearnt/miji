"""Portability: any project skills layout, every personal root guarded, other skill folders reported as facts."""
import json
import shutil
import subprocess
import unittest

from support import INSTALL, PERSONAL_DIRS, REPO, TOOL_FOR_DOTDIR, Sandbox, in_layouts, write


class PersonalRoots(Sandbox):
    """No personal skills folder of any supported tool is ever written."""

    def test_every_personal_root_is_refused(self):
        for root in PERSONAL_DIRS:
            with self.subTest(root=root):
                base = self.fake_home / root
                self.fails("scan", "--home", base / "miji", "--live", base / "skills", "--record")
                self.fails("review", "--home", base / "miji", "--id", "x", "--title", "t", "--no-open")
                self.assertFalse((base / "miji").exists())

    def test_a_case_variant_of_a_personal_root_is_refused(self):
        self.personal_dir(".config/opencode")
        if not (self.fake_home / ".CONFIG").exists():
            self.skipTest("this volume is case-sensitive")
        variant = self.fake_home / ".CONFIG" / "OpenCode"

        self.fails("scan", "--home", variant / "miji", "--live", variant / "skills", "--record")

        self.assertFalse((self.fake_home / ".config" / "opencode" / "miji").exists())

    def test_the_home_folder_is_not_a_project(self):
        live = self.fake_home / ".opencode" / "skills"
        live.mkdir(parents=True)

        out = self.fails("scan", "--home", self.fake_home / ".opencode" / "miji", "--live", live, "--record")

        self.assertIn("home folder", out)
        self.assertFalse((self.fake_home / ".opencode" / "miji").exists())


class Siblings(Sandbox):
    def test_home_and_live_must_sit_side_by_side(self):
        other = self.project / ".opencode" / "skills"
        other.mkdir(parents=True)

        out = self.fails("scan", "--home", self.home, "--live", other)

        self.assertIn("sibling", out)

    def test_the_folder_holding_them_must_be_a_known_dot_folder(self):
        for holder in ("plain", ".other"):
            with self.subTest(holder=holder):
                live = self.project / holder / "skills"
                live.mkdir(parents=True)
                self.fails("scan", "--home", self.project / holder / "miji", "--live", live)

    def test_stamp_refuses_an_unknown_dot_folder(self):
        live = self.project / '.a";touch PWNED;"' / "skills"
        shutil.copytree(REPO / "skills" / "miji", live / "miji")
        self.add_skill("foo", root=live)

        self.fails("stamp", "--live", live)

        self.assertNotIn("PWNED", (live / "foo" / "SKILL.md").read_text())

    def test_home_must_be_named_miji(self):
        self.fails("scan", "--home", self.project / ".claude" / "elsewhere", "--live", self.live)


class SameNameElsewhere(Sandbox):
    def test_reports_each_other_folder_holding_the_same_skill(self):
        self.add_skill("foo")
        self.add_skill("foo", root=self.project / ".agents" / "skills")
        self.add_skill("foo", root=self.personal_dir(".config/opencode"))
        self.add_skill("foo", root=self.personal)
        self.add_skill("bar", root=self.project / ".opencode" / "skills")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        foo = next(s for s in out["skills"] if s["folder"] == "foo")
        places = sorted((p["scope"], p["path"]) for p in foo["same_name_at"])
        self.assertEqual(places, sorted([
            ("project", str(self.project / ".agents" / "skills" / "foo")),
            ("personal", str(self.fake_home / ".config" / "opencode" / "skills" / "foo")),
            ("personal", str(self.personal / "foo"))]))
        self.assertEqual(sorted(s["folder"] for s in out["elsewhere_in_project"]), ["bar", "foo"])
        self.assertEqual({p["root"] for p in out["personal"]},
                         {str(self.personal), str(self.fake_home / ".config" / "opencode" / "skills")})

    def test_a_folder_linked_to_live_is_not_reported_as_elsewhere(self):
        self.add_skill("foo")
        (self.project / ".agents").mkdir()
        (self.project / ".agents" / "skills").symlink_to(self.live)

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        self.assertEqual(out["skills"][0]["same_name_at"], [])
        self.assertEqual(out["elsewhere_in_project"], [])


class TransferByName(Sandbox):
    def test_a_name_in_two_places_is_refused_with_both_listed(self):
        self.add_skill("foo", root=self.personal)
        self.add_skill("foo", root=self.personal_dir(".config/opencode"))

        out = self.fails("transfer", "--home", self.home, "--source", "foo")

        self.assertIn(str(self.personal / "foo"), out)
        self.assertIn(str(self.fake_home / ".config" / "opencode" / "skills" / "foo"), out)
        self.assertFalse((self.home / "inbox" / "miji-foo").exists())

    def test_any_personal_root_is_searched_and_local(self):
        self.add_skill("foo", root=self.personal_dir(".agents"))

        out = self.ok("transfer", "--home", self.home, "--source", "foo")

        self.assertTrue(out["origin"]["is_local"])

    def test_another_skill_folder_of_the_project_is_searched_and_local(self):
        self.add_skill("bar", root=self.project / ".opencode" / "skills")

        out = self.ok("transfer", "--home", self.home, "--source", "bar")

        self.assertTrue(out["origin"]["is_local"])
        self.assertTrue((self.project / ".opencode" / "skills" / "bar" / "SKILL.md").is_file())


@in_layouts(".opencode", ".agents")
class LogLinePath(Sandbox):
    def test_the_line_runs_the_logger_of_this_layout(self):
        self.install_miji()
        md = self.add_skill("foo")

        self.ok("stamp", "--live", self.live)

        line = next(l for l in md.read_text().splitlines() if l.startswith("<!-- miji:log"))
        self.assertIn(f'"$d/{self.DOTDIR}/skills/miji/scripts/log_use.py" foo', line)
        nested = self.project / "src"
        nested.mkdir()
        subprocess.run(["sh", "-c", line.split("`")[1]], cwd=nested, env=self.env, check=True)
        self.assertIn('"foo"', (self.home / "usage.jsonl").read_text())


class XdgConfigHome(Sandbox):
    """OpenCode's personal folder may sit under XDG_CONFIG_HOME; treat that as personal too."""

    def setUp(self):
        super().setUp()
        self.xdg = self.root / "xdg"
        self.env = {**self.env, "XDG_CONFIG_HOME": str(self.xdg)}
        self.base = self.xdg / "opencode" / ".opencode"
        (self.base / "skills").mkdir(parents=True)

    def test_the_tool_refuses_it(self):
        self.fails("scan", "--home", self.base / "miji", "--live", self.base / "skills", "--record")
        self.assertFalse((self.base / "miji").exists())

    def test_the_logger_refuses_it(self):
        script = self.install_miji(self.base / "skills")
        p = self.run_script(script, "foo", cwd=self.xdg / "opencode")
        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse((self.base / "miji").exists())

    def test_the_installer_refuses_it(self):
        p = subprocess.run(["sh", str(INSTALL), str(self.xdg / "opencode"), "--tool", "opencode"], env=self.env,
                           capture_output=True, text=True, timeout=20)
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.base / "skills" / "miji").exists())


@in_layouts(".opencode")
class InstalledToolManagesItsOwnFolder(Sandbox):
    """An installed organizer.py knows which skills folder it sits in, and works on no other."""

    def setUp(self):
        super().setUp()
        self.install_miji()
        self.tool_here = self.live / "miji" / "scripts" / "organizer.py"
        other_dot = ".agents" if self.DOTDIR != ".agents" else ".claude"
        self.other = self.project / other_dot
        self.add_skill("foo", root=self.other / "skills")

    def test_it_works_on_its_own_folder(self):
        p = self.run_script(self.tool_here, "scan", "--home", self.home, "--live", self.live)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_it_refuses_another_layouts_folders(self):
        p = self.run_script(self.tool_here, "scan", "--home", self.other / "miji", "--live", self.other / "skills")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("installed", p.stderr)

    def test_transfer_with_the_wrong_home_is_refused(self):
        p = self.run_script(self.tool_here, "transfer", "--home", self.other / "miji", "--source", "foo")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.other / "miji").exists())

    def test_it_works_through_a_linked_install(self):
        linked = self.root / "linkproj" / self.DOTDIR / "skills"
        linked.mkdir(parents=True)
        self.install_miji(linked, link=True)
        p = self.run_script(linked / "miji" / "scripts" / "organizer.py", "scan",
                            "--home", linked.parent / "miji", "--live", linked)
        self.assertEqual(p.returncode, 0, p.stderr)


class LogUseGuards(Sandbox):
    def test_a_project_folder_linked_into_a_personal_root_is_refused(self):
        target = self.personal_dir(".config/opencode")
        self.install_miji(target)
        other = self.root / "other"
        other.mkdir()
        (other / ".opencode").symlink_to(target.parent)

        p = self.run_script(other / ".opencode" / "skills" / "miji" / "scripts" / "log_use.py", "foo", cwd=other)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse((target.parent / "miji").exists())

    def test_the_home_folder_as_project_is_refused(self):
        live = self.fake_home / ".opencode" / "skills"
        live.mkdir(parents=True)
        script = self.install_miji(live)

        self.run_script(script, "foo", cwd=self.fake_home)

        self.assertFalse((self.fake_home / ".opencode" / "miji").exists())


class InstallTool(Sandbox):
    def install(self, *args):
        return subprocess.run(["sh", str(INSTALL), *map(str, args)], env=self.env, capture_output=True, text=True,
                              timeout=20)

    def test_each_tool_flag_installs_into_its_folder(self):
        for dotdir, tool in TOOL_FOR_DOTDIR.items():
            with self.subTest(tool=tool):
                project = self.root / f"p-{tool}"
                project.mkdir()
                p = self.install(project, "--tool", tool)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertTrue((project / dotdir / "skills" / "miji" / "SKILL.md").is_file())

    def test_default_is_claude_and_flag_may_come_first(self):
        self.assertEqual(self.install(self.project).returncode, 0)
        self.assertTrue((self.live / "miji").is_dir())
        other = self.root / "other"
        other.mkdir()
        self.assertEqual(self.install("--tool", "opencode", other).returncode, 0)
        self.assertTrue((other / ".opencode" / "skills" / "miji").is_dir())

    def test_unknown_tool_is_refused(self):
        p = self.install(self.project, "--tool", "vim")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("claude, agents or opencode", p.stderr)

    def test_every_personal_root_is_refused_through_a_link(self):
        for root in PERSONAL_DIRS:
            with self.subTest(root=root):
                target = self.fake_home / root
                target.mkdir(parents=True, exist_ok=True)
                project = self.root / f"q-{root.replace('/', '-')}"
                project.mkdir()
                (project / ".opencode").symlink_to(target)
                p = self.install(project, "--tool", "opencode")
                self.assertNotEqual(p.returncode, 0)
                self.assertFalse((target / "skills" / "miji").exists())

    def test_the_home_folder_is_refused(self):
        p = self.install(self.fake_home, "--tool", "agents")
        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.fake_home / ".agents" / "skills" / "miji").exists())


if __name__ == "__main__":
    unittest.main()
