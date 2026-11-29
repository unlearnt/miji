"""miji loop: the improvement loop's bookkeeping (ADR 0005, Three roles), so a budget is real, every round is on
record, and the optimizer never sees a test case. Python 3 stdlib only; used by organizer.py (`loop ...`),
runner.py (the judge's runs) and verify.py.

Nothing here starts a model. The optimizer edits a copy of the staged skill without its evals/, in
MIJIDIR/local/loop/<unit>/work/ (`loop brief`); `loop round` copies it back and records the round; the judge is
`test --set visible`, whose results the runner adds to the round it judged; the verifier is consulted at most once
per round. The record is staging/<id>/LOOP.json, which goes on the diff page and into the history entry:
  {"format", "unit", "optimizer": "sub-agent" | "same-agent", "evals": <digest of the staged evals/>,
   "visible_runs_at_start", "budgets": [{"rounds", "test_model", "runs", "planned_sessions", "question",
   "approved_in_chat", "at"}], "entries": [{"n" (0 is the baseline), "at", "staged", "aims_at", "started",
   "judged": [{"at", "results_sha256", "counts", "failing"}]}], "verifications": [{"n", "at", "kinds", "fingerprint",
   "staged", "spec_sha256", "reading_sha256"}], "repeated_runs": [{"n", "at", "kinds", "fingerprint", "staged",
   "spec_sha256", "reading_at", "why"}]}
A judge run counts as started when it begins and as judged when it finishes; one never finished is shown, never held
against the unit.
"""
import hashlib, json, os, re, shutil, sys
from pathlib import Path

import organizer as o
import observations as obs
import sessions as s
from cases import EVALS, JOBS_FILE, RESULTS_JSON, SPLIT_FILE, case_problems, read_jobs

LOOP_JSON = "LOOP.json"
FORMAT = 1
FAILING = ("still-failing", "regression")
OPTIMIZERS = ("sub-agent", "same-agent")
OPTIMIZER_PART = re.compile(r"^## For the optimizer\s*$(.*?)(?=^## |\Z)", re.M | re.S)

# ---------- the record ----------

def unit_of(a):
    import apply as ap
    import history as h
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    plan = ap.unit_plan(home, live_dir, Path(os.path.abspath(Path(a.live).expanduser())).parent.parent, a.id)
    if not plan["new"]:
        sys.exit(f"Unit {a.id} puts no skill live, so there is nothing for the loop to improve.")
    return home, live_dir, plan, h.manual(home)

def damaged(path, why):
    sys.exit(f"{path} is not a loop record this miji wrote ({why}); it is written only by `loop`. Put it back from "
             "the page or the person's copy, or abandon the unit.")

def is_list(x, good):
    return isinstance(x, list) and all(good(i) for i in x)

def shape_problem(data):
    """Why a loop record is not in the form loop writes, or None. Every field any command reads is checked here."""
    strs = lambda x: is_list(x, lambda i: isinstance(i, str))
    budget = lambda b: (isinstance(b, dict) and type(b.get("rounds")) is int and type(b.get("runs")) is int
                        and isinstance(b.get("question"), str) and isinstance(b.get("approved_in_chat"), str)
                        and (b.get("test_model") is None or isinstance(b.get("test_model"), str)))
    judged = lambda j: (isinstance(j, dict) and isinstance(j.get("results_sha256"), str)
                        and isinstance(j.get("counts"), dict) and strs(j.get("failing")))
    entry = lambda e: (isinstance(e, dict) and type(e.get("n")) is int and isinstance(e.get("staged"), str)
                       and strs(e.get("aims_at")) and type(e.get("started", 0)) is int and is_list(e.get("judged"), judged))
    consulted = lambda v: (isinstance(v, dict) and type(v.get("n")) is int and isinstance(v.get("kinds"), dict)
                           and isinstance(v.get("fingerprint"), str))
    if not isinstance(data, dict) or data.get("format") != FORMAT or data.get("optimizer") not in OPTIMIZERS:
        return "its format or optimizer is missing"
    if not (isinstance(data.get("evals"), str) and type(data.get("visible_runs_at_start")) is int):
        return "its case digest or run count is missing"
    if not (is_list(data.get("budgets"), budget) and data["budgets"]):
        return "a budget is not in the form loop writes"
    if not (is_list(data.get("entries"), entry) and data["entries"]):
        return "a round is not in the form loop writes"
    if not is_list(data.get("verifications"), consulted):
        return "a consultation of the verifier is not in the form loop writes"
    again = lambda r: isinstance(r, dict) and type(r.get("n")) is int and isinstance(r.get("kinds"), dict) \
        and isinstance(r.get("at"), str)
    if not is_list(data.get("repeated_runs", []), again):
        return "a run of the verifier made again is not in the form loop writes"
    return None

