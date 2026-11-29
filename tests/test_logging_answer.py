"""Usage logging from the first run: the person is asked once per machine, the answer is kept in MIJIDIR/local/,
scan reports logging: {asked, on} with `on` read from the skills, and a yes stamps every editable skill and checks
one logged call, taking the lines out again when the call is not logged."""
import json
import os
import shutil

from support import Sandbox, in_layouts, skill_md

QUESTION = "Turn usage logging on? One line goes into every skill and is committed; your log stays here."


@in_layouts(".opencode")
class Answer(Sandbox):
    def setUp(self):
        super().setUp()
        self.install_miji()
        self.add_skill("foo")
        self.add_skill("bar")

    def answer(self, answer, *, said="yes please", env=None):
        args = ("logging", "--home", self.home, "--live", self.live, "--answer", answer, "--question", QUESTION,
                "--approved-in-chat", said)
        if env is None:
            return self.ok(*args)
        self.env = env
        return self.tool(*args)

    def logging(self):
        return self.ok("scan", "--home", self.home, "--live", self.live)["logging"]

    def test_not_asked_until_the_answer_is_recorded(self):
        self.assertEqual(self.logging(), {"asked": False, "on": False})

    def test_yes_stamps_every_editable_skill_and_checks_one_call(self):
        out = self.answer("yes")

        self.assertEqual((out["asked"], out["on"]), (True, True))
        self.assertEqual(sorted(out["stamped"]), ["bar", "foo"])
        self.assertIn(out["checked"], ("bar", "foo"))
        self.assertIn(out["checked"], (self.home / "local" / "usage.jsonl").read_text())
        self.assertEqual(self.logging(), {"asked": True, "on": True})
        self.assertNotIn("miji:log", (self.live / "miji" / "SKILL.md").read_text())
        record = json.loads((self.home / "local" / "logging.json").read_text())
        self.assertEqual((record["answer"], record["question"], record["approved_in_chat"]),
                         ("yes", QUESTION, "yes please"))

    def test_no_is_recorded_and_changes_no_skill(self):
        before = (self.live / "foo" / "SKILL.md").read_bytes()
        out = self.answer("no", said="no thanks")
        self.assertEqual((out["asked"], out["on"]), (True, False))
        self.assertEqual((self.live / "foo" / "SKILL.md").read_bytes(), before)
        self.assertEqual(self.logging(), {"asked": True, "on": False})

    def test_on_is_read_from_the_skills_not_the_answer(self):
        self.answer("yes")
        self.ok("stamp", "--live", self.live, "--remove")
        self.assertEqual(self.logging(), {"asked": True, "on": False})

    def test_when_the_call_is_not_logged_the_lines_come_out_again(self):
        bare = self.root / "bin"
        bare.mkdir()
        for tool in ("dirname",):
            os.symlink(shutil.which(tool), bare / tool)
        p = self.answer("yes", env={**self.env, "PATH": str(bare)})

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("does not work here", p.stdout)
        self.assertNotIn("miji:log", (self.live / "foo" / "SKILL.md").read_text())
        self.assertTrue(json.loads((self.home / "local" / "logging.json").read_text())["answer"] == "yes")

    def test_refusals(self):
        for extra, needle in ((("--answer", "maybe"), "answer"),):
            with self.subTest(extra=extra):
                self.assertIn(needle, self.fails("logging", "--home", self.home, "--live", self.live, *extra,
                                                 "--question", QUESTION, "--approved-in-chat", "yes"))
        for question, said in (("", "yes"), (QUESTION, "  ")):
            with self.subTest(question=question, said=said):
                self.assertIn("--approved-in-chat", self.fails(
                    "logging", "--home", self.home, "--live", self.live, "--answer", "yes",
                    "--question", question, "--approved-in-chat", said))
        self.assertFalse((self.home / "local" / "logging.json").exists())
        shutil.rmtree(self.live / "miji")
        self.assertIn("install", self.fails("logging", "--home", self.home, "--live", self.live, "--answer", "yes",
                                            "--question", QUESTION, "--approved-in-chat", "yes").lower())

    def test_nothing_to_stamp_yet_is_said_and_the_answer_kept(self):
        for name in ("foo", "bar"):
            shutil.rmtree(self.live / name)
        out = self.answer("yes")
        self.assertFalse(out["on"])
        self.assertIn("Not on yet", out["problem"])
        self.assertEqual(self.logging(), {"asked": True, "on": False})
