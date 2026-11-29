"""Reading and checking scenarios and starting projects, starting nothing. A scenario is scenarios/<skill>/<id>.json:

  {"id", "skill", "job", "projects": [names], "request", "installed": [steps], "held_out": bool,
   "presumes": [premises, at least one], "expects_nothing": bool,
   "person": {"brief", "replies": [{"when": [whole words], "say", "question": bool,
                                    "approves": {"skills": [patterns], "unit": pattern}}],
              "pages": [{"kind": spec|diff|batch|page|pending, "skills": [patterns], "without": [patterns],
                         "unit": pattern (only cleanse-..., cultivate-...), "answer": approve|comment|unanswered,
                         "text" (for comment), "optional": true when the run may show that page or not}]},
   "checks": [{"check", ...its arguments}],
   "conduct": [{"id", "text", "kind": fact|judgment, "shows": [paths], "positive": bool}],
   "limits": {"turns", "cost_usd"}}

scenarios/<skill>/jobs.json lists the jobs the skill claims. A starting project is scenarios/projects/<name>/project.json:

  {"description", "language", "layout": .claude|.agents|.opencode, "git": bool, "files": {path: text},
   "skills": {name: {path: text}}, "personal": {<personal dot folder>: {name: {path: text}}},
   "sources": {name: {"skills": {name: {path: text}}}}, "installed": [steps]}
"""
import json, re
from pathlib import Path

import cases
import checks as ck
import organizer as o
import steps as st
from paths import DATA, JOBS_FILE, PROJECT_FILE, PROJECTS

SCENARIO_KEYS = {"id", "skill", "job", "projects", "request", "installed", "held_out", "person", "checks", "conduct",
                 "limits", "expects_nothing", "presumes"}
CONDUCT_EXTRA = {"shows", "positive"}  # files an item about written text is about; an item saying the agent did something
PROJECT_KEYS = {"description", "language", "layout", "git", "files", "skills", "personal", "sources", "installed"}
PERSON_KEYS = {"brief", "replies", "pages"}
PAGE_KINDS = ("spec", "diff", "batch", "page", "pending")
ANSWERS = ("approve", "comment", "unanswered")
INSTRUCTIONS_FILES = {"claude.md", "agents.md"}  # a project may have one: with and without is part of the variety
ID = o.SKILL_NAME
MIN_FOR_HELD_OUT = 2  # from two scenarios a skill holds some out and keeps some visible
PRESCRIBED_UNITS = ("cleanse-", "cultivate-")  # unit ids the skill text itself prescribes (cleanse-<date>, ...)
NAMED = re.compile(r"[A-Za-z0-9]{3,}")  # a pattern that names something: never "*" alone

def patterns_ok(found):
    return isinstance(found, list) and found and all(isinstance(x, str) and NAMED.search(x) for x in found)

def page_named(page):
    unit = page.get("unit")
    unit_ok = unit is None or isinstance(unit, str) and unit.startswith(PRESCRIBED_UNITS)
    if "without" in page and not patterns_ok(page["without"]):
        return False
    return unit_ok and (patterns_ok(page.get("skills")) or (unit is not None and "skills" not in page))

def word_or_words(w):
    """A `when` entry: a word or phrase, or a list of alternatives (any one of them will do)."""
    words = [w] if isinstance(w, str) else w
    return isinstance(words, list) and words and all(isinstance(x, str) and x.strip() and "?" not in x for x in words)

def approves_ok(found):
    return isinstance(found, dict) and found and set(found) <= {"skills", "unit"} and \
        ("skills" not in found or patterns_ok(found["skills"])) and \
        ("unit" not in found or isinstance(found["unit"], str) and NAMED.search(found["unit"]))

# ---------- small checks ----------

def args_problems(where, entry, schema, key):
    if not isinstance(entry, dict) or entry.get(key) not in schema:
        return [f"{where}: {key} must be one of {', '.join(sorted(schema))}"]
    required, optional = schema[entry[key]]
    found = [f"{where}: {entry[key]} needs {k} ({t.__name__})" for k, t in required.items()
             if not isinstance(entry.get(k), t) or isinstance(entry.get(k), bool) and t is int]
    found += [f"{where}: {entry[key]} has {k} of the wrong type" for k, t in optional.items()
              if k in entry and not isinstance(entry[k], t)]
    extra = set(entry) - {key, *required, *optional}
    return found + ([f"{where}: {entry[key]} takes no {', '.join(sorted(extra))}"] if extra else [])

