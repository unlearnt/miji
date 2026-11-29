"""miji flow: the one way a project's work gets done, as stages with the skill that does each (ADR 0007).
Python 3 stdlib only; imported by organizer.py, which provides the `flow` command, and by apply.py and scan.py.

MIJIDIR/flow.json is committed: {"format": 1, "confirmed": {"question", "answer"} of the last change to the stages,
"stages": [{"id", "name", "does", "confirmed": the question and answer that last changed it}], "places": {skill: stage
id | "support"}, "keep_two": {stage id: {"reason": <the person's reason>, "skills": [the skills it covers]}}}. A
stage with two skills and no reason covering exactly those skills is a duplicate to resolve; a stage with none is
a gap. Every field is checked on read, since anyone may have edited the file.
"""
import json, os, sys, tempfile
from pathlib import Path

import organizer as o

FLOW_FILE = "flow.json"
FORMAT = 1
SUPPORT = "support"  # a skill used from several stages, not a stage of its own
KEYS = {"format", "confirmed", "stages", "places", "keep_two"}
STAGE_KEYS = {"id", "name", "does"}
PLACED_KINDS = ("adoption", "merge", "improvement", "restore")  # units whose resulting skill must be on the flow

# ---------- the record ----------

def one_line(text):
    return isinstance(text, str) and bool(text.strip()) and "\n" not in text

def stage_id_ok(sid):
    return isinstance(sid, str) and o.valid_skill_name(sid) and sid != SUPPORT

def flow_problem(data):
    """Why this is not a flow record, or None."""
    import results as res
    if not isinstance(data, dict) or set(data) - KEYS or data.get("format") != FORMAT:
        return f"it holds {{\"format\": {FORMAT}}} and only {', '.join(sorted(KEYS - {'format'}))}"
    stages = data.get("stages")
    if not isinstance(stages, list) or not all(isinstance(s, dict) and set(s) - {"confirmed"} == STAGE_KEYS
                                               and answer_ok(s.get("confirmed")) for s in stages):
        return "\"stages\" is a list of {\"id\", \"name\", \"does\", \"confirmed\": {\"question\", \"answer\"}}"
    bad = next((s for s in stages if not (stage_id_ok(s["id"]) and one_line(s["name"]) and one_line(s["does"]))), None)
    if bad:
        return (f"stage {bad['id']!r} needs an id (lowercase words joined by hyphens, not '{SUPPORT}'), a name, and "
                "one line on what happens there")
    ids = [s["id"] for s in stages]
    if len(set(ids)) != len(ids):
        return "a stage id is listed twice"
    places = data.get("places", {})
    if not isinstance(places, dict) or not all(o.valid_skill_name(k) and v in (*ids, SUPPORT) for k, v in places.items()):
        return f"\"places\" maps each skill's name to a stage id or \"{SUPPORT}\""
    keep = data.get("keep_two", {})
    if not isinstance(keep, dict) or not all(k in ids and kept_ok(v) for k, v in keep.items()):
        return ("\"keep_two\" maps a stage id to {\"reason\": the person's reason in a sentence, \"skills\": the two "
                "or more skills it covers}")
    return None if answer_ok(data.get("confirmed")) else "\"confirmed\" is {\"question\", \"answer\"}"

def answer_ok(v):
    """None (nothing confirmed yet), or the question asked and the person's answer, each said in words."""
    return v is None or (isinstance(v, dict) and set(v) == {"question", "answer"}
                         and all(one_line(v[k]) for k in ("question", "answer")))

def kept_ok(v):
    import results as res
    names = v.get("skills") if isinstance(v, dict) else None
    return (set(v) == {"reason", "skills"} and res.real_reason(v["reason"]) and isinstance(names, list)
            and len(names) >= 2 and len(set(names)) == len(names)
            and all(isinstance(n, str) and o.valid_skill_name(n) for n in names))

def read_flow(home):
    """The flow record, or None when the project has none yet."""
    path = home / FLOW_FILE
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{path} is not valid JSON ({e}). It is committed: put back the last good version from git.")
    problem = flow_problem(data)
    if problem:
        sys.exit(f"{path}: {problem}. It is committed: put back the last good version from git, or fix it by hand.")
    return {"places": {}, "keep_two": {}, **data}

def write_flow(home, data):
    problem = flow_problem(data)
    if problem:  # never write what would be refused on read
        sys.exit(f"miji would write a broken {FLOW_FILE} ({problem}); nothing was changed.")
    fd, tmp = tempfile.mkstemp(prefix=".flow-", suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, home / FLOW_FILE)

