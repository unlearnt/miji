"""miji test: run a skill's test cases on the version before a unit and the version after it, and hand back
one small table, so the agent running miji never holds raw transcripts. Python 3 stdlib only.

Imported by organizer.py, which provides the `test` command. The case files are read by cases.py, sessions and
scratch projects are in sessions.py, and the table and the check apply makes are in results.py.
"""
import atexit, hashlib, json, os, random, secrets, shlex, shutil, signal, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import organizer as o
import sessions as s
from cases import (HELD_OUT_RUNS, RESULTS_JSON, RESULTS_MD, cmd_check, cmd_split, coverage, held_out, link_problems,
                   load_cases, local_dir, local_path, observations_of, read_split, scratch_root)
from results import (FORMAT, before_skills, build_table, bound_to, case_file_owners, extras_for, markdown, no_tests_markdown,
                     real_reason)

SIDES = ("before", "after")
WITHOUT = "without"
MODEL_ENV = "MIJI_TEST_MODEL"
DEFAULT_GRADER_MODEL = "haiku"
DEFAULT_WORKERS = 4
DEFAULT_TIMEOUT_SECONDS = 900
GRADE_TRIES = 2  # a malformed reply is asked again once, then recorded as ungraded
STATE_FILE = "state.json"
VISIBLE_RUNS = "visible_runs.json"  # in the unit's staging folder, beside the held-out count
HELD_OUT_SHOWN = "held_out_shown.json"  # how often --show-held-out printed held-out rows to the agent
JOB_REPLY = "When you have written the result where `write_result_to` says, reply with the single word: done."
JOBS_HOME = "jobs"  # job folders live in MIJIDIR/local/jobs/<name>/

# ---------- setting up ----------

def context(a):
    """Everything a run needs that is not its state. Writes nothing."""
    import apply as ap
    import history as h
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    project = Path(os.path.abspath(Path(a.live).expanduser())).parent.parent
    plan = ap.unit_plan(home, live_dir, project, a.id)
    if not plan["new"]:
        sys.exit(f"Unit {a.id} puts no skill live, so there are no test cases to run.")
    cases, jobs, problems = load_cases(plan["new"])
    if problems:
        sys.exit("The test cases have problems (see `test --check`): " + "; ".join(problems))
    split = read_split(plan["new"])
    ctx = {"home": home, "live_dir": live_dir, "project": project.resolve(), "plan": plan, "unit": a.id,
           "dotdir": live_dir.parent.name, "cases": {c["id"]: c for c in cases}, "all_cases": cases, "jobs": jobs,
           "held": held_out([c["id"] for c in cases], split, observations_of(cases)),
           "model": s.check_model(a.model or os.environ.get(MODEL_ENV)), "grader_model": s.check_model(a.grader_model),
           "runs": a.runs, "allow_shell": a.allow_shell, "workers": a.workers, "timeout": a.timeout,
           "keep_scratch": a.keep_scratch, "scratch": scratch_root(home), "manual": h.manual(home),
           "links": scratch_links(home, live_dir)}
    through = link_problems(cases, ctx["links"])
    if through:
        sys.exit("The test cases have problems: " + "; ".join(through) + ". Plant the fixture somewhere else.")
    ctx["session"], ctx["session_kind"] = s.template(a.session_command, s.SESSION_ENV, a.i_own_this_command)
    ctx["grader"], ctx["grader_kind"] = s.template(a.grader_command, s.GRADER_ENV, a.i_own_this_command)
    ctx["session_output"], ctx["grader_output"] = a.session_output, a.grader_output
    check_layout(ctx, a)
    return ctx

def scratch_links(home, live_dir):
    """The linked targets' folders targets.json calls for: each scratch project gets the same links."""
    import targets
    return targets.linked_folders(home, live_dir)

def default_layout_ok(dotdir, links):
    return dotdir == s.DEFAULT_LAYOUT or f"{s.DEFAULT_LAYOUT}/skills" in links

def check_layout(ctx, a):
    default = not (a.session_command or os.environ.get(s.SESSION_ENV))
    if default and not default_layout_ok(ctx["dotdir"], ctx["links"]) and not (a.emit_jobs or a.collect):
        sys.exit(f"The default test command is Claude Code's, which reads skills only from {s.DEFAULT_LAYOUT}/skills; "
                 f"this project keeps them in {ctx['dotdir']}/skills, so the skills under test would not be loaded. "
                 "Pass --session-command for the tool in use (with --i-own-this-command, and --session-output text "
                 "unless it prints Claude Code's JSON), or use --emit-jobs and --collect with sub-agents.")

def check_temp_outside_home(ctx):
    """Test sessions are denied the home folder, and the tool's rules cannot exempt a folder inside a denied one,
    so sessions cannot start when the temporary folder is inside it. Only runs that start sessions need this."""
    if any("{deny}" in t for t in ctx["session"]) and o.is_under(ctx["scratch"], Path.home()):
        sys.exit(f"The temporary folder ({ctx['scratch'].parent.parent}) is inside the home folder, which test "
                 "sessions are denied. Set TMPDIR to a folder outside it (on Windows the default one is inside it).")

