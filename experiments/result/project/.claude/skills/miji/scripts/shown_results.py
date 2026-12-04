"""miji test results beside a unit's diff (ADR 0008): whether the results in a unit's staging folder were made for the
unit as it is now, what its pages show of them, and what the history entry keeps when they were shown. They inform
the person; nothing waits on them, and their absence is never reported. Python 3 stdlib only; used by review_cmd.py,
apply.py and batch.py.

They are evidence, not part of what is approved: a page that showed them stays valid when they are run again or
removed before apply, and the entry then records that what was shown was no longer current, and keeps the copy the
page showed (`review` saves it beside the page, as r<N>-shown/). Only real files at the top of a unit's staging
folder count: a link at such a name is refused.

Results are current when RESULTS.json was written by this miji for exactly what is staged and live now, covers the
staged skill's cases, and RESULTS.md is the table its raw outcomes make. Anything else is out of date: the page leaves
it out and says so in one line.
"""
import os, sys
from pathlib import Path

import organizer as o
from cases import RESULTS_JSON, RESULTS_MD
from results import bound_to, build_table, extras_for, load_results, markdown

STALE = ("Test results in staging were made for another state of this unit (or were changed by hand), so they are "
         "left out of this page.")
EVIDENCE = (RESULTS_MD, RESULTS_JSON)  # what the runner writes at the top of a unit's staging folder

def results_unit(home, path):
    """The unit whose results file `path` is, or None: only a real file (never a link) named as one of EVIDENCE at
    the top of MIJIDIR/staging/<unit>/, compared as written, without following any link."""
    p = Path(os.path.abspath(path))
    staging = Path(os.path.abspath(Path(home).expanduser())) / "staging"
    if p.name not in EVIDENCE or p.parent.parent != staging or p.is_symlink() or (p.exists() and not p.is_file()):
        return None
    return p.parent.name

def refuse_linked_evidence(stage):
    """A link at a results name in a unit's staging folder is not results: it could stand for any file, so the unit
    is refused until it is removed."""
    linked = sorted(name for name in EVIDENCE if (Path(stage) / name).is_symlink())
    if linked:
        sys.exit(f"{stage} holds a link named like a test results file ({', '.join(linked)}). Results files are "
                 "plain files written by miji's commands; remove the link and run the command again.")

def evidence_paths(plan, project):
    """The record paths of the unit's results files, which no "changed since the page" check binds: each name of
    EVIDENCE at the top of its staging folder, and never a link there (refused anyway)."""
    stage = plan["stage"]
    return {o.record_path(stage / name, project) for name in EVIDENCE if not (stage / name).is_symlink()}

def keep_shown_copy(home, paths, folder):
    """Copy the results files a page shows into `folder` beside the page, so the entry keeps what was shown even if
    they are run again or removed before apply. Only real results files at the top of a unit's staging folder."""
    import shutil
    found = [Path(p) for p in paths if results_unit(home, p) and Path(p).is_file()]
    shutil.rmtree(folder, ignore_errors=True)
    for p in found:
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, folder / p.name)

def covers(plan, data):
    """The results were made for the staged skill's cases as they are: every case it has, and no other."""
    from cases import load_cases
    cases, _, problems = load_cases(plan["new"])
    ids = sorted(c["id"] for c in cases)
    return not problems and sorted(data["all_cases"]) == ids and sorted(r["id"] for r in data["raw_cases"]) == ids

def results_table(plan, live_dir, manual):
    """The results table when RESULTS.json and RESULTS.md are current for the unit as staged now, else None."""
    rj, rm = plan["stage"] / RESULTS_JSON, plan["stage"] / RESULTS_MD
    try:
        data = load_results(rj)
        if data["bound"] != bound_to(plan, live_dir) or not covers(plan, data):
            return None
        table = build_table(data, extras_for(plan, live_dir, manual))
        return table if rm.read_text(encoding="utf-8") == markdown(table) else None
    except (SystemExit, OSError, ValueError, KeyError, TypeError, AttributeError):
        return None

def current_table(home, unit, live_dir, project, manual):
    import apply as ap
    try:
        plan = ap.unit_plan(home, live_dir, project, unit)
    except SystemExit:
        return None
    return results_table(plan, live_dir, manual) if plan.get("new") else None

def current_given(home, items, manual):
    """Any page: the results files given by hand that are not current for their unit as staged now are taken out;
    (items, the one line when some were)."""
    given = Path(os.path.abspath(home))
    live_dir, project = (given.parent / "skills").resolve(), given.parent.parent
    kept, dropped, tables = [], False, {}
    for item in items:
        units = {u for p in item[2:] if (u := results_unit(home, p))}
        for unit in units - set(tables):
            tables[unit] = current_table(home, unit, live_dir, project, manual)
        ok = all(tables[u] is not None for u in units)
        kept += [item] if ok else []
        dropped = dropped or not ok
    return kept, [STALE] if dropped else []

def page_items(home, plan, live_dir, manual, items):
    """The diff page's items with the unit's results handled here: any the agent gave are taken out, then RESULTS.md
    is added when current; (items, the one line said when results are there but out of date)."""
    paths = [plan["stage"] / name for name in EVIDENCE]
    managed = {Path(os.path.abspath(p)) for p in paths}
    kept = [i for i in items if not any(Path(os.path.abspath(p)) in managed for p in i[2:])]
    if not plan.get("new") or not any(p.is_file() for p in paths):
        return kept, []
    if results_table(plan, live_dir, manual) is None:
        return kept, [STALE]
    return [*kept, ("doc", "Test results", str(plan["stage"] / RESULTS_MD))], []

def approval(home, plan, live_dir, manual, shown, shown_copy):
    """What the history entry keeps of the results the approved page showed (`shown(path)` gives the hash a file had
    on it, or None): the table's facts while what was shown is still current at apply, else `current: false`; and
    where the copy the page showed is kept."""
    stage = plan["stage"]
    if not shown(stage / RESULTS_MD):
        return {}
    same = o.file_sha(stage / RESULTS_MD) == shown(stage / RESULTS_MD)
    table = results_table(plan, live_dir, manual) if same else None
    return {"tests": "shown", "current": table is not None, "shown_copy": shown_copy,
            "shown_sha256": shown(stage / RESULTS_MD),
            **({"results_sha256": o.file_sha(stage / RESULTS_JSON), "flagged": table["flagged"], "mode": table["mode"],
                "commands": table["commands"]} if table else {})}