def empty_flow():
    return {"format": FORMAT, "confirmed": None, "stages": [], "places": {}, "keep_two": {}}

# ---------- the skills it is about ----------

def skill_names(root):
    return {d.name for d in root.iterdir() if (d / "SKILL.md").is_file()} if root.is_dir() else set()

def present_skills(home, live):
    """Every skill of the project the flow can hold: live ones (miji's own excepted) and inbox items."""
    return (skill_names(live) - o.OWN_SKILLS) | skill_names(home / "inbox")

def staged_skills(home):
    """Skills staged in an unfinished unit, which may be placed before they go live (a merge's new name)."""
    root = home / "staging"
    return set().union(*(skill_names(d) for d in root.iterdir() if d.is_dir())) if root.is_dir() else set()

def show_data(home, live, flow):
    present = present_skills(home, live)
    places = {k: v for k, v in flow["places"].items() if k in present}
    stages = [{**s, "skills": sorted(k for k, v in places.items() if v == s["id"]),
               "keep_two": flow["keep_two"].get(s["id"])} for s in flow["stages"]]
    covered = lambda s: s["keep_two"] and set(s["skills"]) <= set(s["keep_two"]["skills"])
    return {"exists": True, "confirmed": flow.get("confirmed"), "stages": stages,
            "support": sorted(k for k, v in places.items() if v == SUPPORT),
            "duplicates": [{"stage": s["id"], "skills": s["skills"]} for s in stages
                           if len(s["skills"]) > 1 and not covered(s)],
            "gaps": [s["id"] for s in stages if not s["skills"]],
            "unplaced": sorted(present - set(places)),
            "staged": {k: v for k, v in flow["places"].items() if k not in present and k in staged_skills(home)},
            "gone": sorted(k for k in flow["places"] if k not in present and k not in staged_skills(home))}

def scan_facts(home, live):
    """(counts.flow, {skill: stage}) for the scan: None and {} when the project has no flow."""
    flow = read_flow(home)
    if flow is None:
        return None, {}
    data = show_data(home, live, flow)
    counts = {k: len(data[k]) for k in ("unplaced", "duplicates", "gaps")}
    return counts, dict(flow["places"])

def catalog_flow(home, live):
    flow = read_flow(home)
    return show_data(home, live, flow) if flow else None

# ---------- the gates in apply ----------

def sources_of(plan):
    return [d.name for d in plan["removes"]] + [p.name for p in plan["inbox"]]

def result_stage(flow, plan):
    """Where the unit's skill sits: its own place, or, for an adoption, the place of the skill it renames."""
    new = plan["new"].name
    if new in flow["places"]:
        return flow["places"][new]
    sources = sources_of(plan)
    return flow["places"].get(sources[0]) if plan["kind"] == "adoption" and len(sources) == 1 else None

def unit_keeps_two(flow, plan, stage):
    """UNIT.json's "keeps_two": {stage id: the person's reason}, shown on the unit's page."""
    import results as res
    keeps = plan.get("keeps_two")
    if keeps is None:
        return None
    if not isinstance(keeps, dict) or not all(res.real_reason(r) for r in keeps.values()):
        sys.exit(f'{plan["unit"]}: "keeps_two" is {{"<stage id>": "<the person\'s reason, in a sentence>"}}.')
    if stage == SUPPORT:
        sys.exit(f'{plan["unit"]}: {plan["new"].name} is placed on {SUPPORT}, which is never a duplicate: remove '
                 '"keeps_two" from UNIT.json and build the page again.')
    if set(keeps) != {stage}:
        sys.exit(f'{plan["unit"]}: "keeps_two" names {", ".join(sorted(keeps))}, but {plan["new"].name} goes on '
                 f"the stage {stage}.")
    return keeps[stage]

def covers(flow, stage, skills, renamed=None):
    """True when the reason recorded for the stage covers exactly these skills, its names read through the
    renames of the units being applied (old name -> new name)."""
    kept = flow["keep_two"].get(stage)
    return bool(kept) and {(renamed or {}).get(n, n) for n in kept["skills"]} == set(skills)

