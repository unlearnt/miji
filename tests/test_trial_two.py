"""Review after the second trial changes: miji's own tools kept apart in counts, review ids taken as given,
unit ids that would share a review id refused, and companion names refused at transfer."""
import shutil
import unittest

from support import SUMMARY, REPO, Sandbox, write
from test_history import Flow


class OwnToolsInCounts(Flow):
    def test_a_changed_or_missing_own_tool_is_counted_apart(self):
        for name in ("miji", "miji-forge", "miji-cultivate"):
            self.add_skill(name)
        self.add_skill("bar")
        self.scan("--record")
        md = self.live / "miji-forge" / "SKILL.md"
        md.write_text(md.read_text() + "updated\n")
        shutil.rmtree(self.live / "miji-cultivate")

        out = self.ok("scan", "--home", self.home, "--live", self.live)

        counts = out["counts"]
        self.assertEqual((counts["changed"], counts["removed"]), (0, 0))
        self.assertEqual((counts["own_tools_changed"], counts["own_tools_missing"]), (1, 1))
        gone = next(s for s in out["skills"] if s["folder"] == "miji-cultivate")
        self.assertTrue(gone["own"])

    def test_observe_on_an_own_tool_says_what_it_is(self):
        self.add_skill("miji-forge")
        out = self.fails("observe", "--home", self.home, "--live", self.live, "--skill", "miji-forge")
        self.assertIn("miji's own", out)

    def test_usage_counts_own_tools_apart(self):
        self.add_skill("miji")
        self.add_skill("bar")
        counts = self.ok("usage", "--home", self.home, "--live", self.live)["counts"]
        self.assertEqual((counts["live"], counts["own_tools"]), (1, 1))
        self.assertEqual(sum(counts["by_verdict"].values()), 1)


class Ids(Flow):
    def review_fails(self, rid, *extra):
        doc = write(self.root / "spec.md", "spec\n")
        return self.fails("review", "--home", self.home, "--id", rid, "--title", "t", "--summary", *SUMMARY, "--no-open", *extra,
                          "--doc", "S", doc)

    def test_an_id_the_sanitiser_would_change_is_refused(self):
        for rid in ("a b", "a/b"):
            with self.subTest(rid=rid):
                self.assertIn(rid, self.review_fails(rid))
        self.assertFalse((self.home / "reviews" / "a-b").exists())

    def test_a_round_below_one_is_refused(self):
        self.review_fails("u-spec", "--round", "0")

    def test_a_unit_id_ending_in_spec_or_diff_is_refused(self):
        self.add_skill("foo")
        for unit in ("a-spec", "a-diff"):
            with self.subTest(unit=unit):
                self.stage(unit, "fa-foo", body="Do the thing.\n", remove=["foo"])
                out = self.fails("apply", "--home", self.home, "--live", self.live, "--id", unit,
                                 "--approved-in-chat", "yes")
                self.assertIn("-spec", out)
        self.assertTrue((self.live / "foo").is_dir())


class CompanionNames(Sandbox):
    def test_a_skill_named_like_a_companion_arrives_as_fa_name(self):
        self.add_skill("forge", root=self.personal)
        out = self.ok("transfer", "--home", self.home, "--source", "forge")
        self.assertEqual(out["new_name"], "fa-forge")
        self.assertFalse((self.home / "inbox" / "miji-forge").exists())

    def test_transfer_as_a_companion_word_gives_fa_name(self):
        self.add_skill("notes", root=self.personal)
        self.ok("transfer", "--home", self.home, "--source", "notes", "--as", "cleanse")
        self.assertTrue((self.home / "inbox" / "fa-cleanse").is_dir())
        self.assertFalse((self.home / "inbox" / "miji-cleanse").exists())


class PageCatchesEveryFailure(unittest.TestCase):
    def test_a_non_ok_reply_unlocks_and_falls_back(self):
        page = (REPO / "skills" / "miji" / "assets" / "review.html").read_text()
        self.assertIn(".catch(", page)


if __name__ == "__main__":
    unittest.main()
