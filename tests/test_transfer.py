"""transfer and discover: symlinks (1), clean failure (2), provenance (3), source lookup (19)."""
import json
import os
import unittest

from support import Sandbox, in_layouts, write


@in_layouts(".opencode")
class TransferSymlinks(Sandbox):
    def test_refuses_a_source_containing_a_symlink(self):
        secret = write(self.root / "secret" / "id_rsa", "KEY")
        src = self.root / "fetched" / "foo"
        self.add_skill("foo", root=src.parent)
        (src / "references").symlink_to(secret.parent)

        out = self.fails("transfer", "--home", self.home, "--source", src, "--origin", "https://example.com/r")

        self.assertIn("references", out)
        self.assertFalse((self.home / "inbox" / "miji-foo").exists())

    def test_discover_reports_symlinks_per_skill(self):
        src = self.root / "repo" / "foo"
        self.add_skill("foo", root=src.parent)
        (src / "notes.md").symlink_to(self.root)

        found = self.ok("discover", "--root", self.root / "repo")["skills"]

        self.assertEqual(found[0]["symlinks"], ["notes.md"])

    def test_a_symlinked_personal_skill_folder_is_still_transferred(self):
        real = self.root / "shared" / "foo"
        self.add_skill("foo", root=real.parent)
        (self.personal / "foo").symlink_to(real)

        out = self.ok("transfer", "--home", self.home, "--source", "foo")

        self.assertEqual(out["new_name"], "miji-foo")


class TransferFailure(Sandbox):
    def test_failed_copy_leaves_nothing_behind_and_retry_works(self):
        self.add_skill("foo", root=self.personal)
        locked = write(self.personal / "foo" / "data.txt", "x")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o644)

        self.fails("transfer", "--home", self.home, "--source", "foo")

        self.assertFalse((self.home / "inbox" / "miji-foo").exists())
        self.assertEqual([p.name for p in self.home.iterdir() if p.name.startswith(".")], [])
        locked.chmod(0o644)
        self.ok("transfer", "--home", self.home, "--source", "foo")
        self.assertTrue((self.home / "inbox" / "miji-foo" / "data.txt").is_file())


@in_layouts(".opencode")
class TransferOrigin(Sandbox):
    def origin(self, name):
        return json.loads((self.home / "inbox" / f"{name}.origin.json").read_text())

    def test_personal_source_defaults_to_local_origin(self):
        self.add_skill("foo", root=self.personal)

        self.ok("transfer", "--home", self.home, "--source", "foo")

        self.assertTrue(self.origin("miji-foo")["is_local"])
        self.assertFalse((self.home / "inbox" / "miji-foo" / "miji-foo.origin.json").exists())

    def test_outside_path_needs_an_origin(self):
        self.add_skill("foo", root=self.root / "clone")

        out = self.fails("transfer", "--home", self.home, "--source", self.root / "clone" / "foo")

        self.assertIn("--origin", out)

    def test_fetched_origin_is_recorded_and_shown_in_scan(self):
        self.add_skill("foo", root=self.root / "clone")
        url = "https://github.com/x/y path=foo commit=abc license=MIT"

        self.ok("transfer", "--home", self.home, "--source", self.root / "clone" / "foo", "--origin", url)

        self.assertFalse(self.origin("miji-foo")["is_local"])
        item = self.scan()[("inbox", "miji-foo")]
        self.assertEqual(item["origin"]["origin"], url)
        self.assertFalse(item["origin"]["is_local"])

    def test_inbox_item_without_origin_shows_null(self):
        self.add_skill("miji-draft", root=self.home / "inbox")

        self.assertIsNone(self.scan()[("inbox", "miji-draft")]["origin"])


class TransferSourceKind(Sandbox):
    def test_refuses_an_outside_source_that_is_itself_a_link(self):
        self.add_skill("foo", root=self.root / "real")
        (self.root / "link").symlink_to(self.root / "real" / "foo")

        out = self.fails("transfer", "--home", self.home, "--source", self.root / "link", "--origin", "https://x/y")

        self.assertIn("symbolic link", out)
        self.assertFalse((self.home / "inbox" / "link").exists())

    def test_only_personal_skills_folder_defaults_to_local(self):
        cache = self.fake_home / ".claude" / "plugins" / "cache" / "p"
        self.add_skill("foo", root=cache)

        out = self.fails("transfer", "--home", self.home, "--source", cache / "foo")

        self.assertIn("--origin", out)


class TransferThroughLinks(Sandbox):
    def repo(self, at):
        (at / ".git").mkdir(parents=True)
        return at

    def test_refuses_a_link_inside_the_repository_on_the_way_to_the_source(self):
        repo = self.repo(self.root / "clone" / "repo")
        self.add_skill("foo", root=self.root / "elsewhere")
        (repo / "skills").symlink_to(self.root / "elsewhere")

        out = self.fails("transfer", "--home", self.home, "--source", repo / "skills" / "foo", "--origin", "https://x/y")

        self.assertIn("symbolic link", out)

    def test_refuses_an_inner_link_when_the_repository_root_is_reached_through_a_link(self):
        repo = self.repo(self.root / "real" / "repo")
        self.add_skill("foo", root=self.root / "elsewhere")
        (repo / "skills").symlink_to(self.root / "elsewhere")
        (self.root / "rootlink").symlink_to(repo)

        out = self.fails("transfer", "--home", self.home, "--source", self.root / "rootlink" / "skills" / "foo",
                         "--origin", "https://x/y")

        self.assertIn("symbolic link", out)

    def test_a_link_above_the_repository_is_fine(self):
        repo = self.repo(self.root / "real" / "repo")
        self.add_skill("foo", root=repo)
        (self.root / "alias").symlink_to(self.root / "real")

        self.ok("transfer", "--home", self.home, "--source", self.root / "alias" / "repo" / "foo", "--origin", "https://x/y")


class TransferSourceLookup(Sandbox):
    def test_falls_back_to_personal_when_cwd_folder_has_no_skill(self):
        (self.project / "foo").mkdir()
        self.add_skill("foo", root=self.personal)

        out = self.ok("transfer", "--home", self.home, "--source", "foo")

        self.assertEqual(os.path.realpath(out["source"]), os.path.realpath(self.personal / "foo"))


if __name__ == "__main__":
    unittest.main()
