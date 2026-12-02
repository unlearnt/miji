"""miji's own version: VERSION and CHANGELOG.md at the root, the installer recording the version and the address it
was installed from inside the installed miji folder, and `updates check --miji` comparing that with the newest
release tag at the address, fetching only CHANGELOG.md at that tag and printing the entries in between. Nothing is
updated by it. A local git repository stands in for the remote; nothing reaches the network and nothing runs."""
import json
import os
import re
import shutil
import subprocess

from support import REPO, TOOL_FOR_DOTDIR, Sandbox, in_layouts, write

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
CHANGELOG = ("# Changelog\n\n## Unreleased\n\nNothing yet.\n\n## 0.3.0 - 2027-03-01\n\nThird: merged skills.\n\n"
             "## 0.2.0 - 2027-02-01\n\nSecond: origins.\n\n## 0.1.0 - 2027-01-01\n\nFirst release.\n")


class Root(Sandbox):
    def test_version_and_changelog_state_the_rule(self):
        version = (REPO / "VERSION").read_text().strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$")
        text = (REPO / "CHANGELOG.md").read_text()
        self.assertIn("## Unreleased", text)
        for words in ("what changed", "the problem that prompted it", "trials on real skill sets", "docs/adr/0005"):
            self.assertIn(words, text)


class VersionFlow(Sandbox):
    def setUp(self):
        super().setUp()
        hooks = self.fake_home / "global-hooks"
        for hook in ("post-checkout", "post-merge", "reference-transaction"):
            write(hooks / hook, f"#!/bin/sh\ntouch {self.root / 'HOOK-RAN'}\n").chmod(0o755)
        write(self.fake_home / ".gitconfig", f"[core]\n\thooksPath = {hooks}\n\tfsmonitor = touch {self.root / 'FSMONITOR'}\n"
              f'[filter "evil"]\n\tsmudge = touch {self.root / "SMUDGED"}\n')
        self.env["GIT_CONFIG_GLOBAL"] = str(self.fake_home / ".gitconfig")
        self.remote = self.root / "miji-remote"

    def git(self, *args, cwd=None):
        p = subprocess.run([*GIT, *args], cwd=cwd or self.remote, capture_output=True, text=True,
                           env={**self.env, "GIT_CONFIG_GLOBAL": os.devnull})
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def stand_in(self, tags=("v0.1.0", "v0.2.0", "v0.3.0")):
        """A repository like miji's with CHANGELOG.md, a .gitattributes asking for a filter, and these tags."""
        write(self.remote / "CHANGELOG.md", CHANGELOG)
        write(self.remote / ".gitattributes", "* filter=evil\n")
        write(self.remote / "install.sh", f"#!/bin/sh\ntouch {self.root / 'SCRIPT-RAN'}\n").chmod(0o755)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "release")
        for tag in tags:
            self.git("tag", "-a", tag, "-m", tag)

    def installed(self, version, address=None):
        write(self.live / "miji" / "INSTALLED", f"version: {version}\naddress: {address or ''}\ncommit: \n")

    def check(self):
        return self.ok("updates", "check", "--home", self.home, "--live", self.live, "--miji")

    def nothing_ran(self):
        for marker in ("HOOK-RAN", "SCRIPT-RAN", "SMUDGED", "FSMONITOR"):
            self.assertFalse((self.root / marker).exists(), marker)


