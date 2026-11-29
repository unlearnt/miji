#!/usr/bin/env python3
"""Scenarios for miji's own six skills: whole runs with a scripted person, in throwaway projects. Stdlib only.

    python3 scenarios/run.py list
    python3 scenarios/run.py check                    validate every scenario and project; start nothing
    python3 scenarios/run.py run [--skill S] [--id ID] [--model M] [--runs N] [--set visible|all]
    python3 scenarios/run.py results                  the table for CHANGELOG.md: per skill, before and after

`run` starts real sessions and costs tokens: the maintainer runs it (see scenarios/README.md). It prints only the
table; raw transcripts go to scenarios/runs/, which is never committed.
"""
import argparse, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True  # nothing written beside the scenarios
sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import paths  # noqa: E402  (puts miji's scripts on the path)
import build  # noqa: E402
import confine  # noqa: E402
import runall  # noqa: E402
import sessions as s  # noqa: E402
import spec  # noqa: E402
import table  # noqa: E402

DEFAULT_WORKERS = 2
CHECK_WORKERS = 4

def loaded():
    scenarios, jobs, projects, problems = spec.load_all()
    if problems:
        sys.exit("Scenario problems (see `check`):\n- " + "\n- ".join(problems))
    return scenarios, jobs, projects

def cmd_list(a):
    scenarios, _, _ = loaded()
    for sc in scenarios:
        print(f"{sc['skill']:15} {sc['id']:40} {'held-out' if sc.get('held_out') else 'visible ':8} "
              f"{', '.join(sc['projects'])}  ({sc['job']})")

def cmd_check(a):
    """Every scenario and project is valid; then each scenario's starting state is built (no session) to see that
    what its story presumes holds and that doing nothing does not pass it."""
    scenarios, jobs, projects, problems = spec.load_all()
    if (paths.SKILLS / "miji" / "CONFINED").exists():
        problems.append("skills/miji/CONFINED exists in this repository: a confinement file belongs only in a "
                        "throwaway project's installed copy. Remove it.")
    import skilltext
    problems += skilltext.problems()
    if not problems:
        import premises
        with ThreadPoolExecutor(max_workers=CHECK_WORKERS) as pool:
            problems = [p for found in pool.map(premises.evaluate, scenarios) for p in found]
    out = {"ok": not problems, "scenarios": len(scenarios), "projects": sorted(projects),
           "coverage": spec.coverage(scenarios, jobs), "problems": problems}
    print(json.dumps(out, indent=1))
    if problems:
        sys.exit(1)

def chosen(scenarios, a):
    picked = [x for x in scenarios if (not a.skill or x["skill"] == a.skill) and (not a.id or x["id"] == a.id)
              and (a.set == "all" or not x.get("held_out"))]
    if not picked:
        sys.exit("No scenario matches (held-out ones run only with --set all).")
    return picked

def options(a, run_id):
    grader, _ = s.template(None, s.GRADER_ENV, True)
    return {"run_id": run_id, "model": a.model, "person_model": a.person_model, "grader_model": a.grader_model,
            "grader": grader, "timeout": a.timeout, "keep_scratch": a.keep_scratch}

def cmd_run(a):
    if a.runs < 1 or a.workers < 1 or not a.max_cost > 0:
        sys.exit("--runs and --workers must be 1 or more, and --max-cost a positive number of dollars.")
    for model, flag in ((a.model, "--model"), (a.person_model, "--person-model"), (a.grader_model, "--grader-model")):
        runall.check_model_id(model, flag)
    scenarios, jobs, _ = loaded()
    picked = chosen(scenarios, a)
    confine.refuse_temp_inside_home(build.scratch_base())
    coverage = {k: v["without_scenario"] for k, v in spec.coverage(scenarios, jobs).items()}
    records, meta, stopped = runall.run(a, picked, coverage, options)
    print(table.printed(table.rows(records), a.show_held_out))
    if stopped:
        sys.exit("Interrupted: every session was stopped and the scratch projects removed; the results so far are "
                 "saved, marked interrupted.")
    if meta["over_budget"]:
        sys.exit(f"Over budget: the run passed --max-cost {a.max_cost} (spent {meta['spent']}); every session was "
                 "stopped and the results are saved, marked over budget.")

def cmd_results(a):
    runs = table.all_runs()
    if not runs:
        sys.exit("No scenario run is saved yet (scenarios/runs/ is empty).")
    accepted = {}
    for given in a.accept or []:
        sid, _, why = given.partition("=")
        if not sid or len(why.split()) < 3:
            sys.exit(f"--accept {given!r}: give SCENARIO=the reason, in a sentence.")
        accepted[sid] = why.strip()
    text = table.changelog(runs, sorted({r["skill"] for run in runs for r in run["records"]}), accepted,
                           a.show_held_out, a.label_unreal)
    runall.runs_folder("")
    (paths.RUNS / "RESULTS.md").write_text(text + "\n", encoding="utf-8")
    print(text)

def parser():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    r = sub.add_parser("run")
    r.add_argument("--skill")
    r.add_argument("--id")
    r.add_argument("--model", required=True, help="the full model id the sessions run on (such as claude-haiku-5-5)")
    r.add_argument("--runs", type=int, default=1, help="runs of each scenario on each of its projects")
    r.add_argument("--set", choices=("visible", "all"), default="visible")
    r.add_argument("--person-model", required=True, help="a full model id; the cheapest is enough")
    r.add_argument("--grader-model", required=True, help="a full model id; the cheapest is enough")
    r.add_argument("--timeout", type=int, default=3600 // 2, help="seconds per turn")
    r.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    r.add_argument("--keep-scratch", action="store_true", help="keep each run's throwaway project")
    r.add_argument("--max-cost", type=float, required=True, help="dollars the whole run may spend; it stops past them")
    r.add_argument("--show-held-out", action="store_true", help="show held-out rows one by one (else only counts)")
    r.add_argument("--preflight-only", action="store_true", help="start the preflight session and nothing else")
    r.set_defaults(fn=cmd_run)
    res = sub.add_parser("results")
    res.add_argument("--accept", action="append", metavar="SCENARIO=REASON",
                     help="a regression the maintainer accepts by name, with the reason")
    res.add_argument("--show-held-out", action="store_true")
    res.add_argument("--label-unreal", action="store_true",
                     help="print results of stand-in, over-budget or interrupted runs, labelled NOT EVIDENCE")
    res.set_defaults(fn=cmd_results)
    return p

def main(argv=None):
    a = parser().parse_args(argv)
    a.fn(a)

if __name__ == "__main__":
    main()
