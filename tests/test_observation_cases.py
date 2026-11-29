"""A case may name the observation it came from. The split keeps such a case visible, so the loop has the signal it
was written for, unless that observation has two or more cases: then exactly one of them is held out."""
import json
import sys
import unittest

from support import SCRIPTS

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import cases  # noqa: E402

PLAIN = ["a", "b", "c", "d", "e"]


class Split(unittest.TestCase):
    def test_a_lone_observation_case_is_always_visible(self):
        obs = {"o1": "3f9a1c0b2e"}
        for i in range(40):
            held = cases.initial_split([*PLAIN, "o1"], f"seed{i}", obs)
            self.assertNotIn("o1", held)

    def test_two_cases_of_one_observation_hold_out_exactly_one(self):
        obs = {"o1": "x1", "o2": "x1", "o3": "x1", "p1": "y2"}
        for i in range(40):
            held = cases.initial_split([*PLAIN, "o1", "o2", "o3", "p1"], f"seed{i}", obs)
            self.assertEqual(len(held & {"o1", "o2", "o3"}), 1)
            self.assertNotIn("p1", held)

    def test_a_later_observation_case_is_placed_without_moving_others(self):
        split = {"seed": "s", "held_out": {"a"}, "visible": {"b", "c"}}
        self.assertEqual(cases.held_out(["a", "b", "c", "o1"], split, {"o1": "x"}), {"a"})
        both = cases.held_out(["a", "b", "c", "o1", "o2"], split, {"o1": "x", "o2": "x"})
        self.assertEqual(len(both & {"o1", "o2"}), 1)
        self.assertIn("a", both)
        recorded = {"seed": "s", "held_out": {"a"}, "visible": {"b", "c", "o1"}}
        self.assertEqual(cases.held_out(["a", "b", "c", "o1", "o2"], recorded, {"o1": "x", "o2": "x"}), {"a", "o2"})

    def test_the_observation_field_is_checked(self):
        base = {"id": "c1", "job": "write", "request": "do it",
                "checklist": [{"id": "f1", "text": "x", "kind": "fact"}]}
        self.assertEqual(cases.case_problems("c1.json", {**base, "observation": "3f9a1c0b2e"}, {"write"}), [])
        for bad in ("", 3, "has space"):
            with self.subTest(bad=bad):
                self.assertTrue(cases.case_problems("c1.json", {**base, "observation": bad}, {"write"}))
        json.dumps(base)
