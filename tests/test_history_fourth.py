"""Fourth review round: a stamped line for any name in its place, edits on top of unrecorded hand edits,
restore's needs_review, observe's clean failure, and CRLF renames on a yes."""
import json
import os
import shutil
import unittest
from unittest import mock

from support import write
from test_history import Flow, load


class StampedBeforeAdoption(Flow):
    def test_the_whole_path_stays_unchanged_and_restores_on_a_yes(self):
        self.install_miji()
        self.add_skill("notes")
        self.ok("stamp", "--live", self.live)
        stage = self.stage("adopt-notes", kind="adoption", remove=["notes"])
        shutil.copytree(self.live / "notes", stage / "miji-notes")
        md = stage / "miji-notes" / "SKILL.md"
        md.write_text(md.read_text().replace("name: notes", "name: miji-notes").replace("# notes", "# miji-notes"))
        p = self.apply("adopt-notes", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

        first = self.scan()[("live", "miji-notes")]
        self.assertEqual((first["status"], first["logs_usage"]), ("unchanged", False))
        self.ok("stamp", "--live", self.live)
        second = self.scan()[("live", "miji-notes")]
        self.assertEqual((second["status"], second["logs_usage"]), ("unchanged", True))

        self.stage("archive-notes", remove=["miji-notes"])
        self.assertEqual(self.apply_reviewed("archive-notes").returncode, 0)
        out = self.restore(self.entries()[-1].name, "miji-notes")
        self.assertFalse(out["needs_review"])
        p = self.apply("restore-miji-notes", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_corrected_line_in_the_staged_copy_is_still_a_rename(self):
        self.install_miji()
        self.add_skill("notes")
        self.ok("stamp", "--live", self.live)
        stage = self.stage("adopt-notes", kind="adoption", remove=["notes"])
        shutil.copytree(self.live / "notes", stage / "miji-notes")
        md = stage / "miji-notes" / "SKILL.md"
        md.write_text(md.read_text().replace("name: notes", "name: miji-notes").replace("# notes", "# miji-notes")
                      .replace('log_use.py" notes', 'log_use.py" miji-notes'))

        p = self.apply("adopt-notes", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)


class ExactLineRule(Flow):
    def stamp_line(self, name):
        org = load("organizer")
        return org.log_line(name, ".claude/skills/miji/scripts/log_use.py")

    def put_after_frontmatter(self, md, line):
        text = md.read_text()
        end = text.index("---\n", 4) + 4
        md.write_text(text[:end] + line + "\n" + text[end:])

    def test_a_line_for_another_name_is_ignored_but_is_not_logging(self):
        self.adopt("foo")
        self.put_after_frontmatter(self.live / "miji-foo" / "SKILL.md", self.stamp_line("someone-else"))

        found = self.scan()[("live", "miji-foo")]

        self.assertEqual((found["status"], found["logs_usage"]), ("unchanged", False))

    def test_the_same_line_further_down_is_content(self):
        self.adopt("foo")
        md = self.live / "miji-foo" / "SKILL.md"
        md.write_text(md.read_text() + self.stamp_line("miji-foo") + "\n")

        self.assertEqual(self.scan()[("live", "miji-foo")]["status"], "changed")

    def test_the_rule_is_only_for_skill_md(self):
        self.add_skill("foo")
        write(self.live / "foo" / "ref.md", "---\nname: ref\n---\nbody\n")
        self.stage("adopt-foo", "miji-foo", body="Do the thing.\n", remove=["foo"])
        write(self.home / "staging" / "adopt-foo" / "miji-foo" / "ref.md", "---\nname: ref\n---\nbody\n")
        self.assertEqual(self.apply("adopt-foo", "--approved-in-chat", "yes").returncode, 0)
        self.put_after_frontmatter(self.live / "miji-foo" / "ref.md", self.stamp_line("miji-foo"))

        self.assertEqual(self.scan()[("live", "miji-foo")]["status"], "changed")

    def test_stamp_remove_skips_skills_without_a_line(self):
        self.install_miji()
        self.add_skill("foo")

        out = self.ok("stamp", "--live", self.live, "--remove")

        self.assertEqual(out, {"updated": [], "skipped": {}})


class EditsOverHandEdits(Flow):
    def adopt_with_ref(self, name):
        self.add_skill(name)
        write(self.live / name / "ref.md", "original\n")
        self.stage(f"adopt-{name}", f"miji-{name}", body="Do the thing.\n", remove=[name])
        write(self.home / "staging" / f"adopt-{name}" / f"miji-{name}" / "ref.md", "original\n")
        self.assertEqual(self.apply(f"adopt-{name}", "--approved-in-chat", "yes").returncode, 0)

    def edit_unit(self, path):
        self.add_skill("zed")
        self.stage("adopt-zed", "miji-zed", body="Do the thing.\n", remove=["zed"], edits={path: "edited\n"})
        return self.apply("adopt-zed", "--approved-in-chat", "yes", "--edits-approved-in-chat", "yes")

    def test_an_edit_over_an_unrecorded_hand_edit_is_refused_until_observed(self):
        self.adopt_with_ref("oc")
        (self.live / "miji-oc" / "ref.md").write_text("hand edit\n")

        p = self.edit_unit(".claude/skills/miji-oc/extra.md")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("observe", p.stderr)
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "miji-oc")
        shutil.rmtree(self.home / "staging" / "adopt-zed")
        self.assertEqual(self.edit_unit(".claude/skills/miji-oc/extra.md").returncode, 0)
        (self.live / "miji-oc" / "ref.md").write_text("second hand edit\n")
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "miji-oc")

    def test_an_edit_staged_under_another_letter_case_is_laid_over_on_observe(self):
        if not (self.project / ".CLAUDE").exists():
            self.skipTest("this volume is case-sensitive")
        self.adopt_with_ref("oc")
        self.assertEqual(self.edit_unit(".claude/SKILLS/miji-oc/extra.md").returncode, 0)
        (self.live / "miji-oc" / "ref.md").write_text("hand edit\n")

        out = self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "miji-oc")

        before = self.home / "history" / out["entry"] / "before" / "skills" / "miji-oc"
        self.assertEqual((before / "extra.md").read_text(), "edited\n")


