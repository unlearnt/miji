"""miji test cases: reading and checking a skill's evals/, the local folder, and what changed in the cases since the
version before. Python 3 stdlib only; used by runner.py and results.py.

evals/jobs.json lists the jobs the skill claims: names, or {"name", "from"} where `from` is the skill a merged
job came from. Each other evals/*.json is one case:
  {"id", "job", "request", "files": {path: text}, "needs_shell": bool,
   "checklist": [{"id", "text", "kind": "fact" | "judgment" | "file", and for a file item
                  "path", "check": "exists" | "absent" | "contains" | "unchanged", "value" (for contains)}]}
"""
import hashlib, json, re, sys, tempfile
from pathlib import Path

import organizer as o

EVALS, JOBS_FILE = "evals", "jobs.json"
OLD_SPLIT = "split.json"  # a held-out split an older miji wrote inside a skill; stage and review report it
RESULTS_JSON, RESULTS_MD = "RESULTS.json", "RESULTS.md"
LOCAL = o.LOCAL
local_dir = o.local_dir  # MIJIDIR/local/, which ignores itself
CASE_KEYS = {"id", "job", "request", "files", "needs_shell", "checklist", "observation"}
OBSERVATION_ID = re.compile(r"[0-9a-f]{4,64}")  # the short id `observations` lists: the case's source, for people
ITEM_KEYS = {"id", "text", "kind", "path", "check", "value"}
ITEM_KINDS = ("fact", "judgment", "file")
FILE_CHECKS = ("exists", "absent", "contains", "unchanged")
ID = o.SKILL_NAME  # case and item ids: lowercase words joined by hyphens, like a skill name
# What a supported tool (or a common other one) loads at session start as its configuration or instructions. A
# case may not plant these as fixtures; a file item may still check them, since a check only reads after the run.
STARTUP_FILES = {"claude.md", "claude.local.md", "agents.md", "gemini.md", ".cursorrules", ".mcp.json",
                 "opencode.json", "opencode.jsonc"}
TOOL_DIRS = {*o.PROJECT_DOTDIRS, ".codex", ".gemini", ".cursor", ".config", *o.SKIP}

# ---------- the local folder ----------

def local_path(home, *parts):
    return home.joinpath(LOCAL, *parts)

def scratch_root(home):
    """Scratch projects live in the system's temporary folder, outside the project: a session started inside the
    project would also read the project's instructions files and skills folders above it."""
    key = hashlib.sha256(str(Path(home).resolve()).encode()).hexdigest()[:12]
    return Path(tempfile.gettempdir()).resolve() / "miji-scratch" / key

# ---------- reading and checking cases ----------

def path_problem(path):
    """Why a path is not a plain relative path inside the project, or None."""
    if not isinstance(path, str) or not path:
        return "is empty"
    if "\0" in path or "\\" in path or Path(path).is_absolute():
        return "must be a relative path with forward slashes"
    if any(p in ("", ".", "..") for p in path.split("/")):
        return "has an empty, '.' or '..' part"
    return None

def fixture_problem(path):
    """Why a fixture may not be planted, or None: besides being a plain path, it goes through no tool or
    version-control folder and is not a file a tool loads at session start."""
    problem = path_problem(path)
    if problem:
        return problem
    keys = [o.name_key(p) for p in path.split("/")]
    if set(keys) & {o.name_key(d) for d in TOOL_DIRS}:
        return "goes through a tool's own folder or a version-control folder"
    if keys[-1] in STARTUP_FILES:
        return "is a file a tool loads at session start"
    return None

def link_problems(cases, links):
    """Fixtures whose path goes through a linked target's folder: written there, they would land through the link
    in the skills folder, over the skill under test. Letter case is ignored, as some disks do."""
    key = lambda path: [o.name_key(p) for p in path.split("/")]
    return [f"{c['id']}: fixture {path!r} goes through {rel}, a linked target's folder (a link to the skills folder)"
            for c in cases for path in c.get("files", {}) for rel in links
            if key(path)[:len(key(rel))] == key(rel)]

def files_problems(where, files):
    if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()):
        return [f"{where}: files maps paths to text"]
    found = [f"{where}: fixture {k!r} {p}" for k in files for p in [fixture_problem(k)] if p]
    names = {o.name_key(k): k for k in files if not fixture_problem(k)}  # letter case ignored, as some disks do
    found += [f"{where}: fixture {names[a]!r} is a file, so {names[b]!r} cannot be inside it"
              for a in names for b in names if b.startswith(a + "/")]
    return found

