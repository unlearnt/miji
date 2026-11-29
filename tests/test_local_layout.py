"""What miji records about one person's use is never committed: the usage log and the manifest live in
MIJIDIR/local/, and reviews/ and staging/ each carry their own .gitignore, written by the tool."""
import json
import subprocess

from support import Sandbox, in_layouts, write


def git(project, *args, env=None):
    return subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, env=env, check=True)


@in_layouts(".opencode")
class LocalFolder(Sandbox):
    def test_the_usage_log_is_written_in_the_local_folder(self):
        script = self.install_miji()
        self.agree_to_logging()
        self.run_script(script, "foo")
        self.assertIn('"foo"', (self.home / "local" / "usage.jsonl").read_text())
        self.assertEqual((self.home / "local" / ".gitignore").read_text(), "*\n")
        self.assertFalse((self.home / "usage.jsonl").exists())

    def test_the_manifest_is_kept_in_the_local_folder(self):
        self.add_skill("foo")
        self.scan("--record")
        self.assertEqual(json.loads((self.home / "local" / "manifest.json").read_text())["format"], 1)
        self.assertFalse((self.home / "manifest.json").exists())

    def test_files_at_the_old_paths_are_named_once_and_ignored(self):
        self.add_skill("foo")
        self.scan("--record")
        write(self.home / "usage.jsonl", json.dumps({"ts": "2026-01-01T00:00:00+00:00", "skill": "foo"}) + "\n")
        write(self.home / "manifest.json", "{}")
        out = self.ok("scan", "--home", self.home, "--live", self.live)
        self.assertEqual(sorted(out["old_files"]["paths"]), ["manifest.json", "usage.jsonl"])
        self.assertEqual(len(out["old_files"]["note"].split("\n")), 1)
        self.assertIn("git", out["old_files"]["note"])
        self.assertIn("rm ", out["old_files"]["note"])
        self.assertNotIn("old_files", self.ok("scan", "--home", self.home, "--live", self.live))
        usage = self.ok("usage", "--home", self.home, "--live", self.live)
        self.assertEqual(usage["calls_logged"], 0)
        (self.home / "usage.jsonl").unlink()
        (self.home / "manifest.json").unlink()
        self.assertNotIn("old_files", self.ok("scan", "--home", self.home, "--live", self.live))

    def test_the_manifest_is_never_read_from_the_old_path(self):
        self.add_skill("foo")
        self.scan("--record")
        (self.home / "local" / "manifest.json").unlink()
        write(self.home / "manifest.json", json.dumps({"format": 1, "entries": [], "adopted": {},
                                                       "seen": {"foo": "0000"}}))
        self.assertEqual(self.scan()[("live", "foo")]["status"], "new")

    def test_scan_sets_up_every_self_ignoring_folder_and_repairs_their_gitignore(self):
        self.scan()
        for folder in ("local", "reviews", "staging"):
            self.assertEqual((self.home / folder / ".gitignore").read_text(), "*\n", folder)
            (self.home / folder / ".gitignore").write_text("!keep\n")
        (self.home / "local" / ".gitignore").unlink()
        self.scan()
        for folder in ("local", "reviews", "staging"):
            self.assertEqual((self.home / folder / ".gitignore").read_text(), "*\n", folder)

    def test_reviews_and_staging_ignore_themselves(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        self.scan()
        self.review("adopt-foo-diff", "--doc", "Unit", self.home / "staging" / "adopt-foo" / "UNIT.json")
        for folder in ("reviews", "staging"):
            self.assertEqual((self.home / folder / ".gitignore").read_text(), "*\n", folder)


@in_layouts(".opencode")
class NothingPersonalIsCommitted(Sandbox):
    def test_git_status_shows_nothing_from_local_reviews_or_staging(self):
        env = {**self.env, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@e"}
        git(self.project, "init", "-q", env=env)
        logger = self.install_miji()
        self.add_skill("foo")
        self.add_skill("bar")
        self.scan()
        self.ok("logging", "--home", self.home, "--live", self.live, "--answer", "yes",
                "--question", "Turn usage logging on?", "--approved-in-chat", "yes")
        self.run_script(logger, "foo")
        self.run_script(logger, "--note", "The step order was unclear.", "foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"], body="Do the thing.\n")
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.stage("adopt-bar", "fa-bar", remove=["bar"])
        self.review("adopt-bar-diff", "--doc", "Unit", self.home / "staging" / "adopt-bar" / "UNIT.json")
        self.scan("--record")
        self.ok("usage", "--home", self.home, "--live", self.live)
        self.ok("observations", "--home", self.home)

        status = git(self.project, "status", "--porcelain", "--untracked-files=all", env=env).stdout

        dot = self.DOTDIR
        personal = [x for x in status.splitlines()
                    if any(f"{dot}/miji/{f}/" in x for f in ("local", "reviews", "staging"))]
        self.assertEqual(personal, [])
        self.assertIn(f"{dot}/miji/history/", status)
        self.assertIn(f"{dot}/miji/FORMAT", status)

    def test_a_hand_made_staging_folder_is_ignored_after_the_first_scan(self):
        git(self.project, "init", "-q")
        self.scan()
        write(self.home / "staging" / "adopt-x" / "SPEC.md", "spec\n")
        status = git(self.project, "status", "--porcelain", "--untracked-files=all").stdout
        self.assertNotIn("staging", status)

    def test_files_already_tracked_in_a_self_ignoring_folder_are_named_once(self):
        env = {**self.env, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@e", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@e"}
        git(self.project, "init", "-q", env=env)
        write(self.home / "reviews" / "old" / "r1.html", "x\n")
        git(self.project, "add", "-A", env=env)
        git(self.project, "commit", "-qm", "x", env=env)
        out = self.ok("scan", "--home", self.home, "--live", self.live)
        self.assertEqual(out["tracked_personal"]["paths"], [f"{self.DOTDIR}/miji/reviews/old/r1.html"])
        self.assertIn("git rm --cached", out["tracked_personal"]["note"])
        self.assertNotIn("tracked_personal", self.ok("scan", "--home", self.home, "--live", self.live))
