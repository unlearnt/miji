"""Reads that must stay where they belong: shape, requires and discover never read inside sources or through a
link; a review page never shows a file through a link; nothing in a clone is read unless it is a regular file
with a single name; and the sources lock is held by one command at a time."""
import json
import os
import subprocess
import sys
import time
from unittest import mock

from support import SCRIPTS, SUMMARY, TOOL, Sandbox, skill_md, write
from test_sources import SourceFlow

sys.path.insert(0, str(SCRIPTS))
import sources  # noqa: E402

SECRET = "STRIPE_SECRET_KEY=sk_live_PROJECTSECRET"
HANG_SECONDS = 10


class ShapeAndRequiresInsideSources(SourceFlow):
    def setUp(self):
        super().setUp()
        self.add()
        self.clone = self.home / "local" / "sources" / "demo"

    def test_shape_refuses_a_skill_inside_sources(self):
        self.assertIn("sources", self.fails("shape", "--skill", self.clone / "skills" / "alpha"))
        self.assertIn("sources", self.fails("shape", "--skill", self.live, "--with", self.clone / "skills" / "beta"))

    def test_requires_refuses_a_folder_inside_sources(self):
        self.assertIn("sources", self.fails("requires", "--live", self.clone / "skills"))

    def test_discover_refuses_a_folder_inside_sources(self):
        self.assertIn("sources", self.fails("discover", "--root", self.clone))

    def test_a_link_into_sources_is_refused_too(self):
        (self.root / "peek").symlink_to(self.clone / "skills" / "alpha")
        self.assertIn("sources", self.fails("shape", "--skill", self.root / "peek"))


class ShapeSkipsLinks(Sandbox):
    def setUp(self):
        super().setUp()
        outside = self.root / "outside"
        write(outside / "secret-notes.md", "```bash\nsecretprog --leak\n```\n" + "line\n" * 150)
        write(outside / "dir" / "hidden-file.md", "x\n")
        self.skill = self.root / "repo" / "x"
        write(self.skill / "SKILL.md", skill_md("x", "Run `git status --short` first.\n"))
        (self.skill / "references").mkdir()
        (self.skill / "references" / "peek.md").symlink_to(outside / "secret-notes.md")
        (self.skill / "linked").symlink_to(outside / "dir")

    def test_shape_lists_no_linked_file_or_folder(self):
        out = json.dumps(self.ok("shape", "--skill", self.skill))
        for name in ("peek.md", "hidden-file", "secretprog"):
            self.assertNotIn(name, out)

    def test_requires_reads_no_linked_file(self):
        live_skill = self.live / "x"
        write(live_skill / "SKILL.md", skill_md("x"))
        (live_skill / "notes.md").symlink_to(self.root / "outside" / "secret-notes.md")
        self.assertNotIn("secretprog", json.dumps(self.ok("requires", "--live", self.live)))

    def test_discover_counts_no_linked_file(self):
        found = self.ok("discover", "--root", self.root / "repo")["skills"][0]
        self.assertEqual(found["files"], 1)


class ReviewThroughLinks(Sandbox):
    def review_doc(self, path):
        return self.tool("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY,
                         "--no-open", "--doc", "d", path)

    def assert_refused(self, path):
        p = self.review_doc(path)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn("link", p.stderr)
        page = self.home / "reviews" / "x" / "r1.html"
        self.assertFalse(page.exists() and "sk_live" in page.read_text())

    def test_a_file_that_is_a_link_is_refused(self):
        write(self.project / ".env", SECRET + "\n")
        peek = self.home / "inbox" / "x" / "peek.md"
        peek.parent.mkdir(parents=True)
        peek.symlink_to("../../../../.env")
        self.assertIn("sk_live", peek.read_text())  # the link does reach the secret
        self.assert_refused(peek)

    def test_a_file_reached_through_a_linked_folder_is_refused(self):
        write(self.root / "elsewhere" / "notes.md", SECRET + "\n")
        (self.home / "inbox").mkdir(parents=True)
        (self.home / "inbox" / "x").symlink_to(self.root / "elsewhere")
        self.assert_refused(self.home / "inbox" / "x" / "notes.md")

    def test_a_plain_file_is_still_shown(self):
        doc = write(self.home / "inbox" / "x" / "plain.md", "plain\n")
        self.assertEqual(self.review_doc(doc).returncode, 0)