def item_problems(where, item, seen):
    if not isinstance(item, dict) or set(item) - ITEM_KEYS:
        return [f"{where}: an item is an object with only {', '.join(sorted(ITEM_KEYS))}"]
    found, iid, kind = [], item.get("id"), item.get("kind")
    if not isinstance(iid, str) or not ID.fullmatch(iid):
        found.append(f"{where}: item id {iid!r} must be lowercase words joined by hyphens")
    elif iid in seen:
        found.append(f"{where}: item id {iid} is used twice")
    seen.add(iid)
    if not isinstance(item.get("text"), str) or not item["text"].strip():
        found.append(f"{where}: item {iid} has no text")
    if kind not in ITEM_KINDS:
        found.append(f"{where}: item {iid} has kind {kind!r}, not one of {', '.join(ITEM_KINDS)}")
    elif kind == "file":
        problem = path_problem(item.get("path"))
        if problem:
            found.append(f"{where}: file item {iid} needs a path inside the project: {item.get('path')!r} {problem}")
        if item.get("check") not in FILE_CHECKS:
            found.append(f"{where}: file item {iid} needs a check: {', '.join(FILE_CHECKS)}")
        if item.get("check") == "contains" and not isinstance(item.get("value"), str):
            found.append(f"{where}: file item {iid} checks `contains` and needs a string value")
    elif {"path", "check", "value"} & set(item):
        found.append(f"{where}: only a file item has path, check or value ({iid})")
    return found

def case_problems(where, case, job_names):
    if not isinstance(case, dict) or set(case) - CASE_KEYS:
        return [f"{where}: a case is an object with only {', '.join(sorted(CASE_KEYS))}"]
    found, cid = [], case.get("id")
    if not isinstance(cid, str) or not ID.fullmatch(cid):
        found.append(f"{where}: case id {cid!r} must be lowercase words joined by hyphens")
    if case.get("job") not in job_names:
        found.append(f"{where}: job {case.get('job')!r} is not listed in {JOBS_FILE}")
    request = case.get("request")
    if not isinstance(request, str) or not request.strip():
        found.append(f"{where}: no request")
    elif request.lstrip().startswith("-"):
        found.append(f"{where}: the request starts with '-', which a command line would read as an option")
    found += files_problems(where, case.get("files", {}))
    if "observation" in case and not (isinstance(case["observation"], str) and OBSERVATION_ID.fullmatch(case["observation"])):
        found.append(f"{where}: observation is the id of the observation the case came from, as `observations` lists it")
    if not isinstance(case.get("needs_shell", False), bool):
        found.append(f"{where}: needs_shell is true or false")
    items = case.get("checklist")
    if not isinstance(items, list) or not items:
        return found + [f"{where}: no checklist"]
    seen = set()
    for n, item in enumerate(items, 1):
        found += item_problems(f"{where} item {n}", item, seen)
    if not any(isinstance(i, dict) and i.get("kind") in ("fact", "file") for i in items):
        found.append(f"{where}: needs at least one fact or file item; judgment items never decide a pass")
    return found

def read_json(path, problems):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        problems.append(f"{path.name}: not readable JSON ({e})")
        return None

def read_jobs(folder, problems):
    """The claimed jobs as [{"name", "from"}]; `from` is None for a job that was not merged in."""
    if not (folder / JOBS_FILE).is_file():
        problems.append(f"no {EVALS}/{JOBS_FILE} listing the jobs the skill claims to do")
        return []
    raw = read_json(folder / JOBS_FILE, problems)
    if raw is None:
        return []
    jobs = [{"name": j, "from": None} if isinstance(j, str) else
            {"name": j.get("name"), "from": j.get("from")} if isinstance(j, dict) and set(j) <= {"name", "from"}
            else None for j in raw] if isinstance(raw, list) else [None]
    good = lambda j: (j and isinstance(j["name"], str) and j["name"].strip()
                      and (j["from"] is None or isinstance(j["from"], str) and o.valid_skill_name(j["from"])))
    names = [j["name"] for j in jobs if j]
    if not jobs or not all(good(j) for j in jobs) or len(set(names)) != len(names):
        problems.append(f'{JOBS_FILE} must be a non-empty list of distinct job names, each a string or '
                        '{"name": ..., "from": <the skill a merged job came from>}')
        return []
    return jobs

