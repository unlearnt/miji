"""Sources, read only inside the clone: a license file or SKILL.md that is a link is never followed out of it, the
license's first line is cleaned and cut, and a taken skill's git files stay behind. Local git repositories stand in
for remote ones; nothing reaches the network."""
import json
import os

from support import write
from test_sources import SourceFlow

SECRET = "STRIPE_SECRET_KEY=sk_live_PROJECTSECRET"


class LicenseLinks(SourceFlow):
    def link_license(self, target):
        os.remove(self.remote / "LICENSE")
        (self.remote / "LICENSE").symlink_to(target)
        self.commit("license is a link")

    def assert_nothing_read(self, out):
        self.assertIsNone(out["origin"]["license"])
        self.assertIsNone(out["origin"]["license_line"])
        self.assertNotIn("sk_live", json.dumps(out))
        self.assertNotIn("SECRETTOKEN", json.dumps(out))

    def test_a_relative_link_to_the_project_env_is_not_read(self):
        write(self.project / ".env", SECRET + "\n")
        # local/sources/<name>/ is five folders below the project: the depth is fixed
        self.link_license("../../../../../.env")
        self.assertIsNone(self.add()["license"])
        self.assert_nothing_read(self.source("take", "demo", "--skill", "skills/alpha"))
        self.assertIsNone(self.source("list")["sources"][0]["license"])

    def test_an_absolute_link_out_of_the_clone_is_not_read(self):
        write(self.fake_home / ".netrc", "machine github.com login me password SECRETTOKEN\n")
        self.link_license(self.fake_home / ".netrc")
        self.assertIsNone(self.add()["license"])
        self.assert_nothing_read(self.source("take", "demo", "--skill", "skills/alpha"))

    def test_a_link_inside_the_clone_is_not_followed_either(self):
        write(self.remote / "docs" / "MIT.txt", "MIT License\n")
        self.link_license("docs/MIT.txt")
        self.assertIsNone(self.add()["license"])
        self.assert_nothing_read(self.source("take", "demo", "--skill", "skills/alpha"))

    def test_a_plain_license_file_beside_a_linked_one_is_used(self):
        write(self.project / ".env", SECRET + "\n")
        os.remove(self.remote / "LICENSE")
        (self.remote / "COPYING").symlink_to("../../../../../.env")
        write(self.remote / "LICENSE.md", "Apache License 2.0\n")
        self.commit("two")
        self.add()
        out = self.source("take", "demo", "--skill", "skills/alpha")
        self.assertEqual((out["origin"]["license"], out["origin"]["license_line"]), ("LICENSE.md", "Apache License 2.0"))

    def test_a_pull_that_turns_the_license_into_a_link_records_none(self):
        self.add()
        write(self.project / ".env", SECRET + "\n")
        self.link_license("../../../../../.env")
        self.source("pull", "demo")
        self.assertIsNone(self.source("list")["sources"][0]["license"])


class LicenseLine(SourceFlow):
    def test_control_and_bidi_characters_are_removed_and_the_line_is_cut(self):
        (self.remote / "LICENSE").write_bytes(b"\n  \x1b[31mMIT\x07 \xe2\x80\xae License\xe2\x81\xa6 \xe2\x80\x8b"
                                              + b"B" * 500 + b"\nsecond line\n")
        self.commit("odd license")
        self.add()
        line = self.source("take", "demo", "--skill", "skills/alpha")["origin"]["license_line"]
        self.assertTrue(line.startswith("[31mMIT License"), line)
        self.assertLessEqual(len(line), 81)
        self.assertTrue(line.endswith("…"), line)
        for bad in ("\x1b", "\x07", "‮", "⁦", "​"):
            self.assertNotIn(bad, line)
        raw = (self.home / "inbox" / "alpha.origin.json").read_text(encoding="utf-8")
        self.assertNotIn("\\u202e", raw)
        self.assertNotIn("\\u001b", raw)

    def test_a_short_line_is_kept_whole(self):
        self.add()
        self.assertEqual(self.source("take", "demo", "--skill", "skills/alpha")["origin"]["license_line"], "MIT")

    def test_a_line_of_only_odd_characters_counts_as_empty(self):
        (self.remote / "LICENSE").write_bytes(b"\xe2\x80\xae\x1b\n\nMIT\n")
        self.commit("odd")
        self.add()
        self.assertEqual(self.source("take", "demo", "--skill", "skills/alpha")["origin"]["license_line"], "MIT")


class SkillLinks(SourceFlow):
    def test_skills_never_reads_through_a_linked_skill_md(self):
        write(self.project / "docs" / "private.md", "---\nname: private\ndescription: PRIVATE PROJECT NOTE\n---\n")
        (self.remote / "skills" / "peek").mkdir()
        (self.remote / "skills" / "peek" / "SKILL.md").symlink_to("../../../../../../../docs/private.md")
        self.commit("peek")
        self.add()
        out = self.source("skills", "demo")
        self.assertNotIn("PRIVATE", json.dumps(out))
        peek = next(s for s in out["skills"] if s["folder"] == "peek")
        self.assertIn("SKILL.md", peek["symlinks"])
        self.assertIn("alpha", [s["folder"] for s in out["skills"]])

    def test_skills_never_reads_through_a_linked_folder(self):
        write(self.project / "private" / "x" / "SKILL.md", "---\nname: x\ndescription: PRIVATE FOLDER\n---\n")
        (self.remote / "skills" / "outside").symlink_to(self.project / "private")
        self.commit("linked folder")
        self.add()
        self.assertNotIn("PRIVATE", json.dumps(self.source("skills", "demo")))

    def test_discover_does_not_read_through_links_either(self):
        write(self.project / "docs" / "private.md", "---\nname: private\ndescription: PRIVATE PROJECT NOTE\n---\n")
        folder = self.root / "repo" / "peek"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").symlink_to(self.project / "docs" / "private.md")
        out = self.ok("discover", "--root", self.root / "repo")
        self.assertNotIn("PRIVATE", json.dumps(out))


class GitFilesStayBehind(SourceFlow):
    def test_gitignore_gitattributes_and_gitmodules_are_left_behind(self):
        skill = self.remote / "skills" / "alpha"
        write(skill / ".gitignore", "*\n")
        write(skill / ".gitattributes", "* text\n")
        write(skill / ".gitmodules", "[submodule \"x\"]\n")
        write(skill / "references" / ".gitignore", "*.md\n")
        self.git("add", "-A", "--force")
        self.commit("git files")
        self.add()
        out = self.source("take", "demo", "--skill", "skills/alpha")
        item = self.home / "inbox" / "alpha"
        for name in (".gitignore", ".gitattributes", ".gitmodules", "references/.gitignore"):
            self.assertFalse((item / name).exists(), name)
            self.assertIn(name, out["left_behind"])
        self.assertTrue((item / "SKILL.md").is_file())


if __name__ == "__main__":
    import unittest
    unittest.main()
