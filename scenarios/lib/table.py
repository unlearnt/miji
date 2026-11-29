"""The table a scenario run prints, and the results table for the changelog: per skill, the latest run beside the
latest earlier run on other text. A run's results are scenarios/runs/<run id>/results.json; the folder is
git-ignored, so raw results never reach the repository, and only the table the maintainer pastes into CHANGELOG.md
does. Held-out scenarios are files in a public repository, so "held out" means only this: `run` skips them unless
--set all; their rows are shown as counts unless --show-held-out; every held-out run is counted; and results show
them apart from the visible ones, flagging a change where the visible ones improved and the held-out ones did not."""
import hashlib, json, sys

import results as res
from paths import RUNS, SKILLS
from snap import tree

RESULTS_FILE = "results.json"
HUB = "miji"

def skill_digest(skill):
    """The text a run of the skill depended on: the skill's folder, and for a companion the hub's SKILL.md and the
    references it loads from there."""
    parts = [tree(SKILLS / skill)]
    if skill != HUB:
        parts += [tree(SKILLS / HUB / "references"), tree(SKILLS / HUB, ("scripts", "assets", "references"))]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:12]

def cell(record):
    passed = sum(r["pass"] for r in record["files"])
    facts = record.get("conduct")
    shown = f"{sum(v['pass'] for v in facts.values())}/{len(facts)}" if facts is not None else "-"
    judged = ", ".join(f"{k} {v}" for k, v in record.get("judgment", {}).items())
    return {"files": f"{passed}/{len(record['files'])}", "conduct": shown + (f" (judgment: {judged})" if judged else "")}

def status_of(outcomes):
    """A scenario's status on one project over its runs, as the test runner reads one side of a case: an ungraded
    or errored run is never shown as a pass."""
    return res.side_result(outcomes)

def across(statuses):
    """A result counts only if it holds across the projects: the worst of them."""
    for bad in ("errored", "ungraded", "fail", "unstable"):
        if bad in statuses:
            return bad
    return "pass"

def rows(records):
    """One row per scenario and project: its runs folded into one status."""
    grouped = {}
    for r in records:
        grouped.setdefault((r["scenario"], r["project"]), []).append(r)
    out = []
    for (sid, project), runs in sorted(grouped.items()):
        last = runs[-1]
        out.append({"scenario": sid, "skill": last["skill"], "project": project, "held_out": last["held_out"],
                    **cell(last), "status": status_of([x["status"] for x in runs]), "runs": len(runs),
                    "errored": [x["errored"] for x in runs if x.get("errored")],
                    "failed": [c["reason"] for x in runs for c in x["files"] if not c["pass"]][:3] +
                              [f"{k}: {v['reason']}" for x in runs for k, v in (x.get("conduct") or {}).items()
                               if not v["pass"]][:3],
                    "denied": sum(len(x.get("denied", [])) for x in runs)})
    return out

def counts(table_rows):
    found = {}
    for r in table_rows:
        found[r["status"]] = found.get(r["status"], 0) + 1
    return ", ".join(f"{n} {k}" for k, n in sorted(found.items())) or "none"

def printed(table_rows, show_held_out=False):
    shown = [r for r in table_rows if show_held_out or not r["held_out"]]
    held = [r for r in table_rows if r["held_out"] and not show_held_out]
    lines = ["| Scenario | Project | File checks | Conduct | Status |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {r['scenario']}{' (held out)' if r['held_out'] else ''} | {r['project']} | {r['files']} | "
              f"{r['conduct']} | {r['status']} |" for r in shown]
    if held:
        lines.append(f"Held-out runs: {len(held)} ({counts(held)}); rows only with --show-held-out.")
    lines += [f"- {r['scenario']} on {r['project']}: {why}" for r in shown for why in r["errored"] + r["failed"]]
    lines += [f"- {r['scenario']} on {r['project']}: {r['denied']} tool call(s) denied (listed in record.json)"
              for r in shown if r["denied"]]
    return "\n".join(lines)

def save(run_id, meta, records):
    folder = RUNS / run_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / RESULTS_FILE).write_text(json.dumps({**meta, "records": records}, indent=1), encoding="utf-8")

def all_runs():
    """Every saved run, oldest first."""
    found = []
    for path in sorted(RUNS.glob(f"*/{RESULTS_FILE}")) if RUNS.is_dir() else []:
        try:
            found.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return sorted(found, key=lambda r: r.get("started", ""))

# ---------- the changelog table ----------

def mine(run, skill):
    return [r for r in run["records"] if r["skill"] == skill]

def models(run, skill):
    return sorted({m for r in mine(run, skill) for m in r.get("models_seen", []) if m}) or [run.get("model", "?")]

