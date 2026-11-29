"""The verifier (ADR 0005, Three roles): run once when a change has settled, with what the optimizer never saw.
It runs every case (held-out included) before and after, checks nothing was lost, removed or loosened and how much
the skill grew, has a fresh session read the acceptance rubric against the whole skill, writes VERIFY.json and
VERIFY.md bound to the staged skill, and prints only a coarse verdict. `apply` refuses a merge or an improvement
without it, or with a failing kind the person did not accept by name."""
import json
import shutil
from pathlib import Path

from runner_support import GOOD, UNIT, RunnerFlow
from support import in_layouts, write

REASON = "The person accepts this for the reason they gave in chat."
ACCEPTANCE = "rubric-accepting-skill-changes.md"
BASE_LINES = {"principle": "special-case", "general": "too-specific", "nothing-dropped": "dropped-behaviour",
              "words-justified": "grew-without-reason", "standard-shape": "shape"}
BAD = {"old": ["good"], "new": ["bad"]}


class VerifyFlow(RunnerFlow):
    def setUp(self):
        super().setUp()
        self.unit()
        for cid in ("c1", "c2", "c3"):
            self.case(cid)
        self.split(["c1"], ["c2", "c3"])
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")})

    def respec(self, note="x"):
        """Change the spec's words, so the verifier may read the rubric again (it never reads twice for one state)."""
        spec = self.home / "staging" / UNIT / "SPEC.md"
        spec.write_text((spec.read_text() if spec.is_file() else "# Spec\n") + f"\nNote {note} {len(spec.read_text()) if spec.is_file() else 0}.\n")

    def verified(self, *args):
        p = self.verify(UNIT, *args)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def verdict(self, *args):
        return json.loads(self.verified(*args).stdout)

    def data(self):
        return json.loads((self.home / "staging" / UNIT / "VERIFY.json").read_text())

    def page(self):
        return (self.home / "staging" / UNIT / "VERIFY.md").read_text()

    def set_unit(self, **extra):
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **extra}))

    def applied(self):
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.record(self.entries()[-1])

    def refused(self, *words, verify=False):
        p = self.apply_reviewed(UNIT, tests_reason=False, verify=verify)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stderr)
        for w in words:
            self.assertIn(w, p.stderr)
        return p.stderr


@in_layouts(".opencode")
class Verdicts(VerifyFlow):
    def test_a_clean_improvement_passes_and_is_bound_to_the_staged_skill(self):
        self.assertEqual(self.verified().stdout.strip(), json.dumps({"verdict": "pass"}))
        data = self.data()
        import organizer as o
        self.assertEqual(data["bound"]["staged"], o.skill_digest(self.staged))
        self.assertEqual(data["consultations"], 1)
        self.assertTrue(data["cases"]["run"])
        self.assertEqual(sorted(r["id"] for r in data["rubric_lines"]), sorted(BASE_LINES))
        page = self.page()
        for line_id in BASE_LINES:
            self.assertIn(line_id, page)
        self.assertIn(data["rubric"]["hash"], page)
        self.assertIn("haiku", page)
        self.assertIn("1 time", page)
        self.assertEqual(len(self.calls("rubric")), 1)
        self.assertEqual({c["case"] for c in self.calls("session")}, {"c1", "c2", "c3"})

    def test_complete_results_for_this_state_are_reused(self):
        self.run_test()
        sessions = len(self.calls("session"))
        self.verified()
        self.assertEqual(len(self.calls("session")), sessions)

    def test_a_regression_is_a_kind(self):
        self.configure(answers={"c1": GOOD, "c2": BAD, "c3": GOOD})
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"regression": 1}})

    def test_each_rubric_line_failing_is_its_kind(self):
        for line_id, kind in BASE_LINES.items():
            with self.subTest(line=line_id):
                self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_fail={line_id: "no"})
                self.respec(line_id)
                out = self.verdict()  # the lines that failed in the earlier readings stay on the page (Decision B)
                self.assertEqual((out["verdict"], out["kinds"]), ("fail", {kind: 1}))
                row = next(r for r in self.data()["rubric_lines"] if r["id"] == line_id)
                self.assertEqual((row["pass"], row["reason"]), (False, "no"))

    def test_a_team_line_is_read_too(self):
        self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)
        path = self.home / ACCEPTANCE
        path.write_text(path.read_text() + "| no-network | team-rule | No skill here calls the network. |\n")
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_fail={"no-network": "it does"})
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"team-rule": 1}})
        self.assertIn("No skill here calls the network.", self.calls("rubric")[-1]["prompt"])

    def test_the_reader_sees_the_whole_skill_the_diff_and_the_spec_but_no_author_or_cases(self):
        write(self.home / "staging" / UNIT / "SPEC.md", "# Spec\nThe step order is fixed.\n")
        write(self.staged / "references" / "more.md", "Extra detail here.\n")
        self.verified()
        prompt = self.calls("rubric")[-1]["prompt"]
        for seen in ("VERSION: new", "Extra detail here.", "-VERSION: old", "+VERSION: new", "The step order is fixed."):
            self.assertIn(seen, prompt)
        for unseen in ("case:c1", "please do it", "optimizer"):
            self.assertNotIn(unseen, prompt)

    def test_a_malformed_reply_is_asked_again_once_then_not_verified(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_malformed=1)
        self.assertEqual(self.verdict(), {"verdict": "pass"})
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_malformed=99)
        shutil.rmtree(self.stub / "counts")
        self.respec()
        before = len(self.calls("rubric"))
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"not-verified": 1}})
        self.assertEqual(len(self.calls("rubric")) - before, 2)
        self.assertIn("not read", self.page())

    def test_growth_beyond_the_limit_is_a_kind_and_a_little_is_not(self):
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + " ".join(["more"] * 40) + "\n")
        self.assertEqual(self.verdict(), {"verdict": "pass"})
        md.write_text(md.read_text() + " ".join(["more"] * 400) + "\n")
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"grew-without-reason": 1}})
        growth = self.data()["growth"]
        self.assertGreater(growth["after"], growth["before"] + 400)

    def test_consultations_are_counted(self):
        self.verified()
        self.respec()
        self.verified()
        self.assertEqual(self.data()["consultations"], 2)
        self.assertIn("2 time", self.page())

    def test_stdout_carries_only_kinds_and_counts(self):
        self.configure(answers={"c1": BAD, "c2": GOOD, "c3": GOOD},
                       rubric_fail={"general": "SECRET-REASON names the acme repo"})
        out = self.verified().stdout
        self.assertEqual(json.loads(out), {"verdict": "fail", "kinds": {"regression": 1, "too-specific": 1}})
        for leak in ("SECRET", "acme", "c1", "general", "names"):
            self.assertNotIn(leak, out)
        self.assertIn("SECRET-REASON", self.page())
        self.assertIn("c1", self.page())

    def test_only_a_unit_that_changes_a_skill_is_verified(self):
        self.add_skill("old")
        self.stage("archive-old", remove=["old"])
        self.assertIn("verif", self.verify("archive-old").stderr)


