"""The report after a standing answer is written once the unit is live, so it can never stop the command."""
import sys
import unittest

from support import SCRIPTS

sys.path.insert(0, str(SCRIPTS))
import returned  # noqa: E402


class StandingReport(unittest.TestCase):
    def test_a_skill_no_answer_names_is_reported_without_an_answer(self):
        approval = {"returned": [{"skill": "tdd"}, {"skill": "plan"}],
                    "answers": [{"skills": ["plan"], "recorded": "2026-01-01", "approved_in_chat": "yes, always"}]}
        out = returned.standing_report(approval)
        self.assertIn("tdd came back unchanged and was removed again", out)
        self.assertIn('"yes, always"', out)

    def test_answers_missing_altogether(self):
        self.assertIn("tdd", returned.standing_report({"returned": [{"skill": "tdd"}]}))


if __name__ == "__main__":
    unittest.main()
