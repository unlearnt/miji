"""miji targets (ADR 0002): one manual in one skills folder, served to the other tools a project uses. Python 3
stdlib only; used by organizer.py (`target ...`) and scan.py (one read-only line).

Which tools exist is data shipped with miji, assets/tools.json: per tool its name, the project skills folders it
reads (lowest precedence first), its own folder, how a skill is called, its instructions file, and every place it
loads skills from in precedence order. Which tools a project uses is a committed choice, MIJIDIR/targets.json:
  {"format": 1, "targets": [{"tool": "<id>"}, {"tool": "<own id>", "folder": "<relative path ending in skills>"}]}
A target is native when the tool reads the manual's folder (nothing is made), linked when its own folder is a link
to it (target_links.py), and rendered never: no rendered target is built until a specific tool is named.
"""
import json, os, sys
from pathlib import Path

import organizer as o
import target_links as tl

TOOLS_DATA = Path(__file__).resolve().parent.parent / "assets" / "tools.json"
TARGETS_JSON = "targets.json"
FORMAT = 1
SCOPES = ("project", "personal", "other")
TEXT_FIELDS = ("name", "folder", "call", "instructions")
SHARED = ("A link shares the whole skills folder: {name} sees the pending skills there too, not only the manual.")
RENDERED = ("A rendered target (files in a tool's own format, generated from the manual) is not built: none is, "
            "until a specific tool is named, because each needs that tool's documentation (docs/adr/0002). Serve "
            "the tool natively or through a link, or leave it out.")
UNKNOWN_OVERRIDES = "miji has no data for this tool, so which other folders win over the manual in it is not known"

# ---------- the data ----------

def folder_problem(rel):
    """Why `rel` is not a project skills folder as targets name one, or None."""
    if not isinstance(rel, str) or not rel.strip():
        return "it is empty"
    parts = rel.split("/")
    if "\\" in rel or os.path.isabs(rel) or rel.startswith("~") or any(p in ("", ".", "..") for p in parts):
        return "it must stay inside the project: a relative path with / between its parts, without . or .."
    if any(p != p.strip() or any(ord(c) < 32 or ord(c) == 127 for c in p) for p in parts):
        return "a part of it starts or ends with a space, or holds a control character or a line break"
    if any(o.name_key(p) == ".git" for p in parts):
        return "it is inside .git, git's own folder"
    if parts[-1] != "skills":
        return "it must be a folder ending in skills"
    return None

def is_format(found):
    return type(found) is int and found == FORMAT  # true is not 1

def tool_problem(tid, t):
    if not o.SKILL_NAME.match(tid):
        return f"{tid!r} is not a tool id (lowercase letters, digits and hyphens)"
    if not isinstance(t, dict) or not all(isinstance(t.get(k), str) and t[k] for k in TEXT_FIELDS):
        return f"{tid} lacks one of {', '.join(TEXT_FIELDS)}"
    reads, order = t.get("reads"), t.get("precedence")
    if not (isinstance(reads, list) and reads and all(folder_problem(r) is None for r in reads)) \
            or folder_problem(t["folder"]) or t["folder"] not in reads:
        return f"{tid}'s reads or folder is not a list of project skills folders holding its folder"
    good = lambda p: isinstance(p, dict) and isinstance(p.get("place"), str) and p.get("scope") in SCOPES
    if not (isinstance(order, list) and all(good(p) for p in order)) or \
            [p["place"] for p in order if p["scope"] == "project"] != reads:
        return f"{tid}'s precedence does not list its project folders as reads does"
    if not (isinstance(t.get("notes", []), list) and all(isinstance(n, str) for n in t.get("notes", []))):
        return f"{tid}'s notes are not a list of lines"
    return None

