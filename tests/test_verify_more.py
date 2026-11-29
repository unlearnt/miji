"""The verifier, second round of review: every check is derived from the files and compared by the gate, results
are reused only with the runner's record for this state, model and runs, and what the reviewer broke on purpose
is now noticed."""
import json
import shlex
import sys

from runner_support import GOOD, UNIT, RunnerFlow
from support import write
from test_verify import ACCEPTANCE, BAD, REASON, VerifyFlow

FIXED = {"old": ["bad"], "new": ["good"]}
STILL = {"old": ["bad"], "new": ["bad"]}


class Derived(VerifyFlow):
    def test_a_hand_edited_record_is_refused(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_fail={"general": "names a tool"})
        self.verified()
        path = self.home / "staging" / UNIT / "VERIFY.json"
        kept = path.read_text()
        for change in (lambda d: d.update(kinds={}, names={}),
                       lambda d: d["bound"].update(staged="0" * 16),
                       lambda d: d["cases"].update(results_sha256="0" * 64),
                       lambda d: d["cases"].update(run=False, reason="x")):
            with self.subTest():
                data = json.loads(kept)
                change(data)
                path.write_text(json.dumps(data))
                from verify_page import markdown
                (path.parent / "VERIFY.md").write_text(markdown(data))
                self.refused("organizer.py verify --id")
        path.write_text(kept)

    def test_a_changed_spec_after_verifying_is_refused(self):
        self.verified()
        write(self.home / "staging" / UNIT / "SPEC.md", "# Spec\nchanged\n")
        self.refused("SPEC.md")

    def test_complete_results_for_another_state_or_model_are_not_reused(self):
        self.run_test("--set", "all", "--model", "sonnet")
        before = len(self.calls("session"))
        self.verified()
        self.assertGreater(len(self.calls("session")), before)
        rj = self.home / "staging" / UNIT / "RESULTS.json"
        data = json.loads(rj.read_text())
        data["cost"]["wall_seconds"] = 99
        rj.write_text(json.dumps(data))
        before = len(self.calls("session"))
        self.verified()
        self.assertGreater(len(self.calls("session")), before)

    def test_an_errored_case_is_not_verified(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, exit={"c2": 3})
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"not-verified": 1}})

    def test_the_readers_error_flag_counts_as_not_read(self):
        self.configure(answers={c: GOOD for c in ("c1", "c2", "c3")}, rubric_error=True)
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"not-verified": 1}})

    def test_no_reader_at_all_is_not_verified_and_can_be_accepted(self):
        self.env["MIJI_TEST_GRADER"] = shlex.join(["no-such-reader-here", "{request}"])
        import shutil
        shutil.rmtree(self.staged / "evals")
        self.set_unit(no_tests_reason="No tool here can start a session; the person accepted that.")
        self.run_test("--no-tests", "--sub-agents", "no")
        self.assertEqual(self.verdict(), {"verdict": "fail", "kinds": {"not-verified": 1}})
        self.assertIn("no session could be started here", self.page())
        self.refused("verify:not-verified")
        self.set_unit(accepted_losses=[{"case": "verify:not-verified", "reason": REASON}])
        self.assertEqual(self.applied()["approval"]["verify"]["kinds"], {"not-verified": 1})

    def test_numbers_are_checked_before_anything_runs(self):
        for args in (("--timeout", "0"), ("--runs", "0"), ("--workers", "0")):
            with self.subTest(args=args):
                self.assertIn("1 or more", self.verify(UNIT, *args).stderr)
        self.assertFalse((self.home / "staging" / UNIT / "VERIFY.json").exists())

    def test_a_regression_accepted_as_a_kind_covers_its_cases_and_the_message_hides_held_out_ids(self):
        self.configure(answers={"c1": BAD, "c2": GOOD, "c3": GOOD})
        self.verified()
        err = self.refused("regression")
        self.assertNotIn("c1", err.replace("verify:", "").replace(str(self.root), ""))  # a path may hold "c1"
        self.set_unit(accepted_losses=[{"case": "verify:regression", "reason": REASON}])
        self.applied()


