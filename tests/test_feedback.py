"""Feedback given in chat (A) and approvals that carry a general note (G)."""
import json
import unittest

from support import REPO, Sandbox, write


class ChatFeedback(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("old")
        stage = self.stage("cleanse-x", remove=["old"])
        self.review("cleanse-x", "--doc", "Spec", stage / "SPEC.md", *self.unit_doc("cleanse-x"))

    def record(self, *extra):
        return self.tool("feedback", "--home", self.home, "--id", "cleanse-x", "--round", "1", *extra)

    def test_recorded_chat_approval_lets_apply_run_and_is_marked(self):
        p = self.record("--decision", "approved")
        self.assertEqual(p.returncode, 0, p.stderr)

        a = self.apply("cleanse-x", "--review", "cleanse-x")

        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(json.loads(a.stdout)["approval"]["recorded_from"], "chat")

    def test_needs_a_built_page(self):
        p = self.tool("feedback", "--home", self.home, "--id", "nothing", "--round", "1", "--decision", "approved")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("review", p.stderr)

    def test_a_note_cannot_ride_on_an_approval(self):
        p = self.record("--decision", "approved", "--note", "small thing")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("another round", p.stderr)

    def test_changes_requested_with_note_is_recorded(self):
        self.assertEqual(self.record("--decision", "changes-requested", "--note", "shorter").returncode, 0)
        text = (self.home / "reviews" / "cleanse-x" / "r1.feedback.txt").read_text()
        self.assertIn("GENERAL: shorter", text)
        self.assertIn("SOURCE: chat", text)

    def test_does_not_overwrite_feedback_from_the_page(self):
        self.feedback("cleanse-x", "changes-requested")
        p = self.record("--decision", "approved")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changes-requested", (self.home / "reviews" / "cleanse-x" / "r1.feedback.txt").read_text())


    def hand_save(self, decision):
        write(self.home / "reviews" / "cleanse-x" / "r1.feedback.txt", f"MIJI REVIEW cleanse-x round 1\nDECISION: {decision}\n")

    def test_replaces_a_hand_saved_block_that_has_no_nonce_and_keeps_it(self):
        self.hand_save("approved")

        p = self.record("--decision", "approved")

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.apply("cleanse-x", "--review", "cleanse-x").returncode, 0)
        kept = self.only_entry() / "reviews" / "cleanse-x" / "r1.feedback.hand-saved.txt"
        self.assertTrue(kept.is_file())

    def test_a_hand_saved_approval_with_a_note_is_not_replaced(self):
        write(self.home / "reviews" / "cleanse-x" / "r1.feedback.txt",
              "MIJI REVIEW cleanse-x round 1\nDECISION: approved\nGENERAL: but fix the title first\n")
        p = self.record("--decision", "approved")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("note", p.stderr)

    def test_page_feedback_under_a_preamble_line_is_not_replaced(self):
        write(self.home / "reviews" / "cleanse-x" / "r1.feedback.txt",
              f"here it is\nMIJI REVIEW cleanse-x round 1 nonce {self.nonce('cleanse-x')}\nDECISION: approved\n")
        self.assertNotEqual(self.record("--decision", "approved").returncode, 0)

    def test_a_folder_in_the_feedback_place_is_a_clean_error(self):
        (self.home / "reviews" / "cleanse-x" / "r1.feedback.txt").mkdir()
        p = self.record("--decision", "approved")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)

    def test_does_not_turn_a_hand_saved_request_for_changes_into_an_approval(self):
        self.hand_save("changes-requested")

        p = self.record("--decision", "approved")

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("changes-requested", p.stderr)


class ApplyMessages(Sandbox):
    def setUp(self):
        super().setUp()
        self.add_skill("old")
        stage = self.stage("cleanse-x", remove=["old"])
        self.review("cleanse-x", "--doc", "Spec", stage / "SPEC.md", *self.unit_doc("cleanse-x"))
        self.path = self.home / "reviews" / "cleanse-x" / "r1.feedback.txt"

    def refusal(self):
        p = self.apply("cleanse-x", "--review", "cleanse-x")
        self.assertNotEqual(p.returncode, 0)
        self.assertTrue((self.live / "old").is_dir())
        return p.stderr

    def test_block_without_a_nonce_points_to_the_feedback_command(self):
        write(self.path, "MIJI REVIEW cleanse-x round 1\nDECISION: approved\n")
        out = self.refusal()
        self.assertIn("no nonce", out)
        self.assertIn("feedback --home", out)

    def test_block_with_another_nonce_says_earlier_build(self):
        self.feedback("cleanse-x", nonce="0000")
        self.assertIn("earlier build", self.refusal())

    def test_missing_feedback_says_none_recorded(self):
        self.assertIn("No feedback", self.refusal())

    def test_approval_with_a_general_note_is_refused(self):
        nonce = self.nonce("cleanse-x")
        write(self.path, f"MIJI REVIEW cleanse-x round 1 nonce {nonce}\nDECISION: approved\nGENERAL: tweak x\n")
        out = self.refusal()
        self.assertIn("note", out)
        self.assertIn("new round", out)


class PageHint(unittest.TestCase):
    def test_page_says_a_note_on_an_approval_means_another_round(self):
        html = (REPO / "skills" / "miji" / "assets" / "review.html").read_text()
        self.assertIn("means another round", html)


if __name__ == "__main__":
    unittest.main()
