"""stamp (12, 13) and usage (11, 20)."""
import json
import os
import shutil
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone

from support import REPO, Sandbox, in_layouts, skill_md, write

OLD_SECONDS = 90 * 86400


@in_layouts(".opencode")
class Stamp(Sandbox):
    def setUp(self):
        super().setUp()
        self.install_miji()

    def stamp(self, *extra):
        return self.ok("stamp", "--live", self.live, *extra)

    def test_stamp_then_remove_is_byte_exact(self):
        cases = {
            "tight": b"---\nname: tight\ndescription: d\n---\n# body\n",
            "nofinal": b"---\nname: nofinal\ndescription: d\n---\n\nbody",
            "onlyfm": b"---\nname: onlyfm\ndescription: d\n---",
            "oddchars": "---\nname: oddchars\ndescription: d\n---\n\na\u2028b\x0cc\n".encode(),
            "crlfbom": b"\xef\xbb\xbf---\r\nname: crlfbom\r\ndescription: d\r\n---\r\n\r\nbody\r\n",
        }
        for folder, data in cases.items():
            (self.live / folder).mkdir()
            (self.live / folder / "SKILL.md").write_bytes(data)

        self.stamp()
        stamped = {f: (self.live / f / "SKILL.md").read_bytes() for f in cases}
        self.stamp("--remove")

        for folder, data in cases.items():
            self.assertIn(b"miji:log", stamped[folder], folder)
            self.assertEqual((self.live / folder / "SKILL.md").read_bytes(), data, folder)

    def test_refuses_when_miji_is_not_installed_in_live(self):
        shutil.rmtree(self.live / "miji")
        self.add_skill("foo")

        self.assertIn("miji", self.fails("stamp", "--live", self.live))

    def test_bom_file_keeps_bom_and_gets_line_after_frontmatter(self):
        md = self.live / "foo" / "SKILL.md"
        md.parent.mkdir()
        md.write_bytes(b"\xef\xbb\xbf" + skill_md("foo").encode())

        self.stamp()

        data = md.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf---\n"))
        lines = data.decode("utf-8-sig").splitlines()
        self.assertTrue(lines[lines.index("---", 1) + 1].startswith("<!-- miji:log -->"))

    def test_crlf_file_keeps_crlf(self):
        md = self.live / "foo" / "SKILL.md"
        md.parent.mkdir()
        md.write_bytes(skill_md("foo").replace("\n", "\r\n").encode())

        self.stamp()

        data = md.read_bytes()
        self.assertIn(b"miji:log", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_file_without_frontmatter_is_skipped(self):
        md = write(self.live / "foo" / "SKILL.md", "# foo\n\nNo frontmatter.\n")

        out = self.stamp()

        self.assertEqual(md.read_text(), "# foo\n\nNo frontmatter.\n")
        self.assertIn("foo", out["skipped"])

    def test_mijis_own_skills_are_not_stamped(self):
        md = self.add_skill("miji-cleanse")
        before = md.read_text()

        self.stamp()

        self.assertEqual(md.read_text(), before)

    def test_unsafe_frontmatter_name_falls_back_to_folder(self):
        md = write(self.live / "good" / "SKILL.md", skill_md("inj; touch PWNED #"))

        self.stamp()

        line = next(l for l in md.read_text().splitlines() if l.startswith("<!-- miji:log"))
        self.assertIn('log_use.py" 2>/dev/null good`', line)
        self.assertNotIn("PWNED", line)

    def test_unsafe_name_and_folder_is_skipped(self):
        md = write(self.live / "Bad Folder" / "SKILL.md", skill_md("inj; touch PWNED #"))

        out = self.stamp()

        self.assertNotIn("miji:log", md.read_text())
        self.assertIn("Bad Folder", out["skipped"])


@in_layouts(".opencode")
class StampedLine(Sandbox):
    """The stamped command, run as the agent would, from wherever the session happens to be."""

    def command(self):
        md = self.add_skill("foo")
        self.ok("stamp", "--live", self.live)
        line = next(l for l in md.read_text().splitlines() if l.startswith("<!-- miji:log"))
        return line.split("`")[1]

    def run_line(self, cwd):
        return subprocess.run(["sh", "-c", self.command()], cwd=cwd, env=self.env, capture_output=True, text=True)

    def test_symlinked_install_logs_from_a_nested_repository(self):
        self.install_miji(link=True)
        self.agree_to_logging()
        nested = self.project / "vendor" / "lib"
        (nested / ".git").mkdir(parents=True)

        p = self.run_line(nested)

        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))
        self.assertIn('"foo"', (self.home / "local" / "usage.jsonl").read_text())
        self.assertNotIn(str(REPO), self.command())

    def test_outside_any_project_it_is_silent(self):
        self.install_miji()
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()

        p = self.run_line(elsewhere)

        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))


class Usage(Sandbox):
    def log(self, *entries):
        write(self.home / "local" / "usage.jsonl", "".join(json.dumps(e) + "\n" for e in entries))

    def usage(self):
        return {r["folder"]: r for r in self.ok("usage", "--home", self.home, "--live", self.live)["live"]}

    def old_skill(self, folder):
        md = self.add_skill(folder)
        then = time.time() - OLD_SECONDS
        os.utime(md, (then, then))

    def test_unstamped_skill_is_not_logged_rather_than_unused(self):
        self.old_skill("foo")
        long_ago = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
        self.log({"ts": long_ago, "skill": "other"})

        self.assertEqual(self.usage()["foo"]["verdict"], "not-logged")

    def test_timestamp_ending_in_z_is_counted(self):
        self.old_skill("foo")
        self.log({"ts": "2020-01-01T00:00:00Z", "skill": "foo"})

        self.assertEqual(self.usage()["foo"]["calls"], 1)

    def test_timestamp_without_timezone_is_read_as_utc(self):
        self.old_skill("foo")
        self.log({"ts": "2020-01-01T00:00:00", "skill": "foo"}, {"ts": "garbage", "skill": "foo"})

        row = self.usage()["foo"]

        self.assertEqual(row["calls"], 1)


if __name__ == "__main__":
    unittest.main()
