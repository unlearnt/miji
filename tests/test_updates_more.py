"""Updates, tried harder: a skill moved or renamed in its source, an identical update, hand-edited origin records,
a renamed default branch and a force-push, what `check` leaves behind, two origins from the same path, and the
details the first tests did not pin down. Local git repositories stand in for remote ones."""
import json
import shutil
import subprocess
import sys
from unittest import mock

from support import SCRIPTS, in_layouts, write
from test_updates import UpdatesFlow

sys.path.insert(0, str(SCRIPTS))
import organizer as o  # noqa: E402


def history_record(flow, item):
    found = list((flow.home / "history").glob(f"*/before/inbox/{item}.origin.json"))
    flow.assertEqual(len(found), 1, found)
    return found[0]


@in_layouts(".agents")
class MovedInSource(UpdatesFlow):
    def test_a_skill_the_author_moved_is_reported_and_nothing_is_pulled(self):
        self.alpha_adopted()
        self.git("mv", "skills/alpha", "skills/alpha2")
        self.commit("renamed")
        recorded = (self.home / "sources.json").read_text()
        out = self.take_fails("fa-alpha")
        self.assertIn("removed or moved", out)
        self.assertEqual((self.home / "sources.json").read_text(), recorded)
        self.assertFalse((self.home / "inbox" / "alpha").exists())
        for _ in range(2):
            self.assertEqual(self.statuses(self.check(), "fa-alpha"), ["gone from source"])

    def test_pull_lists_a_renamed_skill_as_changed(self):
        self.alpha_adopted()
        self.git("mv", "skills/alpha", "skills/alpha2")
        self.commit("renamed")
        changed = {c["path"]: c for c in self.source("pull", "demo")["changed"]}
        self.assertTrue(changed["skills/alpha"]["taken"])

    def test_a_skill_whose_name_only_starts_the_same_is_not_this_one(self):
        self.alpha_adopted()
        write(self.remote / "skills" / "alpha-two" / "SKILL.md", "---\nname: alpha-two\n---\n\nTwo.\n")
        self.commit("alpha-two")
        self.source("pull", "demo")
        self.assertEqual(self.statuses(self.check(), "fa-alpha"), ["unchanged"])


@in_layouts(".agents")
class Honest(UpdatesFlow):
    def test_an_identical_update_leaves_nothing_behind(self):
        self.alpha_adopted()
        write(self.remote / "skills" / "beta" / "SKILL.md", "---\nname: beta\n---\n\nBeta changed.\n")
        new = self.commit("beta only")
        out = self.take("fa-alpha")
        self.assertTrue(out["nothing_to_do"])
        self.assertIn("same", out["next"])
        self.assertIn("sources.json", out["next"])
        self.assertFalse((self.home / "inbox" / "alpha").exists())
        self.assertFalse((self.home / "inbox" / "alpha.origin.json").exists())
        self.assertEqual(json.loads((self.home / "sources.json").read_text())["sources"][0]["commit"], new)

    def test_take_says_it_rewrote_sources_json_and_gives_the_previous_original(self):
        self.alpha_adopted()
        self.move_remote()
        out = self.take("fa-alpha")
        self.assertIn("sources.json", out["next"])
        self.assertTrue(self.project.joinpath(out["previous"], "SKILL.md").is_file())
        self.assertIn("/before/inbox/alpha", out["previous"])

    def test_check_leaves_a_project_where_miji_never_ran_as_it_was(self):
        self.ok("updates", "check", "--home", self.home, "--live", self.live)
        self.ok("updates", "check", "--home", self.home, "--live", self.live, "--miji")
        self.assertFalse(self.home.exists())