class OddFilesInAClone(SourceFlow):
    def setUp(self):
        super().setUp()
        self.add()
        self.clone = self.home / "local" / "sources" / "demo"
        write(self.project / ".env", SECRET + "\n")

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(TOOL), *map(str, args)], cwd=self.project, env=self.env,
                              capture_output=True, text=True, timeout=HANG_SECONDS)

    def test_a_fifo_as_skill_md_does_not_hang_skills_or_pull(self):
        (self.clone / "skills" / "pipe").mkdir()
        os.mkfifo(self.clone / "skills" / "pipe" / "SKILL.md")
        for args in (("source", "skills", "--home", self.home, "demo"),
                     ("source", "pull", "--home", self.home, "demo")):
            p = self.run_tool(*args)
            self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("pipe", self.run_tool("source", "skills", "--home", self.home, "demo").stdout)

    def test_a_hard_linked_skill_md_is_not_read(self):
        (self.clone / "skills" / "peek").mkdir()
        os.link(write(self.project / "docs" / "private.md", "---\nname: p\ndescription: PRIVATE NOTE\n---\n"),
                self.clone / "skills" / "peek" / "SKILL.md")
        p = self.run_tool("source", "skills", "--home", self.home, "demo")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("PRIVATE", p.stdout)

    def test_a_hard_linked_license_is_not_read(self):
        os.remove(self.clone / "LICENSE")
        os.link(self.project / ".env", self.clone / "LICENSE")
        out = self.source("take", "demo", "--skill", "skills/alpha")
        self.assertIsNone(out["origin"]["license_line"])
        self.assertNotIn("sk_live", json.dumps(out))

    def test_a_hard_linked_file_in_the_skill_is_not_taken(self):
        os.link(self.project / ".env", self.clone / "skills" / "alpha" / "notes.md")
        out = self.fails("source", "take", "--home", self.home, "demo", "--skill", "skills/alpha")
        self.assertIn("notes.md", out)
        self.assertFalse((self.home / "inbox" / "alpha").exists())


HOLD = """import sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import sources
from pathlib import Path
with sources.locked(Path(sys.argv[2])):
    print("held", flush=True)
    time.sleep(30)
"""


class SourcesLock(SourceFlow):
    """The lock is the operating system's: it ends with the process that holds it, so a lock left behind by a
    command that stopped is never in the way, and no command ever removes another's. No hard links needed."""

    def lock(self):
        return self.home / "local" / "sources.json.lock"

    def test_a_lock_file_left_by_a_stopped_command_is_not_in_the_way(self):
        write(self.lock(), "999999999\n")
        with mock.patch.object(sources, "LOCK_WAIT_SECONDS", 0.3):
            with sources.locked(self.home):
                self.assertEqual(self.lock().read_text().strip(), str(os.getpid()))

    def test_a_running_holder_keeps_the_lock_and_the_other_command_stops(self):
        holder = subprocess.Popen([sys.executable, "-c", HOLD, str(SCRIPTS), str(self.home)], env=self.env,
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(holder.kill)
        self.assertEqual(holder.stdout.readline().strip(), "held")

        with mock.patch.object(sources, "LOCK_WAIT_SECONDS", 0.3):
            with self.assertRaises(SystemExit) as stopped:
                with sources.locked(self.home):
                    pass

        self.assertIn(str(holder.pid), str(stopped.exception))
        self.assertEqual(self.lock().read_text().strip(), str(holder.pid))
        holder.kill()
        holder.wait()
        with mock.patch.object(sources, "LOCK_WAIT_SECONDS", 0.3):
            with sources.locked(self.home):
                pass

    def test_no_hard_link_is_needed(self):
        with mock.patch.object(os, "link", side_effect=OSError("no hard links here")):
            with sources.locked(self.home):
                pass
            with sources.locked(self.home):
                pass
