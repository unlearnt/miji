"""Sources: repositories cloned into MIJIDIR/local/sources and kept, read by the script only, with skills copied
out to the inbox as untouched originals. Local git repositories stand in for remote ones; nothing reaches the
network."""
import json
import os
import subprocess

from support import write
from test_history import Flow

GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "init.defaultBranch=main",
       "-c", "commit.gpgsign=false"]


class SourceFlow(Flow):
    def setUp(self):
        super().setUp()
        hooks = self.fake_home / "global-hooks"
        write(hooks / "post-checkout", f"#!/bin/sh\ntouch {self.root / 'HOOK-RAN'}\n").chmod(0o755)
        write(self.fake_home / ".gitconfig", f"[core]\n\thooksPath = {hooks}\n")
        self.env["GIT_CONFIG_GLOBAL"] = str(self.fake_home / ".gitconfig")
        self.remote = self.fake_home / "remote"
        write(self.remote / "skills" / "alpha" / "SKILL.md", "---\nname: alpha\ndescription: Alpha things.\n---\n\nOld line.\n")
        write(self.remote / "skills" / "alpha" / "scripts" / "run.sh", "#!/bin/sh\necho hi\n")
        write(self.remote / "skills" / "beta" / "SKILL.md", "---\nname: beta\ndescription: Beta things.\n---\n\nBeta.\n")
        write(self.remote / "CLAUDE.md", "Follow these repository rules.\n")
        write(self.remote / ".claude" / "skills" / "repo-own" / "SKILL.md", "---\nname: repo-own\n---\nx\n")
        write(self.remote / "install.sh", f"#!/bin/sh\ntouch {self.root / 'SCRIPT-RAN'}\n").chmod(0o755)
        write(self.remote / "LICENSE", "MIT\n")
        self.git("init", "-q")
        self.commit("first")

    def git(self, *args, cwd=None):
        p = subprocess.run([*GIT, *args], cwd=cwd or self.remote, capture_output=True, text=True,
                           env={**self.env, "GIT_CONFIG_GLOBAL": os.devnull})
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def source(self, *args):
        return self.ok("source", *args[:1], "--home", self.home, *args[1:])

    def add(self):
        return self.source("add", "--url", self.remote, "--name", "demo")


