"""One folder per review (MIJIDIR/reviews/<review id>/r<N>.*), and a page that says it recorded the answer and
tries to close itself after a submit to the --wait server."""
import json
import subprocess
import sys
import unittest
import urllib.request

from support import SUMMARY, REPO, TOOL, Sandbox, write
from test_history import Flow


class Layout(Flow):
    def test_review_writes_its_rounds_into_its_own_folder(self):
        doc = write(self.root / "spec.md", "spec\n")

        self.review("u-spec", "--doc", "Spec", doc)
        self.review("u-spec", "--doc", "Spec", doc, round_no=2)

        folder = self.home / "reviews" / "u-spec"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["r1.html", "r1.json", "r2.html", "r2.json"])
        self.assertEqual(sorted(p.name for p in (self.home / "reviews").iterdir()), [".gitignore", "u-spec"])

    def test_feedback_command_writes_into_the_folder(self):
        doc = write(self.root / "spec.md", "spec\n")
        self.review("u-spec", "--doc", "Spec", doc)

        self.ok("feedback", "--home", self.home, "--id", "u-spec", "--round", "1", "--decision", "approved")

        self.assertTrue((self.home / "reviews" / "u-spec" / "r1.feedback.txt").is_file())

    def test_a_hand_saved_block_is_set_aside_in_the_folder(self):
        doc = write(self.root / "spec.md", "spec\n")
        self.review("u-spec", "--doc", "Spec", doc)
        write(self.home / "reviews" / "u-spec" / "r1.feedback.txt", "MIJI REVIEW u-spec round 1\nDECISION: approved\n")

        self.ok("feedback", "--home", self.home, "--id", "u-spec", "--round", "1", "--decision", "approved")

        self.assertTrue((self.home / "reviews" / "u-spec" / "r1.feedback.hand-saved.txt").is_file())

    def test_apply_moves_the_unit_review_folders_into_the_entry(self):
        self.add_skill("foo")
        self.stage("adopt-foo", "fa-foo", remove=["foo"])

        self.assertEqual(self.apply_reviewed("adopt-foo").returncode, 0)

        reviews = self.only_entry() / "reviews"
        self.assertEqual(sorted(p.name for p in reviews.iterdir()), ["adopt-foo-diff", "adopt-foo-spec"])
        self.assertTrue((reviews / "adopt-foo-diff" / "r1.feedback.txt").is_file())
        self.assertFalse((self.home / "reviews" / "adopt-foo-diff").exists())

    def test_stray_flat_files_from_an_older_copy_are_ignored(self):
        write(self.home / "reviews" / "x-diff-r1.json", "{}")
        write(self.home / "reviews" / "x-diff-r1.feedback.txt", "MIJI REVIEW x-diff round 1\nDECISION: approved\n")
        self.add_skill("foo")
        self.stage("x", "fa-foo", remove=["foo"])

        out = self.fails("apply", "--home", self.home, "--live", self.live, "--id", "x", "--review", "x-diff")

        self.assertIn("No review page was built", out)
        self.assertTrue((self.live / "foo").is_dir())

    def test_a_review_id_that_is_not_a_plain_name_is_refused(self):
        doc = write(self.root / "spec.md", "spec\n")
        out = self.fails("review", "--home", self.home, "--id", "..", "--title", "t", "--summary", *SUMMARY, "--no-open", "--doc", "S", doc)
        self.assertIn("..", out)
        self.assertFalse((self.home / "r1.html").exists())


class PageClosesItself(Sandbox):
    def test_the_page_confirms_and_tries_to_close_after_a_submit(self):
        page = (REPO / "skills" / "miji" / "assets" / "review.html").read_text()
        self.assertIn("window.close()", page)
        self.assertIn("Recorded: ", page)

    def test_the_served_page_records_the_answer_in_the_review_folder(self):
        doc = write(self.root / "spec.md", "spec\n")
        cmd = [sys.executable, str(TOOL), "review", "--home", str(self.home), "--id", "u-spec", "--title", "t", "--summary", *SUMMARY,
               "--no-open", "--wait", "--timeout", "30", "--doc", "Spec", str(doc)]
        proc = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(proc.kill)
        line = proc.stdout.readline()
        url = line[line.index("http://"):].strip()
        nonce = self.nonce("u-spec")
        body = f"MIJI REVIEW u-spec round 1 nonce {nonce}\nDECISION: approved\n".encode()
        urllib.request.urlopen(urllib.request.Request(url + "feedback", data=body, method="POST"), timeout=10)
        proc.communicate(timeout=30)

        self.assertIn("approved", (self.home / "reviews" / "u-spec" / "r1.feedback.txt").read_text())


if __name__ == "__main__":
    unittest.main()
