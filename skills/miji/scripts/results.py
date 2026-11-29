"""miji test results: the rules that turn runs into a table, RESULTS.md, and the check `apply` makes on them.
Python 3 stdlib only; used by runner.py and apply.py.

RESULTS.json keeps the raw outcome of every run. Everything shown (statuses, what blocks, RESULTS.md) is rebuilt
from those raw outcomes by the functions here, by the runner and again by `apply`, so editing a derived field
changes nothing and editing RESULTS.md is caught.
"""
import hashlib, json, re, sys, unicodedata

import organizer as o
from cases import (EVALS, FITTED, RESULTS_JSON, RESULTS_MD, case_changes, case_files, held_out, load_cases,
                   observations_of, read_split, MIN_CASES_FOR_HELD_OUT)

FORMAT = 1
MIN_REASON_CHARS, MIN_REASON_WORDS = 15, 3  # a reason the person gave is a sentence, not "ok"
OUTCOMES = ("pass", "fail", "errored", "ungraded")
BLOCKING_STATUSES = ("regression", "ungraded", "errored")

# ---------- one case ----------

def side_result(outcomes):
    """errored, ungraded, pass, unstable (failed once, passed otherwise) or fail. No runs, or an outcome this
    miji does not write, counts as errored."""
    if not outcomes or "errored" in outcomes or not set(outcomes) <= set(OUTCOMES):
        return "errored"
    if "ungraded" in outcomes:
        return "ungraded"
    fails = outcomes.count("fail")
    return "pass" if not fails else "unstable" if fails == 1 and "pass" in outcomes else "fail"

def noisy(outcomes):
    return "pass" in outcomes and "fail" in outcomes

def case_status(before, after, without):
    b, a = side_result(before), side_result(after)
    for bad in ("errored", "ungraded"):
        if bad in (a, b):
            return bad
    if a == "fail":
        return "still-failing" if b == "fail" else "regression"
    status = "unstable" if "unstable" in (a, b) else "fixed" if b == "fail" else "pass"
    return "does-not-test-the-skill" if without and side_result(without) == "pass" else status

def n_of_m(outcomes):
    return f"{outcomes.count('pass')}/{len(outcomes)}" if outcomes else "-"

# ---------- the whole table ----------

def clean(outcomes, result):
    return not noisy(outcomes) and side_result(outcomes) == result

def fitted(rows):
    """Whether the visible cases improved far more than the held-out ones did. Only cases whose runs agreed on
    both sides count. Rate = cases fixed / cases that failed before. A held-out rate under half the visible rate
    is a warning to judge; it blocks only in the clear case: held-out cases had room (two or more failed
    before) and not one of them was fixed."""
    def rate(rs):  # a case that went from failing to unstable is undecided and not counted
        room = [r for r in rs if clean(r["before"], "fail") and not noisy(r["after"])]
        fixed = [r for r in room if clean(r["after"], "pass")]
        return len(room), len(fixed)
    vis_room, vis_fixed = rate([r for r in rows if r["set"] == "visible"])
    ho_room, ho_fixed = rate([r for r in rows if r["set"] == "held-out"])
    if not (vis_fixed and ho_room) or ho_fixed / ho_room >= (vis_fixed / vis_room) / 2:
        return None
    return "blocking" if ho_fixed == 0 and ho_room >= 2 else "warning"

def before_passed(rows, which):
    rs = [r for r in rows if r["set"] == which]
    return {"passed": sum(side_result(r["before"]) == "pass" for r in rs), "of": len(rs)}

