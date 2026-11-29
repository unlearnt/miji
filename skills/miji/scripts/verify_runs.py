"""miji verify runs: every run of the verifier on a unit, kept where removing VERIFY.json cannot reset it. Python 3
stdlib only; used by verify.py, verify_gate.py, verify_page.py and runner.py.

A run is a consultation (the rubric read) or a run again (the cases run again, a kept reading reused). With a loop,
consultations are LOOP.json's "verifications" and runs again its "repeated_runs"; with none, both are in the two
answer files (verify.ANSWERS), a run again marked "repeat": true. Each run records its round ("n", None with no
loop), the staged skill's digest, the reading's fingerprint and failing kinds; a consultation also the hash of its
reading, so an edited verify_readings.json or VERIFY.json is noticed. A running hash of the list (its length and
digest) is kept in RESULTS.json and in local/runs/<id>/, so a list emptied or cut is noticed too.

Any kind that failed in an earlier run on the same staged skill in the same round stays on the page and blocks
unless the person accepts it by name: the retry of a failing case inside one run already allows for a flaky case,
and a judgement read twice is not "unstable". Each kind is counted on its own.
"""
import hashlib, json, sys

import organizer as o

CHAIN = "verify_chain.json"  # in local/runs/<id>/
AGAIN_WHY = {
    "not-bound": "something the rubric reading is not bound to changed (another live skill, or the unit)",
    "spec": "the spec was changed back, and the reading made for this version of the spec was reused",
    "reused": "what the reading is bound to was changed back, and the reading made for this version was reused",
    "record-gone": "VERIFY.json was missing or was an earlier record",
}
GONE = ("The verifier's record of its runs is gone or was cut (LOOP.json, or with no loop verify_answers.json and "
        "its copy in local/runs/{unit}/): it no longer holds the runs RESULTS.json and local/runs/{unit}/{chain} "
        "account for. Staging is never committed, so git cannot put it back: run `organizer.py abandon --id "
        "{unit}` and start the unit again; without the record the earlier answers cannot be shown.")

def reading_sha(reading):
    """The hash of a rubric reading as kept and as VERIFY.json shows it: its lines, whether it was read, the tries and
    the route (what the reader could not see is worked out again, so it is left out)."""
    kept = {k: v for k, v in reading.items() if k != "cut"}
    return hashlib.sha256(json.dumps(kept, sort_keys=True).encode()).hexdigest()

def verify_json_reading(data):
    return {**data["reading"], "lines": data["rubric_lines"]}

def staged_digest(skill):
    """The staged skill as the verifier's runs are bound to it: its Markdown by its words, so a change of whitespace
    alone (a blank line, a space) is the same skill and clears no earlier failure, as with the spec
    (verify.bound_text); every other file byte for byte."""
    h = hashlib.sha256()
    for p in o.files_of(skill):
        rel = p.relative_to(skill).as_posix()
        data = o.unstamped(p.read_bytes()) if rel == "SKILL.md" else p.read_bytes()
        if p.suffix.lower() == ".md":  # prose: by its words; anything else (a script) byte for byte
            data = " ".join(data.decode("utf-8", errors="replace").split()).encode()
        h.update(rel.encode() + b"\0" + data + b"\0")
    return h.hexdigest()[:16]

def run_of(plan, n, fp, kinds, at, **extra):
    return {"n": n, "at": at, "kinds": kinds, "fingerprint": fp, "staged": staged_digest(plan["new"]),
            "spec_sha256": o.file_sha(plan["stage"] / "SPEC.md"), **extra}

def all_runs(stage):
    """Every run, oldest first, each with "repeat" true or false."""
    import loop
    import verify as vf
    data = loop.read_loop(stage, required=False)
    if data is None:
        return [{**r, "n": None, "repeat": bool(r.get("repeat"))} for r in vf.runs_outside_loop(stage)]
    found = [{**v, "repeat": False} for v in data["verifications"]] + \
            [{**r, "repeat": True} for r in data.get("repeated_runs", [])]
    return sorted(found, key=lambda r: r["at"])

def round_now(stage):
    import loop
    data = loop.read_loop(stage, required=False)
    return data["entries"][-1]["n"] if data else None

# ---------- the running hash ----------

def chain_of(runs):
    keep = [{k: r.get(k) for k in ("at", "n", "kinds", "fingerprint", "staged", "repeat")} for r in runs]
    return {"count": len(runs), "sha256": hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()}

def chain(stage):
    return chain_of(all_runs(stage))

def chain_file(stage):
    return stage.parent.parent / "local" / "runs" / stage.name / CHAIN

def keep_chain(stage):
    path = chain_file(stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(chain(stage)), encoding="utf-8")