def load_tools():
    """{id: tool} from assets/tools.json, checked: miji acts on it, so a damaged file is refused, never guessed."""
    try:
        data = json.loads(TOOLS_DATA.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        damaged_data(e)
    if not isinstance(data, dict) or not is_format(data.get("format")) or not isinstance(data.get("tools"), dict):
        damaged_data(f"its format is not {FORMAT}, or it has no tools")
    for tid, t in data["tools"].items():
        problem = tool_problem(tid, t)
        if problem:
            damaged_data(problem)
    return data["tools"]

def damaged_data(why):
    sys.exit(f"{TOOLS_DATA} ({TOOLS_DATA.name}, shipped with miji) is not in the form miji reads ({why}). Reinstall "
             "miji in this project.")

# ---------- the project's choice ----------

def targets_problem(data, tools):
    if not isinstance(data, dict) or not is_format(data.get("format")) or not isinstance(data.get("targets"), list):
        return f"its format is not {FORMAT}, or it has no list of targets"
    seen = set()
    for t in data["targets"]:
        if not isinstance(t, dict) or not isinstance(t.get("tool"), str) or set(t) - {"tool", "folder"}:
            return "a target is not {\"tool\": ...} with, for a tool of the project's own, \"folder\""
        if t["tool"] in seen or not o.SKILL_NAME.match(t["tool"]):
            return f"{t['tool']!r} is not a tool id, or is listed twice"
        if "folder" in t and (t["tool"] in tools or folder_problem(t["folder"])):
            return f"{t['tool']}'s folder is not a project skills folder of a tool of the project's own"
        seen.add(t["tool"])
    return None

def read_targets(home, tools):
    path = Path(home) / TARGETS_JSON
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        damaged_targets(path, e)
    problem = targets_problem(data, tools)
    if problem:
        damaged_targets(path, problem)
    return data["targets"]

def damaged_targets(path, why):
    sys.exit(f"{path} is not a list of targets miji wrote ({why}). It is committed: put back the version in git, or "
             "remove it and add the targets again with `organizer.py target add`.")

def save_targets(home, chosen):
    path = Path(home) / TARGETS_JSON
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{TARGETS_JSON}.new")
    tmp.write_text(json.dumps({"format": FORMAT, "targets": chosen}, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)

# ---------- one target ----------

def places(a):
    """(MIJIDIR, LIVE as given, PROJECT, LIVE's path inside the project)."""
    live = Path(os.path.abspath(Path(a.live).expanduser()))
    project = live.parent.parent
    return Path(os.path.abspath(Path(a.home).expanduser())), live, project, live.relative_to(project).as_posix()

def resolve(entry, tools, manual):
    """What a chosen target is: native (it reads the manual's folder), linked (at its own folder) or unknown."""
    known = tools.get(entry["tool"])
    if not known and "folder" not in entry:
        return {"tool": entry["tool"], "kind": "unknown"}
    reads, folder = (known["reads"], known["folder"]) if known else ([entry["folder"]], entry["folder"])
    kind = "native" if manual in reads else "linked"
    return {"tool": entry["tool"], "name": known["name"] if known else entry["tool"], "kind": kind,
            "folder": manual if kind == "native" else folder, "known": known}

def overridden_by(info):
    """The places that win over the manual's skill of the same name in this tool, from the data; no folder is read."""
    if not info["known"]:
        return [UNKNOWN_OVERRIDES]
    order = info["known"]["precedence"]
    at = next(i for i, p in enumerate(order) if p["scope"] == "project" and p["place"] == info["folder"])
    return [f"{p['place']} ({p['scope']})" for p in order[at + 1:]]

def machine_state(info, project, live, home):
    """(state, problem, fix) on this machine."""
    if info["kind"] == "native":
        return "native", None, None
    if info["kind"] == "unknown":
        return "unknown", f"miji has no data for {info['tool']}", "remove it (`target remove`) or declare its folder"
    refused = tl.place_problem(project, live, home, info["folder"])
    if refused:
        return "refused", refused, "remove this target (`target remove`)"
    found = tl.state(project, live, info["folder"])
    why = tl.problem(project, live, info["folder"], found)
    return (found, None, None) if why is None else (found, *why)

SERVES = {"native": "native", "linked": "linked", "linked-above": "linked"}

def shown(info, project, live, home):
    found, problem, fix = machine_state(info, project, live, home)
    out = {"tool": info["tool"], "kind": info["kind"], "state": found,
           "serves": SERVES.get(found, "not served")}
    if found == "linked-above":
        out["note"] = tl.above_note(project, live, info["folder"])
    if info["kind"] != "unknown":
        out.update(name=info["name"], folder=info["folder"], overridden_by=overridden_by(info))
        if info["known"]:
            out.update(call=info["known"]["call"], instructions=info["known"]["instructions"],
                       notes=info["known"].get("notes", []))
    if info["kind"] == "linked":
        out["shared"] = SHARED.format(name=info["name"])
    return {**out, **({"problem": problem, "fix": fix} if problem else {})}

def chosen_infos(a):
    home, live, project, manual = places(a)
    tools = load_tools()
    chosen = read_targets(home, tools)
    return home, live, project, tools, chosen, [resolve(t, tools, manual) for t in chosen]

# ---------- the commands ----------

def new_entry(a, tools):
    if a.rendered:
        sys.exit(RENDERED)
    if a.tool in tools:
        if a.folder:
            sys.exit(f"miji knows {tools[a.tool]['name']}'s folder from its documentation ({tools[a.tool]['folder']}); "
                     "--folder is only for a tool of the project's own.")
        return {"tool": a.tool}
    if not o.SKILL_NAME.match(a.tool):
        sys.exit(f"{a.tool!r} is not a tool id: use lowercase letters, digits and hyphens.")
    if not a.folder:
        sys.exit(f"miji has no data for {a.tool}; it knows {', '.join(sorted(tools))}. To serve a tool of the "
                 f"project's own, give its project skills folder: `target add {a.tool} --folder PATH` (a relative path "
                 "inside the project, ending in skills).")
    problem = folder_problem(a.folder)
    if problem:
        sys.exit(f"--folder {a.folder} is refused: {problem}.")
    return {"tool": a.tool, "folder": a.folder}

def link_one(info, project, live, home):
    """Makes the link a linked target needs, or refuses: returns whether one was made."""
    refused = tl.place_problem(project, live, home, info["folder"])
    if refused:
        sys.exit(f"No link is made for {info['tool']}: {refused}.")
    found = tl.state(project, live, info["folder"])
    if found in ("linked", "linked-above"):
        return False
    if found != "missing":
        problem, fix = tl.problem(project, live, info["folder"], found)
        sys.exit(f"No link is made for {info['tool']}: {problem}. {fix[0].upper() + fix[1:]}.")
    tl.create(project, live, info["folder"])
    return True

def same_place(project, a, b):
    """True when two folders inside the project are one place: by name (letter case ignored, as some disks do) or,
    through a link above them (an aliased parent), by where their parents really are."""
    key = lambda rel: [o.name_key(p) for p in rel.split("/")]
    if key(a) == key(b):
        return True
    da, db = (project / a).parent, (project / b).parent
    if not (da.exists() and db.exists()):
        return False
    return os.path.samefile(da, db) and o.name_key(Path(a).name) == o.name_key(Path(b).name)

def refuse_same_folder(info, chosen, tools, manual, project):
    """One folder serves one target: a second target naming a folder another linked target has is refused, naming
    the first."""
    if info["kind"] != "linked":
        return
    first = next((i for i in (resolve(t, tools, manual) for t in chosen)
                  if i["kind"] == "linked" and same_place(project, i["folder"], info["folder"])), None)
    if first:
        sys.exit(f"{info['folder']} is already the folder of the target {first['tool']} ({first['folder']}): one "
                 f"folder serves one target. Remove {first['tool']} first (`target remove {first['tool']}`) if "
                 f"{info['tool']} should have it.")

def add(a):
    home, live, project, tools, chosen, _ = chosen_infos(a)
    entry = new_entry(a, tools)
    info = resolve(entry, tools, places(a)[3])
    if any(t["tool"] == entry["tool"] for t in chosen):
        return {"tool": entry["tool"], "kind": info["kind"], "already": True}
    refuse_same_folder(info, chosen, tools, places(a)[3], project)
    out = {"tool": entry["tool"], "kind": info["kind"], "folder": info["folder"]}
    if info["kind"] == "native":
        out["note"] = f"{info['name']} already reads the skills folder: the choice is recorded and nothing is made."
    else:
        made = link_one(info, project, live, home)
        out.update(made=made, note=SHARED.format(name=info["name"]), git=tl.git_note(project, info["folder"]))
        if tl.state(project, live, info["folder"]) == "linked-above":
            out["above"] = tl.above_note(project, live, info["folder"])
    save_targets(home, [*chosen, entry])
    return {**out, "overridden_by": overridden_by(info)}

def remove(a):
    home, live, project, _, chosen, infos = chosen_infos(a)
    info = next((i for i in infos if i["tool"] == a.tool), None)
    if info is None:
        sys.exit(f"{a.tool} is not a target of this project (`target list`).")
    out = {"tool": a.tool, "removed": True}
    if info["kind"] == "unknown":
        out["left"] = (f"miji has no data for {a.tool} and no folder is recorded for it, so nothing on disk was "
                       "touched: any link made for it is left where it is.")
    if info["kind"] == "linked":
        out.update(unlink(info, project, live, home))
    save_targets(home, [t for t in chosen if t["tool"] != a.tool])
    return out

def unlink(info, project, live, home):
    found, problem, _ = machine_state(info, project, live, home)
    keep = "miji removes only a link it can see leads to the skills folder, so it is left as it is"
    if found == "linked":
        why = tl.remove_link(project / info["folder"])
        if why is None:
            return {"unlinked": info["folder"], "git": "If the link was committed, commit its removal too."}
        return {"left": f"{info['folder']} was not removed: {why}; {keep}."}
    if found == "linked-above":
        return {"left": f"{tl.above_note(project, live, info['folder'])}."}
    return {} if found == "missing" else {"left": f"{problem}: {keep}."}

def listing(a):
    home, live, project, tools, _, infos = chosen_infos(a)
    return {"manual": places(a)[3], "targets": [shown(i, project, live, home) for i in infos],
            "known_tools": {k: t["name"] for k, t in sorted(tools.items())}}

def check(a):
    """Read-only: each target's state on this machine, and what to do about each one not in place."""
    home, live, project, _, _, infos = chosen_infos(a)
    found = [shown(i, project, live, home) for i in infos]
    return {"targets": found, "ok": all("problem" not in t for t in found)}

def link(a):
    """Makes every link the committed choice calls for that is missing here; refuses, making none, when any
    target's folder holds something else."""
    home, live, project, _, _, infos = chosen_infos(a)
    linked = [i for i in infos if i["kind"] == "linked"]
    blocked = [s for s in (shown(i, project, live, home) for i in linked)
               if s["state"] not in ("linked", "linked-above", "missing")]
    if blocked:
        sys.exit("No link is made: " + "; ".join(f"{b['problem']} ({b['fix']})" for b in blocked) + ".")
    made = [i["folder"] for i in linked if link_one(i, project, live, home)]
    return {"made": made, "git": [tl.git_note(project, f) for f in made]}

def linked_folders(home, live):
    """The folders of the linked targets targets.json calls for (read-only; for the test runner's scratch projects)."""
    if not (Path(home) / TARGETS_JSON).exists():
        return []
    a = type("A", (), {"home": str(home), "live": str(live)})
    return [i["folder"] for i in chosen_infos(a)[-1] if i["kind"] == "linked"]

def scan_note(home, live):
    """One read-only line for the scan when the committed choice calls for a link not in place on this machine."""
    if not (Path(home) / TARGETS_JSON).exists():
        return {}
    a = type("A", (), {"home": str(home), "live": str(live)})
    try:
        home, live, project, _, _, infos = chosen_infos(a)
    except SystemExit as e:
        return {"targets": f"{e} (`organizer.py target check`)"}
    away = [i["folder"] for i in infos if i["kind"] == "linked"
            and machine_state(i, project, live, home)[0] not in ("linked", "linked-above")]
    if not away:
        return {}
    return {"targets": f"targets.json calls for a link at {', '.join(away)} that is not in place on this machine: run "
                       "`organizer.py target check`, then `organizer.py target link`."}

def add_target_parser(sub):
    p = sub.add_parser("target", help="the tools the manual is served to: native or linked, never a copy")
    inner = p.add_subparsers(dest="target_cmd", required=True)
    for name, fn, text in (("list", listing, "each chosen tool: native, linked or not served, and its state here"),
                           ("add", add, "choose a tool; a linked one gets its link made"),
                           ("remove", remove, "drop a tool; only a link that leads to the skills folder is removed"),
                           ("check", check, "read-only: what is missing or in the way on this machine"),
                           ("link", link, "make the links the committed choice calls for (after cloning)")):
        q = inner.add_parser(name, help=text)
        if name in ("add", "remove"):
            q.add_argument("tool", help="a tool id from tools.json, or a tool of the project's own")
        if name == "add":
            q.add_argument("--folder", help="for a tool of the project's own: its project skills folder")
            q.add_argument("--rendered", action="store_true", help="files in the tool's own format (not built)")
        q.add_argument("--home", required=True)
        q.add_argument("--live", required=True)
        q.set_defaults(fn=lambda a, fn=fn: print_json(fn(a)))

def print_json(data):
    json.dump(data, sys.stdout, indent=1)
    print()
