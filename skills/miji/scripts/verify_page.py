"""miji verify page: VERIFY.md, written for the person's diff review page from VERIFY.json, and written the same
way again by the gate to compare. Python 3 stdlib only; used by verify.py and verify_gate.py."""
from verify import NO_LOOP, ROUTES, SAME_AGENT
from verify_runs import AGAIN_WHY, blocking

def cell(text):
    return " ".join(str(text).split()).replace("|", "\\|")

def kinds_text(kinds):
    return ", ".join(f"{k} {n}" for k, n in kinds.items())

def verdict(d):
    failed = [kinds_text(d["kinds"])] if d["kinds"] else []
    failed += [f"{k} in {n} earlier run(s) of the same skill" for k, n in blocking(d["earlier_runs"]).items()]
    return "pass" if not failed else "not passed: " + "; ".join(failed)

def head(d):
    r, drift = d["reading"], d["base_lines"]
    reader = ROUTES[r["route"]] + (f", on {d['model']}" if r["route"] == "direct" else "")
    out = [f"# Verification of {d['unit']} ({d['skill']})", "", f"Verdict: {verdict(d)}.", ""]
    if d["loop"] and d["loop"]["optimizer"] == "same-agent":
        out += [f"**{SAME_AGENT}**", ""]
    if not d["loop"]:
        out += [f"**{NO_LOOP}**", ""]
    out += [f"The verifier was consulted {d['consultations']} time(s) for this unit; each consultation makes the "
            "held-out cases a little less held out.",
            f"Acceptance rubric: {d['rubric']['file']}, hash {d['rubric']['hash']}. Read by {reader}.",
            f"Spec: {'SPEC.md ' + d['spec_sha256'][:12] if d['spec_sha256'] else 'none'}."]
    if d["reread"]:
        out.append("The rubric reading kept for this state (verify_readings.json) was gone, so the rubric was read "
                   "again: this reading is counted as a consultation, and the earlier one is listed below.")
    if d.get("held_out_shown"):
        out.append(f"Held-out rows were printed to the agent {d['held_out_shown']} time(s) (`test --show-held-out`).")
    if drift["missing"] or drift["changed"]:
        out.append("Base lines this project's rubric leaves out: " + (", ".join(drift["missing"]) or "none") +
                   "; base lines it changed: " + (", ".join(drift["changed"]) or "none") + ".")
    return out

def answers_part(d):
    """Every answer the verifier gave before this one, for this round of the loop (or this unit without one), so a
    pass after several tries is seen as such."""
    if not d["earlier_answers"]:
        return []
    when = f"round {d['loop']['rounds_used']}" if d["loop"] else "this unit"
    verdict = lambda a: "pass" if not a["kinds"] else "not passed: " + ", ".join(f"{k} {n}" for k, n in a["kinds"].items())
    return ["", f"## Earlier answers for {when}", "",
            f"The verifier answered {len(d['earlier_answers'])} time(s) before this answer:",
            *[f"- {cell(a['at'])}: {verdict(a)}" for a in d["earlier_answers"]]]

def other_units_part(d):
    """The verifier's consultations for this skill in other units (abandoned or still staged) since its last applied
    change: shown so every consultation is counted, never blocking."""
    found = d.get("other_units") or []
    if not found:
        return []
    out = ["", "## The verifier on this skill in other units", "",
           "Consultations for this skill in other units since its last applied change. Shown, not blocking: each one "
           "made the held-out cases a little less held out."]
    for x in found:
        state = "abandoned" if x.get("abandoned") else "still staged"
        about = ", ".join(cell(n) for n in x.get("names") or [])
        out.append(f"- {cell(x['unit'])} ({state}; about {about or 'no skill'}): {x['consultations']} consultation(s), {x['runs_again']} run(s) "
                   f"again; failing kinds seen: {', '.join(x['kinds_seen']) or 'none'}.")
    return out

def repeats_part(d):
    """Every time the verifier was run again, with its verdict and why, so a pass after failing runs shows."""
    found = d["repeated_runs"]
    if not found:
        return []
    when = f"round {d['loop']['rounds_used']}" if d["loop"] else "this unit"
    out = ["", f"## The verifier run again, {when}", "",
           f"The verifier was run again {len(found)} time(s): each time the test cases ran again and a kept rubric "
           "reading was reused, not read again, and not counted as a consultation."]
    for x in found:
        result = kinds_text(x["kinds"]) or "pass"
        out.append(f"- {cell(x['at'])}: {result}; run again because {AGAIN_WHY.get(x['why'], x['why'])} (reading of "
                   f"{cell(x['reading_at'])}).")
    return out

