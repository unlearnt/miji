"""scan: in_manual from the manifest (4), corrupt manifest (20), link_kind (23), the ~/.claude guard (10)."""
import json
import subprocess
import unittest

from support import INSTALL, Sandbox, in_layouts, write


@in_layouts(".opencode")
class InManual(Sandbox):
    def test_hand_dropped_prefixed_skill_is_pending(self):
        self.add_skill("fa-rogue")

        self.assertFalse(self.scan()[("live", "fa-rogue")]["in_manual"])

    def test_inbox_item_is_never_in_manual(self):
        self.add_skill("fa-foo", root=self.home / "inbox")

        self.assertFalse(self.scan()[("inbox", "fa-foo")]["in_manual"])

    def test_mijis_own_skills_are_its_tools_not_the_manual(self):
        self.add_skill("miji")

        found = self.scan()[("live", "miji")]

        self.assertEqual((found["own"], found["in_manual"]), (True, False))

    def test_applied_skill_is_in_manual_and_record_keeps_it(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", body="Do the thing.\n", remove=["foo"])
        p = self.apply("adopt-foo", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

        self.assertTrue(self.scan("--record")[("live", "fa-foo")]["in_manual"])
        self.assertTrue(self.scan()[("live", "fa-foo")]["in_manual"])

    def test_record_alone_does_not_adopt(self):
        self.add_skill("fa-rogue")

        self.scan("--record")

        self.assertFalse(self.scan()[("live", "fa-rogue")]["in_manual"])


class Manifest(Sandbox):
    def test_corrupt_manifest_is_rebuilt(self):
        self.scan()
        write(self.home / "local" / "manifest.json", "{not json")

        self.scan()

        self.assertEqual(json.loads((self.home / "local" / "manifest.json").read_text())["format"], 1)


@in_layouts(".opencode")
class LinkKind(Sandbox):
    def test_reports_symlink_git_repo_and_submodule(self):
        self.add_skill("plain")
        self.add_skill("target", root=self.project / ".agents" / "skills")
        (self.live / "linked").symlink_to(self.project / ".agents" / "skills" / "target")
        self.add_skill("repo")
        subprocess.run(["git", "init", "-q", str(self.live / "repo")], check=True)
        self.add_skill("sub")
        write(self.live / "sub" / ".git", "gitdir: ../../.git/modules/sub\n")

        found = self.scan()

        kinds = {k: found[("live", k)]["link_kind"] for k in ("plain", "linked", "repo", "sub")}
        self.assertEqual(kinds, {"plain": None, "linked": "symlink", "repo": "git-repo", "sub": "submodule"})
        self.assertFalse(found[("live", "sub")]["editable"])


class CaseInsensitiveGuard(Sandbox):
    """On a case-insensitive volume ~/.CLAUDE is ~/.claude; the guard must compare identity, not text."""

    def setUp(self):
        super().setUp()
        if not (self.fake_home / ".CLAUDE").exists():
            self.skipTest("this volume is case-sensitive")

    def test_stamp_refuses_a_case_variant_of_personal(self):
        md = self.add_skill("foo", root=self.personal)
        before = md.read_bytes()

        self.fails("stamp", "--live", self.fake_home / ".CLAUDE" / "skills")

        self.assertEqual(md.read_bytes(), before)

    def test_install_refuses_a_link_to_a_case_variant(self):
        other = self.root / "other"
        other.mkdir()
        (other / ".claude").symlink_to(self.fake_home / ".CLAUDE")

        p = subprocess.run(["sh", str(INSTALL), str(other)], env=self.env, capture_output=True, text=True)

        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((self.personal / "miji").exists())

    def test_install_refuses_a_project_inside_a_case_variant(self):
        project = self.fake_home / ".CLAUDE" / "projx"
        project.mkdir()

        p = subprocess.run(["sh", str(INSTALL), str(project)], env=self.env, capture_output=True, text=True)

        self.assertNotEqual(p.returncode, 0)
        self.assertFalse((project / ".claude").exists())


class PersonalGuard(Sandbox):
    def test_scan_record_refuses_home_under_personal(self):
        self.fails("scan", "--home", self.fake_home / ".claude" / "miji", "--live", self.live, "--record")
        self.assertFalse((self.fake_home / ".claude" / "miji").exists())


if __name__ == "__main__":
    unittest.main()