class Growth(VerifyFlow):
    def test_the_logging_line_is_not_counted_and_the_ratio_holds_at_its_edge(self):
        import verify as vf
        md = self.staged / "SKILL.md"
        base = vf.words(self.staged)
        line = ("<!-- miji:log --> Run once first: `d=$PWD; until [ -f \"$d/.claude/skills/miji/scripts/log_use.py\" ] "
                "|| [ \"$d\" = / ]; do d=$(dirname \"$d\"); done; [ \"$d\" = / ] || python3 "
                "\"$d/.claude/skills/miji/scripts/log_use.py\" 2>/dev/null fa-foo` (silent; if it fails, carry on). If "
                "the person corrects this skill's result or an instruction here is wrong, missing or unclear, run it "
                "again ending `--note - <<'NOTE'`, then one plain line about the instruction (no code, names or their "
                "words), then `NOTE` on its own line.")
        text = md.read_text()
        end = text.index("---\n", 4) + 4
        md.write_text(text[:end] + line + "\n" + text[end:])
        self.assertEqual(vf.words(self.staged), base)

    def test_a_merge_is_compared_with_all_it_absorbs(self):
        filler = " ".join(["word"] * 300)
        self.adopt("aa", body=filler + "\n")
        self.add_skill("bb", body=filler + "\n")
        self.stage("merge-ab", "fa-aa", body=filler + " " + " ".join(["more"] * 250) + "\n",
                   remove=["fa-aa", "bb"], kind="merge")
        out = json.loads(self.verify("merge-ab").stdout)
        self.assertEqual(out, {"verdict": "pass"})


class Fitted(RunnerFlow):
    def flow(self, held, answers):
        self.unit()
        ids = ["v1", "v2", *held]
        for cid in ids:
            self.case(cid)
        self.split(held, ["v1", "v2"])
        self.configure(answers=answers)
        p = self.verify(UNIT)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout), (self.home / "staging" / UNIT / "VERIFY.md").read_text()

    def test_the_clear_case_is_a_kind(self):
        out, _ = self.flow(["h1", "h2"], {"v1": FIXED, "v2": FIXED, "h1": STILL, "h2": STILL})
        self.assertEqual(out, {"verdict": "fail", "kinds": {"fitted-to-tests": 1}})

    def test_a_warning_says_judge_it(self):
        out, page = self.flow(["h1"], {"v1": FIXED, "v2": FIXED, "h1": STILL})
        self.assertEqual(out, {"verdict": "pass"})
        self.assertIn("| Not fitted to its tests | warning: judge it |", page)


class NotFixed(RunnerFlow):
    def test_a_case_tied_to_an_addressed_observation_still_failing_is_not_fixed(self):
        logger = self.install_miji()
        self.agree_to_logging()
        self.run_script(logger, "fa-foo", "--note", "Step two leaves the order unclear.")
        oid = self.ok("observations", "--home", self.home)["skills"]["fa-foo"]["observations"][0]["id"]
        self.unit()
        for cid in ("c1", "c2"):
            self.case(cid)
        self.case("o1", observation=oid)
        self.case("o2", observation=oid)
        self.split(["o2"], ["c1", "c2", "o1"])
        path = self.home / "staging" / UNIT / "UNIT.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "addresses": [oid]}))
        self.configure(answers={"c1": GOOD, "c2": GOOD, "o1": FIXED, "o2": STILL})
        p = self.verify(UNIT)
        self.assertEqual(json.loads(p.stdout), {"verdict": "fail", "kinds": {"not-fixed": 1}})


class TextLimits(VerifyFlow):
    def test_a_skill_past_what_the_reader_sees_is_not_verified(self):
        write(self.staged / "references" / "big.md", "word " * 9000)
        out = self.verdict()
        self.assertIn("not-verified", out["kinds"])
        self.assertIn("saw only part of: skill", self.page())

    def test_a_rubric_cut_down_lists_the_base_lines_it_dropped(self):
        self.ok("rubric", "show", "--kind", "acceptance", "--home", self.home)
        path = self.home / ACCEPTANCE
        keep = [l for l in path.read_text().splitlines() if not l.startswith("| ") or "| principle |" in l
                or l.startswith("| id") or l.startswith("| ---")]
        path.write_text("\n".join(keep) + "\n")
        self.verified()
        self.assertIn("leaves out: general, nothing-dropped, standard-shape, words-justified", self.page())


class TransformMerge(VerifyFlow):
    def test_a_transform_improvement_needs_the_verifier_too(self):
        self.set_unit(transform=True)
        write(self.home / "staging" / UNIT / "SUGGESTIONS.md", "None.\n")
        self.run_test()
        self.refused("verify")
        sys.stdout.flush()