def build_table(data, extras):
    """The table from RESULTS.json's raw outcomes and from what the gate recomputes itself (`extras`: skills of
    the manual edited but not tested, cases removed or changed since the version before)."""
    rows = []
    for raw in data["raw_cases"]:
        row = {"id": raw["id"], "job": raw["job"], "set": raw["set"], "before": n_of_m(raw["before"]),
               "after": n_of_m(raw["after"]), "status": case_status(raw["before"], raw["after"], raw.get("without"))}
        if raw.get("without") is not None:
            row["without"] = n_of_m(raw["without"])
        if noisy(raw["before"]) or noisy(raw["after"]):
            row["noisy"] = True
        if raw.get("errors"):
            row["errors"] = raw["errors"]
        if raw.get("judgment"):
            row["judgment"] = raw["judgment"]
        if raw.get("denials"):
            row["denials"] = raw["denials"]
        rows.append(row)
    fit = fitted(data["raw_cases"])
    blocking = [{"case": r["id"], "status": r["status"]} for r in rows if r["status"] in BLOCKING_STATUSES]
    blocking += [{"case": FITTED, "status": FITTED}] if fit == "blocking" else []
    blocking += [{"case": f"removed:{c}", "status": "case removed"} for c in extras["removed"]]
    blocking += [{"case": f"changed:{c}", "status": "case changed"} for c in extras["changed"]]
    blocking += [{"case": f"edited:{s}", "status": "edited, not tested"} for s in extras["edited"]]
    blocking += [{"case": "split-changed", "status": "split changed"}] if extras["split_changed"] else []
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"unit": data["unit"], "skill": data["skill"], "mode": data["mode"], "set": data["set"],
            "complete": data["complete"], "cases": rows, "counts": counts,
            "before_passed": {s: before_passed(data["raw_cases"], s) for s in ("visible", "held-out")},
            "coverage": data["coverage"], "models": data["models"], "cost": data["cost"],
            "commands": data.get("commands", {}),
            "held_out_runs": data["held_out_runs"], "fitted_to_tests": fit,
            "before_from_cache": data.get("before_from_cache", 0),
            "noisy": [r["id"] for r in rows if r.get("noisy")], "skipped_links": data.get("skipped_links", []),
            "left_out": data.get("left_out", []),
            "edited_not_tested": extras["edited"], "removed_cases": extras["removed"],
            "changed_cases": extras["changed"], "blocking": blocking}

def markdown(table):
    cell = lambda s: str(s).replace("|", "\\|")
    bp, cost = table["before_passed"], table["cost"]
    sessions = "; ".join(f"{kind}: " + ", ".join(f"{n} on {m}" for m, n in by.items())
                         for kind, by in cost["sessions"].items() if by) or "none"
    spent = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in cost.items() if k not in ("sessions", "wall_seconds"))
    lines = [f"# Test results for {table['unit']} ({table['skill']})", "",
             f"The version before already passed {bp['visible']['passed']} of {bp['visible']['of']} visible cases "
             f"and {bp['held-out']['passed']} of {bp['held-out']['of']} held-out cases.", "",
             f"Run by: {'sub-agents (as trustworthy as the agent that ran them)' if table['mode'] == 'sub-agents' else 'test sessions started by the script'}"
             f"{commands_line(table['commands'])}. "
             f"Test model: {table['models']['test']}. Grader: {table['models']['grader']}. Sessions: {sessions}. "
             f"Time: {cost['wall_seconds']} s{'. ' + spent.capitalize() if spent else ''}. "
             f"Before results reused: {table['before_from_cache']}. Held-out set run {table['held_out_runs']} time(s) for this unit. Cases run: {table['set']}"
             f"{'' if table['complete'] else ' (not all cases)'}.", "",
             "| Case | Job | Set | Before | After | Status |", "| --- | --- | --- | --- | --- | --- |"]
    for r in table["cases"]:
        status = r["status"] + (" (noisy)" if r.get("noisy") else "")
        lines.append(f"| {cell(r['id'])} | {cell(r['job'])} | {r['set']} | {r['before']} | {r['after']} | {status} |")
    lines += [f"- {r['id']}: {side} did not run: {cell(why)}" for r in table["cases"]
              for side, whys in r.get("errors", {}).items() for why in whys]
    lines += [f"- {r['id']}: tool calls denied: " + ", ".join(f"{k} {v}" for k, v in r["denials"].items())
              for r in table["cases"] if r.get("denials")]
    judged = [f"- {r['id']} {j}: before {v['before']}, after {v['after']}"
              for r in table["cases"] for j, v in r.get("judgment", {}).items()]
    if judged:
        lines += ["", "Judgment items (graded twice, never decide a pass):", *judged]
    if table["noisy"]:
        lines += ["", "Noisy (runs disagreed; one run cannot tell a real change from chance here, so run these "
                      "with --runs 3): " + ", ".join(table["noisy"])]
    if table["fitted_to_tests"] == "warning":
        lines += ["", "Warning: the visible cases improved far more than the held-out ones. Judge whether the change "
                      "was fitted to its tests."]
    lines += ["", "Jobs with no case: " + (", ".join(table["coverage"]["without_case"]) or "none"),
              "Skills of the manual edited but not tested: " + (", ".join(table["edited_not_tested"]) or "none"),
              "Cases removed: " + (", ".join(table["removed_cases"]) or "none") + ". Cases changed: " +
              (", ".join(table["changed_cases"]) or "none") + ".",
              "Links left out of the scratch projects: " + (", ".join(table["skipped_links"]) or "none"),
              "Files left out of the test project (a tool would load them at session start): " +
              (", ".join(table.get("left_out", [])) or "none"),
              "Blocking: " + (", ".join(f"{b['case']} ({b['status']})" for b in table["blocking"]) or "none"),
              "", "Behaviour outside these cases is unchecked.", ""]
    return "\n".join(lines)