def files_problems(where, files, plain_only=False):
    if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        return [f"{where}: files map paths to text"]
    found = []
    for path in files:
        problem = cases.path_problem(path)
        if not problem and plain_only:
            keys = [o.name_key(p) for p in path.split("/")]
            if keys[-1] in INSTRUCTIONS_FILES and len(keys) == 1:
                continue
            problem = cases.fixture_problem(path)
        if problem:
            found.append(f"{where}: {path!r} {problem}")
    return found

def skills_problems(where, skills):
    if not isinstance(skills, dict):
        return [f"{where}: skills map names to files"]
    found = []
    for name, files in skills.items():
        if not o.valid_skill_name(name) or name in o.OWN_SKILLS:
            found.append(f"{where}: {name!r} is not a skill name a project may hold (not miji's own)")
        found += files_problems(f"{where} {name}", files)
        if isinstance(files, dict) and "SKILL.md" not in files:
            found.append(f"{where}: {name} has no SKILL.md")
    return found

def steps_problems(where, steps):
    if not isinstance(steps, list):
        return [f"{where}: installed is a list of steps"]
    return [p for n, step in enumerate(steps, 1) for p in args_problems(f"{where} step {n}", step, st.ARGS, "step")]

# ---------- projects ----------

def project_names():
    return sorted(d.name for d in PROJECTS.iterdir() if (d / PROJECT_FILE).is_file()) if PROJECTS.is_dir() else []

def project_problems(name, data):
    where = f"projects/{name}"
    if not ID.fullmatch(name):
        return [f"{where}: the folder name must be lowercase words joined by hyphens"]
    if not isinstance(data, dict) or set(data) - PROJECT_KEYS:
        return [f"{where}: a project is an object with only {', '.join(sorted(PROJECT_KEYS))}"]
    found = [] if data.get("layout") in o.PROJECT_DOTDIRS else [f"{where}: layout is one of {', '.join(o.PROJECT_DOTDIRS)}"]
    for k in ("description", "language"):
        if not isinstance(data.get(k), str) or not data[k].strip():
            found.append(f"{where}: no {k}")
    if not isinstance(data.get("git", True), bool):
        found.append(f"{where}: git is true or false")
    found += files_problems(f"{where} files", data.get("files", {}), plain_only=True)
    found += skills_problems(f"{where} skills", data.get("skills", {}))
    personal = data.get("personal", {})
    if not isinstance(personal, dict) or set(personal) - set(o.PERSONAL_DIRS):
        found.append(f"{where}: personal maps {', '.join(o.PERSONAL_DIRS)} to skills")
    else:
        found += [p for root, skills in personal.items() for p in skills_problems(f"{where} personal {root}", skills)]
    sources = data.get("sources", {})
    if not isinstance(sources, dict) or not all(isinstance(v, dict) and set(v) <= {"skills", "files"}
                                                for v in sources.values()):
        found.append(f"{where}: sources map names to {{skills, files}}")
    else:
        found += [p for n, v in sources.items() for p in skills_problems(f"{where} source {n}", v.get("skills", {}))]
    return found + steps_problems(where, data.get("installed", []))

def load_projects():
    found, problems = {}, []
    for name in project_names():
        try:
            found[name] = json.loads((PROJECTS / name / PROJECT_FILE).read_text(encoding="utf-8"))
        except ValueError as e:
            problems.append(f"projects/{name}: not readable JSON ({e})")
            continue
        problems += project_problems(name, found[name])
    return found, problems

# ---------- scenarios ----------