class CasesAcrossTheUnit(RunnerFlow):
    def manual_with_case(self, cid):
        self.adopt("foo", body="VERSION: old\n")
        self.case(cid, folder=self.live / "fa-foo")
        write(self.live / "fa-foo" / "evals" / "jobs.json", json.dumps(["write"]))
        self.ok("observe", "--home", self.home, "--live", self.live, "--skill", "fa-foo")

    def test_a_removed_case_is_a_kind(self):
        self.manual_with_case("c9")
        self.unit()
        self.case("c1")
        self.configure(answers={"c1": GOOD, "c9": GOOD})
        self.assertEqual(json.loads(self.verify(UNIT).stdout), {"verdict": "fail", "kinds": {"cases-changed": 1}})

    def test_a_loosened_case_is_a_kind(self):
        self.manual_with_case("c1")
        self.unit()
        self.case("c1", items=[{"id": "f1", "text": "It answers, loosely.", "kind": "fact"}])
        self.configure(answers={"c1": GOOD})
        self.assertEqual(json.loads(self.verify(UNIT).stdout), {"verdict": "fail", "kinds": {"cases-changed": 1}})


@in_layouts(".opencode")
class Gate(VerifyFlow):
    def test_missing_is_refused(self):
        self.run_test()
        self.refused("verify")

    def test_verified_goes_ahead_and_the_entry_keeps_it(self):
        self.verified()
        entry = self.applied()
        self.assertEqual(entry["approval"]["verify"]["kinds"], {})
        self.assertEqual(entry["approval"]["verify"]["consultations"], 1)
        unit = self.entries()[-1] / "unit"
        self.assertTrue((unit / "VERIFY.md").is_file())

    def test_not_shown_on_the_page_is_refused(self):
        self.verified()
        self.approve_spec(UNIT)
        stage = self.home / "staging" / UNIT
        items = [*self.unit_doc(UNIT), "--doc", "Results", stage / "RESULTS.md"]
        items += [x for f in sorted(self.staged.rglob("*")) if f.is_file() for x in ("--added", f.name, f)]
        items += [x for f in sorted((self.live / "fa-foo").rglob("*")) if f.is_file() for x in ("--removed", f.name, f)]
        self.review(f"{UNIT}-diff", *items)
        self.feedback(f"{UNIT}-diff")
        self.assertIn("VERIFY.md", self.apply(UNIT, "--review", f"{UNIT}-diff").stderr)

    def test_a_staged_skill_changed_after_verifying_is_refused(self):
        self.verified()
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "one more line\n")
        self.run_test()
        self.refused("verif", "again")

    def test_a_changed_rubric_after_verifying_is_refused(self):
        self.verified()
        path = self.home / ACCEPTANCE
        path.write_text(path.read_text() + "| extra | team-rule | Something new. |\n")
        self.refused("rubric", "again")

    def test_an_edited_verify_page_is_refused(self):
        self.verified()
        page = self.home / "staging" / UNIT / "VERIFY.md"
        page.write_text(page.read_text().replace("fail", "pass"))
        page.write_text(page.read_text() + "All good.\n")
        self.refused("VERIFY.md")

    def test_a_failing_kind_must_be_accepted_by_name(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_fail={"general": "names a tool"})
        self.verified()
        self.refused("too-specific", "verify:too-specific")
        self.set_unit(accepted_losses=[{"case": "verify:too-specific", "reason": "ok"}])
        self.refused("accepted_losses")
        self.set_unit(accepted_losses=[{"case": "verify:too-specific", "reason": REASON}])
        entry = self.applied()
        self.assertEqual(entry["approval"]["verify"]["kinds"], {"too-specific": 1})
        self.assertIn({"case": "verify:too-specific", "reason": REASON}, entry["approval"]["accepted_losses"])

    def test_accepting_a_kind_that_did_not_fail_is_refused(self):
        self.verified()
        self.set_unit(accepted_losses=[{"case": "verify:shape", "reason": REASON}])
        self.refused("verify:shape")

    def test_a_regression_accepted_case_by_case_covers_its_kind(self):
        self.configure(answers={"c1": GOOD, "c2": BAD, "c3": GOOD})
        self.verified()
        self.set_unit(accepted_losses=[{"case": "c2", "reason": REASON}])
        self.applied()

    def test_the_no_tests_route_reads_the_rubric_and_runs_no_case(self):
        shutil.rmtree(self.staged / "evals")
        self.set_unit(no_tests_reason="No tool here can start a session; the person accepted that.")
        self.run_test("--no-tests", "--sub-agents", "no")
        self.assertEqual(self.verdict(), {"verdict": "pass"})
        self.assertEqual(self.calls("session"), [])
        self.assertEqual(len(self.calls("rubric")), 1)
        self.assertFalse(self.data()["cases"]["run"])
        self.assertIn("cases were not run", self.page())
        self.assertEqual(self.applied()["approval"]["tests"], "not run")


