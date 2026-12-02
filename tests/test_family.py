"""Skills that call each other, adopted together (ADR 0001): scan shows who names whom, `family stage` renames a
family and rewrites the mentions that are certainly the skill (test_rename_zones has the rule), one page shows it
all, and `apply --batch` checks every member before it applies any."""
import json

from support import SUMMARY, Sandbox, in_layouts, skill_md, write

PLAN = ("Run /plan first, then the code-review skill. See `code` for style.\n"
        "Plain prose: make a plan and review code.\n")
REVIEW = "Called after /plan. Uses skills/code/ rules and code-review-extra notes.\n"
CODE = "Style rules. The code-review skill reads these.\n"


class FamilyFlow(Sandbox):
    MEMBERS = ("plan", "code-review", "code")

    def setUp(self):
        super().setUp()
        self.add_skill("plan", body=PLAN)
        write(self.live / "plan" / "references" / "steps.md", "After this, call code-review.\n")
        write(self.live / "plan" / "scripts" / "run.sh", "echo use /code-review\n").chmod(0o755)
        self.add_skill("code-review", body=REVIEW)
        self.add_skill("code", body=CODE)
        self.add_skill("other", body="Uses /plan too.\n")
        self.adopt_ship()
        write(self.project / "AGENTS.md", "Use the plan skill and code-review.\nNothing else here.\n")

    def adopt_ship(self):
        self.add_skill("ship", body="Ship once you run /code-review and it passes.\n")
        self.stage("adopt-ship", "fa-ship", body="Ship once you run /code-review and it passes.\n", remove=["ship"])
        self.assertEqual(self.apply("adopt-ship", "--approved-in-chat", "yes").returncode, 0)

    def family(self, *names, batch="fam"):
        return self.ok("family", "stage", "--home", self.home, "--live", self.live, "--batch", batch,
                       *[x for n in names for x in ("--skill", n)])

    def family_fails(self, *names, batch="fam"):
        return self.fails("family", "stage", "--home", self.home, "--live", self.live, "--batch", batch,
                          *[x for n in names for x in ("--skill", n)])

    def overlap(self, batch="fam", members=None):
        members = members or [f"fa-{n}" for n in self.MEMBERS]
        closest = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in ("fa-ship", "other")]
        write(self.home / "staging" / batch / "OVERLAP.json",
              json.dumps({"members": {m: {"closest": closest} for m in members}}))

    def page(self, batch="fam"):
        return self.ok("review", "--home", self.home, "--id", f"{batch}-diff", "--batch", batch, "--title", "Family",
                       "--summary", *SUMMARY, "--no-open")

    def approve(self, batch="fam"):
        self.page(batch)
        self.feedback(f"{batch}-diff")

    def apply_batch(self, batch="fam"):
        return self.tool("apply", "--home", self.home, "--live", self.live, "--batch", batch,
                         "--review", f"{batch}-diff")

    def staged(self, name, rel="SKILL.md", batch="fam"):
        return (self.home / "staging" / f"{batch}-fa-{name}" / f"fa-{name}" / rel).read_text()

    def staged_family(self):
        out = self.family(*self.MEMBERS)
        self.overlap()
        return out


@in_layouts(".agents")
class Scan(FamilyFlow):
    def test_each_pending_skill_lists_the_skills_it_names(self):
        skills = {s["folder"]: s for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]
                  if s["where"] == "live" and s["status"] != "removed"}
        self.assertEqual(skills["plan"]["names"], ["code", "code-review"])
        self.assertEqual(skills["code-review"]["names"], ["code", "plan"])
        self.assertEqual(skills["other"]["names"], ["plan"])
        self.assertNotIn("names", skills["fa-ship"])


