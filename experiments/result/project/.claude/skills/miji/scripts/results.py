"""miji test results: the rules that turn runs into a table, and RESULTS.md. Python 3 stdlib only; used by
runner.py and shown_results.py (what a diff page shows of them).

RESULTS.json keeps the raw outcome of every run. Everything shown (statuses, what is flagged, RESULTS.md) is rebuilt
from those raw outcomes by the functions here, by the runner and again before a page shows them, so editing a derived
field changes nothing and editing RESULTS.md is caught. Results inform the person; nothing waits on them (ADR 0008).
"""
import hashlib, json, re, sys, unicodedata

import organizer as o
from cases import case_changes

FORMAT = 2  # 2: no held-out split; every case runs every time
MIN_REASON_CHARS, MIN_REASON_WORDS = 15, 3  # a reason the person gave is a sentence, not "ok"
OUTCOMES = ("pass", "fail", "errored", "ungraded")
FLAGGED_STATUSES = ("regression", "ungraded", "errored")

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

def before_passed(rows):
    return {"passed": sum(side_result(r["before"]) == "pass" for r in rows), "of": len(rows)}

def build_table(data, extras):
    """The table from RESULTS.json's raw outcomes and from what is worked out again from the files (`extras`: skills
    of the manual edited but not tested, cases removed or changed since the version before)."""
    rows = []
    for raw in data["raw_cases"]:
        row = {"id": raw["id"], "job": raw["job"], "before": n_of_m(raw["before"]),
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
    flagged = [{"case": r["id"], "status": r["status"]} for r in rows if r["status"] in FLAGGED_STATUSES]
    flagged += [{"case": f"removed:{c}", "status": "case removed"} for c in extras["removed"]]
    flagged += [{"case": f"changed:{c}", "status": "case changed"} for c in extras["changed"]]
    flagged += [{"case": f"edited:{s}", "status": "edited, not tested"} for s in extras["edited"]]
    counts = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"unit": data["unit"], "skill": data["skill"], "mode": data["mode"], "cases": rows, "counts": counts,
            "before_passed": before_passed(data["raw_cases"]),
            "coverage": data["coverage"], "models": data["models"], "cost": data["cost"],
            "commands": data.get("commands", {}),
            "before_from_cache": data.get("before_from_cache", 0),
            "noisy": [r["id"] for r in rows if r.get("noisy")], "skipped_links": data.get("skipped_links", []),
            "left_out": data.get("left_out", []),
            "edited_not_tested": extras["edited"], "removed_cases": extras["removed"],
            "changed_cases": extras["changed"], "flagged": flagged}

def markdown(table):
    cell = lambda s: str(s).replace("|", "\\|")
    bp, cost = table["before_passed"], table["cost"]
    sessions = "; ".join(f"{kind}: " + ", ".join(f"{n} on {m}" for m, n in by.items())
                         for kind, by in cost["sessions"].items() if by) or "none"
    spent = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in cost.items() if k not in ("sessions", "wall_seconds"))
    lines = [f"# Test results for {table['unit']} ({table['skill']})", "",
             f"The version before already passed {bp['passed']} of {bp['of']} cases.", "",
             f"Run by: {'sub-agents (as trustworthy as the agent that ran them)' if table['mode'] == 'sub-agents' else 'test sessions started by the script'}"
             f"{commands_line(table['commands'])}. "
             f"Test model: {table['models']['test']}. Grader: {table['models']['grader']}. Sessions: {sessions}. "
             f"Time: {cost['wall_seconds']} s{'. ' + spent.capitalize() if spent else ''}. "
             f"Before results reused: {table['before_from_cache']}.", "",
             "| Case | Job | Before | After | Status |", "| --- | --- | --- | --- | --- |"]
    for r in table["cases"]:
        status = r["status"] + (" (noisy)" if r.get("noisy") else "")
        lines.append(f"| {cell(r['id'])} | {cell(r['job'])} | {r['before']} | {r['after']} | {status} |")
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
    lines += ["", "Jobs with no case: " + (", ".join(table["coverage"]["without_case"]) or "none"),
              "Skills of the manual edited but not tested: " + (", ".join(table["edited_not_tested"]) or "none"),
              "Cases removed: " + (", ".join(table["removed_cases"]) or "none") + ". Cases changed: " +
              (", ".join(table["changed_cases"]) or "none") + ".",
              "Links left out of the scratch projects: " + (", ".join(table["skipped_links"]) or "none"),
              "Files left out of the test project (a tool would load them at session start): " +
              (", ".join(table.get("left_out", [])) or "none"),
              "Flagged for the person: " + (", ".join(f"{b['case']} ({b['status']})" for b in table["flagged"]) or "none"),
              "", "Behaviour outside these cases is unchecked.", ""]
    return "\n".join(lines)

def commands_line(commands):
    return "".join(f", {v['kind']} {k} command {v['sha256'][:12]}" for k, v in sorted(commands.items()))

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

def extras_for(plan, live_dir, manual):
    import apply as ap
    removed, changed = case_changes(plan["new"], sources_of(plan))
    edited = [n for n in ap.touched_names(plan, live_dir) if n in manual]
    return {"removed": removed, "changed": changed, "edited": edited}

# ---------- a reason in the person's words ----------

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
    shape = {"raw_cases": list, "bound": dict, "all_cases": list, "coverage": dict,
             "models": dict, "cost": dict, "unit": str, "skill": str, "mode": str}
    if not isinstance(data, dict) or data.get("format") != FORMAT or \
            not all(isinstance(data.get(k), t) for k, t in shape.items()):
        sys.exit(f"{rj} is not a results file this miji wrote; run the tests again.")
    strs = lambda x: isinstance(x, list) and all(isinstance(i, str) for i in x)
    good_raw = lambda r: (isinstance(r, dict) and all(isinstance(r.get(k), str) for k in ("id", "job"))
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
