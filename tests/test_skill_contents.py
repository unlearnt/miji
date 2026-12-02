"""No silent loss of what a skill folder holds. `.DS_Store` and `__pycache__` are junk: never copied, never checked.
A skill holding `node_modules` or a `.git` is not adopted, merged from or transformed as it is: `stage`, `family stage`
and `apply` refuse, naming the path (a skill that is its own repository may be copied with --resolve-link, as the
reference says, and its repository is kept in the entry). An archive keeps everything but the junk in its entry, the
git-ignore check walks exactly those files, and a restore puts them back."""
import json
import subprocess

from support import Sandbox, skill_md, write


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("other")
        self.add_skill("zzz")

    def stage_as(self, skill, *extra):
        return self.tool("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                         "--as", f"fa-{skill}", *extra)


class Refusals(Base):
    def test_stage_refuses_node_modules_and_a_nested_git_naming_the_path(self):
        self.add_skill("npm")
        write(self.live / "npm" / "node_modules" / "x" / "index.js", "x\n")
        self.add_skill("nested")
        write(self.live / "nested" / "vendor" / ".git" / "HEAD", "ref\n")
        for skill, path in (("npm", "npm/node_modules"), ("nested", "nested/vendor/.git")):
            with self.subTest(skill=skill):
                p = self.stage_as(skill)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn(path, p.stderr)
                self.assertIn("Remove it", p.stderr)

    def test_a_skill_that_is_its_own_repository_needs_resolve_link(self):
        self.add_skill("repo")
        write(self.live / "repo" / ".git" / "HEAD", "ref\n")
        p = self.stage_as("repo")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("--resolve-link", p.stderr)
        p = self.stage_as("repo", "--resolve-link")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.home / "staging" / "adopt-repo" / "fa-repo" / ".git").exists())

    def test_family_stage_refuses_a_member_with_node_modules(self):
        self.add_skill("aaa", body="Run /bbb first.\n")
        self.add_skill("bbb", body="Run /aaa first.\n")
        write(self.live / "bbb" / "node_modules" / "x.js", "x\n")
        out = self.fails("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                         "--skill", "aaa", "--skill", "bbb")
        self.assertIn("bbb/node_modules", out)

    def test_apply_refuses_an_adoption_whose_source_holds_node_modules(self):
        self.add_skill("npm")
        self.stage("adopt-npm", "fa-npm", body="Do the thing.\n", remove=["npm"])
        write(self.live / "npm" / "node_modules" / "x.js", "x\n")
        p = self.apply("adopt-npm", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("npm/node_modules", p.stderr)


class ArchiveKeepsAll(Base):
    def test_an_archive_keeps_node_modules_and_git_and_a_restore_puts_them_back(self):
        self.add_skill("fa-tool")
        self.stage("adopt-tool", "fa-tool", body="Do the thing.\n", remove=["fa-tool"])
        self.assertEqual(self.apply("adopt-tool", "--approved-in-chat", "yes").returncode, 0)
        write(self.live / "fa-tool" / "node_modules" / "dep" / "index.js", "module.exports = 1;\n")
        write(self.live / "fa-tool" / "scripts" / ".git", "gitdir: elsewhere\n")
        write(self.live / "fa-tool" / ".DS_Store", "junk\n")
        self.stage("arch", remove=["fa-tool"])
        p = self.apply_reviewed("arch")
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = self.home / "history" / json.loads(p.stdout)["entry"]
        kept = entry / "before" / "skills" / "fa-tool"
        self.assertTrue((kept / "node_modules" / "dep" / "index.js").is_file())
        self.assertTrue((kept / "scripts" / ".git").is_file())
        self.assertFalse((kept / ".DS_Store").exists())
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", entry.name, "--skill", "fa-tool",
                "--id", "restore-tool")
        p = self.apply("restore-tool", "--approved-in-chat", "yes, bring it back")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue((self.live / "fa-tool" / "node_modules" / "dep" / "index.js").is_file())
        self.assertTrue((self.live / "fa-tool" / "scripts" / ".git").is_file())

    def test_the_git_ignore_check_walks_what_the_entry_copies(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", "node_modules/\n")
        self.add_skill("npm")
        write(self.live / "npm" / "node_modules" / "x.js", "x\n")
        self.stage("arch", remove=["npm"])
        self.review("arch", *self.unit_doc("arch"))
        notice = json.loads((self.home / "reviews" / "arch" / "r1.json").read_text())["ignored_notice"]
        self.assertEqual(notice, [".claude/skills/npm/node_modules/x.js"])


class Unheld(Base):
    def test_family_stage_names_its_own_refusal(self):
        self.add_skill("aaa", body="Run /bbb first.\n")
        self.add_skill("bbb", body="Run /aaa first.\n")
        write(self.live / "bbb" / "sub" / ".git", "gitdir: x\n")
        out = self.fails("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                         "--skill", "aaa", "--skill", "bbb")
        self.assertIn("bbb/sub/.git", out)
        self.assertIn("out of the family", out)

    def test_apply_refuses_an_inbox_item_holding_node_modules(self):
        write(self.home / "inbox" / "npm" / "SKILL.md", skill_md("npm"))
        write(self.home / "inbox" / "npm.origin.json", json.dumps({"origin": "local", "is_local": True, "source": "x"}))
        self.stage("adopt-npm", "fa-npm", body="Do the thing.\n", inbox=["npm"])
        write(self.home / "inbox" / "npm" / "node_modules" / "x.js", "x\n")
        p = self.apply("adopt-npm", "--approved-in-chat", "yes")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("npm/node_modules", p.stderr)

    def test_entry_files_leaves_out_only_the_junk(self):
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import organizer as o
        folder = self.live / "kit"
        for rel in ("SKILL.md", ".DS_Store", "__pycache__/x.pyc", "node_modules/y.js", ".git/HEAD", "a/.DS_Store"):
            write(folder / rel, "x\n")
        self.assertEqual(sorted(p.relative_to(folder).as_posix() for p in o.entry_files(folder)),
                         [".git/HEAD", "SKILL.md", "node_modules/y.js"])


class NestedRepository(Base):
    def test_an_archive_keeping_a_nested_repository_says_git_will_not_commit_it(self):
        self.add_skill("kit")
        write(self.live / "kit" / "vendor" / ".git" / "HEAD", "ref\n")
        self.stage("arch", remove=["kit"])
        self.review("arch", *self.unit_doc("arch"))
        line = ("a repository is kept inside .claude/skills/kit/vendor: git will not commit what is inside it, so a "
                "restore of it works only on this machine.")
        html = (self.home / "reviews" / "arch" / "r1.html").read_text()
        self.assertIn(line, html)
        self.feedback("arch")
        p = self.apply("arch", "--review", "arch")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(line, json.loads(p.stdout)["not_committed"])
        self.assertIn(line, self.record(self.only_entry())["not_committed"])
