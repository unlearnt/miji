"""Small guards: the verifier's whitespace-blind digest is blind only in Markdown; a second target through an aliased
folder is still the first target's folder; install.sh refuses a skills folder that is a link; a skills folder
linked to a folder that is not a dot folder gets advice that works."""
import os
import subprocess
import sys

from support import INSTALL, SCRIPTS, Sandbox, skill_md, write
from test_targets import TargetFlow

sys.path.insert(0, str(SCRIPTS))


class Digest(Sandbox):
    def test_only_markdown_is_read_by_its_words(self):
        import verify_runs as vr
        skill = self.live / "fa-x"
        write(skill / "SKILL.md", skill_md("fa-x"))
        write(skill / "scripts" / "run.py", "if x:\n    y()\n")
        first = vr.staged_digest(skill)
        write(skill / "SKILL.md", skill_md("fa-x") + "\n\n  \n")
        self.assertEqual(vr.staged_digest(skill), first)
        write(skill / "scripts" / "run.py", "if x:\n  y()\n")  # indentation is meaning in a script
        self.assertNotEqual(vr.staged_digest(skill), first)


class Alias(TargetFlow):
    def test_a_second_target_through_an_aliased_folder_is_refused(self):
        (self.project / "tools").mkdir()
        (self.project / "alias").symlink_to("tools")
        self.target("add", "mine", "--folder", "tools/skills")
        out = self.target_fails("add", "theirs", "--folder", "alias/skills")
        self.assertIn("mine", out)


class OtherUsersHomes(Sandbox):
    """`~user` in a path or an address is refused with a message before anything expands it, confined or not; never
    a traceback (`~root/x` expanded and then could not be read; an unknown user could not be expanded at all)."""

    def test_every_path_or_address_argument_refuses_another_users_home(self):
        self.home.mkdir(parents=True, exist_ok=True)
        common = ("--home", self.home, "--live", self.live)
        for user in ("~root", "~nosuch-user-miji"):
            for args in (("source", "add", "--home", self.home, "--url", f"{user}/x"),
                         ("transfer", "--home", self.home, "--source", f"{user}/x", "--origin", "local"),
                         ("discover", "--root", f"{user}/x"),
                         ("shape", "--skill", f"{user}/x"),
                         ("scan", "--home", f"{user}/miji", "--live", self.live),
                         ("scan", "--home", self.home, "--live", f"{user}/skills"),
                         ("target", "add", "codex", "--folder", f"{user}/skills", *common),
                         ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", "a", "b", "c",
                          "--doc", "d", f"{user}/x")):
                with self.subTest(args=args[:2], user=user):
                    self.assertIn("another user's home folder", self.fails(*args))


class BadAddresses(Sandbox):
    def test_an_unreadable_or_empty_address_gets_a_message_not_a_traceback(self):
        import stat
        self.home.mkdir(parents=True, exist_ok=True)
        locked = self.root / "locked"
        (locked / "x").mkdir(parents=True)
        locked.chmod(0)
        self.addCleanup(locked.chmod, stat.S_IRWXU)
        for url in (str(locked / "x"), "", "   "):
            with self.subTest(url=url):
                self.assertIn("not an address miji fetches from", self.fails("source", "add", "--home", self.home,
                                                                              "--url", url))
        closed = self.root / "closed"
        (closed / "deeper").mkdir(parents=True)
        for folder in (closed, closed / "deeper"):
            with self.subTest(unreadable=folder.name):
                folder.chmod(0)
                p = self.tool("discover", "--root", closed)
                folder.chmod(stat.S_IRWXU)
                self.assertNotEqual(p.returncode, 0)  # never an empty list, as if nothing were there
                self.assertNotIn("Traceback", p.stderr)
                self.assertIn("cannot be read", p.stdout + p.stderr)
        skill = locked / "x" / "s"
        for args in (("transfer", "--home", self.home, "--source", skill, "--origin", "local"),
                     ("discover", "--root", locked / "x"), ("shape", "--skill", skill),
                     ("scan", "--home", self.home, "--live", locked / "x"),
                     ("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", "a", "b", "c",
                      "--doc", "d", skill / "SKILL.md", "--no-open")):
            with self.subTest(args=args[:1]):
                self.assertIn("permission denied", self.fails(*args))


class Install(Sandbox):
    def test_a_skills_folder_that_is_a_link_is_refused(self):
        project = self.root / "p2"
        (project / ".claude").mkdir(parents=True)
        (self.root / "elsewhere").mkdir()
        (project / ".claude" / "skills").symlink_to(self.root / "elsewhere")
        p = subprocess.run(["sh", str(INSTALL), str(project)], capture_output=True, text=True, env=self.env)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("link", p.stderr)
        self.assertEqual(list((self.root / "elsewhere").iterdir()), [])


class NonDotLink(Sandbox):
    def test_the_advice_for_a_skills_folder_linked_to_a_plain_folder_works(self):
        shared = self.project / "shared"
        write(shared / "foo" / "SKILL.md", skill_md("foo"))
        self.live.rmdir()
        self.live.symlink_to("../shared")
        out = self.fails("scan", "--home", self.home, "--live", self.live)
        self.assertNotIn(f"--live {shared}", out)
        self.assertIn("not a skills folder miji manages", out)