def duplicate_refusal(new, others, stage, placing=False):
    """Why a second skill may not join a stage, and how the person keeps both: when placing a skill, the reason
    recorded first with `keep-two --skill`; for a unit, that or "keeps_two" on the unit's page."""
    record = (f"`flow keep-two --stage {stage} --skill {new} --reason \"<their reason>\"`, then place it again"
              if placing else
              f"`flow keep-two --stage {stage} --reason \"<their reason>\"`, or \"keeps_two\": "
              f"{{\"{stage}\": \"<their reason>\"}} in UNIT.json, shown on the unit's page")
    return (f"{new} would join {', '.join(others)} on the stage {stage}: two skills doing one stage of the flow is a "
            "duplicate to resolve. Name which is the base, ask the person, fold in what only the newcomer does (a "
            "merge) and archive the rest. Keeping both is possible only as the person's explicit choice, recorded "
            "for exactly these skills (a reason recorded for other skills on that stage does not cover a new one): "
            f"{record}.")

def check_unit(home, plan, manual, earlier=()):
    """Once a flow exists, the skill an adoption, merge, improvement or restore puts live is placed on it first,
    and no stage is left with two skills of the manual unless the person's reason covers exactly those skills.
    `earlier` holds (skill, stage, its sources) for units of the same batch applied before this one. Returns the
    stage, or None."""
    flow = read_flow(home)
    if flow is None or plan["kind"] not in PLACED_KINDS or not plan["new"]:
        return None
    new = plan["new"].name
    stage = result_stage(flow, plan)
    if stage is None:
        sys.exit(f"{new} is not on the flow: place it first, before anything else is decided about it "
                 f"(`organizer.py flow place --skill {new} --stage <stage id>|{SUPPORT}`).")
    keeps = unit_keeps_two(flow, plan, stage)
    if stage == SUPPORT:
        return stage
    gone = {*sources_of(plan), new}
    others = sorted({n for n in manual if n not in gone and flow["places"].get(n) == stage} |
                    {n for n, s, _ in earlier if s == stage})
    renamed = {src: n for n, _, sources in [*earlier, (new, stage, sources_of(plan))] for src in sources}
    if others and not (keeps or covers(flow, stage, [*others, new], renamed)):
        sys.exit(duplicate_refusal(new, others, stage))
    return stage

def kept_after(flow, plan, places, stage, manual):
    """keep_two once the unit is applied: each reason's skills read through the rename, the ones taken out
    dropped, a reason covering fewer than two skills gone; and the unit's own keeps_two, when it did make a
    second skill on its stage, recorded for exactly the skills there."""
    new = plan["new"].name if plan["new"] else None
    renamed = {s: new for s in sources_of(plan)} if new else {}
    gone = set(sources_of(plan)) - {new}
    keep = {}
    for sid, kept in flow["keep_two"].items():
        names = sorted({renamed.get(n, n) for n in kept["skills"] if n in renamed or n not in gone})
        if len(names) >= 2:
            keep[sid] = {**kept, "skills": names}
    reason = (plan.get("keeps_two") or {}).get(stage)
    on_stage = sorted(n for n, v in places.items() if v == stage and n in manual)
    if reason and stage != SUPPORT and len(on_stage) >= 2:
        keep[stage] = {"reason": " ".join(reason.split()), "skills": on_stage}
    return keep

def after_apply(home, plan, stage):
    """The skills a unit took out drop off the map, and its skill takes the place it was given (a renamed skill
    keeps its place). Runs once the entry is complete, so it never stops the command: a problem is a warning."""
    import history as h
    try:
        flow = read_flow(home)
        if flow is None:
            return
        gone = set(sources_of(plan)) - ({plan["new"].name} if plan["new"] else set())
        places = {k: v for k, v in flow["places"].items() if k not in gone}
        if plan["new"] and stage:
            places[plan["new"].name] = stage
        keep = kept_after(flow, plan, places, stage, h.manual(home))
        write_flow(home, {**flow, "places": places, "keep_two": keep})
    except SystemExit as e:
        print(f"The unit is applied and its entry complete, but {FLOW_FILE} was not brought up to date: {e.code} "
              "Fix it with the `flow` commands.", file=sys.stderr)

def forget(home, names):
    """Skills gone from the project drop off the map and out of every reason, like a unit's removals (used when
    `observe` records a removal). Never stops the command."""
    try:
        flow = read_flow(home)
        if flow is None or not set(names) & set(flow["places"]):
            return
        keep = {sid: {**k, "skills": [n for n in k["skills"] if n not in names]} for sid, k in flow["keep_two"].items()}
        write_flow(home, {**flow, "places": {k: v for k, v in flow["places"].items() if k not in names},
                          "keep_two": {sid: k for sid, k in keep.items() if len(k["skills"]) >= 2}})
    except SystemExit as e:
        print(f"{FLOW_FILE} was not brought up to date: {e.code}", file=sys.stderr)