class RestoreNeedsReview(Flow):
    def test_a_prefixed_version_never_reviewed_needs_review(self):
        self.add_skill("miji-evil")
        self.stage("archive-evil", remove=["miji-evil"])
        self.apply_reviewed("archive-evil")

        out = self.restore(self.entries()[-1].name, "miji-evil")

        self.assertTrue(out["needs_review"])


class ObserveCleanFailure(Flow):
    def test_a_failed_copy_leaves_no_entry_folder(self):
        self.adopt("foo")
        md = self.live / "miji-foo" / "SKILL.md"
        md.write_text(md.read_text() + "Hand edit.\n")
        h = load("history")
        def failing(src, dst):
            raise OSError("disk full")

        with mock.patch.dict(os.environ, {"HOME": str(self.fake_home)}), \
                mock.patch.object(h, "copy_skill", failing), self.assertRaises(SystemExit):
            h.cmd_observe(type("A", (), {"home": str(self.home), "live": str(self.live), "skill": "miji-foo"})())

        self.assertEqual(len(self.entries()), 1)


class CrlfRename(Flow):
    def test_a_crlf_skill_is_adopted_on_a_yes(self):
        (self.live / "foo").mkdir()
        (self.live / "foo" / "SKILL.md").write_bytes(b"---\r\nname: foo\r\ndescription: d\r\n---\r\n\r\nBody\r\n")
        stage = self.stage("adopt-foo", kind="adoption", remove=["foo"])
        (stage / "miji-foo").mkdir()
        (stage / "miji-foo" / "SKILL.md").write_bytes(b"---\r\nname: miji-foo\r\ndescription: d\r\n---\r\n\r\nBody\r\n")

        p = self.apply("adopt-foo", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