def commands_line(commands):
    return "".join(f", {v['kind']} {k} command {v['sha256'][:12]}" for k, v in sorted(commands.items()))

NO_TESTS_FILE = "NO_TESTS.json"  # in the unit's staging folder: what the agent stated about sub-agents
SUB_AGENT_ANSWERS = ("yes", "no")
STATED = {"yes": "The agent stated that its tool can start other agents (sub-agents).",
          "no": "The agent stated that its tool cannot start other agents (sub-agents), so the sub-agent route was "
                "not available either."}

def no_tests_markdown(unit, reason, not_run=0, sub_agents="no"):
    kept = (f"The skill has {not_run} test case(s), not run on this machine: no test session can start here. "
            "They are kept for a machine that can run them.\n\n") if not_run else ""
    return (f"# Test results for {unit}\n\nTests were not run for this unit. The person's reason: "
            f"{' '.join(reason.split())}\n\n{STATED[sub_agents]}\n\n{kept}Nothing about this change was checked by "
            "tests.\n")

def stated_sub_agents(stage):
    """What the agent stated, with `test --no-tests --sub-agents`, about its tool starting other agents; None when
    nothing was stated."""
    try:
        found = json.loads((stage / NO_TESTS_FILE).read_text(encoding="utf-8")).get("sub_agents")
    except (OSError, ValueError, AttributeError):
        return None
    return found if found in SUB_AGENT_ANSWERS else None

def cases_not_run(plan, sub_agents=None):
    """The case files the no-tests route keeps unrun: allowed only where no test session can start, directly or
    through sub-agents (which the agent states, since the script cannot see it)."""
    import sessions
    owners = case_file_owners(plan)
    stated = sub_agents or stated_sub_agents(plan["stage"])
    if owners and (sessions.direct_possible() or stated == "yes"):
        how = "test sessions can start here" if sessions.direct_possible() else \
            "the agent stated that its tool can start sub-agents, which can run them (--emit-jobs, --collect)"
        sys.exit(f"{', '.join(owners)} {'has' if len(owners) == 1 else 'have'} a case file and {how}, so "
                 f"\"no_tests_reason\" does not apply: run the tests with `organizer.py test --id {plan['id']}` "
                 "(fix a broken case rather than skip the tests).")
    return len(case_files(plan["new"] / EVALS)) if owners and (plan["new"] / EVALS).is_dir() else 0

# ---------- what the results are bound to ----------

def edits_digest(edits):
    h = hashlib.sha256()
    for e in sorted(edits, key=lambda e: e["path"]):
        h.update(e["path"].encode() + b"\0" + e["staged"].read_bytes() + b"\0")
    return h.hexdigest()[:16]

def seen_digest(skill):
    """A digest of what a scratch project holds of a skill (no evals/, no links), the same the cache uses."""
    import sessions
    h = hashlib.sha256()
    for rel, p in sessions.skill_files(skill)[0]:
        h.update(rel.encode() + b"\0" + sessions.seen_bytes(rel, p) + b"\0")
    return h.hexdigest()[:16]

