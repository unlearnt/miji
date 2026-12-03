"""Origins (GLOSSARY: Origin): where each skill in the manual came from, replayed from the history. One origin per
skill that went into it: a source at a commit, a local folder with the digest of the copy taken, a draft written
with the person, or a skill already in the project. A merged-away skill passes its origins on; a restore brings
its own back. `origins` prints them and `catalog-data` uses the same data. Local git repositories stand in for
remote ones."""
import json
import shutil

from support import SCRIPTS, SUMMARY, in_layouts, write
from test_sources import SourceFlow

import sys
sys.path.insert(0, str(SCRIPTS))
sys.dont_write_bytecode = True
import organizer as o  # noqa: E402


class OriginsFlow(SourceFlow):
    def origins(self, skill=None):
        extra = ("--skill", skill) if skill else ()
        return self.ok("origins", "--home", self.home, "--live", self.live, *extra)["skills"]

    def kinds(self, skill):
        return [x["kind"] for x in self.origins()[skill]]

    def adopt_item(self, item, name=None):
        """Adopt an inbox item as it arrived, renamed to fa-<name>, through both reviews."""
        name = name or o.adopted_name(item)
        stage = self.home / "staging" / f"adopt-{name}"
        shutil.copytree(self.home / "inbox" / item, stage / name)
        md = stage / name / "SKILL.md"
        md.write_text(md.read_text().replace(f"name: {item}", f"name: {name}", 1) + "Adopted with a change.\n")
        write(stage / "UNIT.json", json.dumps({"kind": "adoption", "remove": [], "inbox": [item]}))
        write(stage / "SPEC.md", "# Spec\n")
        self.write_overlap(stage, {item})
        p = self.apply_reviewed(f"adopt-{name}")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout)["entry"]

    def personal_skill(self, name="bar", body="Personal steps.\n"):
        self.add_skill(name, root=self.personal, body=body)
        return self.personal / name

    def transfer(self, name="bar"):
        return self.ok("transfer", "--home", self.home, "--source", name)

    def take_alpha(self):
        self.add()
        return self.source("take", "demo", "--skill", "skills/alpha")

    def forge(self, name="fa-draft"):
        self.add_skill(name, root=self.home / "inbox", body="Drafted with the person.\n")
        write(self.home / "inbox" / f"{name}.origin.json", json.dumps({"origin": "forged", "is_local": False}))

    def merge(self, unit, into, remove=(), inbox=()):
        self.stage(unit, into, remove=list(remove), inbox=list(inbox), kind="merge")
        p = self.apply_reviewed(unit)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout)["entry"]


@in_layouts(".agents")
class EachKind(OriginsFlow):
    def test_a_skill_adopted_in_place_was_already_in_the_project(self):
        entry = self.adopt("foo")["entry"]
        self.assertEqual(self.origins()["fa-foo"], [{"n": 1, "kind": "in-project", "skill": "foo", "entry": entry}])

    def test_a_transfer_from_a_personal_folder_keeps_the_folder_and_its_digest(self):
        folder = self.personal_skill()
        self.transfer()
        entry = self.adopt_item("fa-bar")
        found = self.origins()["fa-bar"]
        self.assertEqual([{k: v for k, v in x.items() if k != "local_key"} for x in found],
                         [{"n": 1, "kind": "local", "place": "a personal skills folder", "folder_name": "bar",
                           "digest": o.digest(folder), "item": "fa-bar", "entry": entry}])
        self.assertRegex(found[0]["local_key"], "^[0-9a-f]{16}$")  # where it is: on this machine only, under local/

    def test_a_source_take_keeps_the_source_path_commit_and_license_line(self):
        took = self.take_alpha()
        self.adopt_item("alpha")
        (found,) = self.origins()["fa-alpha"]
        self.assertEqual({k: found[k] for k in ("kind", "source", "address", "path", "commit", "license_line")},
                         {"kind": "source", "source": "demo", "address": "~/remote", "path": "skills/alpha",
                          "commit": took["origin"]["commit"], "license_line": "MIT"})

    def test_a_draft_written_with_the_person(self):
        self.forge()
        self.adopt_item("fa-draft")
        self.assertEqual(self.kinds("fa-draft"), ["draft"])

    def test_one_skill_and_catalog_data_use_the_same_origins(self):
        self.take_alpha()
        self.adopt_item("alpha")
        self.adopt("foo")
        both = self.origins()
        self.assertEqual(set(both), {"fa-alpha", "fa-foo"})
        self.assertEqual(self.origins("fa-alpha"), {"fa-alpha": both["fa-alpha"]})
        catalog = {s["name"]: s["origin"] for s in self.ok("catalog-data", "--home", self.home, "--live", self.live)["skills"]}
        self.assertEqual(catalog, both)
        self.assertIn("not in the manual", self.fails("origins", "--home", self.home, "--live", self.live,
                                                      "--skill", "fa-nothing"))


