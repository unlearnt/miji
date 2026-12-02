"""A family leaves no pending skill calling a member's old name: references in pending skills outside the batch are
rewritten as edits, shown in their own group on the page, so those skills stay pending and keep working. Their
frontmatter is untouched. Pending skills that name a member, or are named by one, are suggested as members. The
trial's shape: a full skill, a shortcut that only calls it, a combination that calls it and another, and a pending
skill that calls it by the Skill tool and by its command."""
import json
import subprocess

from support import SUMMARY, Sandbox, in_layouts, skill_md, write

FULL = "Ask one question at a time until the plan holds.\n"
SHORTCUT = 'Call the Skill tool with "grilling".\n'
COMBINATION = 'Call the Skill tool twice, for "grilling" and "domain-modeling".\n'
CALLER = 'Call the Skill tool with "grilling".\n\nThen run /grilling first, and write the PRD.\n'
USER_ONLY = "disable-model-invocation: true\n"


def user_only(name, body, description="A shortcut."):
    return f"---\nname: {name}\ndescription: {description}\n{USER_ONLY}---\n\n# {name}\n\n{body}"


class Trial(Sandbox):
    MEMBERS = ("grilling", "grill-me", "grill-with-docs")

    def setUp(self):
        super().setUp()
        self.add_skill("grilling", body=FULL)
        write(self.live / "grill-me" / "SKILL.md", user_only("grill-me", SHORTCUT))
        write(self.live / "grill-with-docs" / "SKILL.md", user_only("grill-with-docs", COMBINATION))
        self.add_skill("domain-modeling", body="Keep a glossary of the project's words.\n")
        write(self.live / "to-prd" / "SKILL.md",
              skill_md("to-prd", CALLER, description="Write a PRD; uses the grilling skill first."))
        self.add_skill("plain", body="Nothing to do with the others.\n")

    def family(self, batch="fam"):
        return self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", batch,
                       *[x for n in self.MEMBERS for x in ("--skill", n)])

    def overlap(self, batch="fam"):
        closest = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"}
                   for n in ("domain-modeling", "plain")]
        write(self.home / "staging" / batch / "OVERLAP.json",
              json.dumps({"members": {f"fa-{m}": {"closest": closest} for m in self.MEMBERS}}))

    def page(self, batch="fam"):
        return self.ok("review", "--home", self.home, "--id", f"{batch}-diff", "--batch", batch, "--title", "Family",
                       "--summary", *SUMMARY, "--no-open")

    def apply_batch(self, batch="fam"):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--batch", batch,
                         "--review", f"{batch}-diff")

    def adopt(self):
        self.ok("scan", "--home", self.home, "--live", self.live, "--record")  # every pending skill seen as it is
        out = self.family()
        self.overlap()
        self.page()
        self.feedback("fam-diff")
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        return out, json.loads(p.stdout)

    def caller_edit(self, out, name="to-prd"):
        return next(e for e in out["pending_callers"] if e["path"] == f"{self.DOTDIR}/skills/{name}/SKILL.md")

    def live_calls(self, names):
        """Certain references to any of the names left in LIVE, by the rule."""
        import sys
        from support import SCRIPTS
        sys.path.insert(0, str(SCRIPTS))
        import callers as cl
        return [c for d in sorted(self.live.iterdir()) if (d / "SKILL.md").is_file()
                for c in cl.skill_calls(d, d.name, {n: None for n in names})]


