"""The history's renames as `stage` and `family stage` use them (caller_edits.history_renames): in history order,
across several entries; never a name a live skill answers to now; under a copy's own names; and kept when a staged
copy is made again."""
import json
import sys

from support import Sandbox, SCRIPTS, write

sys.path.insert(0, str(SCRIPTS))
import caller_edits as ce  # noqa: E402


class Base(Sandbox):
    def setUp(self):
        super().setUp()
        for name in ("aaa", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")

    def overlap(self, stage):
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def chat_adopt(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        self.overlap(stage)
        p = self.apply(f"adopt-{skill}", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)

    def merge(self, unit, new, sources):
        self.stage(unit, new, body="Do both.\n", remove=sources)
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", unit)
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stderr)

    def stage_late(self, body, unit="adopt-late"):
        self.add_skill("late", body=body)
        return self.ok("stage", "--home", self.home, "--live", self.live, "--id", unit, "--skill", "late",
                       "--as", "fa-late")

    def late(self, unit="adopt-late"):
        return (self.home / "staging" / unit / "fa-late" / "SKILL.md").read_text()


class Order(Base):
    def test_renamed_then_merged_away(self):  # a -> b, then b -> c
        self.chat_adopt("aaa")
        self.add_skill("fa-bbb", body="Do bbb.\n")
        self.merge("m1", "fa-ccc", ["fa-aaa", "fa-bbb"])
        self.assertEqual(ce.renamed_since(self.home, set()),
                         [("aaa", "fa-aaa"), ("fa-aaa", "fa-ccc"), ("fa-bbb", "fa-ccc")])
        self.assertEqual(ce.history_renames(self.home)[0], {"aaa": "fa-ccc", "fa-aaa": "fa-ccc", "fa-bbb": "fa-ccc"})
        self.stage_late("Run /aaa first.\n")
        self.assertIn("Run /fa-ccc first.", self.late())

    def test_renamed_and_back(self):  # a -> b, then b -> a
        self.chat_adopt("aaa")
        self.add_skill("fa-bbb", body="Do bbb.\n")
        self.merge("m1", "fa-ccc", ["fa-aaa", "fa-bbb"])
        self.add_skill("fa-ddd", body="Do ddd.\n")
        self.merge("m2", "fa-aaa", ["fa-ccc", "fa-ddd"])
        self.assertEqual(ce.renamed_since(self.home, set()),
                         [("aaa", "fa-aaa"), ("fa-aaa", "fa-ccc"), ("fa-bbb", "fa-ccc"), ("fa-ccc", "fa-aaa"),
                          ("fa-ddd", "fa-aaa")])
        self.assertEqual(ce.history_renames(self.home),
                         ({"aaa": "fa-aaa", "fa-bbb": "fa-aaa", "fa-ccc": "fa-aaa", "fa-ddd": "fa-aaa"}, []))


class Names(Base):
    def test_a_name_a_live_skill_answers_to_now_is_left_out(self):
        self.chat_adopt("aaa")
        self.add_skill("aaa", body="Another skill under the old name.\n")
        self.assertNotIn("aaa", ce.history_renames(self.home)[0])
        self.stage_late("Run /aaa first.\n")
        self.assertIn("Run /aaa first.", self.late())

    def test_the_copys_own_names_win_over_the_historys(self):
        self.chat_adopt("aaa")
        write(self.home / "inbox" / "aaa" / "SKILL.md",
              "---\nname: aaa\ndescription: d\n---\n\n# aaa\n\nRun /aaa first.\n")
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", "adopt-two", "--inbox", "--skill", "aaa",
                "--as", "fa-aaa-two")
        text = (self.home / "staging" / "adopt-two" / "fa-aaa-two" / "SKILL.md").read_text()
        self.assertIn("Run /fa-aaa-two first.", text)

    def test_a_copy_made_again_keeps_its_history_rewrites(self):
        self.chat_adopt("aaa")
        self.add_skill("bbb", body="Do bbb.\n")
        self.stage_late("Run /aaa first.\nThen run /bbb.\n")
        self.assertIn("Run /fa-aaa first.", self.late())
        self.chat_adopt("bbb")  # rewrites the live `late`, so its staged copy is made again at apply
        stage = self.home / "staging" / "adopt-late"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": ["late"]}))
        self.overlap(stage)
        p = self.apply("adopt-late", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (self.live / "fa-late" / "SKILL.md").read_text()
        self.assertIn("Then run /fa-bbb.", text)
        self.assertIn("Run /fa-aaa first.", text)


if __name__ == "__main__":
    import unittest
    unittest.main()