@in_layouts(".agents")
class HandEdited(UpdatesFlow):
    def test_fields_of_the_wrong_type_are_an_unreadable_record_not_a_crash(self):
        self.alpha_adopted()
        path = history_record(self, "alpha")
        for bad in (["x"], 7):
            path.write_text(json.dumps({**json.loads(path.read_text()), "source": bad}))
            (origin,) = self.origins()["fa-alpha"]
            self.assertEqual(origin["kind"], "other")
            self.assertEqual(self.statuses(self.check(), "fa-alpha"), ["not checked"])
            self.assertIn("nothing to take", self.take_fails("fa-alpha"))

    def test_a_local_origin_redirected_elsewhere_is_refused(self):
        self.bar_adopted()
        path = history_record(self, "fa-bar")
        elsewhere = write(self.root / "elsewhere" / "evil" / "SKILL.md", "---\nname: evil\n---\nx\n").parent
        path.write_text(json.dumps({**json.loads(path.read_text()), "source": str(elsewhere)}))
        self.assertIn("not in a personal skills folder", self.take_fails("fa-bar"))
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())

    def test_a_local_origin_inside_the_sources_folder_is_refused(self):
        self.alpha_adopted()
        self.bar_adopted()
        path = history_record(self, "fa-bar")
        path.write_text(json.dumps({**json.loads(path.read_text()),
                                    "source": o.record_path(self.home / "local" / "sources" / "demo" / "skills" / "alpha",
                                                            self.project)}))
        self.assertIn("sources folder", self.take_fails("fa-bar"))

    def test_no_digest_recorded_is_said(self):
        self.bar_adopted()
        path = history_record(self, "fa-bar")
        record = json.loads(path.read_text())
        record.pop("digest")
        path.write_text(json.dumps(record))
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["no digest recorded"])


class Branches(UpdatesFlow):
    def test_a_renamed_default_branch_is_said_plainly(self):
        self.alpha_adopted()
        self.git("branch", "-m", "main", "trunk")
        self.move_remote()
        out = self.take_fails("fa-alpha")
        self.assertIn("default branch", out)
        self.assertIn("trunk", out)

    def test_a_force_push_is_said_first(self):
        self.alpha_adopted()
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + "rewritten\n")
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "rewritten")
        out = self.take_fails("fa-alpha")
        self.assertTrue(out.strip().startswith("The source's history was rewritten"), out)

    def test_sources_are_asked_side_by_side_within_one_limit(self):
        import updates
        calls = []
        def slow(address):
            calls.append(address)
            import time
            time.sleep(0.5)
            raise updates.g.GitFailed("no answer")
        entries = [{"name": f"s{i}", "address": "https://example.invalid/x.git", "commit": "a" * 40} for i in range(4)]
        import time
        with mock.patch.object(updates, "remote_head", slow):
            started = time.monotonic()
            found = updates.source_states(self.home, entries)
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual({s["status"] for s in found.values()}, {"unreachable"})

    def test_ls_remote_has_a_time_limit_and_ends_options_before_the_address(self):
        import updates
        seen = {}
        def fake(args, **kw):
            seen.update(args=args, timeout=kw.get("timeout"))
            return subprocess.CompletedProcess(args, 0, "b" * 40 + "\tHEAD\n", "")
        with mock.patch.object(updates.g.subprocess, "run", fake):
            updates.remote_head("--upload-pack=touch x")
        args = seen["args"]
        self.assertEqual(args[args.index("--") + 1], "--upload-pack=touch x")
        self.assertEqual(seen["timeout"], updates.LS_REMOTE_TIMEOUT_SECONDS)


@in_layouts(".agents")
class SamePath(UpdatesFlow):
    def test_an_applied_update_replaces_only_the_origin_it_was_taken_for(self):
        self.take_alpha()
        self.source("take", "demo", "--skill", "skills/alpha", "--as", "alpha-again")
        self.merge("merge", "fa-alpha", inbox=["alpha", "alpha-again"])
        old = [x["commit"] for x in self.origins()["fa-alpha"]]
        new = self.move_remote()
        self.take("fa-alpha", "--origin", "2")
        self.stage("upd", "fa-alpha", body="Updated.\n", remove=["fa-alpha"], inbox=["alpha-again"], kind="improvement")
        p = self.apply_reviewed("upd")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        found = self.origins()["fa-alpha"]
        self.assertEqual([x["commit"] for x in found], [old[0], new])
        self.assertEqual(found[1]["item"], "alpha-again")


@in_layouts(".agents")
class OriginalDiff(UpdatesFlow):
    def diff(self, *extra):
        p = self.tool("original-diff", "--home", self.home, "--skill", *extra)
        return p

    def test_a_local_origin_improved_since_is_diffed_against_its_original(self):
        folder = self.bar_adopted()
        self.improve("fa-bar", "Improved in the manual.\n")
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")
        self.take("fa-bar")
        p = self.diff("fa-bar")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("+A new step.", p.stdout)
        self.assertNotIn("Improved in the manual", p.stdout)
        self.assertNotIn("Adopted with a change", p.stdout)  # the staged copy, not the original it came from

    def test_a_merged_skill_names_the_origin(self):
        self.bar_adopted()
        self.take_alpha()
        self.merge("merge", "fa-bar", remove=["fa-bar"], inbox=["alpha"])
        self.move_remote()
        self.take("fa-bar", "--origin", "2")
        self.assertIn("--origin", self.diff("fa-bar").stderr)
        p = self.diff("fa-bar", "--origin", "2")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("+A newer line from the author.", p.stdout)