def kept_chains(stage):
    from cases import RESULTS_JSON
    found = []
    for path, key in ((stage / RESULTS_JSON, "verify_runs"), (chain_file(stage), None)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            data = data[key] if key else data
            if type(data.get("count")) is int and isinstance(data.get("sha256"), str):
                found.append(data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return found

def chain_problem(stage):
    """GONE, when the runs on record no longer start with the runs a kept hash accounts for; else None."""
    runs = all_runs(stage)
    for c in kept_chains(stage):
        if len(runs) < c["count"] or chain_of(runs[:c["count"]])["sha256"] != c["sha256"]:
            return GONE.format(unit=stage.name, chain=CHAIN)
    return None

# ---------- consultations and readings ----------

def consultation_for(stage, fp, at=None):
    """The latest consultation that read the rubric for this fingerprint (at `at`, when given)."""
    found = [r for r in all_runs(stage) if not r["repeat"] and r.get("fingerprint") == fp
             and (at is None or r["at"] == at)]
    return found[-1] if found else None

def answered(stage, fp):
    """Whether the rubric was already read for this fingerprint: in this round with a loop, at all without one."""
    n = round_now(stage)
    return any(not r["repeat"] and r.get("fingerprint") == fp and r["n"] == n for r in all_runs(stage))

def check_kept(stage, fp, kept):
    """A kept reading is reused only when it is the one the verifier recorded for this fingerprint."""
    found = consultation_for(stage, fp)
    if found is None:
        sys.exit(GONE.format(unit=stage.name, chain=CHAIN))
    if found.get("reading_sha256") != reading_sha(kept["reading"]):
        sys.exit("verify_readings.json holds a rubric reading for this state that is not the one the verifier "
                 "recorded: it was changed by hand. Remove the file and run `verify` again: the rubric is then read "
                 "again, and that reading is counted as a consultation and shown on VERIFY.md.")

def again_why(stage, plan, fp):
    """Why the verifier is run again: VERIFY.json is gone or earlier than the last run, the spec (or something else
    the reading is bound to) was changed back to a version already read, or something it is not bound to changed."""
    import verify as vf
    runs = all_runs(stage)
    last = runs[-1] if runs else None
    try:
        had_record = json.loads((stage / vf.VERIFY_JSON).read_text(encoding="utf-8")).get("run_at") == last["at"]
    except (OSError, ValueError, AttributeError, TypeError):
        had_record = False
    if not had_record:
        return "record-gone"
    if last.get("spec_sha256") != o.file_sha(plan["stage"] / "SPEC.md"):
        return "spec"
    return "reused" if last.get("fingerprint") != fp else "not-bound"

def repeats_shown(stage):
    """The runs again of this round (of this unit, with no loop), as the page lists them."""
    n = round_now(stage)
    return [{"at": r["at"], "reading_at": r.get("reading_at"), "kinds": r["kinds"], "why": r.get("why", "not-bound")}
            for r in all_runs(stage) if r["repeat"] and r["n"] == n]

# ---------- what failed in earlier runs ----------

def earlier_failures(stage, n, staged, kinds, run_at):
    """{kind: {"runs": [run numbers], "of": M}}: each kind not failing now that failed in another run on the same
    staged skill in the same round, runs numbered 1 to M in the order they were made. Never pooled across kinds."""
    same = [r for r in all_runs(stage) if r["n"] == n and r.get("staged") == staged]
    found = {}
    for number, r in enumerate(same, 1):
        if r["at"] == run_at:
            continue
        for kind in r["kinds"]:
            if kind not in kinds:
                found.setdefault(kind, []).append(number)
    return {k: {"runs": v, "of": len(same)} for k, v in sorted(found.items())}

def blocking(earlier):
    """Every kind that failed in an earlier run blocks unless accepted by name: {kind: how many runs}."""
    return {k: len(v["runs"]) for k, v in earlier.items()}

def latest_problem(stage, data):
    """Why VERIFY.json is not the record of the verifier's latest run, or None."""
    gone = chain_problem(stage)
    if gone:
        return gone
    runs = all_runs(stage)
    if runs and data.get("run_at") != runs[-1]["at"]:
        return f"VERIFY.json is the record of an earlier run of the verifier; a later run was made at {runs[-1]['at']}"
    found = consultation_for(stage, data.get("reading_fingerprint"), data.get("at"))
    if found is None:
        return GONE.format(unit=stage.name, chain=CHAIN)
    if found.get("reading_sha256") != reading_sha(verify_json_reading(data)):
        return "the rubric reading VERIFY.json shows is not the one the verifier recorded"
    return None