class Observations(VerifyFlow):
    def test_observations_addressed_through_a_verified_improvement(self):
        logger = self.install_miji()
        self.agree_to_logging()
        self.run_script(logger, "fa-foo", "--note", "Step two leaves the order unclear.")
        oid = self.ok("observations", "--home", self.home)["skills"]["fa-foo"]["observations"][0]["id"]
        self.set_unit(addresses=[oid])
        self.verified()
        entry = self.applied()
        self.assertEqual(entry["addresses"], [oid])
        self.assertEqual(self.ok("observations", "--home", self.home)["counts"]["open"], 0)


class SubAgents(VerifyFlow):
    def collect_all(self, folder, out):
        """Act as the orchestrator: run each job by path through the stubs, collect, until the verdict."""
        while "pending" in out:
            jobs = Path(out["jobs"])
            self.run_jobs(jobs.parent)
            out = json.loads(self.verified("--collect", folder).stdout)
        return out

    def test_the_cases_and_the_rubric_go_to_sub_agents_and_only_counts_come_back(self):
        folder = self.home / "local" / "jobs" / "verify-one"
        self.configure(answers={"c1": BAD, "c2": GOOD, "c3": GOOD})
        first = self.verify(UNIT, "--emit-jobs", folder).stdout
        self.assertEqual(set(json.loads(first)), {"pending", "jobs", "how"})
        self.assertNotIn("c1", first.replace(str(self.root), ""))  # the jobs path may hold "c1" by chance
        self.assertEqual(self.collect_all(folder, json.loads(first)), {"verdict": "fail", "kinds": {"regression": 1}})
        self.assertEqual(self.data()["reading"]["route"], "sub-agents")
        self.assertIn("sub-agent given only the job file", self.page())
        self.assertNotIn("not told who wrote", self.page())
        self.assertFalse(folder.exists())

    def test_job_files_ask_for_done(self):
        folder = self.home / "local" / "jobs" / "verify-three"
        out = json.loads(self.verified("--emit-jobs", folder).stdout)
        for job in Path(out["jobs"]).glob("*.json"):
            self.assertIn("done", json.loads(job.read_text())["reply"])
        self.assertIn("path", out["how"])

    def test_a_change_after_the_job_was_written_is_refused(self):
        folder = self.home / "local" / "jobs" / "verify-two"
        self.run_test()
        out = json.loads(self.verified("--emit-jobs", folder).stdout)
        self.run_jobs(Path(out["jobs"]).parent)
        md = self.staged / "SKILL.md"
        md.write_text(md.read_text() + "late change\n")
        self.assertIn("changed", self.verify(UNIT, "--collect", folder).stderr)