class ThirdReview(UpdatesFlow):
    def test_a_local_folder_retargeted_elsewhere_is_refused(self):
        folder = self.bar_adopted()
        shutil.rmtree(folder)
        secret = write(self.root / "elsewhere" / "bar" / "SKILL.md", "---\nname: bar\n---\nx\n").parent
        write(secret / "id_rsa", "PRIVATE\n")
        folder.symlink_to(secret)
        self.assertIn("outside", self.take_fails("fa-bar"))
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())

    def test_a_personal_skill_that_is_a_link_is_updated_through_the_folder_as_given(self):
        shared = write(self.root / "shared" / "bar" / "SKILL.md", "---\nname: bar\n---\n\nShared steps.\n").parent
        (self.personal / "bar").symlink_to(shared)
        self.transfer()
        record = json.loads((self.home / "inbox" / "fa-bar.origin.json").read_text())
        self.assertEqual((record["place"], record["folder_name"]), ("a personal skills folder", "bar"))
        self.assertNotIn("given", record)  # the folder as given is kept on this machine only, under local/
        self.adopt_item("fa-bar")
        (shared / "SKILL.md").write_text((shared / "SKILL.md").read_text() + "A new step.\n")
        self.assertIn("+A new step.", self.take("fa-bar")["diff"])
        shutil.rmtree(self.home / "inbox" / "fa-bar")
        (self.home / "inbox" / "fa-bar.origin.json").unlink()
        other = write(self.root / "other" / "bar" / "SKILL.md", "---\nname: bar\n---\n\nOther.\n").parent
        (self.personal / "bar").unlink()
        (self.personal / "bar").symlink_to(other)
        self.assertIn("no longer leads", self.take_fails("fa-bar"))
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())

    def test_a_second_identical_take_does_not_say_the_source_moved(self):
        self.alpha_adopted()
        write(self.remote / "skills" / "beta" / "SKILL.md", "---\nname: beta\n---\n\nBeta changed.\n")
        self.commit("beta only")
        self.assertIn("moved the source", self.take("fa-alpha")["next"])
        self.assertNotIn("moved the source", self.take("fa-alpha")["next"])

    def test_a_file_moved_out_of_the_skill_counts_as_a_change(self):
        self.alpha_adopted()
        (self.remote / "skills" / "beta" / "scripts").mkdir()
        self.git("mv", "skills/alpha/scripts/run.sh", "skills/beta/scripts/run.sh")
        self.commit("moved a file out")
        self.source("pull", "demo")
        self.assertEqual(self.statuses(self.check(), "fa-alpha"), ["newer"])

    def test_the_overall_limit_cuts_a_source_that_does_not_answer(self):
        import time
        import updates
        def stuck(address):
            time.sleep(3)
            return "c" * 40
        entries = [{"name": "slow", "address": "https://example.invalid/x.git", "commit": "a" * 40}]
        with mock.patch.object(updates, "remote_head", stuck), mock.patch.object(updates, "LS_REMOTE_TIMEOUT_SECONDS", -4.5):
            started = time.monotonic()
            found = updates.source_states(self.home, entries)
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(found["slow"]["status"], "unreachable")
        self.assertIn("no answer", found["slow"]["error"])

    def test_a_relative_address_is_refused_even_where_it_exists(self):
        import os
        import miji_version
        here = os.getcwd()
        write(self.root / "rel" / "x", "x")
        os.chdir(self.root)
        self.addCleanup(os.chdir, here)
        self.assertIsNone(miji_version.address_for_git("rel"))


class OnAnotherMachine(UpdatesFlow):
    """A folder outside the project is kept only in local/ of the machine it was transferred on: elsewhere (here,
    local/ emptied) its origin is not checked and not taken, and says why."""

    def test_an_outside_origin_this_machine_does_not_know_is_named_not_guessed(self):
        # Arrange
        self.bar_adopted()
        (self.home / "local" / "origins.json").unlink()

        # Act
        checked = self.ok("updates", "check", "--home", self.home, "--live", self.live)
        err = self.take_fails("fa-bar")

        # Assert
        self.assertEqual([r["status"] for r in checked["local"]], ["not on this machine"])
        self.assertIn("another machine", err)
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())


if __name__ == "__main__":
    import unittest
    unittest.main()
