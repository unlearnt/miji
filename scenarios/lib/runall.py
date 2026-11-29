"""`run.py run`: the preflight, every scenario run on its workers within the run's cap, and the stop. Ctrl-C (SIGINT,
set here explicitly, since a background job starts with it ignored), SIGTERM and SIGHUP end every session: SIGTERM
to each process group the harness started, SIGKILL after a short grace, and every process carrying the run's
marker (procs.py) the same way. Runs in flight are saved marked interrupted, with what they spent."""
import re, secrets, shutil, signal, sys, time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone

import budget as bd
import build
import confine
import paths
import play
import procs
import sessions as s
import table

PREFLIGHT = "MIJI PREFLIGHT: reply with the single word ready."
PREFLIGHT_SECONDS = 120
IGNORE_ALL = "*\n"
# A full model id names its family and version (claude-haiku-5-5); an alias (haiku, sonnet, opus, default) may
# resolve to another model than the one asked for, so it is refused.
MODEL_ID = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*-\d[a-z0-9.-]*$")
AUTH_ROUTES = ("Under a fake home only these routes are known to work: ANTHROPIC_API_KEY, CLAUDE_CODE_OAUTH_TOKEN (made "
               "once with `claude setup-token`), or Bedrock or Vertex through their environment variables. A login "
               "kept in the real home folder or the keychain is not used, and the harness never falls back to the "
               "real home.")

def check_model_id(model, flag):
    s.check_model(model)
    if not model or not MODEL_ID.match(model):
        sys.exit(f"{flag} {model!r} is not a full model id (such as claude-haiku-5-5): an alias may resolve to another "
                 "model than the one asked for.")

def runs_folder(run_id):
    paths.RUNS.mkdir(exist_ok=True)
    (paths.RUNS / ".gitignore").write_text(IGNORE_ALL, encoding="utf-8")
    return paths.RUNS / run_id

def preflight(run_id, model, budget):
    """One trivial session under a fake home, before any project is built: if it cannot authenticate, stop."""
    root = s.private_folder(build.scratch_base() / run_id / "preflight")
    home, tmp = s.private_folder(root / "home"), s.private_folder(root / "tmp")
    argv, _ = confine.template()
    allowance = budget.reserve(bd.PREFLIGHT_USD)
    values = {"request": PREFLIGHT, "resume": None, "model": model, "allow": None, "deny": list(s.GRADER_DENY),
              "budget": f"{allowance:.4f}"}
    out, err, why, _ = s.call(s.fill(argv, values), str(tmp), PREFLIGHT_SECONDS, env=build.base_env(home, tmp))
    read = s.read_transcript(out)
    budget.settle(allowance, read["usage"].get("cost_usd", 0))
    if why or read["error"] or "ready" not in (read["result"] or "").lower():
        shutil.rmtree(build.scratch_base() / run_id, ignore_errors=True)
        sys.exit(f"The preflight session under a fake home did not answer ({why or read['error'] or read['result']}; "
                 f"{err.strip()[-300:]}). {AUTH_ROUTES} Nothing was built and nothing else was started.")

def interrupted(signum, frame):
    raise KeyboardInterrupt

def catch_signals():
    for sig in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if sig is not None:
            signal.signal(sig, interrupted)

def stop_everything(run_id):
    s.stop_all(grace=s.KILL_AFTER_SECONDS)
    procs.end(procs.marked(run_id))

def play_all(work, opts, folder, budget, workers, records):
    """Each run on the workers; on an interruption, every session is stopped and the runs in flight still return
    their records (marked interrupted)."""
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = [pool.submit(play.play, sc, p, opts, folder / sc["skill"] / sc["id"] / f"{p}-{n}", budget)
               for sc, p, n in work]
    try:
        while futures:
            done, pending = wait(futures, timeout=0.5)
            records += [f.result() for f in done]
            futures = list(pending)
    except KeyboardInterrupt:
        stop_everything(opts["run_id"])
        for f in futures:
            f.cancel()
        done, _ = wait([f for f in futures if not f.cancelled()], timeout=play.BROWSER_WAIT_SECONDS)
        records += [f.result() for f in done]
        raise
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

def run(a, picked, coverage, options):
    """Returns (records, meta, stopped)."""
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(2)
    catch_signals()
    budget, records, started, stopped = bd.Budget(a.max_cost), [], time.monotonic(), False
    _, kind = confine.template()
    try:
        preflight(run_id, a.model, budget)
        if getattr(a, "preflight_only", False):
            print(f"The preflight answered under a fake home ({build.scratch_base() / run_id / 'preflight'}).")
            picked = []
        folder, opts = runs_folder(run_id), options(a, run_id)
        work = [(sc, p, n) for sc in picked for p in sc["projects"] for n in range(1, a.runs + 1)]
        play_all(work, opts, folder, budget, a.workers, records)
    except KeyboardInterrupt:
        stopped = True
    finally:
        stop_everything(run_id)
        if not a.keep_scratch:
            shutil.rmtree(build.scratch_base() / run_id, ignore_errors=True)
    skills = sorted({sc["skill"] for sc in picked})
    meta = {"run_id": run_id, "started": datetime.now(timezone.utc).isoformat(), "model": a.model,
            "person_model": a.person_model, "grader_model": a.grader_model, "command": kind, "set": a.set,
            "scenarios": sorted(sc["id"] for sc in picked), "interrupted": stopped, "max_cost": a.max_cost,
            "spent": budget.spent, "over_budget": budget.over, "stray_search": procs.available(),
            "digests": {k: table.skill_digest(k) for k in skills}, "coverage": coverage,
            "wall_seconds": round(time.monotonic() - started, 1)}
    table.save(run_id, meta, records)
    return records, meta, stopped