def side_parts(ctx, side):
    """(skills, edits that land in them) for one side: before is the project as it is; after has the unit in
    place; without is after with the staged skill taken out."""
    plan = ctx["plan"]
    live = [d for d in sorted(ctx["live_dir"].iterdir()) if (d / "SKILL.md").is_file()]
    if side == "before":  # a transform is tested against its original, even one still in the inbox
        return before_skills(plan, ctx["live_dir"]), []
    gone = {d.name for d in plan["removes"]} | {plan["new"].name}
    skills = [d for d in live if d.name not in gone] + ([plan["new"]] if side == "after" else [])
    return skills, s.skill_edits(plan["edits"], ctx["dotdir"], {d.name for d in skills})

def ensure_folders(ctx):
    ctx["run_dir"] = local_dir(ctx["home"], "runs", ctx["unit"], secrets.token_hex(4))
    ctx["grader_cwd"] = s.private_folder(ctx["scratch"] / "grader")

# ---------- the before cache ----------

def cache_path(ctx, case, mode):
    """Keyed on everything the before results depend on: the whole before project for this case, the case, the
    commands, the models, the runs per side, and how the run was made."""
    skills, edits = side_parts(ctx, "before")
    key = json.dumps([s.side_digest(skills, edits, case), case["hash"], ctx["session"], ctx["grader"], ctx["model"],
                      ctx["grader_model"], ctx["runs"], mode, ctx["session_output"], ctx["grader_output"]])
    return local_path(ctx["home"], "cache", hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")

def load_cache(ctx, selected, mode):
    found = {}
    for cid in selected:
        path = cache_path(ctx, ctx["cases"][cid], mode)
        try:
            found[cid] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        except ValueError:
            found[cid] = None
    return {k: v for k, v in found.items() if v}

def save_cache(ctx, state):
    for cid in state["selected"]:
        summary = side_summary(ctx, state, cid, "before")
        if cid not in state["cached"] and summary["outcomes"] and \
                not {"errored", "ungraded"} & set(summary["outcomes"]):
            path = cache_path(ctx, ctx["cases"][cid], state["mode"])
            local_dir(ctx["home"], "cache")
            path.write_text(json.dumps(summary), encoding="utf-8")

# ---------- the run, as a state that only moves forward ----------

def new_run(ctx, state, cid, side, attempt):
    skills, edits = side_parts(ctx, side)
    root = ctx["scratch"] / secrets.token_hex(6)
    snap, links, left = s.build_scratch(root, ctx["dotdir"], skills, edits, ctx["cases"][cid], ctx["links"])
    state["skipped_links"] = sorted(set(state["skipped_links"]) | set(links))
    state["left_out"] = sorted(set(state.get("left_out", [])) | set(left))
    state["runs"].append({"id": secrets.token_hex(6), "case": cid, "side": side, "attempt": attempt,
                          "project": str(root), "snapshot": snap, "result": None, "error": None, "done": False,
                          "changed": None, "files": {}, "graded": False})

def remove_project(run):
    shutil.rmtree(run["project"], ignore_errors=True)

def finish_run(ctx, run):
    """Check the files and keep what the grader needs, then remove the scratch project (kept with --keep-scratch
    until the run is known to pass)."""
    case, project = ctx["cases"][run["case"]], Path(run["project"])
    if run["error"]:
        run["changed"], run["graded"] = [], True
    else:
        named = {i["path"] for i in case["checklist"] if i["kind"] == "file"}
        run["changed"] = s.changed_files(project, run["snapshot"], named)
        run["files"] = {i["id"]: s.file_check(i, project, run["snapshot"])
                        for i in case["checklist"] if i["kind"] == "file"}
    if not ctx["keep_scratch"]:
        remove_project(run)

def add_grades(state, run, case):
    """One grading of the fact and judgment items, and a second of the judgment items alone."""
    graded = [i["id"] for i in case["checklist"] if i["kind"] in ("fact", "judgment")]
    judged = [i["id"] for i in case["checklist"] if i["kind"] == "judgment"]
    for n, items in ((1, graded), (2, judged)):
        if items:
            state["grades"].append({"id": secrets.token_hex(6), "run": run["id"], "pass_no": n, "items": items,
                                    "fence": secrets.token_hex(8), "tries": 0, "reply": None, "ungraded": False})
    run["graded"] = True

def grades_of(state, run):
    return [g for g in state["grades"] if g["run"] == run["id"]]

def run_outcome(state, run, case):
    """errored, ungraded, pass or fail once the run is graded; None before that. Only fact and file items
    decide; judgment items are reported apart."""
    if run["error"]:
        return "errored"
    grades = grades_of(state, run)
    if not run["graded"] or any(g["reply"] is None and not g["ungraded"] for g in grades):
        return None
    facts = [i["id"] for i in case["checklist"] if i["kind"] == "fact"]
    first = next((g for g in grades if g["pass_no"] == 1), None)
    if facts and first["ungraded"]:
        return "ungraded"
    ok = all(v["pass"] for v in run["files"].values()) and all(first["reply"][f]["pass"] for f in facts)
    return "pass" if ok else "fail"

def side_runs(state, cid, side):
    return sorted((r for r in state["runs"] if r["case"] == cid and r["side"] == side), key=lambda r: r["attempt"])

def advance(ctx, state):
    """Move every run as far as it can go and return the jobs still to do. A failing case earns one more run on
    that side (before and after alike, never on the without side)."""
    for run in state["runs"]:
        if run["done"] and run["changed"] is None:
            finish_run(ctx, run)
        if run["changed"] is not None and not run["graded"]:
            add_grades(state, run, ctx["cases"][run["case"]])
    for cid in state["selected"]:
        for side in state["sides"]:
            runs = side_runs(state, cid, side)
            outcomes = [run_outcome(state, r, ctx["cases"][cid]) for r in runs]
            if not runs or None in outcomes:
                continue
            if ctx["keep_scratch"]:
                for r, out in zip(runs, outcomes):
                    if out == "pass":
                        remove_project(r)
            if side == WITHOUT:
                continue
            if "fail" in outcomes and len(runs) == state["runs_per_side"]:
                new_run(ctx, state, cid, side, len(runs) + 1)
    return ([("session", r) for r in state["runs"] if not r["done"]] +
            [("grade", g) for g in state["grades"] if g["reply"] is None and not g["ungraded"]])

def run_by_id(state, rid):
    return next(r for r in state["runs"] if r["id"] == rid)

def prompt_of(ctx, state, grade):
    run = run_by_id(state, grade["run"])
    return s.grade_prompt(ctx["cases"][run["case"]], run, grade["items"], grade["fence"])

SESSIONS_LOG = "sessions.jsonl"  # in local/runs/: every session started, with what it cost (a scenario counts them)

def log_session(home, kind, model, usage):
    entry = {"at": o.now_stamp(), "kind": kind, "model": model, **usage}
    with open(local_dir(home, "runs") / SESSIONS_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

def count(state, kind, model, usage, home=None):
    if home is not None:
        log_session(home, kind, model, usage)
    by = state["sessions"][kind]
    by[model] = by.get(model, 0) + 1
    for k, v in usage.items():
        state["spent"][k] = round(state["spent"].get(k, 0) + v, 6)

def record_session(ctx, state, run, result, error, usage, denials=0):
    run.update(result=result, error=error, done=True, denials=denials)
    count(state, "test", ctx["model"] or "tool default", usage, ctx["home"])

def record_grade(ctx, state, grade, reply_text, usage):
    (ctx["run_dir"] / f"{grade['id']}.grade{grade['tries'] + 1}.txt").write_text(reply_text or "", encoding="utf-8")
    grade["tries"] += 1
    count(state, "grader", ctx["grader_model"], usage, ctx["home"])
    grade["reply"] = s.parse_grade(reply_text, grade["items"])
    grade["ungraded"] = grade["reply"] is None and grade["tries"] >= GRADE_TRIES

def execute(ctx, state, kind, job):
    """Start one session; return (stdout, stderr, why it failed, seconds)."""
    if kind == "session":
        case = ctx["cases"][job["case"]]
        shell = bool(case.get("needs_shell")) and ctx["allow_shell"]
        values = s.session_values(case["request"], ctx["model"], shell, job["project"], ctx["project"])
        return s.call(s.fill(ctx["session"], values), job["project"], ctx["timeout"])
    values = s.grader_values(prompt_of(ctx, state, job), ctx["grader_model"])
    return s.call(s.fill(ctx["grader"], values), ctx["grader_cwd"], ctx["timeout"])

def record(ctx, state, kind, job, stdout, stderr, why, seconds):
    if kind == "session":
        (ctx["run_dir"] / f"{job['id']}.transcript.txt").write_text(stdout + (f"\n[stderr]\n{stderr}" if stderr else ""),
                                                                     encoding="utf-8")
        read = s.read_transcript(stdout, ctx["session_output"])
        stopped = s.blocking_denials(read["denials"], job["project"])
        denied = f"{stopped} tool call(s) the session needed were denied" if stopped else None
        record_session(ctx, state, job, read["result"], why or read["error"] or denied, read["usage"],
                       len(read["denials"]))
    else:
        read = s.read_transcript(stdout, ctx["grader_output"])
        record_grade(ctx, state, job, None if why or read["error"] else read["result"], read["usage"])

def drive(ctx, state):
    """Direct mode: run the jobs, a bounded number at a time, in a shuffled order, until none is left. On an
    interruption, every session still running is ended and the scratch projects are removed."""
    pool = ThreadPoolExecutor(max_workers=ctx["workers"])
    atexit.register(s.stop_all)  # whatever ends the runner, its sessions end with it
    for sig in (signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if sig is not None:
            signal.signal(sig, interrupted)
    try:
        while True:
            jobs = advance(ctx, state)
            if not jobs:
                return
            random.shuffle(jobs)
            outputs = list(pool.map(lambda j: execute(ctx, state, *j), jobs))
            for (kind, job), out in zip(jobs, outputs):
                record(ctx, state, kind, job, *out)
    except KeyboardInterrupt:
        s.stop_all()
        pool.shutdown(wait=False, cancel_futures=True)
        for run in state["runs"]:
            remove_project(run)
        sys.exit("Interrupted: the running sessions were ended and their scratch projects removed. Nothing was "
                 "written to staging.")
    finally:
        pool.shutdown(wait=True)

def interrupted(signum, frame):
    """A harness timeout or a closed terminal: the same cleanup as Ctrl-C."""
    raise KeyboardInterrupt

# ---------- results ----------

def votes(state, runs, jid):
    got = [g["reply"][jid]["pass"] for r in runs for g in grades_of(state, r) if g["reply"] and jid in g["reply"]]
    return f"{sum(got)}/{len(got)}"

def side_summary(ctx, state, cid, side):
    """{outcomes, judgment, errors} for one side of one case, from its runs or from the before cache."""
    if side == "before" and cid in state["cached"]:
        return state["cached"][cid]
    runs, case = side_runs(state, cid, side), ctx["cases"][cid]
    judged = [i["id"] for i in case["checklist"] if i["kind"] == "judgment"]
    return {"outcomes": [run_outcome(state, r, case) for r in runs],
            "judgment": {j: votes(state, runs, j) for j in judged}, "errors": [r["error"] for r in runs if r["error"]],
            "denials": sum(r.get("denials", 0) for r in runs)}

def raw_case(ctx, state, cid):
    sides = {side: side_summary(ctx, state, cid, side) for side in state["sides"]}
    raw = {"id": cid, "job": ctx["cases"][cid]["job"], "set": "held-out" if cid in ctx["held"] else "visible",
           "before": sides["before"]["outcomes"], "after": sides["after"]["outcomes"],
           "without": sides[WITHOUT]["outcomes"] if WITHOUT in sides else None,
           "errors": {k: v["errors"] for k, v in sides.items() if v.get("errors")}}
    if any(v.get("denials") for v in sides.values()):
        raw["denials"] = {k: v.get("denials", 0) for k, v in sides.items()}
    if sides["after"]["judgment"]:
        raw["judgment"] = {j: {"before": sides["before"]["judgment"].get(j, "0/0"), "after": v}
                           for j, v in sides["after"]["judgment"].items()}
    return raw

def verify_chain(stage):
    """The running hash of the verifier's runs so far, kept here too, so a record of runs cut afterwards is noticed."""
    import verify_runs
    return verify_runs.chain(stage)

def finish(ctx, state):
    save_cache(ctx, state)
    with_case, without_case = coverage(ctx["all_cases"], ctx["jobs"])
    data = {"format": FORMAT, "unit": ctx["unit"], "skill": ctx["plan"]["new"].name, "mode": state["mode"],
            "set": state["set"], "complete": set(state["selected"]) == set(ctx["cases"]),
            "raw_cases": [raw_case(ctx, state, cid) for cid in state["selected"]],
            "all_cases": sorted(ctx["cases"]), "held_out": sorted(ctx["held"]),
            "commands": {k: {"kind": ctx[f"{k}_kind"], "sha256": hashlib.sha256(json.dumps(ctx[k]).encode()).hexdigest()}
                         for k in ("session", "grader")},
            "coverage": {"with_case": with_case, "without_case": without_case},
            "models": {"test": ctx["model"] or "tool default", "grader": ctx["grader_model"]},
            "cost": {"sessions": state["sessions"], "wall_seconds": round(state["wall_seconds"], 1), **state["spent"]},
            "held_out_runs": state["held_out_runs"], "visible_runs": count_run(ctx, state["set"] == "visible", "visible"),
            "held_out_shown": count_run(ctx, False, "shown"),
            "loop": (ctx["plan"]["stage"] / "LOOP.json").is_file(), "skipped_links": state["skipped_links"],
            "left_out": state.get("left_out", []), "before_from_cache": len(state["cached"]),
            "bound": bound_to(ctx["plan"], ctx["live_dir"]), "verify_runs": verify_chain(ctx["plan"]["stage"])}
    table = build_table(data, extras_for(ctx["plan"], ctx["live_dir"], ctx["manual"]))
    stage = ctx["plan"]["stage"]
    (stage / RESULTS_JSON).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    (stage / RESULTS_MD).write_text(markdown(table), encoding="utf-8")
    write_run_record(ctx, state, data)
    if data["loop"] and data["set"] == "visible":
        import loop
        loop.judged(ctx["plan"], o.file_sha(stage / RESULTS_JSON), table)
    return {**table, "results": str(stage / RESULTS_MD)}

def failures(ctx, state, cid):
    """Why the latest failing run of a case on the new version failed: each item that failed, with the reason."""
    case = ctx["cases"][cid]
    failed = [r for r in side_runs(state, cid, "after") if run_outcome(state, r, case) == "fail"]
    if not failed:
        return []
    run, texts = failed[-1], {i["id"]: i["text"] for i in case["checklist"]}
    first = next((g for g in grades_of(state, run) if g["pass_no"] == 1 and g["reply"]), None)
    found = [(k, v["reason"]) for k, v in run["files"].items() if not v["pass"]]
    found += [(k, v["reason"]) for k, v in (first["reply"] if first else {}).items()
              if not v["pass"] and next(i for i in case["checklist"] if i["id"] == k)["kind"] == "fact"]
    return [{"item": k, "text": texts[k], "reason": why} for k, why in found]

def write_run_record(ctx, state, data):
    """local/runs/<unit>/record-<results hash>.json: what these results were made from (so only results with a
    record are reused), and why each visible case failed on the new version (for the optimizer's brief). Never
    anything about a held-out case."""
    sha = o.file_sha(ctx["plan"]["stage"] / RESULTS_JSON)
    visible = [c for c in state["selected"] if c not in ctx["held"]]
    record = {"results_sha256": sha, "bound": data["bound"], "model": data["models"]["test"],
              "grader_model": ctx["grader_model"], "runs": state["runs_per_side"], "set": state["set"],
              "visible_failures": {c: {"request": ctx["cases"][c]["request"], "failed": failures(ctx, state, c)}
                                   for c in visible if failures(ctx, state, c)}}
    (local_dir(ctx["home"], "runs", ctx["unit"]) / f"record-{sha[:16]}.json").write_text(
        json.dumps(record, indent=1), encoding="utf-8")

# ---------- a new run ----------

def selected_ids(ctx, which):
    ids = [c["id"] for c in ctx["all_cases"]]
    return [i for i in ids if which == "all" or (i in ctx["held"]) == (which == "held-out")]

def refuse_unagreed_shell(ctx, selected, mode):
    if ctx["allow_shell"] or mode == "sub-agents":
        import pages
        pages.refuse_unreviewed_shell(ctx["home"], ctx["plan"], sub_agents=mode == "sub-agents")
    need = [c for c in selected if ctx["cases"][c].get("needs_shell")]
    if need and not ctx["allow_shell"]:
        named = [c for c in need if c not in ctx["held"]]
        hidden = len(need) - len(named)
        which = ", ".join(named + ([f"{hidden} held-out case(s)"] if hidden else []))
        sys.exit(f"{which} need a shell. Ask the person whether test sessions may run shell commands (with a shell "
                 "a session can do anything the person can); only if they agree, pass --allow-shell.")

def count_run(ctx, counted, which):
    """How often this unit's held-out set was run (counted when a run starts: starting one is a consultation), or
    its visible set alone (counted when a run finishes), or held-out rows were printed to the agent. Kept in the
    unit's staging folder and carried in RESULTS.json, so removing the counter file does not reset it."""
    stage = ctx["plan"]["stage"]
    path, key = {"held-out": (stage / HELD_OUT_RUNS, "held_out_runs"), "visible": (stage / VISIBLE_RUNS, "visible_runs"),
                 "shown": (stage / HELD_OUT_SHOWN, "held_out_shown")}[which]
    counts = []
    for f in (path, stage / RESULTS_JSON):
        try:
            data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else 0
            counts.append(int(data.get(key, 0) if isinstance(data, dict) else data))
        except (ValueError, TypeError):
            continue
    n = max(counts, default=0)
    if counted:
        n += 1
        path.write_text(json.dumps(n), encoding="utf-8")
    return n

def results_say_loop(stage):
    try:
        return json.loads((stage / RESULTS_JSON).read_text(encoding="utf-8")).get("loop") is True
    except (OSError, ValueError, AttributeError):
        return False

def new_state(ctx, a, mode):
    selected = selected_ids(ctx, a.set)
    if not selected:
        sys.exit(f"No case is in the {a.set} set.")
    refuse_unagreed_shell(ctx, selected, mode)
    in_loop = (ctx["plan"]["stage"] / "LOOP.json").is_file()
    if in_loop:
        import loop
        loop.check_judge(ctx["plan"], a, ctx["model"])
    elif results_say_loop(ctx["plan"]["stage"]) and not getattr(a, "from_verify", False):
        sys.exit("The results say the improvement loop worked on this unit, and its record (LOOP.json) is gone. Put it "
                 "back before running anything: the loop runs only `--set visible`, and the full run is `verify`'s.")
    sides = [*SIDES, *([WITHOUT] if a.without_skill else [])]
    state = {"mode": mode, "set": a.set, "selected": selected, "sides": sides,
             "runs_per_side": a.runs, "runs": [], "grades": [], "cached": load_cache(ctx, selected, mode),
             "sessions": {"test": {}, "grader": {}}, "spent": {}, "wall_seconds": 0.0,
             "held_out_runs": count_run(ctx, bool(ctx["held"] & set(selected)), "held-out"),
             "skipped_links": [], "left_out": [], "params": params_of(a),
             "bound": bound_to(ctx["plan"], ctx["live_dir"])}
    if in_loop and a.set == "visible" and not getattr(a, "from_verify", False):
        loop.started(ctx["plan"])
    for cid in selected:
        for side in sides:
            if not (side == "before" and cid in state["cached"]):
                for n in range(a.runs):
                    new_run(ctx, state, cid, side, n + 1)
    return state

PARAMS = ("model", "grader_model", "runs", "session_command", "grader_command", "allow_shell", "workers",
          "timeout", "set", "without_skill", "keep_scratch", "i_own_this_command", "session_output", "grader_output")

def params_of(a):
    return {k: getattr(a, k) for k in PARAMS}

def command_found(argv, what):
    if not shutil.which(argv[0]):
        sys.exit(f"`{argv[0]}` ({what}) was not found, so test sessions cannot start here. If this tool can start "
                 "sub-agents, use --emit-jobs and --collect instead. With neither, tests cannot run here: a unit "
                 "that needs them goes ahead only if the person accepts that by name (no_tests_reason).")

# ---------- the modes ----------

def cmd_plan(a):
    ctx = context(a)
    selected = selected_ids(ctx, a.set)
    cached = load_cache(ctx, selected, "direct")
    sides = 2 + bool(a.without_skill)
    per_run = lambda cid: (any(i["kind"] in ("fact", "judgment") for i in ctx["cases"][cid]["checklist"]) +
                           any(i["kind"] == "judgment" for i in ctx["cases"][cid]["checklist"]))
    runs = sum(a.runs * (sides - (cid in cached)) for cid in selected)
    graders = sum(a.runs * (sides - (cid in cached)) * per_run(cid) for cid in selected)
    return {"cases": len(selected), "test_sessions": {ctx["model"] or "tool default": runs},
            "grader_sessions": {ctx["grader_model"]: graders}, "before_from_cache": len(cached),
            "reruns_at_most": len(selected) * 2,
            "needs_shell": [c for c in selected if ctx["cases"][c].get("needs_shell")],
            "note": "Each failing case on a side is run once more, which adds a test and a grading session."}

def cmd_run(a):
    ctx = context(a)
    check_temp_outside_home(ctx)
    command_found(ctx["session"], "the session command")
    command_found(ctx["grader"], "the grader command")
    ensure_folders(ctx)
    started = time.monotonic()
    state = new_state(ctx, a, "direct")
    drive(ctx, state)
    state["wall_seconds"] = time.monotonic() - started
    return finish(ctx, state)

def jobs_folder(home, folder):
    path, root = Path(os.path.abspath(Path(folder).expanduser())), local_dir(home, JOBS_HOME)
    if not o.is_under(path, root) or o.same_folder(path, root):
        sys.exit(f"{path} is not a folder of its own inside {root}. Job files and their results hold raw output, "
                 f"which stays in the git-ignored local folder: use {root}/<name>.")
    return path

HOW_JOBS = ("Start one fresh sub-agent per job file with no other context, and give it only the file's path (do not "
            "read the file yourself): it reads the file and does what it says, writes its result where "
            "`write_result_to` says, and replies only \"done\". Then run --collect. Results made this way are only as "
            "trustworthy as the agent that ran them; the table says so.")

def write_jobs(ctx, state, folder, jobs):
    (folder / "jobs").mkdir(parents=True, exist_ok=True)
    (folder / "results").mkdir(exist_ok=True)
    random.shuffle(jobs)
    for kind, job in jobs:
        path, result = folder / "jobs" / f"{job['id']}.json", folder / "results" / f"{job['id']}.txt"
        if kind == "session":
            case = ctx["cases"][job["case"]]
            shell = bool(case.get("needs_shell")) and ctx["allow_shell"]
            body = {"type": "session", "request": case["request"], "project": job["project"],
                    "may": "read, search, write and edit files inside `project` only" + (", and run commands" if shell else "")}
        else:
            body = {"type": "grade", "prompt": prompt_of(ctx, state, job)}
        path.write_text(json.dumps({**body, "write_result_to": str(result), "reply": JOB_REPLY}, indent=1),
                        encoding="utf-8")
    (folder / STATE_FILE).write_text(json.dumps(state), encoding="utf-8")
    return {"pending": len(jobs), "jobs": str(folder / "jobs"),
            "how": HOW_JOBS}

def cmd_emit(a):
    ctx = context(a)
    folder = jobs_folder(ctx["home"], a.emit_jobs)
    if (folder / STATE_FILE).exists():
        sys.exit(f"{folder} already holds a run. Collect it, or remove the folder to start again.")
    ensure_folders(ctx)
    state = new_state(ctx, a, "sub-agents")
    return write_jobs(ctx, state, folder, advance(ctx, state))

def collect_one(ctx, state, folder, kind, job):
    result = folder / "results" / f"{job['id']}.txt"
    if not result.is_file():
        return
    text = result.read_text(encoding="utf-8", errors="replace")
    if kind == "session":
        if not Path(job["project"]).is_dir():
            sys.exit(f"The scratch project of a run is gone ({job['project']}; was --clean run?). Remove {folder} "
                     "and emit the jobs again.")
        (ctx["run_dir"] / f"{job['id']}.transcript.txt").write_text(text, encoding="utf-8")
        record_session(ctx, state, job, text if text.strip() else None,
                       None if text.strip() else "the sub-agent wrote no result", {})
    else:
        record_grade(ctx, state, job, text, {})
    result.unlink()
    (folder / "jobs" / f"{job['id']}.json").unlink(missing_ok=True)

def cmd_collect(a):
    home = Path(a.home).expanduser()
    folder = jobs_folder(home, a.collect)
    try:
        state = json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"No run to collect in {folder} ({e}). Start one with --emit-jobs.")
    for k, v in state["params"].items():
        setattr(a, k, v)
    ctx = context(a)
    if bound_to(ctx["plan"], ctx["live_dir"]) != state["bound"]:
        sys.exit(f"The unit or the project's skills changed since its jobs were written. Remove {folder} and emit "
                 "them again.")
    ensure_folders(ctx)
    started = time.monotonic()
    for kind, job in advance(ctx, state):
        collect_one(ctx, state, folder, kind, job)
    left = advance(ctx, state)
    state["wall_seconds"] += time.monotonic() - started
    if left:
        return write_jobs(ctx, state, folder, left)
    (folder / STATE_FILE).unlink()
    return finish(ctx, state)

def cmd_no_tests(a):
    """Write RESULTS.md saying, in the person's words from UNIT.json, why tests were not run."""
    import apply as ap
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    plan = ap.unit_plan(home, live_dir, Path(os.path.abspath(Path(a.live).expanduser())).parent.parent, a.id)
    if not real_reason(plan["no_tests_reason"]):
        sys.exit("Write the person's reason, in their words, as \"no_tests_reason\" in UNIT.json first.")
    if a.sub_agents is None:
        sys.exit("State whether your tool can start other agents (sub-agents): add --sub-agents yes or --sub-agents no. "
                 "With sub-agents the cases can run through --emit-jobs and --collect; the answer goes on the page.")
    from results import NO_TESTS_FILE, cases_not_run
    not_run = cases_not_run(plan, a.sub_agents) if plan["new"] else 0
    if (plan["stage"] / RESULTS_JSON).exists():
        sys.exit(f"{plan['stage'] / RESULTS_JSON} exists: tests were run, so remove \"no_tests_reason\".")
    (plan["stage"] / NO_TESTS_FILE).write_text(json.dumps({"sub_agents": a.sub_agents}), encoding="utf-8")
    out = plan["stage"] / RESULTS_MD
    out.write_text(no_tests_markdown(plan["id"], plan["no_tests_reason"], not_run, a.sub_agents), encoding="utf-8")
    return {"results": str(out)}

def cmd_clean(a):
    root = scratch_root(Path(a.home).expanduser())
    shutil.rmtree(root, ignore_errors=True)
    return {"removed": str(root)}

def cmd_test(a):
    if a.runs < 1 or a.workers < 1 or a.timeout < 1:
        sys.exit("--runs, --workers and --timeout must be 1 or more.")
    if not a.id and not a.clean and not a.can_run and not (a.check and a.skill):
        sys.exit("Name the unit with --id (or, with --check, a skill folder with --skill).")
    if a.id:
        o.unit_id(a.id)
    if a.allow_shell:
        import confined
        confined.refuse("--allow-shell")
    a.set = a.set or "all"
    fn = next((f for name, f in MODES if getattr(a, name)), cmd_run)
    out = fn(a)
    shown = a.show_held_out and public(out) is not out
    if shown:  # for the person's own inspection; counted, and VERIFY.md says how often
        import apply as ap
        count_run({"plan": {"stage": ap.stage_folder(Path(a.home).expanduser(), a.id)}}, True, "shown")
    json.dump(out if a.show_held_out else public(out), sys.stdout)
    print()

def cmd_can_run(a):
    """Which routes can run test sessions here, starting nothing: the command (from the flag, the setting or the
    default) found on this machine, the layout it needs, and a temporary folder outside the home folder."""
    raw = a.session_command or os.environ.get(s.SESSION_ENV)
    argv = shlex.split(raw) if raw else list(s.DEFAULT_SESSION)
    graders = shlex.split(a.grader_command or os.environ.get(s.GRADER_ENV) or "") or list(s.DEFAULT_SESSION)
    live = Path(a.live).expanduser().resolve()
    found, grader = bool(argv) and shutil.which(argv[0]) is not None, shutil.which(graders[0]) is not None
    layout = bool(raw) or default_layout_ok(live.parent.name, scratch_links(Path(a.home).expanduser(), live))
    outside = not o.is_under(scratch_root(Path(a.home).expanduser()), Path.home())
    direct = found and grader and layout and outside
    stated = {"sub_agents_stated": a.sub_agents} if a.sub_agents else {}
    return {"direct": direct, "can_run": True if direct or a.sub_agents == "yes" else (None if not a.sub_agents else False),
            **stated, "session_command": argv[0], "session_found": found,
            "grader_found": grader, "layout_ok": layout, "temp_outside_home": outside,
            "sub_agents": "The script cannot see whether this tool starts sub-agents: state it with --sub-agents yes|no. "
                          "If it does, the sub-agent route (--emit-jobs, --collect) works without a command.",
            "neither": "With neither, test sessions cannot run here: write no case that cannot run, or keep cases "
                       "marked as not run on this machine (the no-tests route), and accept not-verified by name."}

def public(out):
    """A table as the agent running miji may see it: held-out cases only as counts, by status. RESULTS.md, for the
    person's page, keeps every row; --show-held-out prints them, for the person's own inspection."""
    rows = out.get("cases") if isinstance(out, dict) else None
    if not isinstance(rows, list):
        return out
    held = {r["id"] for r in rows if r.get("set") == "held-out"}
    if not held:
        return out
    statuses = {}
    for r in rows:
        if r["id"] in held:
            statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    blocking = [b for b in out["blocking"] if b["case"] not in held]
    hidden = len(out["blocking"]) - len(blocking)
    return {**out, "cases": [r for r in rows if r["id"] not in held], "noisy": [c for c in out["noisy"] if c not in held],
            "held_out": {"cases": len(held), "statuses": statuses},
            "blocking": blocking + ([{"case": "held-out", "status": f"{hidden} held-out case(s)"}] if hidden else [])}

MODES = (("can_run", cmd_can_run), ("check", cmd_check), ("split", cmd_split), ("plan", cmd_plan), ("clean", cmd_clean),
         ("no_tests", cmd_no_tests), ("emit_jobs", cmd_emit), ("collect", cmd_collect))

def add_test_parser(sub):
    p = sub.add_parser("test", help="run a staged skill's test cases before and after the unit")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", help="the unit whose staged skill is tested")
    p.add_argument("--skill", help="with --check: a skill folder to check instead of the unit's")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--can-run", action="store_true", help="say which routes can run test sessions here; start nothing")
    mode.add_argument("--check", action="store_true", help="validate the cases; run nothing")
    mode.add_argument("--split", action="store_true", help="hold some cases out, once, before any tuning")
    mode.add_argument("--plan", action="store_true", help="say how many sessions a run would start; write nothing")
    mode.add_argument("--clean", action="store_true", help="remove the scratch projects")
    mode.add_argument("--no-tests", action="store_true", help="write RESULTS.md from UNIT.json's no_tests_reason")
    mode.add_argument("--emit-jobs", metavar="DIR", help="write job files for sub-agents instead of starting sessions")
    mode.add_argument("--collect", metavar="DIR", help="read the sub-agents' results and continue")
    p.add_argument("--set", choices=("visible", "held-out", "all"),
                   help="which cases run (default all; a unit in the improvement loop runs --set visible, and verify "
                        "makes the full run)")
    p.add_argument("--show-held-out", action="store_true",
                   help="print held-out cases row by row: for the person's own inspection, never for the loop")
    p.add_argument("--without-skill", action="store_true", help="also run each case with the skill absent")
    p.add_argument("--runs", type=int, default=1, help="runs per case on each side (the same on both)")
    p.add_argument("--model", help=f"model for test sessions (default: ${MODEL_ENV}, else the tool's own default)")
    p.add_argument("--grader-model", default=DEFAULT_GRADER_MODEL)
    p.add_argument("--session-command", help=f"session command template (or ${s.SESSION_ENV})")
    p.add_argument("--grader-command", help=f"grader command template (or ${s.GRADER_ENV})")
    p.add_argument("--i-own-this-command", action="store_true",
                   help="use a custom command even though it sets flags that can widen what a session may do")
    p.add_argument("--session-output", choices=("json", "text"), default="json",
                   help="json: a stream-json result event or one JSON object with a string `result`; text: the "
                        "whole output is the reply and the exit code decides whether the session ran")
    p.add_argument("--grader-output", choices=("json", "text"), default="json")
    p.add_argument("--allow-shell", action="store_true", help="only after the person agreed")
    p.add_argument("--sub-agents", choices=("yes", "no"),
                   help="with --can-run or --no-tests: whether your tool can start other agents, as you state it")
    p.add_argument("--keep-scratch", action="store_true", help="keep the scratch projects of runs that did not pass")
    p.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    p.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS, help="seconds per session")
    p.set_defaults(fn=cmd_test)