def before_skills(plan, live_dir):
    """The skills on the before side: the project as it is, plus, for a transform that is not an update, the
    originals it takes from the inbox. An update (an improvement) is tested against the skill in the manual as it
    is, never against its new original."""
    live = [d for d in sorted(live_dir.iterdir()) if (d / "SKILL.md").is_file()]
    with_originals = plan.get("transform") and plan["kind"] != "improvement"
    originals = list(plan["inbox"]) if with_originals else []
    same = [(d, p) for p in originals for d in live if o.name_key(d.name) == o.name_key(p.name)]
    if same:
        sys.exit("The before side of the tests would hold two skills of the same name, merged into one folder: " +
                 "; ".join(f"{d} and {p}" for d, p in same) + ". Archive the pending one in the skills folder, or "
                 "take the original into the inbox under another name, then run the tests.")
    return live + originals

def bound_to(plan, live_dir):
    """Everything the results depend on: the unit, whether it is a transform, which skills the before side
    held, the staged skill, the skills it replaces, every other live skill, and the staged edits."""
    removed = {d.name for d in plan["removes"]}
    live = {d.name: seen_digest(d) for d in sorted(live_dir.iterdir())
            if (d / "SKILL.md").is_file() and d.name not in removed}
    return {"unit": plan["id"], "transform": bool(plan.get("transform")),
            "before": [f"{d.parent.name}/{d.name}" for d in before_skills(plan, live_dir)],
            "staged": o.skill_digest(plan["new"]),
            "inbox": {p.name: seen_digest(p) for p in plan["inbox"]},
            "removed": {d.name: o.skill_digest(d) for d in plan["removes"]}, "live": live,
            "edits": edits_digest(plan["edits"])}

def sources_of(plan):
    """Every skill the unit takes in: the live skills it removes and the inbox items it uses."""
    return [*plan["removes"], *plan["inbox"]]

def lenient_split(skill):
    try:
        data = json.loads((skill / EVALS / "split.json").read_text(encoding="utf-8"))
        return set(data.get("held_out", [])) if isinstance(data.get("held_out"), list) else set()
    except (OSError, ValueError, AttributeError):
        return set()

def split_changed(plan):
    """True when a case held out in the version before is no longer held out: the held-out set may grow, never
    shrink, across a unit."""
    before = set().union(*(lenient_split(d) for d in sources_of(plan)))
    cases, _, problems = load_cases(plan["new"])
    ids = {c["id"] for c in cases}
    return bool(before & ids - held_out(sorted(ids), read_split(plan["new"]), observations_of(cases))) if not problems else False

def extras_for(plan, live_dir, manual):
    import apply as ap
    removed, changed = case_changes(plan["new"], sources_of(plan))
    edited = [n for n in ap.touched_names(plan, live_dir) if n in manual]
    return {"removed": removed, "changed": changed, "edited": edited, "split_changed": split_changed(plan)}

# ---------- what apply checks ----------

MIN_UNSPACED_LETTERS = 6  # a reason in a script written without spaces (Chinese, Japanese): six letters or more
UNSPACED = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "THAI")

def real_reason(text):
    """A sentence. In text written with spaces: some length and at least three different words of two or more
    letters. In text mostly in a script written without spaces: six letters or more."""
    if not isinstance(text, str):
        return False
    letters = [c for c in text if c.isalpha()]
    unspaced = [c for c in letters if unicodedata.name(c, "").startswith(UNSPACED)]
    if letters and len(unspaced) * 2 >= len(letters):
        return len(letters) >= MIN_UNSPACED_LETTERS
    words = {w.casefold() for w in re.findall(r"[^\W\d_]{2,}", text)}
    return len(text.strip()) >= MIN_REASON_CHARS and len(words) >= MIN_REASON_WORDS

