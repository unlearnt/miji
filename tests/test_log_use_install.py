"""log_use.py finds HOME from its own location (18); install.sh refuses a symlinked ~/.claude (9)."""
import subprocess
import unittest

from support import INSTALL, REPO, Sandbox


class LogUse(Sandbox):
    def test_writes_to_its_own_project_from_a_nested_repository(self):
        script = self.install_miji(self.live)
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)

        p = self.run_script(script, "foo", cwd=nested)

        self.assertEqual((p.returncode, p.stdout), (0, ""))
        self.assertIn('"foo"', (self.home / "usage.jsonl").read_text())
        self.assertFalse((nested / ".claude").exists())

    def test_relative_path_from_project_root_works(self):
        self.install_miji(self.live)

        self.run_script(".claude/skills/miji/scripts/log_use.py", "foo", cwd=self.project)

        self.assertTrue((self.home / "usage.jsonl").is_file())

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


class Install(Sandbox):
    def install(self, project):
        return subprocess.run(["sh", str(INSTALL), str(project)], env=self.env, capture_output=True, text=True)

    def test_installs_into_a_plain_project(self):
        p = self.install(self.project)

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "miji" / "scripts" / "organizer.py").is_file())

    def test_refuses_when_project_claude_is_a_link_to_personal(self):
        other = self.root / "other"
        other.mkdir()
        (other / ".claude").symlink_to(self.fake_home / ".claude")
        sentinel = self.personal / "miji" / "keep.txt"
        sentinel.parent.mkdir()
        sentinel.write_text("mine")

        p = self.install(other)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn(".claude", p.stderr)
        self.assertTrue(sentinel.is_file())

    def test_refuses_when_skills_folder_is_a_link_to_personal(self):
        other = self.root / "other"
        (other / ".claude").mkdir(parents=True)
        (other / ".claude" / "skills").symlink_to(self.personal)

        p = self.install(other)

        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.personal / "miji").exists())


if __name__ == "__main__":
    unittest.main()
