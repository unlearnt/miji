"""A name the rule is sure of is rewritten whether a space, sentence punctuation or the end of the line follows it;
inside a longer name or a path it is never touched; and a mention with no word that marks it as the skill stays
likely (listed, not rewritten), whatever follows it."""
import json
import sys
import unittest

from support import SCRIPTS, Sandbox, write

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import renames as rn  # noqa: E402

M = {"tdd": "fa-tdd", "m": "fa-m", "code-review": "fa-code-review"}
SUB = rn.substitution(M)
AFTER = [",", ".", ";", ":", "!", "?", ")", "]", '"', "'", "", " then go"]

REWRITTEN = [  # (line with {p} where the punctuation goes, the line rewritten)
    ("Run /tdd{p}", "Run /fa-tdd{p}"),
    ("Then run /m{p}", "Then run /fa-m{p}"),
    ("Use `/tdd`{p}", "Use `/fa-tdd`{p}"),
    ("- `/tdd`{p}", "- `/fa-tdd`{p}"),
    ("| `/m`{p} |", "| `/fa-m`{p} |"),
    ("Ask the tdd skill{p}", "Ask the fa-tdd skill{p}"),
    ("See `code-review`{p}", "See `fa-code-review`{p}"),
    ('Call the Skill tool with "tdd"{p}', 'Call the Skill tool with "fa-tdd"{p}'),
    ("Read .claude/skills/tdd{p}", "Read .claude/skills/fa-tdd{p}"),
]
WHOLE_ONLY = ("- `/tdd`{p}", "| `/m`{p} |")  # the whole of an item or cell: punctuation or nothing after it
WHOLE_AFTER = [p for p in AFTER[:-1] if p != ":"]  # a colon-ended item is how routes and paths are listed
# the whole of an item, heading or cell before a colon (likely), or with words after it: never rewritten
WHOLE_COLON = ["- `/tdd`:", "## `/tdd`:", "| `/m`: |", "| `/m`: | the JSON API |"]
WHOLE_NEVER = [*WHOLE_COLON, "- `/tdd` then go", "| `/m` output |"]

LEFT_LIKELY = ["Build it with /tdd{p}", "Then /m{p}", "Use `tdd`{p}"]
LEFT_PLAIN = ["Write the tdd{p}", "Then m{p}"]
NEVER = ["Run /tdd-guide{p}", "Run /tddx{p}", "Run tdd.md{p}", "Run /tdd.md{p}", "Run tdd/{p}", "Run /tdd/x{p}",
         "Run a.tdd.b{p}", "Run https://example.com/tdd{p}", "Run /mx{p}", "Run m.md{p}"]


def cases(pattern, only=None):
    return [(p, pattern.format(p=p)) for p in (only or AFTER)]


class CertainMentionsWithPunctuation(unittest.TestCase):
    def test_a_certain_mention_is_rewritten_whatever_punctuation_follows(self):
        for line, want in REWRITTEN:
            after = WHOLE_AFTER if line in WHOLE_ONLY else AFTER
            for p, text in cases(line, after):
                with self.subTest(text=text):
                    self.assertEqual(SUB(text, "prose"), want.format(p=p))

    def test_the_check_at_page_and_apply_accepts_each_rewrite(self):
        for line, _ in REWRITTEN:
            for _, text in cases(line, WHOLE_AFTER if line in WHOLE_ONLY else AFTER[:-1]):
                with self.subTest(text=text):
                    ok, added = rn.compare_lines(text, SUB(text, "prose"), SUB, M, "markdown")
                    self.assertEqual((ok, added), (True, []))

    def test_a_longer_name_or_a_path_is_never_rewritten(self):
        for line in NEVER:
            for _, text in cases(line):
                with self.subTest(text=text):
                    self.assertEqual(SUB(text, "prose"), text)

    def test_a_whole_item_before_a_colon_or_words_is_never_rewritten(self):
        for text in WHOLE_NEVER:
            with self.subTest(text=text):
                self.assertEqual(SUB(text, "prose"), text)

    def test_a_whole_item_before_a_colon_stays_likely(self):
        for text in WHOLE_COLON:
            with self.subTest(text=text):
                self.assertEqual([x[3] for x in rn.mentions(text, set(M), "markdown", "skill")], [True])

    def test_a_mention_without_a_marking_word_stays_likely(self):
        for line in LEFT_LIKELY:
            for _, text in cases(line):
                with self.subTest(text=text):
                    self.assertEqual(SUB(text, "prose"), text)
                    self.assertEqual([x[3] for x in rn.mentions(text, set(M), "markdown", "skill")], [True])

    def test_a_plain_word_is_neither_rewritten_nor_likely(self):
        for line in LEFT_PLAIN:
            for _, text in cases(line):
                with self.subTest(text=text):
                    self.assertEqual(SUB(text, "prose"), text)
                    self.assertEqual([x[3] for x in rn.mentions(text, set(M), "markdown", "skill")], [False])


class StagedCopyShowsIt(Sandbox):
    BODY = ("Run /tdd, then commit.\n"
            "- `/tdd`.\n"
            "Ask the tdd skill.\n"
            "Build it with /tdd, then run /code-review.\n"
            "Run /tdd-guide.\n"
            "See tdd.md.\n")
    WANT = ("Run /fa-tdd, then commit.\n"
            "- `/fa-tdd`.\n"
            "Ask the fa-tdd skill.\n"
            "Build it with /tdd, then run /code-review.\n"
            "Run /tdd-guide.\n"
            "See tdd.md.\n")

    def test_stage_as_rewrites_a_name_followed_by_punctuation_and_apply_accepts_it(self):
        # Arrange
        self.add_skill("tdd", body=self.BODY)

        # Act
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-tdd", "--skill", "tdd",
                "--as", "fa-tdd")
        stage = self.home / "staging" / "adopt-tdd"
        staged = (stage / "fa-tdd" / "SKILL.md").read_text()
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["tdd"]}))
        self.write_overlap(stage, {"tdd"})
        p = self.apply("adopt-tdd", "--approved-in-chat", "yes")

        # Assert
        self.assertTrue(staged.endswith(self.WANT), staged)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((self.live / "fa-tdd" / "SKILL.md").read_text().endswith(self.WANT))


class StagedOneLetterName(Sandbox):
    def test_a_one_letter_command_before_a_full_stop_is_rewritten_when_invoked(self):
        # Arrange
        self.add_skill("m", body="Then run /m.\nThen /m.\n")

        # Act
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-m", "--skill", "m", "--as", "fa-m")

        # Assert
        text = (self.home / "staging" / "adopt-m" / "fa-m" / "SKILL.md").read_text()
        self.assertTrue(text.endswith("Then run /fa-m.\nThen /m.\n"), text)


if __name__ == "__main__":
    unittest.main()