def load_results(rj):
    try:
        data = json.loads(rj.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{rj} is not valid JSON ({e}); run the tests again.")
    shape = {"raw_cases": list, "bound": dict, "all_cases": list, "held_out": list, "coverage": dict,
             "models": dict, "cost": dict, "unit": str, "skill": str, "mode": str, "set": str, "complete": bool,
             "held_out_runs": int}
    if not isinstance(data, dict) or data.get("format") != FORMAT or \
            not all(isinstance(data.get(k), t) for k, t in shape.items()):
        sys.exit(f"{rj} is not a results file this miji wrote; run the tests again.")
    strs = lambda x: isinstance(x, list) and all(isinstance(i, str) for i in x)
    good_raw = lambda r: (isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("id", "job", "set"))
                          and strs(r.get("before")) and strs(r.get("after"))
                          and isinstance(r.get("errors", {}), dict) and all(strs(v) for v in r.get("errors", {}).values())
                          and isinstance(r.get("judgment", {}), dict)
                          and all(isinstance(v, dict) for v in r.get("judgment", {}).values()))
    parts = (strs(data["coverage"].get("with_case")) and strs(data["coverage"].get("without_case"))
             and all(isinstance(data["models"].get(k), str) for k in ("test", "grader"))
             and isinstance(data["cost"].get("sessions"), dict) and isinstance(data["cost"].get("wall_seconds"), (int, float)))
    if not parts or not all(good_raw(r) for r in data["raw_cases"]):
        sys.exit(f"{rj} has a case entry this miji did not write; run the tests again.")
    return data

def case_file_owners(plan):
    """The staged skill and the skills it replaces that hold any case file at all, readable or not."""
    return [d.name for d in [plan["new"], *sources_of(plan)] if d and (d / EVALS).is_dir() and case_files(d / EVALS)]

def check_no_tests(plan, stage):
    not_run, stated = cases_not_run(plan), stated_sub_agents(stage)
    if (stage / RESULTS_JSON).exists():
        sys.exit(f"{stage / RESULTS_JSON} exists, so tests were run: remove \"no_tests_reason\" from UNIT.json.")
    rm = stage / RESULTS_MD
    if stated is None or not rm.is_file() or \
            rm.read_text(encoding="utf-8") != no_tests_markdown(plan["id"], plan["no_tests_reason"], not_run, stated):
        sys.exit(f"The reason tests were not run must be on the page in words: run `organizer.py test --id "
                 f"{plan['id']} --no-tests --sub-agents yes|no` to write {RESULTS_MD}, and show it with --doc.")
    return {"tests": "not run", "no_tests_reason": plan["no_tests_reason"], "cases_not_run": not_run,
            "sub_agents_stated": stated}

def check_cases(plan, data):
    cases, jobs, problems = load_cases(plan["new"])
    if problems:
        sys.exit("The staged test cases have problems: " + "; ".join(problems))
    ids, split = sorted(c["id"] for c in cases), read_split(plan["new"])
    if len(ids) >= MIN_CASES_FOR_HELD_OUT and not split:
        sys.exit(f"{len(ids)} cases and no split: run `organizer.py test --id {plan['id']} --split` before any "
                 "tuning, then the tests again.")
    ran = sorted(r["id"] for r in data["raw_cases"])
    if not data["complete"] or ran != ids or sorted(data["all_cases"]) != ids:
        sys.exit("The test results do not cover every case, held-out ones included: run the tests with --set all.")
    if sorted(data["held_out"]) != sorted(held_out(ids, split, observations_of(cases))):
        sys.exit("The test results were made with another held-out split; run the tests again.")
    return jobs, cases

def check_merge_sources(plan, jobs, cases):
    """A merge is tested against what it absorbs: each skill it removes has a case for one of its jobs, or the
    person said, with a reason, that it brings no job."""
    sources = [d.name for d in plan["removes"] if d.name != plan["new"].name] + [p.name for p in plan["inbox"]]
    named = {j["from"] for j in jobs if j["from"]} | {x["skill"] for x in plan["contributes_no_job"]}
    strangers = sorted(named - set(sources) - {plan["new"].name})
    if strangers:
        sys.exit(f"jobs.json or \"contributes_no_job\" names {', '.join(strangers)}, which this merge does not take "
                 f"in ({', '.join(sources)}).")
    tested = {j["from"] for j in jobs if j["from"] and any(c["job"] == j["name"] for c in cases)}
    excused = {x["skill"] for x in plan["contributes_no_job"]}
    missing = [s for s in sources if s not in tested and s not in excused]
    if missing:
        sys.exit(f"The merge absorbs {', '.join(missing)} but no case tests a job that came from it. Add a job with "
                 "\"from\" in evals/jobs.json and a case for it, or name the skill under \"contributes_no_job\" in "
                 "UNIT.json with the person's reason.")

