"""The verifier's consultations counted across units (verify_kept.py): the kept lines are chained by hash, so both
copies edited alike or a line cut from the middle of both is reported; a unit's names are every staged skill, what each
was staged from, and its remove and inbox lists, and a later unit is matched on any of them; only units since the last
applied change to one of those names are shown."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import SCRIPTS, skill_md, write
import sys

sys.path.insert(0, str(SCRIPTS))
import verify_kept as vk  # noqa: E402


class Kept(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        patcher = mock.patch.object(vk, "summary", return_value=(1, 0, ["too-specific"]))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def unit(self, unit, skills=(), staged_from=None, remove=(), inbox=()):
        stage = self.home / "staging" / unit
        write(stage / "UNIT.json", json.dumps({"kind": "improvement", "remove": list(remove), "inbox": list(inbox)}))
        for name in skills:
            write(stage / name / "SKILL.md", skill_md(name))
        if staged_from:
            write(vk.staged_from_file(self.home, unit), json.dumps(staged_from))
        return stage

    def keep(self, unit, **names):
        import shutil
        self.unit(unit, **names)
        line = vk.keep(self.home, unit, "Drop it.")
        shutil.rmtree(self.home / "staging" / unit)  # as abandon does next
        return line

    def rewrite_both(self, change):
        for f in vk.files(self.home):
            found = [json.loads(l) for l in f.read_text().splitlines()]
            f.write_text("".join(json.dumps(x) + "\n" for x in change(found)))

    def assert_reported(self, why):
        with self.assertRaises(SystemExit) as caught:
            vk.read(self.home)
        self.assertIn(why, str(caught.exception))


class Chained(Kept):
    def test_both_copies_edited_alike_are_reported(self):
        self.keep("improve-a", skills=["fa-a"])
        self.rewrite_both(lambda found: [{**found[0], "consultations": 0}])
        self.assert_reported("does not follow")

    def test_a_line_cut_from_the_middle_of_both_copies_is_reported(self):
        for unit in ("improve-a", "improve-b", "improve-c"):
            self.keep(unit, skills=["fa-a"])
        self.rewrite_both(lambda found: [found[0], found[2]])
        self.assert_reported("line 2 does not follow")

    def test_both_copies_emptied_of_their_only_line_cannot_be_told_and_say_so(self):
        self.keep("improve-a", skills=["fa-a"])
        self.rewrite_both(lambda found: [])
        self.assertEqual(vk.read(self.home), [])  # what local files cannot show; the docstring says so
        self.assertIn("cannot show", vk.__doc__)

    def test_copies_that_differ_are_reported(self):
        self.keep("improve-a", skills=["fa-a"])
        vk.files(self.home)[1].write_text("")
        self.assert_reported("differ")


class Names(Kept):
    def test_every_staged_skill_is_a_name_of_the_unit(self):
        line = self.keep("improve-pair", skills=["fa-a", "fa-b"])
        self.assertEqual(line["names"], ["fa-a", "fa-b"])

    def test_what_a_skill_was_staged_from_and_the_remove_and_inbox_lists_are_names(self):
        line = self.keep("merge-x", skills=["fa-new"], staged_from={"fa-new": "old-name"}, remove=["fa-gone"],
                         inbox=["fa-in"])
        self.assertEqual(line["names"], ["fa-gone", "fa-in", "fa-new", "old-name"])

    def test_a_later_unit_staging_the_skill_under_another_name_is_matched(self):
        self.keep("improve-a", skills=["fa-a"])
        self.unit("rename-a", skills=["fa-renamed"], staged_from={"fa-renamed": "fa-a"})
        self.assertEqual([x["unit"] for x in vk.other_units(self.home, "rename-a")], ["improve-a"])

    def test_a_later_unit_removing_the_skill_is_matched(self):
        self.keep("improve-a", skills=["fa-a"])
        self.unit("merge-a", skills=["fa-merged"], remove=["fa-a"])
        self.assertEqual([x["unit"] for x in vk.other_units(self.home, "merge-a")], ["improve-a"])

    def test_the_second_of_two_staged_skills_is_matched(self):
        self.keep("improve-pair", skills=["fa-a", "fa-b"])
        self.unit("improve-b", skills=["fa-b"])
        self.assertEqual([x["unit"] for x in vk.other_units(self.home, "improve-b")], ["improve-pair"])

    def test_a_unit_about_other_skills_is_not_shown(self):
        self.keep("improve-a", skills=["fa-a"])
        self.unit("improve-other", skills=["fa-other"])
        self.unit("improve-b", skills=["fa-b"])
        self.assertEqual(vk.other_units(self.home, "improve-b"), [])

    def test_a_staged_unit_with_a_shared_name_is_shown_as_still_staged(self):
        self.unit("improve-a", skills=["fa-a"])
        self.unit("improve-a-two", skills=["fa-a"])
        found = vk.other_units(self.home, "improve-a-two")
        self.assertEqual([(x["unit"], x["abandoned"]) for x in found], [("improve-a", False)])


class Since(Kept):
    def test_only_units_kept_since_the_last_applied_change_are_shown(self):
        self.keep("improve-a", skills=["fa-a"])
        stamp = vk.read(self.home)[0]["at"]
        self.unit("improve-a-two", skills=["fa-a"])
        with mock.patch.object(vk, "last_change", return_value=stamp + "Z"):
            self.assertEqual(vk.other_units(self.home, "improve-a-two"), [])
        with mock.patch.object(vk, "last_change", return_value=""):
            self.assertEqual(len(vk.other_units(self.home, "improve-a-two")), 1)

    def test_a_later_change_to_another_name_of_the_unit_hides_nothing(self):
        # The reviewer's case: fa-old's unit was abandoned; then fa-new went live; now a merge stages fa-merged from
        # both. fa-new's later adoption does not hide fa-old's consultations: only a change to a shared name does.
        self.keep("improve-old", skills=["fa-old"])
        abandoned = vk.read(self.home)[0]["at"]
        later = abandoned + "Z"
        self.unit("merge-x", skills=["fa-merged"], staged_from={"fa-merged": "fa-old"}, remove=["fa-old", "fa-new"])
        entries = [(None, {"state": "complete", "added": "fa-new", "completed": later})]
        with mock.patch("history.all_entries", return_value=entries):
            self.assertEqual([x["unit"] for x in vk.other_units(self.home, "merge-x")], ["improve-old"])
        entries = [(None, {"state": "complete", "added": "fa-old", "completed": later})]
        with mock.patch("history.all_entries", return_value=entries):
            self.assertEqual(vk.other_units(self.home, "merge-x"), [])  # fa-old itself changed since

    def test_the_last_change_is_the_latest_complete_entry_adding_one_of_the_names(self):
        entries = [(None, {"state": "complete", "added": "fa-a", "completed": "2026-01-02"}),
                   (None, {"state": "complete", "added": "fa-other", "completed": "2026-05-01"}),
                   (None, {"state": "started", "added": "fa-a", "completed": "2026-06-01"}),
                   (None, {"state": "complete", "added": "old-name", "completed": "2026-03-01"})]
        with mock.patch("history.all_entries", return_value=entries):
            self.assertEqual(vk.last_change(self.home, {"fa-a", "old-name"}), "2026-03-01")
            self.assertEqual(vk.last_change(self.home, {"fa-none"}), "")


class StagedFrom(unittest.TestCase):
    def test_stage_notes_what_each_skill_was_staged_from(self):
        import stage_cmd
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            stage_cmd.note_source(home, "u", "fa-new", "fa-old")
            stage_cmd.note_source(home, "u", "fa-b", "fa-b")
            self.assertEqual(json.loads(vk.staged_from_file(home, "u").read_text()), {"fa-new": "fa-old", "fa-b": "fa-b"})


if __name__ == "__main__":
    unittest.main()
