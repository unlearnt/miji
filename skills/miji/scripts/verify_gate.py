"""miji verify gate: the check `apply` makes on the verifier's record. Python 3 stdlib only; used by apply.py.

Nothing in VERIFY.json is taken on trust: what failed is derived again from RESULTS.json, the rubric reading it
records and the staged skill as it is; VERIFY.md is written again and compared; the loop's record must agree with
the results' count of visible runs and with the verifier's count of consultations.
"""
import json, sys

import organizer as o
import rubrics
import verify as vf
import verify_runs as vr
from cases import RESULTS_JSON
from results import bound_to, build_table, extras_for, load_results
from verify_page import markdown

def load_record(path, again):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{path} is not readable ({e}): {again}")
    shape = {"bound": dict, "rubric": dict, "cases": dict, "growth": dict, "kinds": dict, "names": dict,
             "consultations": int, "rubric_lines": list, "reading": dict, "unit": str, "skill": str,
             "base_lines": dict, "earlier_answers": list, "at": str, "run_at": str, "earlier_runs": dict,
             "repeated_runs": list}
    if not isinstance(data, dict) or data.get("format") != vf.FORMAT or \
            not all(isinstance(data.get(k), t) for k, t in shape.items()):
        sys.exit(f"{path} is not a record this miji's verifier wrote: {again}")
    return data

def derived_again(plan, live_dir, manual, data, rubric):
    """The record as it should be, from the files as they are now; None where it cannot be."""
    if plan["no_tests_reason"]:
        cases = {"run": False, "reason": " ".join(plan["no_tests_reason"].split()), "not_run": vf.cases_not_run(plan)}
    else:
        rj = plan["stage"] / RESULTS_JSON
        results = load_results(rj)
        cases = {"run": True, "results_sha256": o.file_sha(rj),
                 "table": build_table(results, extras_for(plan, live_dir, manual))}
    reading = {**data["reading"], "lines": data["rubric_lines"], "cut": vf.cut_parts(plan)}
    read_lines = [{k: x.get(k) for k in ("id", "kind", "line")} for x in data["rubric_lines"]]
    lines_ok = not reading["read"] or read_lines == rubric["lines"]
    names = vf.derive(plan, cases, reading, vf.growth(plan))
    check_addressed(plan, cases.get("table"))
    return {"cases": vf.shown_cases(cases), "names": names, "kinds": {k: len(v) for k, v in names.items()},
            "growth": vf.growth(plan), "base_lines": vf.base_drift(rubric), "spec_sha256": o.file_sha(plan["stage"] / "SPEC.md"),
            "lines_ok": lines_ok}

def check_addressed(plan, table):
    """An observation the unit says it addresses is fixed: every case that names it passes. Otherwise take it out
    of "addresses" (the person may still accept the change, as `verify:not-fixed`)."""
    from cases import load_cases, observations_of
    if not table or not plan["addresses"]:
        return
    status = {r["id"]: r["status"] for r in table["cases"]}
    tied = observations_of(load_cases(plan["new"])[0])
    open_ = sorted({x for c, x in tied.items() if x in plan["addresses"] and status.get(c) not in ("pass", "fixed")})
    if open_:
        sys.exit(f"\"addresses\" names {', '.join(open_)}, and a case written for it does not pass. An observation is "
                 "addressed only when it is fixed: fix the skill, or take the id out of \"addresses\".")

def check_loop(plan, data, again):
    import loop
    results = json.loads((plan["stage"] / RESULTS_JSON).read_text(encoding="utf-8")) \
        if (plan["stage"] / RESULTS_JSON).is_file() else {}
    kept = loop.summary(plan["stage"])
    if kept is None:
        if results.get("loop") or data["loop"]:
            sys.exit("The loop worked on this unit, and its record (LOOP.json) is gone. Put it back; without it the "
                     "rounds and the budget cannot be shown.")
        if len(data["earlier_answers"]) != data["consultations"] - 1:
            sys.exit(f"The page lists {len(data['earlier_answers'])} earlier answer(s) of the verifier and it was "
                     f"consulted {data['consultations']} time(s): every answer is listed. {again}")
        return
    if data["loop"] != kept or data["consultations"] != kept["verifications"]:
        sys.exit(f"The loop's record changed since the verifier ran: {again}")
    if not plan["no_tests_reason"] and results.get("visible_runs") != kept["visible_runs"]:
        sys.exit(f"The results count {results.get('visible_runs')} visible run(s), and the loop's record "
                 f"{kept['visible_runs']}: every visible run of a unit in the loop is a judged round. Show the person "
                 "what happened; a run made outside the loop cannot be recorded afterwards.")

