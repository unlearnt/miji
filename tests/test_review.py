"""review: missing paths (7), the ~/.claude guard (10), the URL on --wait (25)."""
import json
import os
import unittest

from support import SUMMARY, Sandbox, in_layouts, write


@in_layouts(".opencode")
class MissingPaths(Sandbox):
    def test_missing_doc_is_an_error(self):
        out = self.fails("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--no-open",
                         "--doc", "Spec", self.root / "nope.md")
        self.assertIn("nope.md", out)

    def test_missing_side_of_a_diff_is_an_error(self):
        new = write(self.root / "new.md", "a\n")
        self.fails("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--no-open",
                   "--diff", "f", self.root / "old.md", new)

    def test_missing_changes_file_is_an_error(self):
        self.fails("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--no-open",
                   "--changes", self.root / "changes.json")

    def test_added_and_removed_render_one_sided_diffs(self):
        new = write(self.root / "new.md", "a\nb\n")
        old = write(self.root / "old.md", "c\n")

        page = self.review("x", "--added", "new", new, "--removed", "gone", old)

        html = (self.home / "reviews" / "x" / "r1.html").read_text()
        self.assertIn('"c": "add"', html)
        self.assertIn('"c": "del"', html)
        self.assertTrue(page.endswith(os.path.join("x", "r1.html")))

    def test_records_the_hash_of_every_file_shown(self):
        doc = write(self.root / "spec.md", "spec\n")

        self.review("x", "--doc", "Spec", doc)

        record = json.loads((self.home / "reviews" / "x" / "r1.json").read_text())
        self.assertIn(str(doc), record["files"])


class Nonce(Sandbox):
    def test_each_build_gets_a_new_nonce_in_record_and_page(self):
        doc = write(self.root / "spec.md", "spec\n")
        self.review("x", "--doc", "Spec", doc)
        first = self.nonce("x")

        self.review("x", "--doc", "Spec", doc)

        self.assertNotEqual(first, self.nonce("x"))
        self.assertIn(self.nonce("x"), (self.home / "reviews" / "x" / "r1.html").read_text())

    def test_building_a_round_removes_its_old_feedback(self):
        doc = write(self.root / "spec.md", "spec\n")
        self.review("x", "--doc", "Spec", doc)
        old = self.feedback("x")

        self.review("x", "--doc", "Spec", doc)

        self.assertFalse(old.exists())


class PersonalGuard(Sandbox):
    def test_review_refuses_home_under_personal(self):
        doc = write(self.root / "spec.md", "spec\n")
        self.fails("review", "--home", self.fake_home / ".claude" / "miji", "--id", "x", "--title", "t", "--summary", *SUMMARY,
                   "--no-open", "--doc", "Spec", doc)
        self.assertFalse((self.fake_home / ".claude" / "miji").exists())


class WaitUrl(Sandbox):
    def test_wait_prints_the_url_and_says_to_relay_it(self):
        doc = write(self.root / "spec.md", "spec\n")

        p = self.tool("review", "--home", self.home, "--id", "x", "--title", "t", "--summary", *SUMMARY, "--no-open", "--wait",
                      "--timeout", "1", "--doc", "Spec", doc)

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("http://127.0.0.1:", p.stdout)
        self.assertIn("Give the person this URL", p.stdout)


if __name__ == "__main__":
    unittest.main()