def is_foreign(path):
    """A JSON file in evals/ that is not a miji case (no `id` and no `checklist`), such as skill-creator's
    evals.json: listed, never read as a case. A file that cannot be read counts as a broken case."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return not (isinstance(data, dict) and {"id", "checklist"} & set(data))

def case_files(folder):
    return [p for p in sorted(folder.glob("*.json")) if p.name != JOBS_FILE and not is_foreign(p)]

def foreign_files(folder):
    return [p.name for p in sorted(folder.glob("*.json"))
            if p.name != JOBS_FILE and is_foreign(p)] if folder.is_dir() else []

def load_cases(skill):
    """(cases sorted by id, each with its file's hash; the jobs; the problems) for a skill folder."""
    folder, problems = skill / EVALS, []
    if not folder.is_dir():
        return [], [], [f"{skill.name} has no {EVALS}/ folder"]
    jobs, cases, owner = read_jobs(folder, problems), [], {}
    names = {j["name"] for j in jobs}
    for path in case_files(folder):
        case = read_json(path, problems)
        found = case_problems(path.name, case, names) if case is not None else []
        problems += found
        if case is None or found:
            continue
        if case["id"] in owner:
            problems.append(f"{path.name}: case id {case['id']} is also used by {owner[case['id']]}")
            continue
        owner[case["id"]] = path.name
        cases.append({**case, "hash": o.file_sha(path)})
    if not cases and not problems:
        problems.append("no test cases")
    return sorted(cases, key=lambda c: c["id"]), jobs, problems

def runnable(skill):
    """True when the skill has at least one case and no problem in its cases."""
    cases, _, problems = load_cases(skill)
    return bool(cases) and not problems

def coverage(cases, jobs):
    covered = {c["job"] for c in cases}
    return [j["name"] for j in jobs if j["name"] in covered], [j["name"] for j in jobs if j["name"] not in covered]

def raw_cases(skill):
    """{id: case content} of whatever case files a skill has, readable or not checked: the version before."""
    folder, found = skill / EVALS, {}
    for path in case_files(folder) if folder.is_dir() else []:
        try:
            case = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(case, dict) and isinstance(case.get("id"), str):
            found[case["id"]] = case
    return found

def case_changes(new_skill, before_skills):
    """Cases of the skills before the unit that the staged skill no longer has, or has with other content.
    Cases are append-only across a unit: each of these is flagged for the person."""
    before = {}
    for skill in before_skills:
        before.update(raw_cases(skill))
    after = raw_cases(new_skill)
    strip = lambda c: {k: v for k, v in c.items() if k != "hash"}
    return (sorted(i for i in before if i not in after),
            sorted(i for i in before if i in after and strip(after[i]) != strip(before[i])))

def leftovers(skill):
    """What an older miji left inside a skill folder, as messages: a held-out split no command reads now."""
    split = Path(skill) / EVALS / OLD_SPLIT
    return [f"{Path(skill).name}/{EVALS}/{OLD_SPLIT} is a held-out split from an older miji that nothing reads now; "
            "remove it from the staged copy before the page, or it goes live with the skill."] if split.is_file() else []

def staged_skill_dir(a):
    if getattr(a, "skill", None):
        return Path(a.skill).expanduser()
    import apply as ap
    stage = ap.stage_folder(Path(a.home).expanduser(), a.id)
    found = [d for d in sorted(stage.iterdir()) if d.name != "edits" and (d / "SKILL.md").is_file()]
    if len(found) != 1:
        sys.exit(f"{stage} must hold exactly one staged skill to test.")
    return found[0]

def merge_sources(a):
    """The skills a merge unit takes in (what it removes and the inbox items it uses), or None for another unit."""
    if getattr(a, "skill", None) or not getattr(a, "id", None):
        return None
    try:
        unit = json.loads((Path(a.home).expanduser() / "staging" / a.id / "UNIT.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return set(unit.get("remove", [])) | set(unit.get("inbox", [])) if unit.get("kind") == "merge" else None

def cmd_check(a):
    skill = staged_skill_dir(a)
    cases, jobs, problems = load_cases(skill)
    if problems:
        sys.exit(f"Test case problems in {skill / EVALS}:\n- " + "\n- ".join(problems))
    with_case, without_case = coverage(cases, jobs)
    sources = merge_sources(a)
    stray = [j["from"] for j in jobs if j["from"] and sources is not None and j["from"] not in sources]
    if stray:
        sys.exit(f"{JOBS_FILE} says jobs came from {', '.join(stray)}, which this merge does not take in "
                 f"({', '.join(sorted(sources))}).")
    return {"ok": True, "cases": len(cases), "jobs": [j["name"] for j in jobs],
            "coverage": {"with_case": with_case, "without_case": without_case},
            "foreign": foreign_files(skill / EVALS)}