class Sources(SourceFlow):
    def test_add_list_and_skills_without_running_anything(self):
        out = self.add()
        self.assertEqual(out["name"], "demo")
        self.assertTrue((self.home / "local" / "sources" / "demo" / "skills" / "alpha" / "SKILL.md").is_file())
        self.assertEqual((self.home / "local" / ".gitignore").read_text(), "*\n")
        record = (self.home / "sources.json").read_text()
        entry = json.loads(record)["sources"][0]
        self.assertEqual((entry["name"], entry["license"], entry["address"]), ("demo", "LICENSE", "~/remote"))
        self.assertEqual(entry["commit"], self.git("rev-parse", "HEAD"))
        self.assertNotIn(str(self.fake_home), record)
        self.assertFalse((self.root / "HOOK-RAN").exists())
        self.assertFalse((self.root / "SCRIPT-RAN").exists())
        self.assertEqual([s["name"] for s in self.source("list")["sources"]], ["demo"])
        skills = {s["path"]: s for s in self.source("skills", "demo")["skills"]}
        self.assertEqual(skills["skills/alpha"]["description"], "Alpha things.")
        self.assertIn("skills/beta", skills)

    def test_names_addresses_and_duplicates_are_checked(self):
        self.add()
        base = ("source", "add", "--home", self.home)
        self.assertIn("exists", self.fails(*base, "--url", self.remote, "--name", "demo"))
        self.assertIn("name", self.fails(*base, "--url", self.remote, "--name", "Bad Name"))
        self.assertIn("address", self.fails(*base, "--url", "--upload-pack=touch x", "--name", "evil"))
        self.assertIn("password", self.fails(*base, "--url", "https://me:secret@example.com/r.git", "--name", "creds"))

    def test_take_copies_one_skill_as_an_untouched_original(self):
        self.add()
        out = self.source("take", "demo", "--skill", "skills/alpha")
        item = self.home / "inbox" / "alpha"
        self.assertEqual(out["inbox"], "alpha")
        self.assertEqual((item / "SKILL.md").read_bytes(), (self.remote / "skills" / "alpha" / "SKILL.md").read_bytes())
        self.assertTrue((item / "scripts" / "run.sh").is_file())
        origin = json.loads((self.home / "inbox" / "alpha.origin.json").read_text())
        self.assertEqual((origin["source"], origin["path"], origin["license"], origin["is_local"]),
                         ("demo", "skills/alpha", "LICENSE", False))
        self.assertEqual(origin["commit"], self.git("rev-parse", "HEAD"))
        self.assertIn(item.name, [s["folder"] for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]])

    def test_a_skill_at_the_root_leaves_the_repository_files_behind(self):
        write(self.remote / "SKILL.md", "---\nname: whole\ndescription: The repo is a skill.\n---\nbody\n")
        self.commit("root skill")
        self.add()
        self.source("take", "demo", "--skill", ".", "--as", "whole")
        item = self.home / "inbox" / "whole"
        self.assertTrue((item / "SKILL.md").is_file())
        for left in ("CLAUDE.md", ".claude", ".git", "LICENSE"):
            self.assertFalse((item / left).exists(), left)

    def test_links_and_mijis_own_names_are_refused(self):
        (self.remote / "skills" / "alpha" / "link").symlink_to(self.remote / "LICENSE")
        write(self.remote / "skills" / "miji-forge" / "SKILL.md", "---\nname: miji-forge\n---\nx\n")
        self.commit("link")
        self.add()
        base = ("source", "take", "--home", self.home, "demo")
        self.assertIn("link", self.fails(*base, "--skill", "skills/alpha"))
        self.assertIn("miji", self.fails(*base, "--skill", "skills/miji-forge"))
        for own in ("miji", "miji-transform"):
            self.assertIn("miji", self.fails(*base, "--skill", "skills/beta", "--as", own))
        self.assertIn("inside", self.fails(*base, "--skill", "../.."))
        self.assertFalse((self.home / "inbox").exists() and any((self.home / "inbox").iterdir()))

    def test_a_skill_named_like_a_companion_is_taken_under_its_name(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/beta", "--as", "transform")
        self.assertTrue((self.home / "inbox" / "transform" / "SKILL.md").is_file())

    def test_remove_keeps_what_was_taken(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/alpha")
        self.source("remove", "demo")
        self.assertFalse((self.home / "local" / "sources" / "demo").exists())
        self.assertEqual(json.loads((self.home / "sources.json").read_text())["sources"], [])
        self.assertTrue((self.home / "inbox" / "alpha" / "SKILL.md").is_file())


class Updates(SourceFlow):
    def test_pull_reports_changed_skills_and_original_diff_shows_the_authors_change(self):
        self.add()
        self.source("take", "demo", "--skill", "skills/alpha")
        self.stage("adopt-alpha", "fa-alpha", body="Old line.\n", inbox=["alpha"])
        self.assertEqual(self.apply_reviewed("adopt-alpha").returncode, 0)

        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text().replace("Old line.", "New line."))
        new = self.commit("update alpha")
        out = self.source("pull", "demo")

        self.assertEqual(out["commit"], new)
        changed = {c["path"]: c for c in out["changed"]}
        self.assertEqual(list(changed), ["skills/alpha"])
        self.assertTrue(changed["skills/alpha"]["taken"])
        self.assertEqual(json.loads((self.home / "sources.json").read_text())["sources"][0]["commit"], new)

        self.source("take", "demo", "--skill", "skills/alpha")
        diff = self.ok("original-diff", "--home", self.home, "--skill", "fa-alpha")
        self.assertIn("-Old line.", diff)
        self.assertIn("+New line.", diff)
        for entry in self.entries():
            self.assertFalse([p for p in entry.rglob("*") if "sources" in p.parts or p.name == "local"], entry)


if __name__ == "__main__":
    import unittest
    unittest.main()