@in_layouts(".agents")
class Stage(FamilyFlow):
    def test_members_are_renamed_and_every_reference_rewritten_by_the_name_rule(self):
        out = self.staged_family()

        self.assertEqual(self.staged("plan"), skill_md("fa-plan", (
            "Run /fa-plan first, then the fa-code-review skill. See `code` for style.\n"
            "Plain prose: make a plan and review code.\n")))
        self.assertEqual(self.staged("plan", "references/steps.md"), "After this, call code-review.\n")
        self.assertEqual(self.staged("plan", "scripts/run.sh"), "echo use /code-review\n")
        self.assertTrue((self.home / "staging" / "fam-fa-plan" / "fa-plan" / "scripts" / "run.sh").stat().st_mode & 0o100)
        self.assertIn("# fa-code-review\n\nCalled after /plan. Uses skills/code/ rules", self.staged("code-review"))
        self.assertIn("The fa-code-review skill reads these.", self.staged("code"))
        self.assertEqual(json.loads((self.home / "staging" / "fam" / "BATCH.json").read_text())["members"],
                         ["fam-fa-plan", "fam-fa-code-review", "fam-fa-code"])
        rewritten = [r for m in out["members"] for r in m["rewritten"]]
        self.assertIn({"file": "plan/SKILL.md", "line": 8, "before": PLAN.split("\n")[0],
                       "after": "Run /fa-plan first, then the fa-code-review skill. See `code` for style."}, rewritten)
        left = {g["file"]: g for g in out["left_as_is"]}
        self.assertEqual(left["plan/references/steps.md"]["lines"],
                         [{"line": 1, "zone": "prose", "likely": True, "text": "After this, call code-review."}])
        self.assertEqual(left["plan/scripts/run.sh"]["lines"][0]["zone"], "code")

    def test_references_from_the_manual_and_the_instructions_file_are_staged_as_edits(self):
        out = self.staged_family()
        dot = self.DOTDIR

        agents = self.home / "staging" / "fam-fa-code" / "edits" / "AGENTS.md"  # every edit with the last member
        ship = self.home / "staging" / "fam-fa-code" / "edits" / dot / "skills" / "fa-ship" / "SKILL.md"
        self.assertIn("AGENTS.md", {g["file"] for g in out["left_as_is"]})
        self.assertEqual(agents.read_text(), "Use the fa-plan skill and code-review.\nNothing else here.\n")
        self.assertIn("Ship once you run /fa-code-review and it passes.", ship.read_text())
        self.assertFalse(any(p.name == "other" for p in (self.home / "staging").rglob("other")))
        self.assertEqual({e["path"] for e in out["edits"]}, {"AGENTS.md", f"{dot}/skills/fa-ship/SKILL.md"})

    def test_a_member_whose_name_ends_like_a_review_is_staged_and_applied(self):
        self.add_skill("to-spec", body="Then run /to-diff.\n")
        self.add_skill("to-diff", body="After /to-spec, run /to-diff.\n")
        out = self.family("to-spec", "to-diff", batch="s")
        ids = [m["unit"] for m in out["members"]]
        self.assertEqual(len(ids), 2)
        self.assertEqual(ids, ["s-fa-to-spec", "s-fa-to-diff"])
        self.overlap("s", ["fa-to-spec", "fa-to-diff"])
        self.approve("s")
        p = self.apply_batch("s")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("run /fa-to-diff", (self.live / "fa-to-spec" / "SKILL.md").read_text())

    def test_a_member_may_not_address_observations(self):
        self.staged_family()
        unit = self.home / "staging" / "fam-fa-plan" / "UNIT.json"
        unit.write_text(json.dumps({**json.loads(unit.read_text()), "addresses": ["abc"]}))
        p = self.tool("review", "--home", self.home, "--id", "fam-diff", "--batch", "fam", "--title", "F",
                      "--summary", *SUMMARY, "--no-open")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("addresses", p.stdout + p.stderr)

    def test_refusals(self):
        self.add_skill("fa-foo")
        self.add_skill("foo")
        self.add_skill("fa-taken")
        self.add_skill("taken")
        self.add_skill("miji")
        for names, needle in ((("foo", "fa-foo"), "both be named fa-foo"), (("plan", "taken"), "fa-taken"),
                              (("plan", "fa-ship"), "manual"), (("plan", "miji"), "miji"),
                              (("plan", "ghost"), "ghost"), (("plan",), "two")):
            with self.subTest(names=names):
                self.assertIn(needle, self.family_fails(*names, batch="b1"))
                self.assertFalse((self.home / "staging" / "b1").exists())
        self.family("plan", "code", batch="b2")
        self.assertIn("exists", self.family_fails("plan", "code", batch="b2"))