def verifier_kind(entry):
    """The verifier's kind for a blocking entry, so that accepting the kind by name accepts its entries too."""
    case = entry["case"]
    if entry["status"] == "regression":
        return "regression"
    if case == FITTED:
        return FITTED
    if case.startswith(("removed:", "changed:")) or case == "split-changed":
        return "cases-changed"
    return "not-verified"

def check_accepted(plan, table, ids):
    accepted = {x["case"] for x in plan["accepted_losses"]}
    blocking = table["blocking"]
    unknown = sorted(x for x in accepted - {b["case"] for b in blocking} - set(ids) if not x.startswith("verify:"))
    if unknown:
        sys.exit(f"\"accepted_losses\" names {', '.join(unknown)}, which is neither a case nor anything that blocks.")
    held = {r["id"] for r in table["cases"] if r["set"] == "held-out"}
    open_ = [b for b in blocking if b["case"] not in accepted and f"verify:{verifier_kind(b)}" not in accepted]
    if open_:
        named = [f"{b['case']} ({b['status']})" for b in open_ if b["case"] not in held]
        hidden = [b for b in open_ if b["case"] in held]
        named += [f"{len(hidden)} held-out case(s) ({', '.join(sorted({b['status'] for b in hidden}))})"] if hidden else []
        sys.exit(f"The test results do not let this unit go ahead: {', '.join(named)} block it. Fix the skill, or "
                 "name what the person accepts, with their reason, under \"accepted_losses\" in UNIT.json (each case "
                 "shown under blocking, or a whole kind as \"verify:<kind>\") and show it on the page again.")

def check_results(plan, live_dir, manual):
    """For a merge, an improvement or a reviewed restore: (what the approval records, files the page must show).
    Either test results bound to exactly this unit, covering every case, with every blocking entry accepted by
    name; or the person's reason why tests cannot run, on the page in words."""
    stage = plan["stage"]
    if plan["no_tests_reason"]:
        return check_no_tests(plan, stage)
    rj, rm = stage / RESULTS_JSON, stage / RESULTS_MD
    if not (rj.is_file() and rm.is_file()):
        sys.exit(f"A {plan['kind']} is applied only with its test results: run `organizer.py test --id "
                 f"{plan['id']}` and show {RESULTS_MD} on the diff review page. If tests cannot run at all, the "
                 "person may accept that for this unit by name: \"no_tests_reason\" in UNIT.json, then "
                 "`organizer.py test --id ID --no-tests`.")
    data = load_results(rj)
    jobs, cases = check_cases(plan, data)
    now = bound_to(plan, live_dir)
    differ = sorted(k for k in now if data["bound"].get(k) != now[k])
    if differ:
        sys.exit(f"The test results were made for another state of this unit ({', '.join(differ)} changed since): "
                 "run the tests again.")
    if not any(o in ("pass", "fail") for r in data["raw_cases"] for o in r["after"]):
        sys.exit("No case produced a graded result on the new version, so nothing was tested: run the tests again "
                 "once sessions can run, or use the no-tests route.")
    if plan["kind"] == "merge":
        check_merge_sources(plan, jobs, cases)
    table = build_table(data, extras_for(plan, live_dir, manual))
    if rm.read_text(encoding="utf-8") != markdown(table):
        sys.exit(f"{RESULTS_MD} does not match the results in {RESULTS_JSON}; run the tests again.")
    check_accepted(plan, table, [c["id"] for c in cases])
    return {"tests": "run", "results_sha256": o.file_sha(rj), "blocking": table["blocking"],
            "accepted_losses": plan["accepted_losses"], "held_out_runs": data["held_out_runs"],
            "mode": data["mode"], "commands": data.get("commands", {})}
