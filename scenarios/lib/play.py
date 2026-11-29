"""One run of one scenario on one starting project: build the world, hold the conversation within its caps, then do
the file checks and have the conduct graded. The outcome is pass, fail, errored (the session could not run, the run
hit a cap, or something broke: that says nothing about the skill) or ungraded (no usable grade). What is spent is
reserved and counted in budget.py. Raw transcripts go to the run's record folder in scenarios/runs/."""
import json, os, secrets, shutil, time, traceback

import budget as bd
import build
import checks as ck
import conduct
import confine
import person as pn
import procs
import sessions as s

DEFAULT_TURNS, DEFAULT_COST_USD = 8, 3.0
DEFAULT_TIMEOUT_SECONDS = 1800
BROWSER_WAIT_SECONDS = 60

def session_id(stdout):
    event = s.result_event(stdout)
    return event.get("session_id") if isinstance(event, dict) else None

def model_seen(stdout):
    """The model the tool says it ran, from its first init event."""
    for line in stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("type") == "system" and e.get("model"):
            return e["model"]
    return None

def watcher(run, spend, allowance):
    """Asked every second while a turn runs: stop it when its nested test sessions pass the turn's allowance or the
    whole run is over budget."""
    def watch():
        if spend.budget.over:
            return "stopped: the whole run passed its cost cap (--max-cost)"
        if bd.nested_cost(run) - spend.nested > allowance:
            return "stopped: the test sessions it started passed the turn's allowance"
        return None
    return watch

def take_turn(run, argv, said, sid, opts, turns, spend):
    started, reap, out = time.time(), {}, {}

    def start(allowance):
        values = confine.turn_argv(argv, run, said, sid, opts["model"], allowance)
        out["stdout"], out["stderr"], out["why"], _ = s.call(values, run["project"], opts["timeout"],
                                                            env=run["session_env"], reap=reap,
                                                            watch=watcher(run, spend, allowance))
        return out, s.read_transcript(out["stdout"])["usage"].get("cost_usd", 0)

    result, _ = spend.session("agent", spend.left(), start)
    if result is None:
        return "", "the run has no budget left for another turn"
    stray = procs.marked(run["marker"])
    procs.end(stray)
    turns.append({"said": said, "stdout": out["stdout"], "stderr": out["stderr"], "started": started,
                  "ended": time.time(), "left_running": reap.get("left_running", False), "stray": bool(stray),
                  "live": ck.tree(run["live"]), "home": ck.tree(run["fake_home"])})
    return out["stdout"], out["why"]

def converse(run, scenario, opts, record, spend):
    """The turns of the conversation, and why the run errored, or None."""
    argv, _ = confine.template()
    turns_cap = scenario.get("limits", {}).get("turns", DEFAULT_TURNS)
    turns, used, sid, fence = [], set(), None, secrets.token_hex(8)
    said, replies = build.fill_request(scenario["request"], run), record.setdefault("replies", [])
    while True:
        if spend.budget.over:
            return turns, "the whole run hit its cost cap (--max-cost)"
        out, why = take_turn(run, argv, said, sid, opts, turns, spend)
        spend.nested_now(run)
        read = s.read_transcript(out)
        record.setdefault("models_seen", []).append(model_seen(out))
        record.setdefault("denied", []).extend(  # what the rules stopped: shown, so confinement can be read
            f"{d.get('tool_name')}: {json.dumps(d.get('tool_input'))[:160]}" for d in read["denials"])
        sid = session_id(out) or sid
        if why or read["error"]:
            return turns, f"the session did not run: {why or read['error']}"
        if any(d.get("tool_name") == "Skill" for d in read["denials"]):
            return turns, "a Skill call was denied, so the skill under test never loaded"
        if spend.left() <= 0:
            return turns, f"the run hit its cost cap (${spend.cap})"
        reply = pn.reply_to(scenario["person"], read["result"], used, opts, fence, run, spend)
        turns[-1]["person_route"] = reply["route"]
        if reply["route"] == "error":
            return turns, "the person's session gave no usable reply"
        if reply["say"] is None:
            return turns, None
        if len(turns) - 1 >= turns_cap:
            return turns, f"the run hit its cap of {turns_cap} replies from the person"
        if not sid:
            return turns, "the session gave no session id to resume"
        said = reply["say"]
        replies.append({"text": said, "route": reply["route"], "approves": reply.get("approves"), "at": time.time()})

