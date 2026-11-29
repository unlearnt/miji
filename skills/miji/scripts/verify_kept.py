"""miji verify kept: the verifier's consultations counted across units, not only within one. Python 3 stdlib only;
used by abandon_cmd.py and verify.py.

The verifier's runs are kept per unit (staging/<id>/ and local/runs/<id>/, verify_runs.py), so a second unit for the
same skill starts its own count. To keep "every time the verifier is consulted is counted and shown" true across
units, `abandon` appends one line per abandoned unit to MIJIDIR/local/verify_kept.jsonl (with a second copy in
local/runs/verify_kept.jsonl): the unit, when, how many consultations and runs again it had, the failing kinds it saw,
the person's words, and every name the unit was about (each staged skill, what each was staged from, and the unit's
`remove` and `inbox`). Each line carries the hash of the line before it with its own content, so a line edited, a
line taken out of the middle, or two copies that differ is reported the way a cut chain of verifier runs is.

What local files cannot show: the whole record removed (both copies), or the same last lines cut from both copies.
Nothing else on this machine holds a count of the lines, so then the earlier units are simply not shown.

VERIFY.md lists, for the skill being verified, the consultations of every other unit whose names meet this unit's
names, abandoned since the last applied change to a name the two share, or still staged: shown, never blocking (within one unit an
earlier failure still blocks; see verify_runs.py).
"""
import hashlib, json, sys
from pathlib import Path

import organizer as o

KEPT = "verify_kept.jsonl"
STAGED = "staged_from.json"  # local/runs/<unit>/: {staged name: what it was staged from}, written by `stage`
GONE = ("The record of abandoned units' verifier runs ({files}) is gone, was cut or was edited: {why}. Put back the "
        "copy that is whole; without it earlier consultations cannot be shown.")

def files(home):
    return [home / o.LOCAL / KEPT, home / o.LOCAL / "runs" / KEPT]

def line_sha(prev, content):
    return hashlib.sha256((prev + json.dumps(content, sort_keys=True)).encode()).hexdigest()

def lines(path):
    try:
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.is_file() else []
    except ValueError:
        return None

def chain_problem(found):
    prev = ""
    for n, line in enumerate(found, 1):
        if not isinstance(line, dict):
            return f"line {n} is not a record"
        content = {k: v for k, v in line.items() if k != "sha"}
        if content.get("prev") != prev or line.get("sha") != line_sha(prev, content):
            return f"line {n} does not follow the one before it"
        prev = line["sha"]
    return None

def read(home):
    """The kept lines; exits when a copy is unreadable, the copies differ, or the chain is broken."""
    copies = [lines(f) for f in files(home)]
    where = ", ".join(str(f) for f in files(home))
    if any(c is None for c in copies):
        sys.exit(GONE.format(files=where, why="a copy is not readable"))
    if copies[0] != copies[1]:
        sys.exit(GONE.format(files=where, why="the two copies differ"))
    problem = chain_problem(copies[0])
    if problem:
        sys.exit(GONE.format(files=where, why=problem))
    return copies[0]

def summary(stage):
    """(consultations, runs again, failing kinds seen) of a unit's verifier record."""
    import verify_runs as vr
    try:
        runs = vr.all_runs(stage)
    except SystemExit:
        runs = []
    kinds = sorted({k for r in runs for k, n in (r.get("kinds") or {}).items() if n})
    return sum(not r["repeat"] for r in runs), sum(bool(r["repeat"]) for r in runs), kinds

def staged_from_file(home, unit):
    return home / o.LOCAL / "runs" / unit / STAGED

def unit_names(home, unit):
    """Every name a unit is about: each staged skill, what each was staged from, and its UNIT.json remove and inbox."""
    stage, names = home / "staging" / unit, set()
    if stage.is_dir():
        names |= {d.name for d in stage.iterdir() if (d / "SKILL.md").is_file()}
        for path, keys in ((staged_from_file(home, unit), None), (stage / "UNIT.json", ("remove", "inbox"))):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if keys is None and isinstance(data, dict):
                names |= {str(v) for v in data.values()}
            elif isinstance(data, dict):
                names |= {str(n) for k in keys for n in data.get(k, []) if isinstance(n, str)}
    return sorted(names)

def keep(home, unit, words):
    """Before a unit's folders go: one chained line, in both copies."""
    stage = home / "staging" / unit
    consulted, again, kinds = summary(stage)
    found = read(home)
    content = {"unit": unit, "names": unit_names(home, unit), "at": o.now_stamp(), "consultations": consulted,
               "runs_again": again, "kinds_seen": kinds, "approved_in_chat": words,
               "prev": found[-1]["sha"] if found else ""}
    line = {**content, "sha": line_sha(content["prev"], content)}
    for f in files(home):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("".join(json.dumps(x) + "\n" for x in [*found, line]), encoding="utf-8")
    return line

def last_change(home, names):
    """When any of these names last went live (the latest complete history entry that added one), or ""."""
    import history as h
    stamps = [r.get("completed") or "" for _, r in h.all_entries(home)
              if r.get("state") == "complete" and r.get("added") in set(names)]  # an entry adds one skill, by name
    return max(stamps, default="")

def other_units(home, unit):
    """The consultations of every other unit whose names meet this one's: abandoned units from the kept record (an
    earlier unit of the same id included) kept after the last applied change to a name they share with this unit,
    so a change to another of this unit's names hides nothing; staged ones from their own record. Shown, never
    blocking."""
    names = set(unit_names(home, unit))
    found = [{**x, "abandoned": True} for x in read(home)
             if (shared := names & set(x.get("names", []))) and x.get("consultations")
             and x.get("at", "") >= last_change(home, shared)]
    for stage in sorted((home / "staging").iterdir()) if (home / "staging").is_dir() else []:
        if stage.name != unit and names & set(unit_names(home, stage.name)):
            consulted, again, kinds = summary(stage)
            if consulted:
                found.append({"unit": stage.name, "names": unit_names(home, stage.name),
                              "consultations": consulted, "runs_again": again, "kinds_seen": kinds, "abandoned": False})
    return found