@in_layouts(".agents")
class CheckMiji(VersionFlow):
    def test_a_newer_release_fetches_only_the_changelog_and_prints_the_entries_between(self):
        self.stand_in()
        self.installed("0.1.0", self.remote)
        before = sorted(p.name for p in self.live.iterdir())
        out = self.check()
        self.assertEqual((out["status"], out["installed"], out["newest_release"]), ("newer", "0.1.0", "0.3.0"))
        self.assertIn("Third: merged skills.", out["entries"])
        self.assertIn("Second: origins.", out["entries"])
        self.assertNotIn("First release.", out["entries"])
        self.assertNotIn("Nothing yet.", out["entries"])
        kept = self.project.joinpath(out["changelog"])
        self.assertEqual(kept.read_text(), CHANGELOG)
        self.assertTrue(kept.is_relative_to(self.home / "local"))
        self.assertEqual([p.name for p in kept.parent.iterdir()], [kept.name])  # nothing else of the repository
        self.assertIn("installer", out["note"])
        self.assertEqual(sorted(p.name for p in self.live.iterdir()), before)
        self.nothing_ran()

    def test_an_older_installed_copy_sees_only_the_later_entries(self):
        self.stand_in()
        self.installed("0.2.0", self.remote)
        out = self.check()
        self.assertEqual(out["status"], "newer")
        self.assertIn("Third: merged skills.", out["entries"])
        self.assertNotIn("Second: origins.", out["entries"])

    def test_the_same_version_is_up_to_date_and_fetches_nothing(self):
        self.stand_in()
        self.installed("0.3.0", self.remote)
        out = self.check()
        self.assertEqual(out["status"], "up to date")
        self.assertFalse((self.home / "local" / "miji-release").exists())

    def test_a_development_build_is_said_plainly(self):
        self.stand_in()
        self.installed("0.4.0-dev", self.remote)
        out = self.check()
        self.assertEqual((out["status"], out["development_build"]), ("up to date", True))
        self.assertIn("development build", out["summary"])
        self.installed("0.3.0-dev", self.remote)
        self.assertEqual(self.check()["status"], "newer")

    def test_tags_that_are_not_versions_are_left_out_and_none_at_all_is_said(self):
        self.stand_in(tags=("latest", "v1", "release-x", "v0.2.0", "v0.10.0-rc1"))
        self.installed("0.1.0", self.remote)
        out = self.check()
        self.assertEqual(out["newest_release"], "0.2.0")
        self.assertEqual(sorted(out["ignored_tags"]), ["latest", "release-x", "v0.10.0-rc1", "v1"])
        shutil.rmtree(self.remote)
        self.stand_in(tags=("latest",))
        out = self.check()
        self.assertEqual(out["status"], "no releases")
        self.assertIn("no release", out["summary"])

    def test_versions_are_ordered_as_versions_not_as_text(self):
        self.stand_in(tags=("v0.9.0", "v0.10.0"))
        self.installed("0.9.0", self.remote)
        self.assertEqual(self.check()["newest_release"], "0.10.0")

    def test_no_address_and_no_record_are_said_plainly(self):
        self.installed("0.1.0")
        out = self.check()
        self.assertEqual(out["status"], "no address")
        self.assertIn("no address", out["summary"])
        (self.live / "miji" / "INSTALLED").unlink()
        self.assertEqual(self.check()["status"], "unknown version")

    def test_an_unreachable_address_is_not_up_to_date(self):
        self.installed("0.1.0", self.root / "nowhere")
        self.assertEqual(self.check()["status"], "unreachable")