def numbers(runs):
    return ", ".join(map(str, runs[:-1])) + " and " + str(runs[-1]) if len(runs) > 1 else str(runs[0])

def earlier_runs_part(d):
    found = d["earlier_runs"]
    if not found:
        return []
    out = ["", "## Failed in an earlier run of the same skill", "",
           "These kinds do not fail in this run, and failed in another run of the verifier on exactly this staged "
           "skill in the same round. Each blocks unless the person accepts it by name."]
    for kind, x in found.items():
        word = "runs" if len(x["runs"]) > 1 else "run"
        out.append(f"- {kind}: failed in {word} {numbers(x['runs'])} of {x['of']}; blocks unless accepted as "
                   f"verify:{kind}.")
    return out

def loop_part(d):
    lp = d["loop"]
    if not lp:
        return []
    who = "a fresh sub-agent" if lp["optimizer"] == "sub-agent" else "the same agent that wrote the cases"
    return ["", "## The loop", "", f"Asked: \"{cell(lp['question'])}\". The person agreed: \"{cell(lp['approved_in_chat'])}\".",
            f"Rounds used: {lp['rounds_used']} of {lp['rounds_agreed']} (budgets agreed: {lp['budgets_agreed']}). Test "
            f"model: {lp['test_model']}, {lp['runs']} run(s) per case. Visible runs: {lp['visible_runs']}. Verifier "
            f"consultations: {lp['verifications']}. The skill was changed by {who}."
            + (f" {lp['unfinished_runs']} judge run(s) started and not finished (not counted)."
               if lp["unfinished_runs"] else "")]

def cases_part(d):
    c, g, names = d["cases"], d["growth"], d["names"]
    if c["run"]:
        lines = [f"Every case, held-out ones included, ran on the version before and after (RESULTS.md; results "
                 f"{c['results_sha256'][:12]}). Held-out set run {c['held_out_runs']} time(s) for this unit.",
                 "Statuses: " + (", ".join(f"{k} {v}" for k, v in sorted(c["counts"].items())) or "none") + ".",
                 "Blocking in the results: " + (", ".join(c["blocking"]) or "none") + "."]
        if not c["held_out_cases"]:
            lines.append("No case was held out, so nothing checks whether the change was fitted to its tests.")
    else:
        lines = [f"Test cases were not run. The person's reason: {c['reason']}"]
        if c.get("not_run"):
            lines.append(f"{c['not_run']} test case(s) are kept, not run on this machine.")
    named = lambda k: ", ".join(names.get(k, [])) or "ok"
    fitted = names.get("fitted-to-tests") and named("fitted-to-tests") or (
        "warning: judge it" if c.get("fitted") == "warning" else "ok")
    checks = [("Nothing that passed before fails now", named("regression")),
              ("Each observation the unit addresses is fixed", named("not-fixed")),
              ("No case removed or loosened", named("cases-changed")),
              ("Not fitted to its tests", fitted),
              ("Everything was checked", named("not-verified")),
              (f"Growth: {g['before']} words before, {g['after']} after", "ok" if g["ok"] else f"grew {g['limit']}")]
    return ["", "## Test cases", "", *lines, "", "| Check | Result |", "| --- | --- |",
            *[f"| {cell(a)} | {cell(b)} |" for a, b in checks]]

def rubric_part(d):
    r = d["reading"]
    out = ["", "## Acceptance rubric", ""]
    if r["read"]:
        out += ["| Line | Kind | Result | Reason |", "| --- | --- | --- | --- |",
                *[f"| {x['id']}: {cell(x['line'])} | {x['kind']} | {'pass' if x['pass'] else 'fail'} | "
                  f"{cell(x['reason'])} |" for x in d["rubric_lines"]]]
    elif r["route"] == "none":
        out.append("The rubric was not read: no session could be started here.")
    else:
        out.append(f"The rubric was not read: no reply in the expected form after {r['tries']} tries.")
    if r["cut"]:
        out += ["", f"The reader saw only part of: {', '.join(r['cut'])}; the rest was not checked."]
    return out

def markdown(d):
    return "\n".join(head(d) + answers_part(d) + other_units_part(d) + repeats_part(d) + earlier_runs_part(d) + loop_part(d) + cases_part(d) + rubric_part(d) +
                     ["", "Behaviour outside these checks is unchecked.", ""])