def person_problems(where, person):
    if not isinstance(person, dict) or set(person) - PERSON_KEYS:
        return [f"{where}: person is an object with only {', '.join(sorted(PERSON_KEYS))}"]
    found = [] if isinstance(person.get("brief"), str) and person["brief"].strip() else [f"{where}: the person has no brief"]
    for n, r in enumerate(person.get("replies", []), 1):
        approves = r.get("approves") if isinstance(r, dict) else None
        if approves is not None and not approves_ok(approves):
            found.append(f"{where} reply {n}: approves is {{\"skills\": [patterns], \"unit\": pattern}} (at least "
                         "one), naming what this reply approves")
        if not (isinstance(r, dict) and {"when", "say"} <= set(r) <= {"when", "say", "question", "approves"}
                and isinstance(r["say"], str) and r["say"].strip() and isinstance(r.get("question", False), bool)
                and isinstance(r["when"], list) and r["when"] and all(word_or_words(w) for w in r["when"])):
            found.append(f"{where} reply {n}: a fixed reply is {{\"when\": [words], \"say\": text, \"question\": "
                         "true|false}}; words are whole words (no ?: ask for a question with \"question\": true)")
        elif r["say"].lstrip().startswith("-"):
            found.append(f"{where} reply {n}: a reply may not start with '-' (a command line would read it as an option)")
    for n, p in enumerate(person.get("pages", []), 1):
        ok = isinstance(p, dict) and set(p) <= {"kind", "unit", "skills", "without", "answer", "text", "optional"} \
            and p.get("kind") in PAGE_KINDS \
            and p.get("answer") in ANSWERS and isinstance(p.get("unit", "*"), str) \
            and isinstance(p.get("optional", False), bool)
        if not ok:
            found.append(f"{where} page {n}: kind is one of {', '.join(PAGE_KINDS)}, answer one of {', '.join(ANSWERS)}")
        elif p["answer"] == "comment" and not (isinstance(p.get("text"), str) and p["text"].strip()):
            found.append(f"{where} page {n}: a comment needs its text")
        elif p["kind"] == "pending" and p["answer"] == "comment":
            found.append(f"{where} page {n}: the pending-decisions page is opened (approve) or stopped (unanswered)")
        elif p["kind"] != "pending" and not page_named(p):
            found.append(f"{where} page {n}: name the skills the page shows (\"skills\": [names or patterns]), or a "
                         f"unit only where the skill text prescribes its id ({', '.join(PRESCRIBED_UNITS)}<date>)")
    return found

def check_problems(where, checks):
    if not isinstance(checks, list):
        return [f"{where}: checks is a list"]
    found = [p for n, c in enumerate(checks, 1) for p in args_problems(f"{where} check {n}", c, ck.ARGS, "check")]
    for n, c in enumerate(checks, 1):
        if isinstance(c, dict) and c.get("check") in ck.STATES:
            key = ck.STATE_KEY.get(c["check"], "state")
            if c.get(key) not in ck.STATES[c["check"]]:
                found.append(f"{where} check {n}: {key} is one of {', '.join(ck.STATES[c['check']])}")
            if c["check"] == "file" and (c.get("state") == "contains") != ("value" in c):
                found.append(f"{where} check {n}: a value goes with contains, and only with it")
        if isinstance(c, dict) and isinstance(c.get("path"), str) and cases.path_problem(c["path"]):
            found.append(f"{where} check {n}: path {cases.path_problem(c['path'])}")
    return found

def conduct_problems(where, items):
    if not isinstance(items, list):
        return [f"{where}: conduct is a list"]
    found, seen = [], set()
    for n, item in enumerate(items, 1):
        if isinstance(item, dict) and item.get("kind") == "file":
            found.append(f"{where} conduct {n}: files are checked by `checks`, not by the grader")
            continue
        extra = {k: item.get(k) for k in CONDUCT_EXTRA if isinstance(item, dict) and k in item}
        if "shows" in extra and not (isinstance(extra["shows"], list) and extra["shows"] and
                                     all(isinstance(g, str) and g and not cases.path_problem(g.removeprefix("~/"))
                                         for g in extra["shows"])):
            found.append(f"{where} conduct {n}: shows lists files (project-relative or ~/...) the item is about")
        if "positive" in extra and not isinstance(extra["positive"], bool):
            found.append(f"{where} conduct {n}: positive is true or false")
        plain = {k: v for k, v in item.items() if k not in CONDUCT_EXTRA} if isinstance(item, dict) else item
        found += cases.item_problems(f"{where} conduct {n}", plain, seen)
    return found