@in_layouts(".agents")
class EndToEnd(Trial):
    def test_after_the_batch_no_live_skill_calls_a_vanished_name(self):
        out, applied = self.adopt()

        self.assertEqual([r["added"] for r in applied["applied"]], [f"fa-{m}" for m in self.MEMBERS])
        self.assertEqual(self.live_calls(self.MEMBERS), [])
        prd = (self.live / "to-prd" / "SKILL.md").read_text()
        self.assertIn('Call the Skill tool with "fa-grilling".', prd)
        self.assertIn("Then run /fa-grilling first", prd)
        self.assertIn('for "fa-grilling" and "domain-modeling"', (self.live / "fa-grill-with-docs" / "SKILL.md").read_text())
        self.assertTrue((self.live / "domain-modeling").is_dir())

    def test_the_pending_caller_stays_pending_with_its_frontmatter_untouched(self):
        out, _ = self.adopt()

        prd = (self.live / "to-prd" / "SKILL.md").read_text()
        self.assertTrue(prd.startswith("---\nname: to-prd\ndescription: Write a PRD; uses the grilling skill first.\n---"))
        self.assertEqual([x["line"] for x in self.caller_edit(out)["rewritten"]], [8, 10])
        skills = {s["folder"]: s for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]
                  if s["where"] == "live" and s["status"] != "removed"}
        self.assertFalse(skills["to-prd"]["in_manual"])
        self.assertEqual(skills["to-prd"]["status"], "unchanged")  # the unit's own edit, not a hand change
        self.assertNotIn("returned", skills["to-prd"])

    def test_the_edit_of_a_pending_skill_is_recorded_in_the_members_entry(self):
        out, applied = self.adopt()

        record = next(r for r in applied["applied"] if r["id"] == self.caller_edit(out)["unit"])
        path = f"{self.DOTDIR}/skills/to-prd/SKILL.md"
        self.assertIn(path, [e["path"] for e in record["edits"]])
        self.assertIn("to-prd", record["touched_after"])
        entry = self.home / "history" / record["entry"]
        self.assertIn("/grilling first", (entry / "before" / "files" / path).read_text())
        manual = {s["folder"] for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]
                  if s.get("in_manual")}
        self.assertNotIn("to-prd", manual)

    def test_the_pending_caller_can_be_adopted_later_from_its_edited_text(self):
        self.adopt()
        self.ok("scan", "--home", self.home, "--live", self.live, "--record")
        self.stage("adopt-to-prd", "fa-to-prd", body=CALLER.replace("grilling", "fa-grilling"), remove=["to-prd"])
        md = self.home / "staging" / "adopt-to-prd" / "fa-to-prd" / "SKILL.md"
        md.write_text(md.read_text().replace("description: A test skill.",
                                             "description: Write a PRD; uses the grilling skill first."))

        p = self.apply("adopt-to-prd", "--approved-in-chat", "yes")

        self.assertEqual(p.returncode, 0, p.stderr)


@in_layouts(".agents")
class StageOutput(Trial):
    def test_pending_callers_are_their_own_group_on_the_page(self):
        out = self.family()
        self.overlap()

        self.assertEqual([e["path"] for e in out["pending_callers"]], [f"{self.DOTDIR}/skills/to-prd/SKILL.md"])
        self.assertNotIn(f"{self.DOTDIR}/skills/to-prd/SKILL.md", [e["path"] for e in out["edits"]])
        self.page()
        record = json.loads((self.home / "reviews" / "fam-diff" / "r1.json").read_text())
        html = (self.home / "reviews" / "fam-diff" / "r1.html").read_text()
        self.assertIn("Skills not in this batch that call a member", html)
        self.assertTrue(any(k.endswith("to-prd/SKILL.md") for k in record["files"]))

    def test_pending_skills_that_name_a_member_are_suggested(self):
        out = self.family()
        self.assertEqual(out["may_belong"], [{"skill": "domain-modeling", "names": [], "named_by": ["grill-with-docs"]},
                                             {"skill": "to-prd", "names": ["grilling"], "named_by": []}])
        self.assertIn("--skill", out["next"])

    def test_undoing_the_rewrite_in_a_pending_caller_is_refused_at_the_page(self):
        out = self.family()
        self.overlap()
        edit = self.home / "staging" / self.caller_edit(out)["unit"] / "edits" / self.DOTDIR / "skills" / "to-prd" / "SKILL.md"
        edit.write_text((self.live / "to-prd" / "SKILL.md").read_text())
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "Family",
                      "--summary", *SUMMARY, "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("to-prd/SKILL.md", p.stderr)  # an edit undone whole changes nothing; either way it is refused


class Unusual(Trial):
    def test_a_git_ignored_pending_caller_is_listed_not_edited_and_does_not_block(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ".claude/skills/to-prd/\n")

        out, applied = self.adopt()

        self.assertEqual(out["pending_callers"], [])
        held = next(x for x in out["not_changed"] if x["path"] == ".claude/skills/to-prd/SKILL.md")
        self.assertIn("ignored by git", held["why"])
        self.assertEqual(held["lines"], [8, 10])
        self.assertIn("Then run /grilling first", (self.live / "to-prd" / "SKILL.md").read_text())
        left = [x for r in applied["applied"] for x in r.get("callers", {}).get("left", [])]
        self.assertTrue(any(x["file"].endswith("to-prd/SKILL.md") and "ignored by git" in x["why"] for x in left))
        self.assertFalse(any("to-prd" in str(p) for r in applied["applied"]
                             for p in (self.home / "history" / r["entry"]).rglob("*")))

    def test_a_returned_pending_caller_is_listed_not_edited_and_does_not_block(self):
        self.stage("arch", remove=["to-prd"])
        self.assertEqual(self.apply_reviewed("arch").returncode, 0)
        write(self.live / "to-prd" / "SKILL.md",
              skill_md("to-prd", CALLER, description="Write a PRD; uses the grilling skill first."))

        out, applied = self.adopt()

        self.assertEqual(out["pending_callers"], [])
        self.assertIn(".claude/skills/to-prd/SKILL.md", [x["path"] for x in out["not_changed"]])
        self.assertIn("Then run /grilling first", (self.live / "to-prd" / "SKILL.md").read_text())
        left = [x for r in applied["applied"] for x in r.get("callers", {}).get("left", [])]
        self.assertTrue(any(x["file"].endswith("to-prd/SKILL.md") for x in left), left)

    def test_a_linked_pending_caller_is_listed_not_edited(self):
        (self.live / "to-prd").rename(self.project / "shared-to-prd")
        (self.live / "to-prd").symlink_to(self.project / "shared-to-prd")
        out = self.family()
        self.assertEqual(out["pending_callers"], [])
        self.assertIn(".claude/skills/to-prd/SKILL.md", [x["path"] for x in out["not_changed"]])