# ---------- commands ----------

def print_json(data):
    json.dump(data, sys.stdout, indent=1, ensure_ascii=False)
    print()

def home_live(a):
    return Path(a.home).expanduser(), Path(os.path.abspath(Path(a.live).expanduser()))

def answered(question, answer, what):
    """{"question", "answer"}: the yes-or-no question put to the person and their answer, which may be a plain
    yes. Both are needed, so the record says what the yes was to."""
    if not (question or "").strip() or "\n" in question.strip():
        sys.exit(f"{what} is the person's answer to a question: pass the question you asked, in one line, with "
                 "--question.")
    if not (answer or "").strip():
        sys.exit(f"{what}: pass the person's answer with --approved-in-chat, as they said it.")
    return {"question": " ".join(question.split()), "answer": " ".join(answer.split())}

def confirmed(a):
    return answered(a.question, a.approved_in_chat, "A change to the stages")

def existing(home, live, places):
    """The places of skills that are still in the project (live, in the inbox, or staged)."""
    there = present_skills(home, live) | staged_skills(home)
    return {k: v for k, v in places.items() if k in there}

def stage_index(flow, sid, what="--id"):
    ids = [s["id"] for s in flow["stages"]]
    if sid not in ids:
        sys.exit(f"{what}: there is no stage {sid!r} (the stages are: {', '.join(ids) or 'none yet'}).")
    return ids.index(sid)

def checked_stage(a):
    if not stage_id_ok(a.id):
        sys.exit(f"--id {a.id!r}: a stage id is lowercase words joined by hyphens, and '{SUPPORT}' is kept for "
                 "skills that are not a stage of the flow.")
    for flag, text in (("--name", a.name), ("--does", a.does)):
        if text is not None and not one_line(text):
            sys.exit(f"{flag} is one line.")
    return a.id

def placed_at(stages, a):
    """Where a stage goes: first, after another, or (by default) last."""
    if a.first:
        return 0
    if a.after is None:
        return len(stages)
    if a.after == a.id:
        sys.exit("A stage cannot go after itself.")
    ids = [s["id"] for s in stages]
    if a.after not in ids:
        sys.exit(f"--after: there is no stage {a.after!r} (the stages are: {', '.join(ids) or 'none yet'}).")
    return ids.index(a.after) + 1

def renamed_stage(stage, a, quote):
    checked_stage(a)
    changes = {k: v.strip() for k, v in (("name", a.name), ("does", a.does)) if v}
    if all(stage[k] == v for k, v in changes.items()):
        sys.exit(f"The stage {a.id} already has that name and description; nothing was changed.")
    return {**stage, **changes, "confirmed": quote}

def cmd_stage(a):
    home, live = home_live(a)
    quote = confirmed(a)
    flow = read_flow(home) or empty_flow()
    stages, places = list(flow["stages"]), existing(home, live, flow["places"])
    if a.stage_cmd == "add":
        checked_stage(a)
        if a.id in [s["id"] for s in stages]:
            sys.exit(f"A stage {a.id} exists already; rename it instead.")
        if not (a.name and a.does):
            sys.exit("A new stage needs --name and --does (one line on what happens there).")
        stages.insert(placed_at(stages, a), {"id": a.id, "name": a.name.strip(), "does": a.does.strip(),
                                             "confirmed": quote})
    else:
        i = stage_index(flow, a.id)
        if a.stage_cmd == "rename":
            stages[i] = renamed_stage(stages[i], a, quote)
        elif a.stage_cmd == "remove":
            on_it = sorted(k for k, v in places.items() if v == a.id)
            if on_it:
                sys.exit(f"{', '.join(on_it)} {'is' if len(on_it) == 1 else 'are'} on the stage {a.id}; place "
                         f"{'it' if len(on_it) == 1 else 'them'} elsewhere first.")
            stages.pop(i)
        else:
            moved = stages.pop(i)
            stages.insert(placed_at(stages, a), {**moved, "confirmed": quote})
    keep = {k: v for k, v in flow["keep_two"].items() if k in [s["id"] for s in stages]}
    write_flow(home, {**flow, "stages": stages, "places": places, "keep_two": keep, "confirmed": quote})
    print_json(show_data(home, live, read_flow(home)))