def comparable(before, after, skill):
    """What differs between two runs, so a before and an after are only ever compared like with like."""
    keys = lambda run: {"model asked for": run.get("model"), "models that ran": models(run, skill),
                        "person model": run.get("person_model"), "grader model": run.get("grader_model"),
                        "set": run.get("set"), "scenarios": sorted({r["scenario"] for r in mine(run, skill)}),
                        "command": run.get("command"), "over budget": bool(run.get("over_budget")),
                        "runs per scenario": runs_per(run, skill)}
    b, a = keys(before), keys(after)
    return [f"{k}: {b[k]} before, {a[k]} after" for k in a if a[k] != b[k]]

def runs_per(run, skill):
    found = {}
    for r in mine(run, skill):
        found[(r["scenario"], r["project"])] = found.get((r["scenario"], r["project"]), 0) + 1
    return sorted(set(found.values()))

def unreal(run):
    """Why a run is not evidence about the skill: run by stand-in sessions, over budget, or interrupted."""
    return [why for why, bad in (("stand-in sessions (command: custom)", run.get("command") != "default"),
                                 ("over budget", run.get("over_budget")), ("interrupted", run.get("interrupted"))) if bad]

def statuses(run, skill, held):
    return {(r["scenario"], r["project"]): r["status"] for r in rows(mine(run, skill)) if r["held_out"] == held}

def held_line(before, after):
    passed = lambda found: sum(v == "pass" for v in found.values())
    return f"Held-out: before {passed(before)}/{len(before)} pass, after {passed(after)}/{len(after)} pass."

def skill_section(runs, skill, accepted, show_held_out, label_unreal=False):
    with_skill = [r for r in runs if mine(r, skill)]
    after = with_skill[-1]
    earlier = [r for r in with_skill[:-1] if r["digests"].get(skill) != after["digests"].get(skill)]
    before = earlier[-1] if earlier else None
    if before:
        differ = comparable(before, after, skill)
        if differ:
            sys.exit(f"{skill}: the latest run and the one before it on other text are not alike, so they are not "
                     "compared: " + "; ".join(differ) + ". Run the before side again like the after side.")
    flagged = sorted({w for r in (before, after) if r for w in unreal(r)})
    if flagged and not label_unreal:
        sys.exit(f"{skill}: these results are not a baseline ({', '.join(flagged)}). Pass --label-unreal to print them "
                 "anyway, labelled as such.")
    out = [f"#### {skill}" + (f" (NOT EVIDENCE: {', '.join(flagged)})" if flagged else ""), "",
           f"Before: {line(before, skill)}.", f"After: {line(after, skill)}.", ""]
    vis_b, vis_a = (statuses(before, skill, False) if before else {}), statuses(after, skill, False)
    out += ["| Scenario | Project | Before | After |", "| --- | --- | --- | --- |"]
    out += [f"| {sid} | {p} | {vis_b.get((sid, p), '-')} | {st} |" for (sid, p), st in sorted(vis_a.items())]
    regress = [k for k, st in vis_a.items() if vis_b.get(k) == "pass" and st != "pass"]
    out += [f"- Regression {sid} on {p}: " + (f"accepted by name: {accepted[sid]}" if sid in accepted else
                                              "NOT accepted") for sid, p in sorted(regress)]
    out += [f"- {r['scenario']} on {r['project']}: {why}" for r in rows(mine(after, skill)) if not r["held_out"]
            for why in r["errored"] + r["failed"]]
    held_b, held_a = (statuses(before, skill, True) if before else {}), statuses(after, skill, True)
    if held_a:
        out += ["", held_line(held_b, held_a)]
        if show_held_out:
            out += [f"- held out {sid} on {p}: {held_b.get((sid, p), '-')} -> {st}" for (sid, p), st in sorted(held_a.items())]
        gained = sum(v == "pass" for v in vis_a.values()) > sum(v == "pass" for v in vis_b.values())
        if before and gained and sum(v == "pass" for v in held_a.values()) <= sum(v == "pass" for v in held_b.values()):
            out.append("Warning: the visible scenarios improved and the held-out ones did not: judge whether the "
                       "change was fitted to its scenarios.")
    held_runs = sum(r["held_out"] for run in with_skill for r in mine(run, skill))
    out += ["", f"Held-out runs of {skill} so far: {held_runs}.",
            "Jobs with no scenario: " + (", ".join(after["coverage"].get(skill, [])) or "none"), ""]
    return out

def line(run, skill):
    if not run:
        return "no earlier run on other text"
    return (f"run {run['run_id']} on {run['started'][:10]}, set {run.get('set')}, models {', '.join(models(run, skill))}, "
            f"person {run.get('person_model')}, grader {run.get('grader_model')}, {len(mine(run, skill))} runs, "
            f"runs per scenario {runs_per(run, skill)}, command {run.get('command')}, skill text "
            f"{run['digests'].get(skill, '?')}" + (", INTERRUPTED" if run.get("interrupted") else "") +
            (", OVER BUDGET" if run.get("over_budget") else ""))

def changelog(runs, skills, accepted=None, show_held_out=False, label_unreal=False):
    out = []
    for skill in skills:
        if any(mine(r, skill) for r in runs):
            out += skill_section(runs, skill, accepted or {}, show_held_out, label_unreal)
    return "\n".join(out)