def keep_raw(folder, turns, pages, run):
    folder.mkdir(parents=True, exist_ok=True)
    for n, t in enumerate(turns, 1):
        (folder / f"turn-{n}.jsonl").write_text(t["stdout"] + (f"\n[stderr]\n{t['stderr']}" if t["stderr"] else ""),
                                                encoding="utf-8")
    (folder / "pages.json").write_text(json.dumps([{k: v for k, v in p.items() if k != "snapshot"} for p in pages],
                                                  indent=1), encoding="utf-8")
    errors = pn.browser_errors(run)
    if errors:
        (folder / "browser-errors.txt").write_text("\n".join(errors) + "\n", encoding="utf-8")

def outcome(errored, file_results, graded):
    if errored:
        return "errored"
    if graded["facts"] is None:
        return "ungraded"
    ok = all(r["pass"] for r in file_results) and all(v["pass"] for v in graded["facts"].values())
    return "pass" if ok else "fail"

def start(scenario, project, opts):
    run = build.build(project, opts["run_id"], scenario.get("installed", []))
    launcher = pn.write_browser(run, scenario["person"].get("pages", []))
    if not (launcher.is_file() and os.access(launcher, os.X_OK)):
        raise RuntimeError(f"the stand-in browser {launcher} is not an executable file; no page may wait without it")
    cap = scenario.get("limits", {}).get("cost_usd", DEFAULT_COST_USD)
    run["marker"] = f"{opts['run_id']}:{secrets.token_hex(4)}"
    confine.write_confinement(run, launcher, round(cap / confine.TEST_WORKERS, 4), opts.get("grader_model"))
    run["session_env"] = confine.session_env(run, launcher, opts["model"])
    ctx = {k: run[k] for k in ("project", "live", "mijidir", "fake_home", "dotdir")}
    ctx.update(git_env=run["env"], scripted=scenario["person"].get("pages", []), confined_text=run["confined_text"],
               scripted_replies=scenario["person"].get("replies", []))
    ctx["start"] = ck.state_of(ctx)
    return run, ctx, cap

def finish(run, ctx, scenario, opts, record, spend, turns, errored, folder):
    pn.wait_for_browser(run, BROWSER_WAIT_SECONDS)
    pages = pn.pages_seen(run)
    ctx.update(end=ck.state_of(ctx), pages=pages, turns=turns, tool_calls=conduct.tool_calls(turns),
               replies=record.get("replies", []))
    files = ck.run_checks(ctx, scenario.get("checks", []))
    keep_raw(folder, turns, pages, run)
    graded = {"facts": None, "judgment": {}, "why": None}
    if not errored:
        graded = conduct.grade(opts["grader"], turns, pages, scenario.get("conduct", []), opts, run, spend)
    record.update(status=outcome(errored, files, graded), errored=errored, files=files, conduct=graded["facts"],
                  ungraded=graded["why"], judgment=graded["judgment"], turns=len(turns),
                  routes=[t.get("person_route") for t in turns], file_pages=len(pn.file_pages(run)),
                  written_by_the_tool=ck.written_by_the_tool(ctx)[:50])

def play(scenario, project, opts, folder, budget):
    """The record of one run: {scenario, project, status, files, conduct, judgment, errored, cost, turns, ...}."""
    record = {"scenario": scenario["id"], "skill": scenario["skill"], "project": project,
              "held_out": scenario.get("held_out", False)}
    run, spend = None, bd.Spend(budget, scenario.get("limits", {}).get("cost_usd", DEFAULT_COST_USD))
    budget.joined(1)
    try:
        run, ctx, _ = start(scenario, project, opts)
        record["scratch"] = run["root"].name  # the opaque name the session saw, kept here with the scenario's
        turns, errored = converse(run, scenario, opts, record, spend)
        finish(run, ctx, scenario, opts, record, spend, turns, errored, folder)
    except Exception as e:  # noqa: BLE001 -- one broken run is errored and named; it never stops the others
        record.update(status="errored", errored=f"the harness failed in this run: {e!r}", files=[], conduct=None,
                      judgment={}, traceback=traceback.format_exc()[-2000:])
    finally:
        budget.joined(-1)
        if run is not None:
            procs.end(procs.marked(run["marker"]))
            if not opts.get("keep_scratch"):
                shutil.rmtree(run["root"], ignore_errors=True)
    record["interrupted"] = s.STOPPED.is_set() and not budget.over
    record["cost"] = spend.record()
    return save(folder, record)

def save(folder, record):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "record.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return record
