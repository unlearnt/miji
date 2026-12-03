"""Checking for updates, only when asked: `updates check` asks each source's remote for its current commit without
cloning, compares each local origin's folder with the digest taken, and lists per skill which origin has something
newer, changing nothing; `updates take` brings one origin's update into the inbox as an untouched original with its
origin record and shows what the author changed, staging and applying nothing. Local git repositories stand in for
remote ones; nothing reaches the network and nothing in a repository runs."""
import json
import os
import shutil
import subprocess
import sys
from unittest import mock

from support import SCRIPTS, in_layouts, write
from test_origins import OriginsFlow

sys.path.insert(0, str(SCRIPTS))


class UpdatesFlow(OriginsFlow):
    def check(self):
        return self.ok("updates", "check", "--home", self.home, "--live", self.live)

    def take(self, skill, *extra):
        return self.ok("updates", "take", "--home", self.home, "--live", self.live, "--skill", skill, *extra)

    def take_fails(self, skill, *extra):
        return self.fails("updates", "take", "--home", self.home, "--live", self.live, "--skill", skill, *extra)

    def alpha_adopted(self):
        took = self.take_alpha()
        self.adopt_item("alpha")
        return took

    def bar_adopted(self):
        folder = self.personal_skill()
        self.transfer()
        self.adopt_item("fa-bar")
        return folder

    def move_remote(self, line="A newer line from the author.\n"):
        md = self.remote / "skills" / "alpha" / "SKILL.md"
        md.write_text(md.read_text() + line)
        return self.commit("newer")

    def statuses(self, out, skill):
        return [x["status"] for x in out["skills"][skill]]

    def state(self):
        """Everything a check must leave as it is."""
        files = sorted(str(p.relative_to(self.project)) for p in self.project.rglob("*")
                       if p.is_file() and not p.is_relative_to(self.home / "local"))
        clone = self.home / "local" / "sources" / "demo"
        head = self.git("rev-parse", "HEAD", cwd=clone) if (clone / ".git").is_dir() else None
        return files, (self.home / "sources.json").read_text() if (self.home / "sources.json").is_file() else None, head

    def nothing_ran(self):
        for marker in ("HOOK-RAN", "SCRIPT-RAN", "SMUDGED", "LFS", "FSMONITOR"):
            self.assertFalse((self.root / marker).exists(), marker)


@in_layouts(".agents")
class Check(UpdatesFlow):
    def test_a_moved_source_and_the_skill_taken_from_it(self):
        self.alpha_adopted()
        new = self.move_remote()
        before = self.state()
        out = self.check()
        (src,) = out["sources"]
        self.assertEqual((src["name"], src["status"], src["remote"]), ("demo", "moved", new))
        self.assertEqual(self.statuses(out, "fa-alpha"), ["source moved, not fetched"])
        self.assertEqual((out["newer"], out["not_fetched"]), ({}, {"fa-alpha": [1]}))
        self.assertEqual(self.state(), before)
        self.nothing_ran()

    def test_an_unchanged_source(self):
        self.alpha_adopted()
        out = self.check()
        self.assertEqual(out["sources"][0]["status"], "unchanged")
        self.assertEqual(self.statuses(out, "fa-alpha"), ["unchanged"])
        self.assertEqual(out["newer"], {})

    def test_an_unreachable_source_is_reported_as_such(self):
        self.alpha_adopted()
        shutil.move(str(self.remote), str(self.root / "moved-away"))
        out = self.check()
        self.assertEqual(out["sources"][0]["status"], "unreachable")
        self.assertTrue(out["sources"][0]["error"])
        self.assertEqual(self.statuses(out, "fa-alpha"), ["unreachable"])
        self.assertEqual(out["newer"], {})

    def test_a_changed_and_a_deleted_local_folder(self):
        folder = self.bar_adopted()
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["unchanged"])
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")
        out = self.check()
        self.assertEqual(out["local"], [{"skill": "fa-bar", "n": 1, "folder": "bar (a personal skills folder)", "status": "changed"}])
        self.assertEqual(out["newer"], {"fa-bar": [1]})
        shutil.rmtree(folder)
        self.assertEqual(self.statuses(self.check(), "fa-bar"), ["gone"])

    def test_a_merged_skill_with_one_of_two_origins_moved(self):
        self.bar_adopted()
        self.take_alpha()
        self.merge("merge", "fa-bar", remove=["fa-bar"], inbox=["alpha"])
        self.move_remote()
        out = self.check()
        self.assertEqual(self.statuses(out, "fa-bar"), ["unchanged", "source moved, not fetched"])
        self.assertEqual(out["not_fetched"], {"fa-bar": [2]})

    def test_a_source_that_moved_without_changing_the_skill(self):
        self.alpha_adopted()
        write(self.remote / "skills" / "beta" / "SKILL.md", "---\nname: beta\n---\n\nBeta changed.\n")
        self.commit("beta only")
        self.source("pull", "demo")
        out = self.check()
        self.assertEqual(out["sources"][0]["status"], "unchanged")
        self.assertEqual(self.statuses(out, "fa-alpha"), ["unchanged"])

    def test_origins_with_nothing_to_check_say_so(self):
        self.adopt("foo")
        self.assertEqual(self.statuses(self.check(), "fa-foo"), ["not checked"])


