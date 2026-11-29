"""`organizer.py stage`: the first copy of a skill for an improvement (or a pending skill's adoption) is the script's
job. It copies the skill from LIVE into the unit's staging folder, all at once, with no link and no cache; it does
nothing when the same copy is already there, refuses when a different one is (never overwriting work), and goes
through the confined checks."""
import json
import os
import stat
import sys

from support import REPO, SCRIPTS, Sandbox, skill_md, write

sys.path.insert(0, str(SCRIPTS))
import confined  # noqa: E402


class Stage(Sandbox):
    def stage(self, *args):
        return self.tool("stage", "--home", self.home, "--live", self.live, *args)

    def linked(self, target):
        write(target / "SKILL.md", skill_md("notes"))
        write(target / "scripts" / "run.py", "print(1)\n").chmod(0o755)
        (self.live / "notes").symlink_to(target, target_is_directory=True)

    def test_a_linked_skill_is_copied_as_plain_files_with_resolve_link_and_applied_without_its_link(self):
        target = self.project / "vendor" / "notes"
        self.linked(target)
        self.assertIn("link", self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes").stderr)
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertEqual(p.returncode, 0, p.stderr)
        staged = self.home / "staging" / "adopt-notes" / "fa-notes"
        self.assertFalse(staged.is_symlink())
        self.assertIn("name: fa-notes", (staged / "SKILL.md").read_text())
        self.assertTrue(os.access(staged / "scripts" / "run.py", os.X_OK))  # file modes kept
        write(staged.parent / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["notes"], "inbox": []}))
        write(staged.parent / "OVERLAP.json", json.dumps({"closest": []}))
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--id", "adopt-notes", "--approved-in-chat",
                      "Yes, adopt notes as fa-notes.")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse(os.path.lexists(self.live / "notes"))  # apply took the live link out
        self.assertTrue((target / "SKILL.md").is_file())  # and left what it led to
        self.assertIn("name: fa-notes", (self.live / "fa-notes" / "SKILL.md").read_text())
        self.assertFalse((self.live / "fa-notes").is_symlink())

    def test_apply_after_the_live_link_was_repointed_to_a_folder_without_a_skill_says_so(self):
        self.linked(self.project / "vendor" / "notes")
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertEqual(p.returncode, 0, p.stderr)
        stage = self.home / "staging" / "adopt-notes"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["notes"], "inbox": []}))
        write(stage / "OVERLAP.json", json.dumps({"closest": []}))
        (self.project / "empty").mkdir()
        (self.live / "notes").unlink()
        (self.live / "notes").symlink_to(self.project / "empty", target_is_directory=True)
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--id", "adopt-notes", "--approved-in-chat",
                      "Yes, adopt notes as fa-notes.")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("notes", p.stderr)
        self.assertFalse((self.live / "fa-notes").exists())

    def test_resolve_link_refuses_a_link_leading_to_one_of_mijis_own_skills(self):
        write(self.live / "miji" / "SKILL.md", skill_md("miji"))
        write(self.live / "miji" / "inner" / "SKILL.md", skill_md("inner"))
        write(self.live / "miji-forge" / "SKILL.md", skill_md("miji-forge"))
        for target in (self.live / "miji", self.live / "miji" / "inner", self.live / "miji-forge"):
            with self.subTest(target=target.name):
                (self.live / "notes").unlink(missing_ok=True)
                (self.live / "notes").symlink_to(target, target_is_directory=True)
                p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("one of miji's own skills", p.stderr)
        self.assertFalse((self.home / "staging" / "adopt-notes" / "fa-notes").exists())

    def test_resolve_link_refuses_a_link_inside_and_a_folder_outside_the_project(self):
        target = self.project / "vendor" / "notes"
        self.linked(target)
        (target / "more").symlink_to(self.root)
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("holds a link", p.stderr)
        (self.live / "notes").unlink()
        self.linked(self.root / "shared" / "notes")
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("transfer", p.stderr)  # transferred from that place as a source
        self.assertFalse((self.home / "staging" / "adopt-notes" / "fa-notes").exists())

    def test_a_skill_is_copied_into_the_units_staging_folder(self):
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        write(self.live / "fa-notes" / "references" / "r.md", "detail\n")
        write(self.live / "fa-notes" / "__pycache__" / "x.pyc", "cache")
        p = self.stage("--id", "improve-notes", "--skill", "fa-notes")
        self.assertEqual(p.returncode, 0, p.stderr)
        staged = self.home / "staging" / "improve-notes" / "fa-notes"
        self.assertEqual((staged / "references" / "r.md").read_text(), "detail\n")
        self.assertFalse((staged / "__pycache__").exists())
        self.assertEqual(sorted(p.name for p in staged.parent.iterdir()), ["fa-notes"])  # nothing half-made beside it

    def test_the_same_copy_again_changes_nothing_and_a_different_one_is_refused(self):
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        self.assertEqual(self.stage("--id", "u", "--skill", "fa-notes").returncode, 0)
        self.assertEqual(self.stage("--id", "u", "--skill", "fa-notes").returncode, 0)
        staged = self.home / "staging" / "u" / "fa-notes" / "SKILL.md"
        staged.write_text(skill_md("fa-notes", "Work in progress.\n"))
        p = self.stage("--id", "u", "--skill", "fa-notes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("already", p.stderr)
        self.assertIn("Work in progress.", staged.read_text())

    def test_a_pending_skill_is_staged_under_its_adopted_name(self):
        write(self.live / "notes" / "SKILL.md", skill_md("notes"))
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("name: fa-notes", (self.home / "staging" / "adopt-notes" / "fa-notes" / "SKILL.md").read_text())
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes")
        self.assertEqual(p.returncode, 0, p.stderr)  # the same copy again
        self.assertEqual(sorted(x.name for x in (self.home / "staging" / "adopt-notes").iterdir()), ["fa-notes"])
        import verify_kept
        self.assertEqual(json.loads(verify_kept.staged_from_file(self.home, "adopt-notes").read_text()),
                         {"fa-notes": "notes"})  # matched by a later unit about either name

    def test_an_inbox_item_is_staged_from_the_inbox(self):
        write(self.home / "inbox" / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        p = self.stage("--id", "adopt-notes", "--skill", "fa-notes", "--inbox")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.home / "staging" / "adopt-notes" / "fa-notes" / "SKILL.md").is_file())
        self.assertTrue((self.home / "inbox" / "fa-notes" / "SKILL.md").is_file())  # the inbox item stays

    def test_a_linked_staging_folder_or_one_on_the_way_is_refused(self):
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        outside = self.root / "outside"
        outside.mkdir()
        for linked in (self.home / "staging" / "u", self.home / "staging"):
            with self.subTest(linked=linked.name):
                linked.parent.mkdir(parents=True, exist_ok=True)
                if linked.is_dir() and not linked.is_symlink():
                    __import__("shutil").rmtree(linked)
                linked.symlink_to(outside)
                p = self.stage("--id", "u", "--skill", "fa-notes")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("link", p.stderr)
                self.assertEqual(list(outside.iterdir()), [])
                linked.unlink()

    def test_what_is_refused(self):
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        write(self.root / "outside" / "x" / "SKILL.md", skill_md("x"))
        (self.live / "fa-linked").symlink_to(self.root / "outside" / "x")
        write(self.live / "fa-inner" / "SKILL.md", skill_md("fa-inner"))
        (self.live / "fa-inner" / "peek").symlink_to(self.root / "outside")
        for args, words in ((("--skill", "missing"), "no skill"), (("--skill", "../outside"), "plain"),
                            (("--skill", "fa-linked"), "link"), (("--skill", "fa-inner"), "link"),
                            (("--skill", "miji"), "miji"), (("--skill", "fa-notes", "--as", "Bad Name"), "name"),
                            (("--skill", "fa-notes", "--id", "../x"), "")):
            with self.subTest(args=args):
                p = self.stage(*(("--id", "u") if "--id" not in args else ()), *args)
                self.assertNotEqual(p.returncode, 0, p.stdout)
                self.assertIn(words, p.stderr)
        self.assertFalse((self.home / "staging" / "u").exists() and any((self.home / "staging" / "u").iterdir()))

    def test_resolve_link_in_a_confined_run_refuses_a_folder_of_the_project_outside_the_runs_roots(self):
        # Only the confinement check refuses this: the folder is inside the project, plain, and no skill of miji's.
        self.install_miji(self.live)
        self.linked(self.project / "vendor" / "notes")
        launcher = write(self.root / "browser", "#!/bin/sh\n")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
        confined.write(self.live, [self.live.parent], [REPO], launcher, scratch=self.root)
        mine = self.live / "miji" / "scripts" / "organizer.py"
        p = self.run_script(mine, "stage", "--home", self.home, "--live", self.live, "--id", "adopt-notes",
                            "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("outside the folders this confined run may touch", p.stderr)

    def test_resolve_link_to_the_project_or_a_folder_holding_the_link_is_refused(self):
        write(self.project / "SKILL.md", skill_md("notes"))
        for target in (self.project, self.project / ".claude"):
            with self.subTest(target=target.name):
                (self.live / "notes").unlink(missing_ok=True)
                (self.live / "notes").symlink_to(target, target_is_directory=True)
                p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("holds a link", p.stderr)  # it holds the link itself

    def test_a_special_file_in_a_skill_is_refused_with_a_message(self):
        target = self.project / "vendor" / "notes"
        self.linked(target)
        os.mkfifo(target / "pipe")
        p = self.stage("--id", "adopt-notes", "--skill", "notes", "--as", "fa-notes", "--resolve-link")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("not a plain file", p.stderr)
        write(self.live / "fa-plain" / "SKILL.md", skill_md("fa-plain"))
        os.mkfifo(self.live / "fa-plain" / "pipe")
        p = self.stage("--id", "improve-plain", "--skill", "fa-plain")
        self.assertIn("not a plain file", p.stderr)
        self.assertFalse((self.home / "staging" / "adopt-notes" / "fa-notes").exists())

    def test_in_a_confined_run_a_home_outside_is_refused(self):
        self.install_miji(self.live)
        write(self.live / "fa-notes" / "SKILL.md", skill_md("fa-notes"))
        launcher = write(self.root / "browser", "#!/bin/sh\n")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
        confined.write(self.live, [self.project], [REPO], launcher)
        mine = self.live / "miji" / "scripts" / "organizer.py"
        p = self.run_script(mine, "stage", "--home", self.home, "--live", self.live, "--id", "u", "--skill", "fa-notes")
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_script(mine, "stage", "--home", self.root / "elsewhere" / ".claude" / "miji",
                            "--live", self.root / "elsewhere" / ".claude" / "skills", "--id", "u", "--skill", "fa-notes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("confined", p.stderr)
        self.assertFalse(os.path.exists(self.root / "elsewhere"))


if __name__ == "__main__":
    import unittest
    unittest.main()
