"""Rename chains are followed in history order (caller_edits.to_live): a name a later unit reuses resolves to what is
live now, never to a loop or to "gone"."""
import json
import sys

from support import SCRIPTS, Sandbox, write

sys.path.insert(0, str(SCRIPTS))
import caller_edits as ce  # noqa: E402

ASK = 'Call the Skill tool with "aaa".\n'


class ToLive(Sandbox):
    def live_now(self, *names):
        for n in names:
            self.add_skill(n)

    def test_a_name_renamed_away_and_back(self):
        self.live_now("a")
        found, gone = ce.to_live(self.home, [("a", "b"), ("b", "a")])
        self.assertEqual((found, gone), ({"b": "a"}, []))

    def test_a_merge_reusing_a_name_an_earlier_merge_took_away(self):
        self.live_now("fa-a")
        renamed = [("fa-a", "fa-c"), ("fa-b", "fa-c"), ("fa-c", "fa-a"), ("fa-d", "fa-a")]
        found, gone = ce.to_live(self.home, renamed)
        self.assertEqual(found, {"fa-b": "fa-a", "fa-c": "fa-a", "fa-d": "fa-a"})
        self.assertEqual(gone, [])

    def test_a_chain_ending_where_nothing_is_live_is_gone(self):
        self.live_now("x")
        self.assertEqual(ce.to_live(self.home, [("a", "b"), ("b", "c")]), ({}, ["c"]))

    def test_renamed_since_is_in_history_order(self):
        self.add_skill("aaa")
        self.add_skill("other")
        self.add_skill("zzz")
        self.stage("one", "fa-aaa", body="Do the thing.\n", remove=["aaa"])
        self.assertEqual(self.apply("one", "--approved-in-chat", "yes").returncode, 0)
        self.assertEqual(ce.renamed_since(self.home, set()), [("aaa", "fa-aaa")])


class ReusedNameAtApply(Sandbox):
    """A staged adoption whose source a merge reusing a name rewrote since: it is applied, not refused."""

    def setUp(self):
        super().setUp()
        for name in ("aaa", "bbb", "other", "zzz"):
            self.add_skill(name, body=f"Do {name}.\n")
        self.add_skill("ask", body=ASK)

    def adopt_staged(self, skill):
        self.ok("stage", "--home", self.home, "--live", self.live, "--id", f"adopt-{skill}", "--skill", skill,
                "--as", f"fa-{skill}")
        stage = self.home / "staging" / f"adopt-{skill}"
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [skill]}))
        write(stage / "OVERLAP.json", json.dumps({"closest": [
            {"skill": n, "verdict": "distinct", "evidence": "x"} for n in ("other", "zzz")]}))

    def merge(self, unit, new, sources):
        self.stage(unit, new, body="Do both.\n", remove=sources)
        self.ok("callers", "--home", self.home, "--live", self.live, "--id", unit)
        self.assertEqual(self.apply_reviewed(unit).returncode, 0)

    def test_a_merge_that_reuses_the_name_an_earlier_merge_took_away(self):
        self.adopt_staged("ask")
        self.adopt_staged("aaa")
        self.assertEqual(self.apply("adopt-aaa", "--approved-in-chat", "yes").returncode, 0)  # aaa -> fa-aaa
        self.add_skill("fa-bbb", body="Do bbb.\n")
        self.merge("m1", "fa-ccc", ["fa-aaa", "fa-bbb"])  # fa-aaa -> fa-ccc
        self.add_skill("fa-ddd", body="Do ddd.\n")
        self.merge("m2", "fa-aaa", ["fa-ccc", "fa-ddd"])  # fa-ccc -> fa-aaa: the name comes back
        p = self.apply("adopt-ask", "--approved-in-chat", "yes")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"fa-aaa"', (self.live / "fa-ask" / "SKILL.md").read_text())