def unaccepted(data, accepted, blocking):
    """The failing kinds the person did not accept: by name (verify:<kind>), or each of its entries one by one
    when they are all entries of the results table (a regression accepted case by case). A kind that failed in
    an earlier run on the same skill this round is accepted only by name."""
    open_ = []
    for kind, n in data["kinds"].items():
        names = data["names"].get(kind, [])
        case_by_case = names and all(x in blocking and x in accepted for x in names)
        if vf.ACCEPT_PREFIX + kind not in accepted and not case_by_case:
            open_.append(f"{kind} {n}")
    open_ += [f"{kind} (failed in {n} earlier run(s) of the same skill)"
              for kind, n in vr.blocking(data["earlier_runs"]).items() if vf.ACCEPT_PREFIX + kind not in accepted]
    return open_

def check_verified(home, plan, live_dir, blocking, manual):
    """For a unit the verifier checks: VERIFY.json made for exactly this state, spec and acceptance rubric, matching
    what the files say now, a VERIFY.md that matches it, a consistent loop record, and every failing kind accepted
    by name. Returns what the approval records."""
    path, unit = plan["stage"] / vf.VERIFY_JSON, plan["id"]
    again = f"run `organizer.py verify --id {unit}` again and show VERIFY.md on the diff page."
    if not path.is_file():
        sys.exit(f"This {plan['kind']} goes live only once the verifier has checked it: run `organizer.py verify --id "
                 f"{unit}` once the change has settled, and show {vf.VERIFY_MD} on the diff review page.")
    data = load_record(path, again)
    differ = sorted(k for k, v in bound_to(plan, live_dir).items() if data["bound"].get(k) != v)
    if differ:
        sys.exit(f"The verifier checked another state of this unit ({', '.join(differ)} changed since): {again}")
    rubric = rubrics.load(home, "acceptance")
    if data["rubric"].get("hash") != rubric["hash"]:
        sys.exit(f"The acceptance rubric changed since the verifier read it: {again}")
    now = derived_again(plan, live_dir, manual, data, rubric)
    if now["spec_sha256"] != data.get("spec_sha256"):
        sys.exit(f"The rubric was read against another SPEC.md than the one on the approved page: {again}")
    if now["cases"] != data["cases"]:
        sys.exit(f"The test results changed since the verifier ran: {again}")
    if not now["lines_ok"] or any(now[k] != data[k] for k in ("names", "kinds", "growth", "base_lines")):
        sys.exit(f"{vf.VERIFY_JSON} does not match what it records: {again}")
    md = plan["stage"] / vf.VERIFY_MD
    if not md.is_file() or md.read_text(encoding="utf-8") != markdown(data):
        sys.exit(f"{vf.VERIFY_MD} does not match {vf.VERIFY_JSON}: {again}")
    check_loop(plan, data, again)
    problem = vr.latest_problem(plan["stage"], data)
    if problem:
        sys.exit(f"{problem}: {again}")
    earlier = vr.earlier_failures(plan["stage"], vr.round_now(plan["stage"]), vr.staged_digest(plan["new"]),
                                  data["kinds"], data["run_at"])
    if earlier != data["earlier_runs"] or data.get("repeated_runs") != vr.repeats_shown(plan["stage"]):
        sys.exit(f"{vf.VERIFY_JSON} does not match the verifier's record of its runs: {again}")
    accepted = {x["case"] for x in plan["accepted_losses"]}
    reported = {*data["kinds"], *data["earlier_runs"]}
    stray = sorted(x for x in accepted if x.startswith(vf.ACCEPT_PREFIX) and x[len(vf.ACCEPT_PREFIX):] not in reported)
    if stray:
        sys.exit(f"\"accepted_losses\" names {', '.join(stray)}, which the verifier did not report.")
    open_ = unaccepted(data, accepted, {b["case"] for b in blocking})
    if open_:
        sys.exit(f"The verifier did not pass this unit: {', '.join(open_)}. VERIFY.md has the "
                 "detail for the person. Fix the skill and verify again within the budget, or name each kind the "
                 f"person accepts ({', '.join(vf.ACCEPT_PREFIX + k.split()[0] for k in open_)}), with their reason, as "
                 "{\"case\": \"verify:<kind>\", \"reason\": ...} under \"accepted_losses\" in UNIT.json and show the "
                 "page again.")
    return {"verify": {"sha256": o.file_sha(path), "kinds": data["kinds"], "rubric_hash": data["rubric"]["hash"],
                       "consultations": data["consultations"], "model": data["model"],
                       "route": data["reading"]["route"], "earlier_runs": data["earlier_runs"],
                       "runs_again": len(data["repeated_runs"])}, **({"loop": data["loop"]} if data["loop"] else {})}
