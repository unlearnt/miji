"""log_use.py finds HOME from its own location (18); install.sh refuses a symlinked ~/.claude (9)."""
import subprocess
import unittest

from support import INSTALL, REPO, TOOL_FOR_DOTDIR, Sandbox, in_layouts


@in_layouts(".opencode")
class LogUse(Sandbox):
    def test_writes_to_its_own_project_from_a_nested_repository(self):
        script = self.install_miji(self.live)
        self.agree_to_logging()
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)

        p = self.run_script(script, "foo", cwd=nested)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIn('"foo"', (self.home / "local" / "usage.jsonl").read_text())
        self.assertFalse((nested / self.DOTDIR).exists())

    def test_relative_path_from_project_root_works(self):
        self.install_miji(self.live)
        self.agree_to_logging()

        self.run_script(f"{self.DOTDIR}/skills/miji/scripts/log_use.py", "foo", cwd=self.project)

        self.assertTrue((self.home / "local" / "usage.jsonl").is_file())

    def test_refuses_under_personal_and_stays_silent(self):
        script = self.install_miji(self.personal)

        p = self.run_script(script, "foo", cwd=self.project)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse((self.fake_home / ".claude" / "miji").exists())

    def test_outside_a_project_layout_does_nothing(self):
        p = self.run_script(REPO / "skills" / "miji" / "scripts" / "log_use.py", "foo", cwd=self.project)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse((REPO / "skills" / ".claude").exists())
        self.assertFalse(self.home.exists())


class LogUseCase(Sandbox):
    def test_refuses_a_link_to_a_case_variant_of_personal(self):
        if not (self.fake_home / ".CLAUDE").exists():
            self.skipTest("this volume is case-sensitive")
        self.install_miji(self.personal)
        other = self.root / "other"
        other.mkdir()
        (other / ".claude").symlink_to(self.fake_home / ".CLAUDE")

        p = self.run_script(other / ".claude" / "skills" / "miji" / "scripts" / "log_use.py", "foo", cwd=other)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertFalse((self.fake_home / ".claude" / "miji").exists())


@in_layouts(".opencode")
class Install(Sandbox):
    def install(self, project, *extra):
        cmd = ["sh", str(INSTALL), str(project), "--tool", TOOL_FOR_DOTDIR[self.DOTDIR], *extra]
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=20)

    def test_installs_into_a_plain_project(self):
        p = self.install(self.project)

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "miji" / "scripts" / "organizer.py").is_file())

    def test_refuses_when_project_claude_is_a_link_to_personal(self):
        other = self.root / "other"
        other.mkdir()
        (other / self.DOTDIR).symlink_to(self.fake_home / ".claude")
        sentinel = self.personal / "miji" / "keep.txt"
        sentinel.parent.mkdir()
        sentinel.write_text("mine")

        p = self.install(other)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("refusing", p.stderr)
        self.assertTrue(sentinel.is_file())

    def test_claude_that_is_a_file_fails_fast(self):
        other = self.root / "other"
        other.mkdir()
        (other / self.DOTDIR).write_text("not a folder")

        p = self.install(other)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not a folder", p.stderr)

    def test_refuses_when_skills_folder_is_a_link_to_personal(self):
        other = self.root / "other"
        (other / self.DOTDIR).mkdir(parents=True)
        (other / self.DOTDIR / "skills").symlink_to(self.personal)

        p = self.install(other)

        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.personal / "miji").exists())


if __name__ == "__main__":
    unittest.main()