@in_layouts(".agents")
class Merged(OriginsFlow):
    def test_a_merge_holds_one_origin_per_skill_that_went_into_it(self):
        self.adopt("foo")
        self.take_alpha()
        self.merge("merge", "fa-foo", remove=["fa-foo"], inbox=["alpha"])
        self.assertEqual(self.kinds("fa-foo"), ["in-project", "source"])

    def test_a_merged_away_skill_passes_its_origins_on_and_a_restore_brings_its_own_back(self):
        self.adopt("foo")
        self.personal_skill()
        self.transfer()
        bar_entry = self.adopt_item("fa-bar")
        self.merge("merge", "fa-foo", remove=["fa-foo", "fa-bar"])
        found = self.origins()
        self.assertEqual(set(found), {"fa-foo"})
        self.assertEqual([x["kind"] for x in found["fa-foo"]], ["in-project", "local"])
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", bar_entry, "--skill", "fa-bar",
                "--side", "after", "--id", "restore-bar")
        self.assertEqual(self.apply("restore-bar", "--approved-in-chat", "yes").returncode, 0)
        found = self.origins()
        self.assertEqual([x["kind"] for x in found["fa-bar"]], ["local"])
        self.assertEqual(found["fa-bar"][0]["folder_name"], "bar")
        self.assertEqual(len(found["fa-foo"]), 2)

    def test_a_restore_of_the_version_before_a_merge_has_the_origins_it_had_then(self):
        adopted = self.adopt("foo")["entry"]
        self.take_alpha()
        self.merge("merge", "fa-foo", remove=["fa-foo"], inbox=["alpha"])
        self.ok("restore", "--home", self.home, "--live", self.live, "--entry", adopted, "--skill", "fa-foo",
                "--side", "after", "--id", "restore-foo")
        self.assertEqual(self.apply("restore-foo", "--approved-in-chat", "yes").returncode, 0)
        self.assertEqual(self.kinds("fa-foo"), ["in-project"])

    def test_a_returned_skill_removed_again_changes_nothing(self):
        self.add_skill("fa-a")
        self.add_skill("b")
        self.merge("merge", "fa-a", remove=["fa-a", "b"])
        self.add_skill("b")
        stage = self.stage("again", remove=["b"])
        (stage / "UNIT.json").write_text(json.dumps({**json.loads((stage / "UNIT.json").read_text()), "returned": True}))
        self.assertEqual(self.apply("again", "--approved-in-chat", "yes, remove it again").returncode, 0)
        found = self.origins()
        self.assertEqual(set(found), {"fa-a"})
        self.assertEqual([x["skill"] for x in found["fa-a"]], ["fa-a", "b"])

    def test_an_improvement_and_an_observed_edit_keep_the_origins(self):
        self.adopt("foo")
        before = self.origins()["fa-foo"]
        self.improve("fa-foo", "Better.\n")
        md = self.live / "fa-foo" / "SKILL.md"
        md.write_text(md.read_text() + "by hand\n")
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")
        self.assertEqual(self.origins()["fa-foo"], before)


class Family(OriginsFlow):
    def test_each_member_of_a_family_batch_has_its_own_origin(self):
        self.add_skill("plan", body="Run /review after.\n")
        self.add_skill("review", body="Called after /plan.\n")
        self.add_skill("other", body="Unrelated.\n")
        self.adopt("ship")
        self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", "fam",
                "--skill", "plan", "--skill", "review")
        closest = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in ("fa-ship", "other")]
        write(self.home / "staging" / "fam" / "OVERLAP.json",
              json.dumps({"members": {m: {"closest": closest} for m in ("fa-plan", "fa-review")}}))
        self.ok("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "Family",
                "--summary", *SUMMARY, "--no-open")
        self.feedback("fam-diff")
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "fam-diff")
        self.assertEqual(p.returncode, 0, p.stderr)
        found = self.origins()
        self.assertEqual({k: [(x["kind"], x["skill"]) for x in v] for k, v in found.items() if k != "fa-ship"},
                         {"fa-plan": [("in-project", "plan")], "fa-review": [("in-project", "review")]})


if __name__ == "__main__":
    import unittest
    unittest.main()