def cmd_place(a):
    home, live = home_live(a)
    flow = read_flow(home)
    if flow is None:
        sys.exit("This project has no flow yet: propose its stages to the person and add them with `flow stage add`.")
    skill = o.plain_name(a.skill, "--skill")
    if skill in o.OWN_SKILLS:
        sys.exit(f"{skill} is one of miji's own tools, not part of the manual or its flow.")
    if skill not in present_skills(home, live) | staged_skills(home):
        sys.exit(f"{skill} is not a skill in this project (live, in the inbox, or staged).")
    if a.stage != SUPPORT:
        stage_index(flow, a.stage, "--stage")
        check_place(home, live, flow, skill, a.stage)
    write_flow(home, {**flow, "places": {**flow["places"], skill: a.stage}})
    print_json(show_data(home, live, read_flow(home)))

def check_place(home, live, flow, skill, stage):
    """A skill of the manual is put beside another of the manual on a stage only with the person's reason
    covering exactly those skills, as in apply."""
    import history as h
    manual = h.manual(home)
    if skill not in manual:
        return
    others = sorted(n for n, v in existing(home, live, flow["places"]).items()
                    if v == stage and n in manual and n != skill)
    if others and not covers(flow, stage, [*others, skill]):
        sys.exit(duplicate_refusal(skill, others, stage, placing=True))

def cmd_keep_two(a):
    import results as res
    home, live = home_live(a)
    flow = read_flow(home)
    if flow is None:
        sys.exit("This project has no flow yet.")
    stage_index(flow, a.stage, "--stage")
    if not res.real_reason(a.reason):
        sys.exit("--reason is the person's reason for keeping two skills on this stage, in their words: a "
                 "sentence (three different words, or six letters in a script written without spaces).")
    joining = [o.plain_name(n, "--skill") for n in a.skill or []]
    unknown = sorted(set(joining) - present_skills(home, live) - staged_skills(home))
    if unknown:
        sys.exit(f"{', '.join(unknown)} is not a skill in this project (live, in the inbox, or staged).")
    skills = sorted({*(n for n, v in existing(home, live, flow["places"]).items() if v == a.stage), *joining})
    if len(skills) < 2:
        sys.exit(f"The stage {a.stage} holds {', '.join(skills) or 'no skill'}: a reason is kept for two or more "
                 "skills on one stage. Place the second first, or name it with --skill.")
    kept = {"reason": " ".join(a.reason.split()), "skills": skills}
    write_flow(home, {**flow, "keep_two": {**flow["keep_two"], a.stage: kept}})
    print_json(show_data(home, live, read_flow(home)))

def cmd_show(a):
    home, live = home_live(a)
    flow = read_flow(home)
    print_json(show_data(home, live, flow) if flow else {"exists": False})

def add_flow_parser(sub):
    p = sub.add_parser("flow", help="the project's flow: stages, and the skill that does each")
    s = p.add_subparsers(dest="flow_cmd", required=True)

    def common(c):
        c.add_argument("--home", required=True)
        c.add_argument("--live", required=True)
        return c
    common(s.add_parser("show")).set_defaults(fn=cmd_show)
    st = s.add_parser("stage", help="add, rename, remove or move a stage (the person's choice)")
    ss = st.add_subparsers(dest="stage_cmd", required=True)
    for cmd in ("add", "rename", "remove", "move"):
        c = common(ss.add_parser(cmd))
        c.add_argument("--id", required=True)
        c.add_argument("--approved-in-chat", metavar="QUOTE", help="the person's answer, as they said it")
        c.add_argument("--question", help="the question you asked them, in one line")
        if cmd in ("add", "rename"):
            c.add_argument("--name")
            c.add_argument("--does", help="one line on what happens at this stage")
        if cmd in ("add", "move"):
            where = c.add_mutually_exclusive_group(required=cmd == "move")
            where.add_argument("--after", metavar="ID")
            where.add_argument("--first", action="store_true")
        c.set_defaults(fn=cmd_stage, **({"after": None, "first": False} if cmd in ("rename", "remove") else {}))
    pl = common(s.add_parser("place", help="put a skill on a stage, or on support"))
    pl.add_argument("--skill", required=True)
    pl.add_argument("--stage", required=True, help=f"a stage id, or {SUPPORT}")
    pl.set_defaults(fn=cmd_place)
    k = common(s.add_parser("keep-two", help="two skills on one stage, as the person's explicit choice"))
    k.add_argument("--stage", required=True)
    k.add_argument("--reason", required=True, help="the person's reason, in their words")
    k.add_argument("--skill", action="append", help="a skill about to be placed on the stage that the reason "
                   "also covers (the skills already on it are covered)")
    k.set_defaults(fn=cmd_keep_two)