def read_loop(stage, required=True):
    path = stage / LOOP_JSON
    if not path.is_file():
        if required:
            sys.exit(f"No loop was started for this unit: agree the budget with the person, then `organizer.py loop "
                     f"start --id {stage.name}`.")
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        damaged(path, e)
    problem = shape_problem(data)
    if problem:
        damaged(path, problem)
    return data

def save(stage, data):
    (stage / LOOP_JSON).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")

def rounds_used(data):
    return len(data["entries"]) - 1

def left(data):
    return max(data["budgets"][-1]["rounds"] - rounds_used(data), 0)

def evals_digest(skill):
    h = hashlib.sha256()
    folder = skill / EVALS
    for p in (o.files_of(folder) if folder.is_dir() else []):
        h.update(p.relative_to(folder).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    return h.hexdigest()[:16]

def summary_of(results_sha, table):
    return {"at": o.now_stamp(), "results_sha256": results_sha, "counts": table["counts"],
            "failing": [r["id"] for r in table["cases"] if r["status"] in FAILING]}

# ---------- the judge (called by runner.py) ----------

def agreed_model(budget):
    return budget["test_model"] or "tool default"

def check_judge(plan, a, model):
    """Before a run on a unit in the loop: only the judge's visible run, on the version the last round recorded,
    with the agreed model and runs. The full run is the verifier's."""
    if getattr(a, "from_verify", False):
        return
    data = read_loop(plan["stage"])
    if a.set != "visible":
        sys.exit("This unit is in the improvement loop: the judge runs `test --set visible`, and the full run, held-out "
                 f"cases included, is made once by `organizer.py verify --id {plan['id']}`.")
    if o.skill_digest(plan["new"]) != data["entries"][-1]["staged"]:
        sys.exit(f"The staged skill changed since the last round was recorded: record the change with `organizer.py "
                 f"loop round --id {plan['id']}` (it copies the work folder back), then run the judge.")
    budget = data["budgets"][-1]
    if (model or "tool default") != agreed_model(budget) or a.runs != budget["runs"]:
        sys.exit(f"The agreed budget is {budget['runs']} run(s) per case on {agreed_model(budget)}: run the judge "
                 "with those (--model, --runs), or agree another budget with the person.")

def started(plan):
    """The runner marks a judge run as started when it begins; one never finished is shown and never blocks."""
    data = read_loop(plan["stage"])
    data["entries"][-1]["started"] = data["entries"][-1].get("started", 0) + 1
    save(plan["stage"], data)

def judged(plan, results_sha, table):
    """The runner adds each finished visible run to the round it judged."""
    data = read_loop(plan["stage"])
    data["entries"][-1]["judged"].append(summary_of(results_sha, table))
    save(plan["stage"], data)

def visible_runs_now(stage):
    """The finished visible runs so far, as the results and their counter say."""
    found = []
    for f, key in ((stage / "visible_runs.json", None), (stage / RESULTS_JSON, "visible_runs")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            found.append(int(data.get(key, 0) if key else data))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return max(found, default=0)

# ---------- start ----------

def cmd_start(a):
    _, _, plan, _ = unit_of(a)
    if a.rounds < 1 or a.runs < 1 or (a.planned_sessions is not None and a.planned_sessions < 1):
        sys.exit("--rounds, --runs and --planned-sessions are 1 or more.")
    if not a.approved_in_chat.strip() or not a.question.strip():
        sys.exit("Give the question you asked (--question) and the person's words agreeing the budget "
                 "(--approved-in-chat); the budget is theirs to set.")
    s.check_model(a.model)
    budget = {"rounds": a.rounds, "test_model": a.model, "runs": a.runs, "planned_sessions": a.planned_sessions,
              "question": a.question.strip(), "approved_in_chat": a.approved_in_chat.strip(), "at": o.now_stamp()}
    data = read_loop(plan["stage"], required=False)
    if data:
        if rounds_used(data) >= a.rounds:
            sys.exit(f"{rounds_used(data)} round(s) are already used; a new budget agreed with the person gives more "
                     "rounds than that.")
        if (a.model, a.runs) != (data["budgets"][-1]["test_model"], data["budgets"][-1]["runs"]):
            sys.exit("A new budget keeps the test model and runs per case the rounds so far were judged with.")
        data["budgets"].append(budget)
    else:  # the baseline is the judge's first run, made after the budget is agreed
        data = {"format": FORMAT, "unit": plan["id"], "optimizer": a.optimizer, "evals": evals_digest(plan["new"]),
                "visible_runs_at_start": visible_runs_now(plan["stage"]), "budgets": [budget], "verifications": [],
                "entries": [{"n": 0, "at": o.now_stamp(), "staged": o.skill_digest(plan["new"]), "aims_at": [],
                             "started": 0, "judged": []}]}
    save(plan["stage"], data)
    return status(plan, data)

# ---------- the optimizer's brief and the round ----------

def work_folder(home, plan):
    return o.local_dir(home, "loop", plan["id"], "work") / plan["new"].name

def without_evals(skill):
    return {p.relative_to(skill).as_posix(): p.read_bytes() for p in o.files_of(skill)
            if p.relative_to(skill).parts[0] != EVALS}

def run_record(plan, results_sha):
    path = Path(plan["stage"]).parent.parent / "local" / "runs" / plan["id"] / f"record-{results_sha[:16]}.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None

def optimizer_part(stage):
    spec = stage / "SPEC.md"
    found = OPTIMIZER_PART.search(spec.read_text(encoding="utf-8", errors="replace")) if spec.is_file() else None
    if not found or not found.group(1).strip():
        sys.exit(f"{spec} has no \"## For the optimizer\" part: what is wrong and what \"fixed\" means, about the "
                 "instruction and the visible cases only. Write it (then \"## For the person\" for the rest) and have "
                 "the spec review approved again.")
    return found.group(1).strip()

def judged_last(data, plan):
    last = data["entries"][-1]
    if not last["judged"]:
        what = "The baseline has" if last["n"] == 0 else f"Round {last['n']} has"
        sys.exit(f"{what} not been judged: run `organizer.py test --id {plan['id']} --set visible`.")
    return last["judged"][-1]

def brief_text(plan, data, work, last):
    record = run_record(plan, last["results_sha256"]) or {"visible_failures": {}}
    kinds = data["verifications"][-1]["kinds"] if data["verifications"] else {}
    lines = [f"# Round {rounds_used(data) + 1} of {data['budgets'][-1]['rounds']}", "",
             f"Change only the skill in {work}. Read nothing outside this folder (no other copy of the skill, no "
             "test cases, no results). State principles rather than special cases, keep the standard shape, and add "
             "no word without a reason. Reply only \"done\" when you have finished.", "",
             "## What is wrong and what fixed means", "", optimizer_part(plan["stage"]), "",
             "## Visible cases that failed last time"]
    for cid in last["failing"]:
        found = record["visible_failures"].get(cid, {"request": "(not recorded)", "failed": []})
        lines += ["", f"### {cid}", f"Request: {found['request']}"]
        lines += [f"- {f['item']}: {f['text']} Why it failed: {f['reason']}" for f in found["failed"]]
    if not last["failing"]:
        lines += ["", "None: every visible case passed."]
    if kinds:
        lines += ["", "## The verifier's last answer", "",
                  "It did not pass the change, for these kinds of reason (no more detail is given): "
                  + ", ".join(f"{k} {n}" for k, n in kinds.items()) + "."]
    return "\n".join(lines) + "\n"

def cmd_brief(a):
    home, _, plan, _ = unit_of(a)
    data = read_loop(plan["stage"])
    last = judged_last(data, plan)
    if not left(data):
        sys.exit("The budget is spent: stop and show the person where it got to, or agree more rounds (loop start).")
    if data["entries"][-1]["n"] == 0 and not last["failing"]:
        sys.exit("No visible case fails in the baseline, so a round would have nothing to aim at. Write a case that "
                 "fails now for each observation (with \"observation\": <its id>, which keeps it visible), add it with "
                 f"`organizer.py loop case add --id {plan['id']} --file CASE.json`, and run the baseline again. A merge "
                 "with nothing to fix, only skills to fold together, skips the rounds: run `organizer.py verify`.")
    work = work_folder(home, plan)
    if work.is_symlink() or (work.is_dir() and without_evals(work) != without_evals(plan["new"])):
        sys.exit(f"{work} holds changes not yet recorded: run `organizer.py loop round --id {plan['id']}` first, or "
                 "remove the folder to throw them away.")
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(plan["new"], work, ignore=lambda d, names: [EVALS] if Path(d) == plan["new"] else [])
    return {"work": str(work), "round": rounds_used(data) + 1, "brief": brief_text(plan, data, work, last)}

def work_problem(work, name):
    """Why the work folder cannot become the staged skill, or None. Checked before anything is copied."""
    if work.is_symlink() or not work.is_dir():
        return f"{work} is a link or not a folder; start the round with `loop brief`"
    links = o.symlinks_in(work)
    if links:
        return f"{work} holds a link ({', '.join(links)}); replace it with a real file"
    skipped = sorted({part for p in work.rglob("*") for part in p.relative_to(work).parts if part in o.SKIP})
    if skipped:
        return f"{work} holds {', '.join(skipped)}, which a skill never carries; remove it"
    cases = [c.name for c in work.iterdir() if o.name_key(c.name) == o.name_key(EVALS)]
    if cases:
        return (f"{work} holds {cases[0]}/, a folder of test cases (evals/): those are never the optimizer's to write "
                "(they are added with `loop case add`)")
    md = work / "SKILL.md"
    if not md.is_file():
        return f"{work} has no SKILL.md"
    if o.frontmatter(md.read_text(encoding="utf-8", errors="replace")).get("name") != name:
        return f"the frontmatter name in {md} must stay {name}"
    return None

def copy_back(work, skill, last):
    """The work folder over the staged skill, all at once: a new copy beside it with the staged evals/, then swapped
    in, so a failure part way leaves the staged skill as it was. Refused, with nothing swapped, when the copy is the
    version the last round recorded (`last`): then the round changed nothing, whatever else was edited by hand."""
    fresh, old = skill.with_name(f".{skill.name}.round"), skill.with_name(f".{skill.name}.before")
    for leftover in (fresh, old):
        shutil.rmtree(leftover, ignore_errors=True)
    shutil.copytree(work, fresh)
    if (skill / EVALS).is_dir():
        shutil.copytree(skill / EVALS, fresh / EVALS)
    if o.skill_digest(fresh) == last:
        shutil.rmtree(fresh)
        sys.exit(f"The work folder holds the version the last round recorded, so there is no round to record. The "
                 f"staged skill differs from it only by a change made outside the work folder: put that change in "
                 f"{work} (or undo it in staging) and run `loop round` again.")
    os.replace(skill, old)
    os.replace(fresh, skill)
    shutil.rmtree(old)

def check_aims(home, plan, ids):
    found, skills = obs.read_all(home), obs.names_now(home, {plan["new"].name, *(d.name for d in plan["removes"]),
                                                             *(p.name for p in plan["inbox"])})
    for i in ids:
        if i not in found or found[i]["skill"] not in skills:
            sys.exit(f"{i}: not an observation about {plan['new'].name} recorded on this machine (see "
                     "`observations`).")

def cmd_round(a):
    home, _, plan, _ = unit_of(a)
    data = read_loop(plan["stage"])
    if not left(data):
        sys.exit(f"The budget is spent: {rounds_used(data)} of {data['budgets'][-1]['rounds']} round(s) used. Stop "
                 "and show the person where it got to, or agree more rounds with them (`loop start` again).")
    judged_last(data, plan)
    work = work_folder(home, plan)
    problem = work_problem(work, plan["new"].name)
    if problem:
        sys.exit(f"The round is not recorded: {problem}.")
    if evals_digest(plan["new"]) != data["evals"]:
        sys.exit(f"The staged skill's {EVALS}/ changed outside `loop case add`. Cases are added only that way and are "
                 "never removed or edited in the loop: put them back.")
    if without_evals(work) == without_evals(plan["new"]):
        sys.exit("Nothing changed since the last round, so there is no round to record.")
    aims = list(dict.fromkeys(a.aims_at or []))
    check_aims(home, plan, aims)
    copy_back(work, plan["new"], data["entries"][-1]["staged"])
    data["entries"].append({"n": len(data["entries"]), "at": o.now_stamp(), "staged": o.skill_digest(plan["new"]),
                            "aims_at": aims, "started": 0, "judged": []})
    save(plan["stage"], data)
    return status(plan, data)

# ---------- adding a case ----------

def cmd_case_add(a):
    home, _, plan, _ = unit_of(a)
    try:
        case = json.loads(Path(a.file).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{a.file} is not readable JSON ({e}).")
    problems = []
    jobs = {j["name"] for j in read_jobs(plan["new"] / EVALS, problems)}
    problems += case_problems(Path(a.file).name, case, jobs)
    if problems:
        sys.exit("The case has problems: " + "; ".join(problems))
    if case.get("observation"):
        check_aims(home, plan, [case["observation"]])
    target = plan["new"] / EVALS / f"{case['id']}.json"
    if target.exists() or any(p.stem == case["id"] for p in (plan["new"] / EVALS).glob("*.json")):
        sys.exit(f"A case {case['id']} exists; cases are never replaced in the loop. Give the new case its own id.")
    target.write_text(json.dumps(case, indent=1) + "\n", encoding="utf-8")
    split = plan["new"] / EVALS / SPLIT_FILE
    if split.is_file() and not case.get("observation"):  # a plain case added here is visible; nothing else moves
        recorded = json.loads(split.read_text(encoding="utf-8"))
        split.write_text(json.dumps({**recorded, "visible": [*recorded["visible"], case["id"]]}, indent=1) + "\n",
                         encoding="utf-8")
    data = read_loop(plan["stage"], required=False)
    if data:  # the round in progress now holds the new case: judge it again before the next round
        data["entries"][-1]["staged"] = o.skill_digest(plan["new"])
        save(plan["stage"], {**data, "evals": evals_digest(plan["new"])})
    return {"case": case["id"], "added": True}

# ---------- the verifier's consultations ----------

def ready_for_verify(plan, model, runs):
    """In the loop, the verifier sees the version the last round recorded and judged, on the agreed model and runs."""
    data = read_loop(plan["stage"], required=False)
    if data is None:
        return
    last, budget = data["entries"][-1], data["budgets"][-1]
    judged_last(data, plan)
    if o.skill_digest(plan["new"]) != last["staged"]:
        sys.exit("The staged skill changed since the last round was recorded: record it with `loop round` first.")
    if (model and model != agreed_model(budget)) or (runs and runs != budget["runs"]):
        sys.exit(f"The agreed budget is {budget['runs']} run(s) per case on {agreed_model(budget)}; verify with those.")

def answered_already(plan, current=True):
    data = read_loop(plan["stage"])
    sys.exit(f"The verifier already answered for round {data['entries'][-1]['n']}, and nothing it is bound to has "
             "changed since (its record is current: show VERIFY.md on the diff page). For a new answer: "
             + ("Do another round first." if left(data) else
                "The budget is spent: stop and show the person where it got to, or agree more rounds (loop start)."))

def note_verification(plan, run):
    """A consultation of the verifier (verify_runs.run_of), on record; its count, or None with no loop."""
    data = read_loop(plan["stage"], required=False)
    if data:
        data["verifications"].append(run)
        save(plan["stage"], data)
    return len(data["verifications"]) if data else None

def note_repeat(plan, run):
    """The verifier run again (a kept reading reused), on record where removing VERIFY.json cannot reset it; False
    with no loop."""
    data = read_loop(plan["stage"], required=False)
    if data:
        save(plan["stage"], {**data, "repeated_runs": [*data.get("repeated_runs", []), run]})
    return bool(data)

def summary(stage):
    """What VERIFY.md and the history entry's approval show of the loop, or None when no loop worked on the unit."""
    data = read_loop(stage, required=False)
    if data is None:
        return None
    budget, found = data["budgets"][-1], data["verifications"]
    finished = sum(len(e["judged"]) for e in data["entries"])
    earlier = [{"at": v.get("at"), "verdict": "fail" if v["kinds"] else "pass", "kinds": v["kinds"]}
               for v in found[:-1] if v["n"] == found[-1]["n"]] if found else []
    return {"rounds_agreed": budget["rounds"], "rounds_used": rounds_used(data), "question": budget["question"],
            "approved_in_chat": budget["approved_in_chat"], "test_model": agreed_model(budget), "runs": budget["runs"],
            "optimizer": data["optimizer"], "budgets_agreed": len(data["budgets"]),
            "visible_runs": data["visible_runs_at_start"] + finished,
            "unfinished_runs": sum(max(e.get("started", 0) - len(e["judged"]), 0) for e in data["entries"]),
            "verifications": len(found), "earlier_answers": earlier}

def status(plan, data):
    return {"unit": plan["id"], "budget": data["budgets"][-1], "budgets_agreed": len(data["budgets"]),
            "optimizer": data["optimizer"], "rounds_used": rounds_used(data), "rounds_left": left(data),
            "baseline": data["entries"][0], "rounds": data["entries"][1:],
            "verify": {"consultations": len(data["verifications"]),
                       "last": (data["verifications"][-1]["kinds"] or "pass") if data["verifications"] else None}}

def cmd_status(a):
    _, _, plan, _ = unit_of(a)
    return status(plan, read_loop(plan["stage"]))

def run(fn):
    def wrapped(a):
        json.dump(fn(a), sys.stdout, indent=1)
        print()
    return wrapped

def add_loop_parser(sub):
    p = sub.add_parser("loop", help="the improvement loop's budget, rounds and cases")
    inner = p.add_subparsers(dest="loop_cmd", required=True)
    commands = (("start", cmd_start, "record the budget the person agreed, and the baseline"),
                ("brief", cmd_brief, "copy the staged skill without evals/ to the work folder; print the brief"),
                ("round", cmd_round, "copy the work folder back and record the round"),
                ("status", cmd_status, "the budget, the rounds and the verifier's consultations"),
                ("case", cmd_case_add, "add a case: `loop case add --file CASE.json`"))
    for name, fn, text in commands:
        q = inner.add_parser(name, help=text)
        if name == "case":
            q.add_argument("action", choices=("add",))
            q.add_argument("--file", required=True, help="the case, as JSON")
        q.add_argument("--home", required=True)
        q.add_argument("--live", required=True)
        q.add_argument("--id", required=True)
        q.set_defaults(fn=run(fn))
        if name == "start":
            q.add_argument("--rounds", type=int, required=True)
            q.add_argument("--model", help="the agreed test model (default: the tool's own default)")
            q.add_argument("--runs", type=int, default=1, help="the agreed runs per case")
            q.add_argument("--planned-sessions", type=int, help="the number of sessions `test --plan` gave")
            q.add_argument("--optimizer", choices=OPTIMIZERS, default="sub-agent",
                           help="who changes the skill: a fresh sub-agent, or the same agent (a tool without them)")
            q.add_argument("--question", required=True, help="the question you asked")
            q.add_argument("--approved-in-chat", required=True, metavar="QUOTE", help="the person's words")
        if name == "round":
            q.add_argument("--aims-at", nargs="+", metavar="ID", help="the observation ids this round aims at")