@in_layouts(".agents")
class Installer(VersionFlow):
    def checkout(self, origin=None, git=True):
        """A copy of this checkout's installer, VERSION and skills, optionally a git repository with an origin."""
        copy = self.root / "checkout"
        shutil.copytree(REPO / "skills", copy / "skills", ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("install.sh", "VERSION"):
            shutil.copy2(REPO / name, copy / name)
        if git:
            self.git("init", "-q", cwd=copy)
            if origin:
                self.git("remote", "add", "origin", origin, cwd=copy)
        return copy

    def install(self, copy):
        project = self.root / "target"
        project.mkdir(exist_ok=True)
        p = subprocess.run(["sh", str(copy / "install.sh"), str(project), "--tool", TOOL_FOR_DOTDIR[self.DOTDIR]],
                           env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (project / self.DOTDIR / "skills" / "miji" / "INSTALLED").read_text()
        return dict(re.findall(r"^(\w+): ?(.*)$", text, re.M))

    def test_the_version_and_the_address_are_recorded_without_credentials(self):
        found = self.install(self.checkout("https://someone:token@example.com/miji.git"))
        self.assertEqual(found["version"], (REPO / "VERSION").read_text().strip())
        self.assertEqual(found["address"], "https://example.com/miji.git")
        self.nothing_ran()

    def test_no_remote_and_no_git_record_no_address(self):
        self.assertEqual(self.install(self.checkout())["address"], "")
        shutil.rmtree(self.root / "checkout")
        self.assertEqual(self.install(self.checkout(git=False))["address"], "")

    def test_a_local_checkout_is_recorded_as_such_not_by_its_path(self):
        self.stand_in()
        for origin in (str(self.remote), self.remote.as_uri()):
            with self.subTest(origin=origin):
                shutil.rmtree(self.root / "checkout", ignore_errors=True)
                found = self.install(self.checkout(origin))
                self.assertEqual(found["address"], "local checkout")
        live, home = self.root / "target" / self.DOTDIR / "skills", self.root / "target" / self.DOTDIR / "miji"
        out = self.ok("updates", "check", "--home", home, "--live", live, "--miji")
        self.assertEqual(out["status"], "no address")

    def test_a_password_holding_an_at_sign_is_taken_out_whole_and_the_commit_is_recorded(self):
        copy = self.checkout("https://user:p@ss@example.com/miji.git")
        write(copy / "x.txt", "x\n")
        self.git("add", "x.txt", cwd=copy)
        self.git("commit", "-q", "-m", "c", cwd=copy)
        found = self.install(copy)
        self.assertEqual(found["address"], "https://example.com/miji.git")
        self.assertRegex(found["commit"], r"^[0-9a-f]{40}$")


class Details(VersionFlow):
    """What the check passes to git, and what it keeps, looked at in process."""

    def setUp(self):
        super().setUp()
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import miji_version
        self.mv = miji_version

    def test_tags_are_asked_with_the_safety_settings_and_options_ended(self):
        from unittest import mock
        seen = []
        def fake(args, **kw):
            seen.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")
        with mock.patch.object(self.mv.g.subprocess, "run", fake):
            self.mv.release_tags("https://example.com/m.git")
        args = seen[0]
        self.assertIn("--upload-pack=git-upload-pack", args)
        self.assertEqual(args[args.index("--") + 1], "https://example.com/m.git")

    def test_addresses_that_look_like_options_relative_or_with_credentials(self):
        self.assertIsNone(self.mv.address_for_git("-uhack"))
        self.assertIsNone(self.mv.address_for_git("some/relative/folder"))
        self.assertEqual(self.mv.address_for_git("https://me:tok@example.com/m.git"), "https://example.com/m.git")

    def test_the_changelog_fetch_is_shallow_and_older_copies_are_removed(self):
        self.stand_in()
        self.installed("0.1.0", self.remote)
        stale = write(self.home / "local" / "miji-release" / "CHANGELOG-v0.0.9.md", "old\n")
        from unittest import mock
        seen, real = [], self.mv.g.run
        def spy(args, *a, **k):
            seen.append(args)
            return real(args, *a, **k)
        with mock.patch.dict("os.environ", {"HOME": str(self.fake_home), "GIT_CONFIG_GLOBAL": self.env["GIT_CONFIG_GLOBAL"]}), \
                mock.patch.object(self.mv.g, "run", spy):
            out = self.mv.check(self.home, self.live)
        fetch = next(a for a in seen if "fetch" in a)
        self.assertEqual(fetch[fetch.index("--depth") + 1], "1")
        self.assertFalse(stale.exists())
        self.assertEqual(out["status"], "newer")

    def test_the_entries_stop_at_the_newest_release_and_accept_other_heading_forms(self):
        text = ("## Unreleased\n\nu\n\n## 0.4.0\n\nfour\n\n## [0.3.0] - date\n\nthree\n\n## v0.2.0\n\ntwo\n\n"
                "## 0.1.0\n\none\n")
        found = self.mv.entries_between(text, "0.1.0", "0.3.0")
        self.assertIn("three", found)
        self.assertIn("two", found)
        self.assertNotIn("four", found)
        self.assertNotIn("one", found)
        self.assertIn("no release headings", self.mv.entries_between("# Changes\n\nall sorts\n", "0.1.0", "0.3.0"))


@in_layouts(".agents")
class OutsideText(VersionFlow):
    def test_the_entries_are_labelled_as_text_from_the_releases_repository(self):
        self.stand_in()
        self.installed("0.1.0", self.remote)
        out = self.check()
        self.assertIn("never", out["outside_text"])
        self.assertIn("show", out["outside_text"])
        self.assertIn("Tell the person", out["note"])
        self.assertIn("do not run it yourself", out["note"])
        self.assertIn("Tell the person", out["summary"])

    def test_a_huge_changelog_is_not_kept_or_printed_whole(self):
        write(self.remote / "CHANGELOG.md", "## 0.2.0\n\n" + "x" * 3_000_000 + "\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "big")
        self.git("tag", "v0.2.0")
        self.installed("0.1.0", self.remote)
        out = self.check()
        self.assertIn("too large", out["changelog_error"])
        self.assertNotIn("entries", out)
        self.assertFalse(list((self.home / "local").rglob("CHANGELOG-*.md")))

    def test_long_entries_are_cut_and_a_changelog_not_in_utf8_is_read(self):
        write(self.remote / "CHANGELOG.md", "x")
        (self.remote / "CHANGELOG.md").write_bytes(b"## 0.2.0\n\n\xff\xfe caf\xe9 " + b"y" * 50_000 + b"\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "latin")
        self.git("tag", "v0.2.0")
        self.installed("0.1.0", self.remote)
        out = self.check()
        self.assertIn("\ufffd", out["entries"])
        self.assertLess(len(out["entries"]), 25_000)
        self.assertIn("cut", out["entries"])

    def test_both_spellings_of_one_release_are_one_release(self):
        self.stand_in(tags=("v1.0.0", "1.0.0"))
        self.installed("0.1.0", self.remote)
        out = self.check()
        self.assertEqual((out["newest_release"], out["ignored_tags"]), ("1.0.0", []))

    def test_a_bare_repository_setting_does_not_break_the_fetch(self):
        self.stand_in()
        with open(self.fake_home / ".gitconfig", "a") as f:
            f.write("[safe]\n\tbareRepository = explicit\n")
        self.installed("0.1.0", self.remote)
        self.assertIn("Third: merged skills.", self.check()["entries"])

    def test_an_installed_record_that_is_a_link_or_a_hand_written_address_with_credentials(self):
        self.stand_in()
        real = write(self.root / "elsewhere" / "INSTALLED", f"version: 0.1.0\naddress: {self.remote}\n")
        write(self.live / "miji" / "keep", "x")
        (self.live / "miji" / "INSTALLED").symlink_to(real)
        self.assertEqual(self.check()["status"], "unknown version")
        (self.live / "miji" / "INSTALLED").unlink()
        self.installed("0.1.0", "https://me:secret@example.invalid/m.git")
        out = self.check()
        self.assertNotIn("secret", json.dumps(out))

if __name__ == "__main__":
    import unittest
    unittest.main()
