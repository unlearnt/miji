"""A family's overlap record may hold member-to-member pairs, each with its verdict and evidence and, when a pair
that is not `distinct` is kept side by side (a merge would change what a member does for callers outside the
unit), the reason. The page shows them and each member's entry keeps its pairs; neighbours outside the family are
still required, each `distinct`."""
import json

from support import write
from test_family import FamilyFlow

REASON = "fa-plan is called by six other skills that rely on what it does now."


class Pairs(FamilyFlow):
    MEMBERS = ("plan", "code-review", "code")

    def setUp(self):
        super().setUp()
        self.family(*self.MEMBERS)
        self.overlap()

    def with_pairs(self, pairs):
        path = self.home / "staging" / "fam" / "OVERLAP.json"
        write(path, json.dumps({**json.loads(path.read_text()), "pairs": pairs}))

    def pair(self, verdict="partial", **extra):
        return {"skills": ["fa-plan", "fa-code-review"], "verdict": verdict, "evidence": "both plan a review", **extra}

    def page_fails(self):
        return self.fails("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "Family",
                          "--summary", "a", "b", "c", "--no-open")

    def test_a_pair_kept_side_by_side_with_its_reason_is_shown_and_recorded(self):
        self.with_pairs([self.pair(reason=REASON), self.pair("distinct", skills=["fa-code", "fa-plan"])])
        self.approve()
        self.assertIn("six other skills", (self.home / "reviews" / "fam-diff" / "r1.html").read_text())
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        entry = next(e for e in self.entries() if self.record(e)["id"] == "fam-fa-plan")
        kept = self.record(entry)["approval"]["overlap_in_family"]
        self.assertEqual([x["verdict"] for x in kept], ["partial", "distinct"])
        self.assertEqual(kept[0]["reason"], REASON)

    def test_a_pair_that_is_not_distinct_needs_its_reason(self):
        self.with_pairs([self.pair()])
        self.assertIn("reason", self.page_fails())

    def test_a_pair_names_two_members(self):
        self.with_pairs([self.pair("distinct", skills=["fa-plan", "other"])])
        self.assertIn("two different members", self.page_fails())

    def test_neighbours_outside_are_still_each_distinct(self):
        path = self.home / "staging" / "fam" / "OVERLAP.json"
        data = json.loads(path.read_text())
        data["members"]["fa-plan"]["closest"][0]["verdict"] = "partial"
        write(path, json.dumps({**data, "pairs": [self.pair(reason=REASON)]}))
        self.approve()
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("not a simple adoption", p.stderr)