class BreakagePass(Trial):
    def test_left_md_covers_the_likely_mentions_in_pending_callers(self):
        md = self.live / "to-prd" / "SKILL.md"
        md.write_text(md.read_text() + "\nAfter that, `grilling` again.\n")
        self.family()
        self.overlap()
        self.page()
        self.assertIn("to-prd/SKILL.md", (self.home / "staging" / "fam" / "LEFT.md").read_text())

    def test_an_edit_of_a_manual_skill_is_not_in_the_pending_group(self):
        self.add_skill("fa-ship", body="Ship after you run /grilling.\n")
        self.stage("adopt-ship", "fa-ship", body="Ship after you run /grilling.\n", remove=["fa-ship"])
        self.assertEqual(self.apply("adopt-ship", "--approved-in-chat", "yes").returncode, 0)
        out = self.family()
        self.assertIn(".claude/skills/fa-ship/SKILL.md", [e["path"] for e in out["edits"]])
        self.assertNotIn(".claude/skills/fa-ship/SKILL.md", [e["path"] for e in out["pending_callers"]])

    def test_may_belong_looks_in_the_inbox_too(self):
        write(self.home / "inbox" / "inboxy" / "SKILL.md", skill_md("inboxy", "Run /grilling first.\n"))
        out = self.family()
        self.assertIn({"skill": "inboxy", "names": ["grilling"], "named_by": []}, out["may_belong"])

    def test_a_git_ignored_member_is_staged_said_so_and_needs_its_page_notice(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ".claude/skills/grill-me/\n")
        out = self.family()
        self.assertEqual(out["ignored_by_git"], [
            "grill-me is ignored by git: approving puts its text into MIJIDIR/history/, which is committed, and the "
            "unit's edit of .gitignore keeps the live fa-grill-me ignored.",
            "Git ignores .claude/skills/grill-me/SKILL.md: approving puts its text into MIJIDIR/history/, which is "
            "committed."])
        self.assertNotIn("grill-me", json.dumps(out["not_changed"]))
        self.overlap()
        self.page()
        self.assertEqual(json.loads((self.home / "reviews" / "fam-diff" / "r1.json").read_text())["ignored_notice"],
                         [".claude/skills/grill-me/SKILL.md"])
        self.feedback("fam-diff")
        self.assertEqual(self.apply_batch().returncode, 0)

    def test_held_callers_are_in_followup_md(self):
        (self.live / "to-prd").rename(self.project / "shared-to-prd")
        (self.live / "to-prd").symlink_to(self.project / "shared-to-prd")
        self.family()
        self.overlap()
        self.page()
        followup = (self.home / "staging" / "fam" / "FOLLOWUP.md").read_text()
        self.assertIn(".claude/skills/to-prd/SKILL.md", followup)
        self.assertIn("not changed by miji", followup)
        callers = (self.home / "staging" / "fam" / "CALLERS.md").read_text()
        self.assertIn("Then run /grilling first", callers)


class BatchGates(Trial):
    def test_a_batch_page_without_callers_md_is_refused(self):
        self.family()
        self.overlap()
        self.page()
        record = self.home / "reviews" / "fam-diff" / "r1.json"
        data = json.loads(record.read_text())
        data["files"] = {k: v for k, v in data["files"].items() if not k.endswith("CALLERS.md")}
        record.write_text(json.dumps(data))
        self.feedback("fam-diff")
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("CALLERS.md", p.stderr)

    def test_a_batch_page_without_the_notice_applies_nothing(self):
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        write(self.project / ".gitignore", ".claude/skills/grill-me/\n")
        self.family()
        self.overlap()
        self.page()
        record = self.home / "reviews" / "fam-diff" / "r1.json"
        data = json.loads(record.read_text())
        data.pop("ignored_notice")
        record.write_text(json.dumps(data))
        self.feedback("fam-diff")
        p = self.apply_batch()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("git ignores", p.stderr)
        self.assertTrue((self.live / "grilling").is_dir())
        self.assertFalse((self.home / "history").exists() and any((self.home / "history").iterdir()))
