"""The skill-text guard (tests/skilltext.py): no code block of any kind and no inline code span tells the agent to
run a program other than miji's own command (a step a script should own), and miji's own command is never followed
by a shell operator. Each form has a failing example, and the shipped text passes."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import skilltext
from support import write

FORMS = {
    "inline": "Then `cp -R a b`.\n",
    "bash block": "```bash\nrm -rf MIJIDIR/staging/u\n```\n",
    "untyped block": "```\ngit diff --no-index a b\n```\n",
    "text block": "```text\nmkdir out\n```\n",
    "zsh block": "```zsh\nnpm test\n```\n",
    "tilde block": "~~~\ncargo test\n~~~\n",
    "indented block": "Run this:\n\n    git pull\n",
    "variable prefix": "`PYTHONPATH=/x python3 run.py`\n",
    "&& after miji": "`PY TOOL scan --home MIJIDIR --live LIVE && rm x`\n",
    "; after miji": "```bash\nPY TOOL scan --home MIJIDIR; touch x\n```\n",
    "pipe after miji": "`PY TOOL scan --home MIJIDIR | tee out`\n",
    "$( after miji": "`PY TOOL scan --home $(pwd)`\n",
    "redirect after miji": "`PY TOOL scan --home MIJIDIR > out.json`\n",
    "pipe without spaces": "```bash\nPY TOOL scan --home MIJIDIR|tee out\n```\n",
    "& in the background": "```bash\nPY TOOL scan --home MIJIDIR &\n```\n",
    "&& in a block": "```bash\nPY TOOL scan --home MIJIDIR && PY TOOL apply\n```\n",
    "$( inside double quotes": "```bash\nPY TOOL review --title \"$(touch x)\"\n```\n",
    "backticks inside double quotes": "~~~\nPY TOOL review --title \"`touch x`\"\n~~~\n",
    "redirect without spaces": "```bash\nPY TOOL scan --home MIJIDIR>out\n```\n",
    "stderr redirect": "```bash\nPY TOOL scan --home MIJIDIR 2>/dev/null\n```\n",
    "input redirect": "```bash\nPY TOOL apply --id x --approved-in-chat - <words.txt\n```\n",
    "operator on a continued line": "```bash\nPY TOOL scan --home MIJIDIR \\\n  --live LIVE | tee out\n```\n",
    "; on a continued line": "```bash\nPY TOOL scan --home MIJIDIR \\\n  ; rm -rf x\n```\n",
    "PY another script": "```bash\nPY other.py --x\n```\n",
    "PY -c": "```bash\nPY -c 'import os'\n```\n",
    "$PY": "```bash\n$PY TOOL scan\n```\n",
    "an unknown program in a block": "```bash\nfrobnicate --all\n```\n",
    "a word in a block": "```\nhello world\n```\n",
    "an operator hidden in an option": "`PY TOOL scan --home [x; rm y]`\n",
    "an operator hidden in a placeholder": "`PY TOOL scan --home <a;b>`\n",
    "<code> span": "Then <code>cp -R a b</code>.\n",
    "./x span": "Then run `./build`.\n",
    "a word followed by a flag": "Then `frobnicate --all`.\n",
    "a word followed by a path": "Then `frobnicate out/x`.\n",
    "a known program with a word": "Then `npm test`.\n",
    "$PY span": "Then `$PY TOOL scan`.\n",
    "an operator in a shorthand span": "`test --plan | tee x`\n",
    "a shell block typed markdown": "```markdown\n# Notes\nrm -rf build/\n```\n",
    "a shell block typed json": "```json\ncurl https://example.invalid/x\n```\n",
    "a shell block typed yaml": "```yaml\n./deploy.sh --now\n```\n",
    "a shell block typed toml": "```toml\nnpm test\n```\n",
    "a here-document not listed": "```bash\nPY LIVE/miji/scripts/log_use.py x --note - <<'NOTE'\nline\nNOTE\n```\n",
}


class Guard(unittest.TestCase):
    def found(self, text):
        with tempfile.TemporaryDirectory() as t:
            write(Path(t) / "x" / "SKILL.md", text)
            return skilltext.problems(Path(t))

    def test_the_shipped_skills_give_no_shell_step(self):
        self.assertEqual(skilltext.problems(), [])

    def test_each_form_is_found(self):
        for label, text in FORMS.items():
            with self.subTest(label):
                self.assertTrue(self.found(text), label)

    def test_mijis_own_commands_pass(self):
        self.assertEqual(self.found(
            "Try `python3 --version`, then `py -3 --version`; `PY TOOL loop round … [--aims-at <ids>]`.\n"
            "```bash\nPY TOOL scan --home MIJIDIR --live LIVE \\\n  --record\n"
            "PY TOOL review --title \"a b c\" --answer <yes|no>   # a comment; or | here\n"
            "PY LIVE/miji/scripts/log_use.py x --note <a note>\n```\n"
            "```json\n{\"a\": \"x | y; $(z)\"}\n```\n```markdown\n# Page\nRemoving the folder is a phrase here.\n| --- | --- |\n- a list item --like this\n```\n"
            "Shorthand `test --plan`, `review --summary`, paths `../SKILL.md` and `PROJECT/<dot folder>/skills`, "
            "the interpreter `py -3`, a setting `OPENCODE_DISABLE_CLAUDE_CODE=1`.\n"), [])

    def test_a_block_that_is_not_commands_passes_only_when_listed_with_why(self):
        text = "```\nhistory/<entry>/\n  ENTRY.json  the record\n```\n"
        self.assertTrue(self.found(text))
        with mock.patch.dict(skilltext.NOT_COMMANDS, {("x/SKILL.md", "history/<entry>/"): "a folder layout"}):
            self.assertEqual(self.found(text), [])

    def test_every_exception_has_a_reason_and_is_still_needed(self):
        for (rel, text), why in skilltext.NOT_COMMANDS.items():
            self.assertTrue(why.strip(), rel)
            self.assertIn(text.split(" \\")[0][:40], (skilltext.SKILL_TEXT / rel).read_text().replace("\\\n  ", " "),
                          (rel, text))

    def test_miji_command_names_are_the_organizers(self):
        self.assertIn("stage", skilltext.subcommands())
        self.assertIn("test", skilltext.subcommands())


if __name__ == "__main__":
    unittest.main()
