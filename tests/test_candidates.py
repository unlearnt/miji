"""`candidates table`: weighted totals for skills found outside, computed from the selection rubric as the project
has it (edited weights included), written to staging/<id>/CANDIDATES.md with each score per criterion."""
import json

from support import Sandbox, in_layouts, write

SELECTION = "rubric-selecting-outside-skills.md"
CRITERIA = ("stars", "last-update", "license", "publisher", "fit", "size", "risk")


def candidate(name, score, decision="take", **override):
    scores = {c: score for c in CRITERIA}
    scores.update(override)
    return {"name": name, "link": f"https://example.org/{name}", "facts": {c: f"{c} fact" for c in CRITERIA},
            "scores": scores, "decision": decision, "reason": "It covers the job well enough."}


@in_layouts(".opencode")
class CandidatesTable(Sandbox):
    UNIT = "cultivate-notes"

    def scores(self, *candidates):
        return write(self.root / "scores.json", json.dumps({"for": "fa-notes", "candidates": list(candidates)}))

    def table(self, path):
        return self.ok("candidates", "table", "--home", self.home, "--id", self.UNIT, "--scores", path)

    def set_weights(self, weights):
        self.ok("rubric", "show", "--kind", "selection", "--home", self.home)
        path = self.home / SELECTION
        out = []
        for line in path.read_text().splitlines():
            cells = line.split("|")
            if len(cells) == 6 and cells[1].strip() in weights:
                cells[3] = f" {weights[cells[1].strip()]} "
            out.append("|".join(cells))
        path.write_text("\n".join(out) + "\n")

    def test_totals_follow_the_base_weights(self):
        out = self.table(self.scores(candidate("one", 5), candidate("two", 2, "skip", risk=0)))
        base = {"stars": 2, "last-update": 2, "license": 3, "publisher": 2, "fit": 4, "size": 2, "risk": 5}
        most = 5 * sum(base.values())
        rows = {c["name"]: c for c in out["candidates"]}
        self.assertEqual((rows["one"]["total"], rows["one"]["most"]), (most, most))
        self.assertEqual(rows["two"]["total"], 2 * (sum(base.values()) - base["risk"]))
        self.assertEqual([c["name"] for c in out["candidates"]], ["one", "two"])

    def test_edited_weights_change_the_totals_and_the_order(self):
        self.set_weights({"stars": 10, "risk": 0, "fit": 1})
        a = candidate("stars-only", 0, stars=5)
        b = candidate("safe-only", 0, risk=5)
        out = self.table(self.scores(b, a))
        rows = {c["name"]: c for c in out["candidates"]}
        self.assertEqual(rows["stars-only"]["total"], 50)
        self.assertEqual(rows["safe-only"]["total"], 0)
        self.assertEqual(out["candidates"][0]["name"], "stars-only")
        self.assertEqual(rows["stars-only"]["most"], 5 * (10 + 2 + 3 + 2 + 1 + 2 + 0))

    def test_the_page_file_shows_each_score_and_the_decision_line(self):
        out = self.table(self.scores(candidate("one", 4), candidate("two", 1, "skip")))
        md = (self.home / "staging" / self.UNIT / "CANDIDATES.md").read_text()
        self.assertEqual(out["file"], str(self.home / "staging" / self.UNIT / "CANDIDATES.md"))
        self.assertIn("Decision: take", md)
        self.assertIn("Decision: skip", md)
        self.assertIn("| stars | 2 | stars fact | 4 | 8 |", md)
        self.assertIn(out["rubric_hash"], md)

    def test_bad_scores_are_refused(self):
        for bad, word in ((candidate("x", 6), "0 to 5"), (candidate("x", 3, decision="maybe"), "decision"),
                          ({**candidate("x", 3), "scores": {"stars": 1}}, "score"),
                          ({**candidate("x", 3), "facts": {}}, "fact"),
                          ({**candidate("x", 3), "scores": {**candidate("x", 3)["scores"], "vibes": 2}}, "vibes")):
            with self.subTest(word=word):
                out = self.fails("candidates", "table", "--home", self.home, "--id", self.UNIT,
                                 "--scores", self.scores(bad))
                self.assertIn(word, out)
        self.assertIn("JSON", self.fails("candidates", "table", "--home", self.home, "--id", self.UNIT,
                                         "--scores", write(self.root / "x.json", "{nope")))


class CandidateEdges(Sandbox):
    UNIT = "cultivate-notes"

    def run_table(self, *candidates, unit=None):
        path = write(self.root / "scores.json", json.dumps({"for": "fa-notes", "candidates": list(candidates)}))
        return self.tool("candidates", "table", "--home", self.home, "--id", unit or self.UNIT, "--scores", path)

    def test_scores_must_be_whole_numbers_from_0_to_5(self):
        for bad in (-1, 2.0, True, "3", None):
            with self.subTest(score=bad):
                p = self.run_table(candidate("x", 3, stars=bad))
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("0 to 5", p.stderr)

    def test_duplicate_names_are_refused(self):
        p = self.run_table(candidate("x", 3), candidate("x", 2))
        self.assertIn("twice", p.stderr)

    def test_a_real_units_folder_or_a_bad_id_is_refused(self):
        write(self.home / "staging" / "improve-foo" / "UNIT.json", "{}")
        self.assertIn("unit", self.run_table(candidate("x", 3), unit="improve-foo").stderr)
        for bad in ("../x", "a/b", "x-diff"):
            with self.subTest(unit=bad):
                self.assertNotEqual(self.run_table(candidate("x", 3), unit=bad).returncode, 0)

    def test_cells_are_escaped(self):
        c = candidate("<b>x</b>", 3)
        c["facts"]["stars"] = "a | b <script>alert(1)</script> *big* [link](http://e)"
        c["reason"] = "line one\n## not a heading"
        p = self.run_table(c)
        self.assertEqual(p.returncode, 0, p.stderr)
        md = (self.home / "staging" / self.UNIT / "CANDIDATES.md").read_text()
        for raw in ("<script>", "<b>", "*big*", "[link](", "\n## not a heading"):
            self.assertNotIn(raw, md)
        self.assertIn("a \\| b", md)
