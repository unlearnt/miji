"""The git safety every project gets on a source: a clone whose own settings name a program, or include another file
of settings, is never used (each key refused before git runs there); its `.git` must be a plain folder (not a
`gitdir:` file, not a link, no `commondir`); the refusal is a plain message, never a traceback. No network and no
transport is involved: the sources are local repositories."""
import os
import subprocess
import sys

from support import SCRIPTS, Sandbox, skill_md, write

sys.path.insert(0, str(SCRIPTS))

PROGRAM_KEYS = ("core.worktree", "core.sshCommand", "core.fsmonitor", "core.hooksPath", "core.gitProxy",
                "core.pager", "core.editor", "core.askPass", "credential.helper", "url.ssh://x/.insteadOf",
                "remote.origin.uploadpack", "remote.origin.receivepack", "remote.origin.proxy", "uploadpack.x",
                "include.path", "includeIf.gitdir:/x.path", "alias.x", "http.proxy", "filter.x.clean",
                "diff.external", "merge.x.driver", "gpg.program", "protocol.allow", "sequence.editor")


class GitSafety(Sandbox):
    def setUp(self):
        super().setUp()
        repo = self.root / "repo"
        write(repo / "skills" / "x" / "SKILL.md", skill_md("x"))
        env = {**self.env, "GIT_CONFIG_GLOBAL": os.devnull}
        for args in (("init", "-q"), ("add", "-A"),
                     ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "x")):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)
        self.ok("source", "add", "--home", self.home, "--url", repo)
        self.clone = next(p for p in (self.home / "local" / "sources").iterdir()
                          if p.is_dir() and not p.name.startswith("."))
        self.config = self.clone / ".git" / "config"

    def git_config(self, *args, path=None):
        subprocess.run(["git", "config", "--file", str(path or self.config), *args], check=True)

    def pull_refused(self, words):
        out = self.fails("source", "pull", "--home", self.home, self.clone.name)
        self.assertIn(words.lower(), out.lower())
        return out

    def test_each_program_naming_key_is_refused_by_name(self):
        for key in PROGRAM_KEYS:
            with self.subTest(key=key):
                self.git_config(key, "x")
                self.pull_refused(key)
                self.git_config("--unset", key)
        self.ok("source", "pull", "--home", self.home, self.clone.name)  # a clean clone pulls

    def test_a_program_in_config_worktree_is_refused(self):
        self.git_config("extensions.worktreeConfig", "true")
        self.git_config("core.repositoryformatversion", "1")
        write(self.clone / ".git" / "config.worktree", "[core]\n\tsshCommand = touch x\n")
        self.pull_refused("core.sshcommand")

    def test_an_included_file_is_refused_whatever_it_holds(self):
        write(self.root / "inc.gitconfig", "[user]\n\tname = nobody\n")
        self.git_config("include.path", str(self.root / "inc.gitconfig"))
        self.pull_refused("include.path")
        self.git_config("--unset", "include.path")
        self.git_config(f"includeIf.gitdir:{self.clone}/.path", str(self.root / "inc.gitconfig"))
        self.pull_refused("includeif")

    def test_a_git_folder_that_is_a_gitdir_file_is_refused(self):
        elsewhere = self.root / "elsewhere.git"
        (self.clone / ".git").rename(elsewhere)
        write(self.clone / ".git", f"gitdir: {elsewhere}\n")
        self.fails("source", "pull", "--home", self.home, self.clone.name)

    def test_a_git_folder_that_is_a_link_or_names_a_common_folder_is_refused(self):
        import source_git as g
        (self.clone / ".git" / "commondir").write_text(str(self.root / "elsewhere.git") + "\n")
        with self.assertRaises(g.GitFailed) as caught:
            g.refuse_programs(self.clone)
        self.assertIn("not a plain folder", str(caught.exception))
        (self.clone / ".git" / "commondir").unlink()
        g.refuse_programs(self.clone)
        moved = self.root / "moved.git"
        (self.clone / ".git").rename(moved)
        (self.clone / ".git").symlink_to(moved, target_is_directory=True)
        with self.assertRaises(g.GitFailed) as caught:
            g.refuse_programs(self.clone)
        self.assertIn("not a plain folder", str(caught.exception))