@in_layouts(".agents")
class Apply(FamilyFlow):
    def test_one_page_then_every_member_applied_in_order_as_its_own_entry(self):
        self.staged_family()
        self.approve()

        p = self.apply_batch()

        self.assertEqual(p.returncode, 0, p.stderr)
        records = json.loads(p.stdout)["applied"]
        self.assertEqual([r["added"] for r in records], ["fa-plan", "fa-code-review", "fa-code"])
        self.assertTrue(all(r["batch"] == "fam" and r["approval"]["kind"] == "batch" for r in records))
        for name in self.MEMBERS:
            self.assertFalse((self.live / name).exists())
            self.assertTrue((self.live / f"fa-{name}").is_dir())
        self.assertIn("fa-plan", (self.project / "AGENTS.md").read_text())
        self.assertIn("/fa-code-review", (self.live / "fa-ship" / "SKILL.md").read_text())
        manual = {s["folder"] for s in self.ok("scan", "--home", self.home, "--live", self.live)["skills"]
                  if s.get("in_manual")}
        self.assertEqual(manual, {"fa-ship", "fa-plan", "fa-code-review", "fa-code"})
        self.assertFalse((self.home / "staging" / "fam").exists())

    def test_a_page_missing_a_members_file_is_refused(self):
        self.staged_family()
        self.page()
        record_file = self.home / "reviews" / "fam-diff" / "r1.json"
        record = json.loads(record_file.read_text())
        dropped = next(k for k in record["files"] if k.endswith("fa-code/SKILL.md"))
        record["files"].pop(dropped)
        record_file.write_text(json.dumps(record))
        self.feedback("fam-diff")

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("Not shown", p.stderr)
        self.assertTrue((self.live / "plan").is_dir())

    def test_a_failing_third_member_leaves_the_first_two_unapplied(self):
        self.staged_family()
        self.approve()
        self.add_skill("fa-code")  # the third member's name is taken after the page

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        for name in ("plan", "code-review"):
            self.assertTrue((self.live / name).is_dir())
            self.assertFalse((self.live / f"fa-{name}").exists())
        self.assertFalse((self.home / "history").exists() and
                         any(json.loads((e / "ENTRY.json").read_text()).get("batch") for e in self.entries()))

    def test_a_member_changed_beyond_the_renames_is_refused(self):
        self.staged_family()
        self.approve()
        md = self.home / "staging" / "fam-fa-code" / "fa-code" / "SKILL.md"
        md.write_text(md.read_text() + "And one more rule.\n")

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertTrue("own unit" in p.stderr or "Changed since review" in p.stderr, p.stderr)
        self.assertTrue((self.live / "plan").is_dir())

    def test_an_edit_changed_beyond_the_renames_is_refused(self):
        self.staged_family()
        self.approve()
        agents = self.home / "staging" / "fam-fa-code" / "edits" / "AGENTS.md"
        agents.write_text(agents.read_text() + "A new rule.\n")

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("AGENTS.md", p.stderr)

    def test_the_overlap_evidence_is_needed_for_every_member(self):
        self.family(*self.MEMBERS)
        self.overlap(members=["fa-plan", "fa-code-review"])
        self.approve()

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("no entry for fa-code", p.stderr)

    def test_the_review_id_must_be_the_batchs(self):
        self.staged_family()
        self.approve()
        p = self.tool("apply", "--home", self.home, "--live", self.live, "--batch", "fam", "--review", "other-diff")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fam-diff", p.stderr)

    def test_a_flow_needs_every_member_placed(self):
        self.ok("flow", "stage", "add", "--home", self.home, "--live", self.live, "--id", "plan", "--name", "Plan",
                "--does", "Plan it.", "--approved-in-chat", "yes", "--question", "Do these stages fit?")
        self.ok("flow", "place", "--home", self.home, "--live", self.live, "--skill", "plan", "--stage", "plan")
        self.staged_family()
        self.approve()

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("place it first", p.stderr)
        self.assertTrue((self.live / "plan").is_dir())


    def test_two_members_on_one_stage_are_a_duplicate_within_the_batch(self):
        self.ok("flow", "stage", "add", "--home", self.home, "--live", self.live, "--id", "plan", "--name", "Plan",
                "--does", "Plan it.", "--approved-in-chat", "yes", "--question", "Do these stages fit?")
        for name, stage in (("plan", "plan"), ("code-review", "plan"), ("code", "support"), ("fa-ship", "support")):
            self.ok("flow", "place", "--home", self.home, "--live", self.live, "--skill", name, "--stage", stage)
        self.staged_family()
        self.approve()

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("fa-plan", p.stderr)
        self.assertTrue((self.live / "plan").is_dir())


class FromASource(FamilyFlow):
    """A member taken from a source shows its original and its origin record on the batch page."""

    def setUp(self):
        super().setUp()
        (self.home / "inbox").mkdir(parents=True, exist_ok=True)
        (self.live / "code").rename(self.home / "inbox" / "code")
        write(self.home / "inbox" / "code.origin.json", json.dumps(
            {"origin": "source", "source": "demo", "address": "https://x/y", "path": "skills/code", "commit": "a" * 40,
             "license": "LICENSE", "license_line": "MIT License", "left_behind": [], "is_local": False}))

    def test_its_origin_record_must_be_on_the_page(self):
        self.staged_family()
        self.page()
        record_file = self.home / "reviews" / "fam-diff" / "r1.json"
        record = json.loads(record_file.read_text())
        origin = next(k for k in record["files"] if k.endswith("code.origin.json"))
        record["files"].pop(origin)
        record_file.write_text(json.dumps(record))
        self.feedback("fam-diff")

        p = self.apply_batch()

        self.assertNotEqual(p.returncode, 0)
        self.assertIn("code.origin.json", p.stderr)

    def test_applied_with_its_origin_on_the_page(self):
        self.staged_family()
        self.approve()
        p = self.apply_batch()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertFalse((self.home / "inbox" / "code").exists())