class NothingRuns(UpdatesFlow):
    def test_filters_hooks_and_config_from_the_repository_never_run(self):
        self.alpha_adopted()
        write(self.remote / ".gitattributes", "* filter=evil\n")
        cfg = (self.fake_home / ".gitconfig").read_text()
        write(self.fake_home / ".gitconfig", cfg + f'[filter "evil"]\n\tsmudge = touch {self.root / "SMUDGED"}\n'
              f'[core]\n\tfsmonitor = touch {self.root / "FSMONITOR"}\n')
        self.move_remote()
        self.check()
        self.take("fa-alpha")
        self.nothing_ran()

    def test_ls_remote_runs_with_the_sources_safety_settings_and_no_prompts(self):
        import updates
        seen = {}

        def fake(args, **kw):
            seen.update(args=args, env=kw.get("env"), stdin=kw.get("stdin"))
            return subprocess.CompletedProcess(args, 0, "a" * 40 + "\tHEAD\n", "")
        with mock.patch.object(updates.g.subprocess, "run", fake):
            self.assertEqual(updates.remote_head("https://example.invalid/r.git"), "a" * 40)
        self.assertIn("core.hooksPath=" + os.devnull, seen["args"])
        self.assertIn("ls-remote", seen["args"])
        self.assertIn("--upload-pack=git-upload-pack", seen["args"])
        self.assertEqual((seen["env"]["GIT_TERMINAL_PROMPT"], seen["stdin"]), ("0", subprocess.DEVNULL))


@in_layouts(".agents")
class Take(UpdatesFlow):
    def untouched(self):
        """What take must leave as it is: nothing staged, nothing applied."""
        staging = self.home / "staging"
        return (sorted(p.name for p in staging.iterdir() if p.name != ".gitignore") if staging.is_dir() else [],
                len(self.entries()), sorted(p.name for p in self.live.iterdir()))

    def test_a_source_origin_is_pulled_and_taken_as_a_pending_update(self):
        self.alpha_adopted()
        new = self.move_remote()
        before = self.untouched()
        out = self.take("fa-alpha")
        item = self.home / "inbox" / "alpha"
        record = json.loads((self.home / "inbox" / "alpha.origin.json").read_text())
        self.assertEqual((record["origin"], record["commit"], record["update_of"]), ("source", new, "fa-alpha"))
        self.assertIn("A newer line from the author.", (item / "SKILL.md").read_text())
        self.assertIn("+A newer line from the author.", out["diff"])
        self.assertIn("improvement", out["next"])
        self.assertEqual(json.loads((self.home / "sources.json").read_text())["sources"][0]["commit"], new)
        self.assertEqual(self.untouched(), before)
        self.assertEqual(self.check()["skills"]["fa-alpha"][0]["status"], "newer")  # until the update is applied

    def test_a_local_origin_is_transferred_again_as_an_untouched_original(self):
        folder = self.bar_adopted()
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")
        before = self.untouched()
        out = self.take("fa-bar")
        record = json.loads((self.home / "inbox" / "fa-bar.origin.json").read_text())
        import organizer as o
        self.assertEqual((record["is_local"], record["digest"], record["update_of"]), (True, o.digest(folder), "fa-bar"))
        self.assertIn("+A new step.", out["diff"])
        self.assertEqual(self.untouched(), before)

    def test_a_merged_skill_takes_one_origin_at_a_time(self):
        self.bar_adopted()
        self.take_alpha()
        self.merge("merge", "fa-bar", remove=["fa-bar"], inbox=["alpha"])
        self.move_remote()
        self.assertIn("--origin", self.take_fails("fa-bar"))
        out = self.take("fa-bar", "--origin", "2")
        self.assertEqual((out["origin"]["kind"], out["inbox"]), ("source", "alpha"))
        self.assertFalse((self.home / "inbox" / "fa-bar").exists())

    def test_an_origin_with_nothing_outside_the_project_is_refused(self):
        self.adopt("foo")
        self.assertIn("nothing to take", self.take_fails("fa-foo"))
        self.assertIn("not in the manual", self.take_fails("fa-nothing"))
        self.alpha_adopted()
        self.assertIn("no origin 3", self.take_fails("fa-alpha", "--origin", "3"))

    def test_a_gone_local_folder_and_an_item_already_in_the_inbox_are_refused(self):
        folder = self.bar_adopted()
        (folder / "SKILL.md").write_text((folder / "SKILL.md").read_text() + "A new step.\n")
        self.take("fa-bar")
        self.assertIn("already", self.take_fails("fa-bar"))
        shutil.rmtree(self.home / "inbox" / "fa-bar")
        (self.home / "inbox" / "fa-bar.origin.json").unlink()
        shutil.rmtree(folder)
        self.assertIn("gone", self.take_fails("fa-bar"))


if __name__ == "__main__":
    import unittest
    unittest.main()