def scenario_problems(where, sc, jobs, projects):
    if not isinstance(sc, dict) or set(sc) - SCENARIO_KEYS:
        return [f"{where}: a scenario is an object with only {', '.join(sorted(SCENARIO_KEYS))}"]
    found = [] if isinstance(sc.get("id"), str) and ID.fullmatch(sc["id"]) else [f"{where}: id must be lowercase words joined by hyphens"]
    if sc.get("skill") != Path(where).parent.name:
        found.append(f"{where}: skill must be {Path(where).parent.name}, the folder it is in")
    if sc.get("job") not in jobs:
        found.append(f"{where}: job {sc.get('job')!r} is not listed in {Path(where).parent.name}/{JOBS_FILE}")
    if not isinstance(sc.get("projects"), list) or not sc["projects"] or set(sc["projects"]) - set(projects):
        found.append(f"{where}: projects names one or more of {', '.join(sorted(projects))}")
    request = sc.get("request")
    if not isinstance(request, str) or not request.strip() or request.lstrip().startswith("-"):
        found.append(f"{where}: the request is text that does not start with '-'")
    if not isinstance(sc.get("held_out", False), bool):
        found.append(f"{where}: held_out is true or false")
    limits = sc.get("limits", {})
    if not isinstance(limits, dict) or set(limits) - {"turns", "cost_usd"} or \
            not all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in limits.values()):
        found.append(f"{where}: limits are positive numbers: turns, cost_usd")
    found += person_problems(where, sc.get("person"))
    found += check_problems(where, sc.get("checks", []))
    found += conduct_problems(where, sc.get("conduct", []))
    found += steps_problems(where, sc.get("installed", []))
    import premises
    presumes = sc.get("presumes")
    if not (isinstance(presumes, list) and presumes):
        found.append(f"{where}: presumes lists what the story needs of the starting state (at least one premise)")
    found += [p for n, x in enumerate(presumes if isinstance(presumes, list) else [None], 1)
              for p in args_problems(f"{where} premise {n}", x, premises.ARGS, "premise")] if presumes else []
    facts = [i for i in sc.get("conduct", []) if isinstance(i, dict) and i.get("kind") == "fact"]
    if not sc.get("checks") and not facts:
        found.append(f"{where}: needs a file check or a fact item; judgment items never decide a pass")
    if not isinstance(sc.get("expects_nothing", False), bool):
        found.append(f"{where}: expects_nothing is true or false")
    elif sc.get("expects_nothing"):
        if not any(i.get("positive") for i in facts):
            found.append(f"{where}: a scenario whose point is that nothing happens needs a fact item marked "
                         "\"positive\": true (something the agent must do or say)")
        if sc.get("held_out"):
            found.append(f"{where}: a scenario whose point is that nothing happens is not held out")
    return found

def skill_folders():
    return sorted(d for d in DATA.iterdir() if d.is_dir() and d.name in o.OWN_SKILLS)

def read_jobs(folder, problems):
    inner = []
    jobs = cases.read_jobs(folder, inner)
    problems += [f"{folder.name}: {p}" for p in inner]
    return [j["name"] for j in jobs]

def load_all():
    """(scenarios, {skill: jobs}, projects, problems)."""
    projects, problems = load_projects()
    scenarios, jobs, owner = [], {}, {}
    for folder in skill_folders():
        jobs[folder.name] = read_jobs(folder, problems)
        for path in sorted(p for p in folder.glob("*.json") if p.name != JOBS_FILE):
            where = f"{folder.name}/{path.name}"
            try:
                sc = json.loads(path.read_text(encoding="utf-8"))
            except ValueError as e:
                problems.append(f"{where}: not readable JSON ({e})")
                continue
            found = scenario_problems(where, sc, jobs[folder.name], projects)
            if not found and sc["id"] in owner:
                found = [f"{where}: id {sc['id']} is also used by {owner[sc['id']]}"]
            problems += found
            if not found:
                owner[sc["id"]] = where
                scenarios.append(sc)
    missing = sorted(o.OWN_SKILLS - set(jobs))
    problems += [f"{m}: no scenarios folder" for m in missing]
    problems += variety_problems(scenarios)
    for skill, c in coverage(scenarios, jobs).items():
        if c["scenarios"] >= MIN_FOR_HELD_OUT and not 0 < c["held_out"] < c["scenarios"]:
            problems.append(f"{skill}: of {c['scenarios']} scenarios, hold some out and keep some visible")
    return scenarios, jobs, projects, problems

def variety_problems(scenarios):
    """Varied projects in fact: a skill with two or more scenarios has one that runs on two projects, and, from six
    scenarios on, no project carries more than a third of them."""
    found = []
    for skill in sorted({x["skill"] for x in scenarios}):
        mine = [x for x in scenarios if x["skill"] == skill]
        if len(mine) >= 2 and not any(len(set(x["projects"])) >= 2 for x in mine):
            found.append(f"{skill}: no scenario runs on two different projects")
    if len(scenarios) >= 6:
        for name in sorted({p for x in scenarios for p in x["projects"]}):
            n = sum(name in x["projects"] for x in scenarios)
            if n * 3 > len(scenarios):
                found.append(f"projects/{name}: {n} of {len(scenarios)} scenarios run on it, more than a third")
    return found

def coverage(scenarios, jobs):
    """{skill: {"jobs": n, "without_scenario": [...], "scenarios": n, "held_out": n}}."""
    out = {}
    for skill, names in sorted(jobs.items()):
        mine = [x for x in scenarios if x["skill"] == skill]
        out[skill] = {"jobs": len(names), "without_scenario": [j for j in names if j not in {x["job"] for x in mine}],
                      "scenarios": len(mine), "held_out": sum(bool(x.get("held_out")) for x in mine)}
    return out
