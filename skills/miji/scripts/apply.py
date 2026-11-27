"""miji apply: put one approved unit live. Python 3 stdlib only.

Imported by organizer.py, which provides the `apply` command; run it as `organizer.py apply`.
The unit is HOME/staging/<id>/: UNIT.json (its kind, what it removes and uses up), the staged skill if any,
edits/ (new versions of other project files, at their project-relative paths), and the spec and test notes.
Everything is checked before anything changes. Then the whole before and after goes into a new history entry
and is checked there before anything live is removed, and the entry says how far apply got.
"""
import json, os, re, shutil, sys
from pathlib import Path

import history as h
import organizer as o

UNIT_FILE = "UNIT.json"
UNIT_KEYS = ("kind", "remove", "inbox", "restore_of")
KINDS = ("adoption", "merge", "improvement", "archive", "restore")
EXEC_BITS = 0o111

# ---------- the unit ----------

def stage_folder(home, unit_id):
    root = home / "staging"
    stage = root / o.plain_name(unit_id, "--id")
    if stage.is_symlink():
        sys.exit(f"{stage} is a symbolic link; a unit is staged in a real folder inside HOME/staging.")
    if not stage.is_dir():
        sys.exit(f"No staging folder at {stage}.")
    return stage

def unit_spec(stage):
    """UNIT.json: the unit's kind, the live skills it takes out, the inbox items it uses up (and, for a restore
    staged by `restore`, which recorded version it came from)."""
    path = stage / UNIT_FILE
    if not path.is_file():
        sys.exit(f'No {path}. Write it as {{"kind": "<{"|".join(KINDS)}>", "remove": [live skill names], '
                 '"inbox": [inbox item names]}.')
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")
    if not isinstance(data, dict) or set(data) - set(UNIT_KEYS):
        sys.exit(f'{path} may only hold {", ".join(UNIT_KEYS)}.')
    if data.get("kind") not in KINDS:
        sys.exit(f'{path}: "kind" must be one of {", ".join(KINDS)}, not {data.get("kind")!r}.')
    for key in ("remove", "inbox"):
        names = data.get(key, [])
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            sys.exit(f'{path}: "{key}" must be a list of names.')
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            sys.exit(f'{path}: {", ".join(twice)} listed more than once under "{key}".')
    return data

def skip_entries(folder):
    """Relative paths of entries named like .git or node_modules: review pages never show them."""
    return sorted((Path(d) / n).relative_to(folder).as_posix()
                  for d, dirs, files in os.walk(folder) for n in dirs + files if n in o.SKIP)

def staged_skill(stage, live_dir, removes):
    found = [d for d in sorted(stage.iterdir()) if d.name != "edits" and (d / "SKILL.md").is_file()]
    if len(found) > 1:
        sys.exit(f"{stage} holds more than one skill folder; a unit puts at most one skill live.")
    if not found:
        return None
    new = found[0]
    if new.is_symlink():
        sys.exit(f"{new} is a symbolic link; stage a real copy of the skill.")
    if not (new.name.startswith(o.TRANSFER_PREFIX) and o.valid_skill_name(new.name)) or new.name in o.OWN_SKILLS:
        sys.exit(f"Staged folder '{new.name}' must be a valid miji-<name> that is not one of miji's own skills.")
    if o.frontmatter((new / "SKILL.md").read_text(encoding="utf-8", errors="replace")).get("name") != new.name:
        sys.exit(f"The frontmatter name in {new}/SKILL.md must be '{new.name}'.")
    checks = ((o.symlinks_in(new), "symbolic links"), (skip_entries(new), "entries a review page never shows"))
    for found_in, what in checks:
        if found_in:
            sys.exit(f"{new} contains {what} ({', '.join(found_in)}); remove them from the staged copy.")
    target = live_dir / new.name
    if (target.exists() or target.is_symlink()) and new.name not in removes:
        sys.exit(f"{target} already exists. List it under \"remove\" in {UNIT_FILE} if this unit replaces it.")
    return new

def links_leaving(folder):
    """Links inside `folder` that are absolute or point outside it; a copy kept in the history would not hold them."""
    real = folder.resolve()
    return [rel for rel in o.symlinks_in(folder)
            if os.path.isabs(os.readlink(folder / rel)) or not o.is_under((folder / rel).resolve(), real)]

def live_source(live_dir, name):
    d = live_dir / o.plain_name(name, f'"remove" entry')
    if not (d.exists() or d.is_symlink()):
        sys.exit(f"'{name}' is not in {live_dir}.")
    if not d.is_dir():
        sys.exit(f"{d} is not a skill folder (or a link to one); apply only takes skill folders out.")
    if name in o.OWN_SKILLS:
        sys.exit(f"{name} is part of miji and is not changed by apply.")
    if o.link_kind(d) == "submodule":
        sys.exit(f"{d} is a git submodule; miji leaves submodules alone.")
    leaving = [] if d.is_symlink() else links_leaving(d)
    if leaving:
        sys.exit(f"{d} has links pointing outside itself ({', '.join(leaving)}), which the copy kept in the "
                 "history could not "
                 "keep. Replace them with real files, or remove them, before applying.")
    return d

def inbox_item(home, name):
    p = home / "inbox" / o.plain_name(name, f'"inbox" entry')
    if not p.is_dir() or p.is_symlink():
        sys.exit(f"'{name}' is not a folder in {home / 'inbox'}.")
    return p

def unit_plan(home, live_dir, project, unit_id):
    stage = stage_folder(home, unit_id)
    spec = unit_spec(stage)
    removes = spec.get("remove", [])
    plan = {"id": unit_id, "stage": stage, "unit": stage / UNIT_FILE, "kind": spec["kind"],
            "restore_of": spec.get("restore_of"),
            "new": staged_skill(stage, live_dir, removes),
            "removes": [live_source(live_dir, n) for n in removes],
            "inbox": [inbox_item(home, n) for n in spec.get("inbox", [])]}
    touched = {*removes, *([plan["new"].name] if plan["new"] else [])}
    plan["edits"] = staged_edits(stage, project, home, live_dir, touched)
    manual = h.manual(home)
    check_kind(plan, manual)
    check_edited_skills_recorded(plan, live_dir, manual)
    return plan

def check_edited_skills_recorded(plan, live_dir, manual):
    """An edit to a skill in the manual goes on top of the version the history records. If someone changed it
    by hand since, that change has to be recorded first, or it would be held nowhere."""
    for name in touched_names(plan, live_dir):
        if name in manual and (live_dir / name).is_dir() and o.skill_digest(live_dir / name) != manual[name]:
            sys.exit(f"{name} has changed by hand since the history last recorded it. Record that first with "
                     f"`organizer.py observe --skill {name}`, then apply this unit.")

def check_kind(plan, manual):
    """The kind has to match what the unit does, where that is cheap to see."""
    kind, new, removes = plan["kind"], plan["new"], [d.name for d in plan["removes"]]
    sources = len(removes) + len(plan["inbox"])
    problem = None
    if kind == "archive":
        problem = ("an archive puts no skill live, but one is staged" if new else
                   f"an archive must list something under \"remove\" or \"inbox\" in {UNIT_FILE}" if not sources
                   else None)
    elif not new:
        problem = f"a {kind} puts one skill live, and none is staged"
    elif kind == "adoption":
        problem = ("an adoption takes exactly one source" if sources != 1 else
                   f"{removes[0]} is already in the manual, so changing it is an improvement"
                   if removes and removes[0] in manual else None)
    elif kind == "merge":
        problem = "a merge takes two or more sources" if sources < 2 else None
    elif kind == "improvement":
        problem = (f"an improvement replaces one skill in the manual with a new version of itself: list "
                   f"\"{new.name}\" alone under \"remove\"" if removes != [new.name] or len(plan["inbox"]) > 1 else
                   f"{new.name} is not in the manual; a skill that is not in it yet is adopted, not improved"
                   if new.name not in manual else None)
    elif kind == "restore":
        problem = ("a restore uses no inbox item and replaces at most the skill of the same name"
                   if plan["inbox"] or set(removes) - {new.name} else None)
    if problem:
        sys.exit(f"{plan['unit']}: kind \"{kind}\" does not fit this unit: {problem}.")

TOOL_CONFIG_FILES = {"opencode.json", "opencode.jsonc", ".mcp.json"}

name_key = o.name_key

def edit_rule_problem(parts, live_dir, touched):
    """Why an edit at these project-relative path parts is not allowed, or None. Edits never touch git's or a
    package manager's folders, a tool's config, or a tool's own folder at any depth, except a skill folder in
    LIVE that this unit neither replaces nor puts live and that is not one of miji's own."""
    keys = [name_key(p) for p in parts]
    odd = next((p for p in parts if p != p.rstrip(". ")), None)
    if odd:
        return f"the path part {odd!r} ends in a dot or space, which some systems ignore"
    skip = next((p for p, k in zip(parts, keys) if k in {name_key(n) for n in o.SKIP}), None)
    if skip:
        return f"{skip} is never edited; remove it from edits/"
    if keys[-1] in {name_key(n) for n in TOOL_CONFIG_FILES}:
        return f"{parts[-1]} is a tool's settings file, which miji never changes"
    dotdirs = {name_key(d) for d in o.PROJECT_DOTDIRS}
    in_live = keys[:2] == [name_key(live_dir.parent.name), name_key(live_dir.name)] and len(parts) >= 4
    tool_folder = next((p for i, (p, k) in enumerate(zip(parts, keys)) if k in dotdirs and not (in_live and i == 0)),
                       None)
    if tool_folder or (keys[0] in dotdirs and not in_live):
        return (f"{tool_folder or parts[0]} is a tool's own folder (settings, other skills folders); an edit there "
                "may only change a file inside a skill folder in the skills folder")
    if in_live and keys[2] in {name_key(n) for n in (*touched, *o.OWN_SKILLS)}:
        return (f"it is inside {parts[2]}, which this unit replaces or puts live, or which is miji's own; change "
                "that skill through the staged copy instead")
    return None

def check_edit_target(target, rel, project, home, live_dir, touched):
    parts = list(Path(rel).parts)
    for depth in range(len(parts), 0, -1):
        here = project.joinpath(*parts[:depth])
        if here.is_symlink():
            sys.exit(f"Edit {rel}: {here} is a symbolic link; edits are written only to real project files.")
        if depth < len(parts) and here.exists() and not here.is_dir():
            sys.exit(f"Edit {rel}: {here} is a file, so nothing can be written below it.")
    if any(o.is_under(target, root) for root in o.personal_roots()):
        sys.exit(f"Edit {rel} would land under a personal folder; miji never writes there.")
    if o.is_under(target, home):
        sys.exit(f"Edit {rel} would land inside HOME ({home}), which only miji's own commands write.")
    problem = edit_rule_problem(parts, live_dir, touched)
    if problem:
        sys.exit(f"Edit {rel} is refused: {problem}.")
    if target.exists() and not target.is_file():
        sys.exit(f"Edit {rel}: {target} exists and is not a file.")

def check_edit_mode(staged, target, rel):
    """An edit keeps the file it replaces executable or not; a new file may not be executable."""
    staged_exec = bool(staged.stat().st_mode & EXEC_BITS)
    target_exec = target.is_file() and bool(target.stat().st_mode & EXEC_BITS)
    if staged_exec != target_exec:
        sys.exit(f"Edit {rel}: the staged file is {'' if staged_exec else 'not '}executable and "
                 f"{'the file it replaces is' if target.is_file() and target_exec else 'the target is not'} "
                 "executable. Match the executable bit; a new file may not be executable.")

def staged_files(folder):
    """Every file under `folder`, nothing filtered out, refusing links."""
    links = o.symlinks_in(folder) + [(Path(d) / n).relative_to(folder).as_posix()
                                     for d, dirs, _ in os.walk(folder) for n in dirs if n in o.SKIP
                                     and (Path(d) / n).is_symlink()]
    if links:
        sys.exit(f"{folder} contains symbolic links ({', '.join(sorted(set(links)))}); stage each edit as a real file.")
    return sorted(Path(d) / n for d, _, files in os.walk(folder) for n in files)

def staged_edits(stage, project, home, live_dir, touched):
    """The files in staging/<id>/edits/, each the new version of the project file at the same relative path."""
    folder = stage / "edits"
    if folder.is_symlink():
        sys.exit(f"{folder} is a symbolic link; stage edits in a real folder.")
    if not folder.is_dir():
        return []
    edits = []
    for f in staged_files(folder):
        rel = f.relative_to(folder)
        target = project / rel
        check_edit_target(target, rel.as_posix(), project, home, live_dir, touched)
        check_edit_mode(f, target, rel.as_posix())
        edits.append({"path": rel.as_posix(), "staged": f, "target": target})
    return edits

# ---------- approval ----------

def latest_review(home, rid):
    """(round, record) of the newest page built for this review id."""
    rounds = [(int(m.group(1)), p) for p in (home / "reviews").glob(f"{rid}-r*.json")
              if (m := re.fullmatch(rf"{re.escape(rid)}-r(\d+)\.json", p.name))]
    if not rounds:
        sys.exit(f"No review page was built for '{rid}'. Run the review first.")
    n, path = max(rounds)
    try:
        return n, json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON ({e}). Build a new round.")

HEADER = re.compile(r"MIJI REVIEW (\S+) round (\d+)(?: nonce (\S+))?")

def feedback_problem(lines, rid, n, nonce):
    """Why these feedback lines do not approve round n of rid, or None when they do."""
    head = HEADER.fullmatch(lines[0]) if lines else None
    new_round = f"Build a new round (--round {n + 1}) and have the person approve it."
    if not head or head.group(1, 2) != (rid, str(n)):
        return f"it is not a feedback block for '{rid}' round {n}."
    if head.group(3) is None:
        return ("its first line has no nonce, so it cannot be tied to the page. If the person answered in chat "
                f"after seeing the content, record it with `organizer.py feedback --home HOME --id {rid} --round {n} "
                "--decision approved`; otherwise have them use the page.")
    if head.group(3) != nonce:
        return f"it came from an earlier build of the page, and feedback on that does not count. {new_round}"
    if lines[1:2] != ["DECISION: approved"]:
        return f"the decision is not approved ({lines[1] if len(lines) > 1 else 'none'})."
    if any(l.startswith("GENERAL:") for l in lines):
        return ("the approval carries a general note, which may ask for a change. Resolve the note with the person, "
                f"then build a new round (--round {n + 1}) for a clean approval.")
    return None

def check_approved(home, rid):
    """The latest round's feedback approves, came from that very build of the page (its nonce), and has no note."""
    n, record = latest_review(home, rid)
    fb = home / "reviews" / f"{rid}-r{n}.feedback.txt"
    if not fb.is_file():
        sys.exit(f"No feedback recorded for review '{rid}' round {n}, the latest page built (expected {fb}).")
    lines = [l.strip() for l in fb.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    problem = feedback_problem(lines, rid, n, record.get("nonce"))
    if problem:
        sys.exit(f"Review '{rid}' round {n} is not approved: {problem}")
    return n, record, ("chat" if "SOURCE: chat" in lines else "page")

def check_shown(record, n, must_show):
    """Every file on the page is still as shown, and every file in `must_show` was on the page."""
    shown = record.get("files", {})
    changed = sorted(p for p, h in shown.items() if o.file_sha(Path(p)) != h)
    if changed:
        sys.exit("Changed since the review page was built: " + ", ".join(changed) +
                 f". Build a new round (--round {n + 1}) so the person sees what will really be applied.")
    missing = sorted(str(p) for p in must_show if str(p.resolve()) not in shown)
    if missing:
        sys.exit("Not shown on the review page: " + ", ".join(missing) +
                 f". Add each with --doc, --diff, --added or --removed and build a new round (--round {n + 1}).")

def review_approval(home, unit_id, review, plan):
    rid, unit_rid = o.review_id(review), o.review_id(unit_id)
    if rid not in (unit_rid, f"{unit_rid}-diff"):
        sys.exit(f"Review '{rid}' does not belong to unit '{unit_id}': apply on '{unit_rid}-diff' (or '{unit_rid}' "
                 "for an archive unit's one review).")
    n, record, source = check_approved(home, rid)
    must = [plan["unit"], *(e["staged"] for e in plan["edits"]), *(e["target"] for e in plan["edits"]
                                                                       if e["target"].is_file())]
    if plan["new"]:
        must += [*o.files_of(plan["new"]), *(f for d in plan["removes"] if not d.is_symlink() for f in o.files_of(d))]
    check_shown(record, n, must)
    return {"kind": "review", "review": rid, "round": n, "nonce": record.get("nonce"), "recorded_from": source}

def is_local(item):
    record = o.read_origin(o.origin_path(item.parent, item.name))
    return bool(record) and record.get("is_local") is True

def name_line_index(text):
    """Index of the frontmatter `name:` line, the one line a rename may rewrite outright; None if absent."""
    lines = text.lstrip(o.BOM).split("\n")
    end = o.frontmatter_end(lines)
    return next((i for i in range(1, end) if lines[i].startswith("name:")), None) if end else None


def name_pattern(name):
    """Where an old name may be read as the new one. A name of several parts (code-review) is unlikely to be
    an ordinary word, so any whole-word use counts. A one-word name (plan, not) counts only where it is marked
    as a name: a command (/plan, with only the line start, whitespace, an opening bracket or a backtick before
    the slash), a path part between two slashes after a word-character part (skills/plan/, never ://plan or
    ~/plan), in backticks, followed by the word skill, or a whole heading (# plan, in any letter case). In plain
    prose, quotes included (and/or, the plan's scope, "plan"), it is left as the word it probably is."""
    word, before, after = re.escape(name), r"(?<![\w-])", r"(?![\w-])"
    if not name.isalpha():
        return f"{before}{word}{after}"
    command = rf"(?<=/)(?<![^\s(\[{{`]/){word}{after}"
    path_part = rf"(?<=[\w.-]/){word}(?=/)"
    ticked = rf"(?<=`){word}{after}|{before}{word}(?=`)"
    return rf"{command}|{path_part}|{ticked}|{before}{word}(?=\s+skill\b)|(?<=# )(?i:{word})(?=\s*$)"

def rename_only(old_text, new_text, old_names, new_name, name_line=None):
    """True when the texts match once every old name (see name_pattern) is read as the new one, apart from the
    frontmatter name line (index `name_line`), which may become `name: <new>`, keeping its line ending."""
    a, b = old_text.split("\n"), new_text.split("\n")
    names = re.compile("|".join(name_pattern(n) for n in sorted(old_names)))
    renamed = lambda x: f"name: {new_name}" + ("\r" if x.endswith("\r") else "")
    return len(a) == len(b) and all(
        names.sub(new_name, x) == names.sub(new_name, y) or (i == name_line and y == renamed(x))
        for i, (x, y) in enumerate(zip(a, b)))

def old_names_of(src):
    """The source's folder name and frontmatter name, plus, for a local transfer whose record matches the
    inbox folder (`foo` came in as `miji-foo`), the folder it came from. Nothing else, however the record reads."""
    meta_name = o.frontmatter((src / "SKILL.md").read_text(encoding="utf-8", errors="replace")).get("name")
    names = {src.name, meta_name}
    origin = o.read_origin(o.origin_path(src.parent, src.name)) or {}
    came_from = Path(str(origin.get("source", ""))).name
    if origin.get("is_local") is True and came_from and src.name in (came_from, o.TRANSFER_PREFIX + came_from):
        names.add(came_from)
    return {n for n in names if n}

def same_but_renamed(x_path, y_path, rel, old_names, new_name):
    if (x_path.stat().st_mode ^ y_path.stat().st_mode) & EXEC_BITS:
        return False
    x, y = x_path.read_bytes(), y_path.read_bytes()
    if x == y:
        return True
    try:
        old_text, new_text = x.decode("utf-8"), y.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if rel != "SKILL.md":
        return rename_only(old_text, new_text, old_names, new_name)
    old_text, new_text = (o.unstamped(t.encode("utf-8")).decode("utf-8") for t in (old_text, new_text))
    return rename_only(old_text, new_text, old_names, new_name, name_line_index(old_text))

def not_a_rename(src, new):
    """Files of the staged skill that differ from the source by more than the rename, mode included."""
    old_names = old_names_of(src)
    before = {p.relative_to(src).as_posix(): p for p in o.files_of(src)}
    after = {p.relative_to(new).as_posix(): p for p in o.files_of(new)}
    bad = sorted(set(before) ^ set(after))
    bad += [rel for rel in sorted(set(before) & set(after))
            if not same_but_renamed(before[rel], after[rel], rel, old_names, new.name)]
    return bad

def chat_restore(home, plan, quote):
    """A yes in chat covers a restore only of a version an approved unit put in the manual, unchanged."""
    new, origin = plan["new"], plan["restore_of"] or {}
    if origin.get("renamed_from"):
        sys.exit(f"{new.name} was restored from {origin['renamed_from']}, a version from before it joined the "
                 "manual, so it needs both reviews: pass --review.")
    if o.skill_digest(new) not in h.reviewed_versions(home, new.name):
        sys.exit(f"{new.name} as staged is not a version an approved unit put in the manual (a changed or "
                 "partial version, one recorded only by an observed hand edit, or one that was never adopted). "
                 "Keep the kind `restore` and take it through both reviews with --review.")
    return {"kind": "chat", "quote": quote, "restore_of": plan["restore_of"]}

def chat_approval(home, plan, quote, edits_quote):
    """A yes in chat covers a simple adoption (one local source, renamed, nothing else changed) or a restore of
    a version an approved unit left, unchanged. Edits to other files need their own yes."""
    if plan["kind"] not in ("adoption", "restore"):
        sys.exit(f"A yes in chat covers one adoption or one exact restore; a {plan['kind']} needs approval on "
                 "a review page, so pass --review.")
    if plan["edits"] and not edits_quote:
        sys.exit("This unit edits other files (" + ", ".join(e["path"] for e in plan["edits"]) + "). The yes to "
                 "the skill does not cover them: show the person each exact edit, and pass their yes with "
                 "--edits-approved-in-chat QUOTE.")
    approval = chat_restore(home, plan, quote) if plan["kind"] == "restore" else rename_approval(home, plan, quote)
    return {**approval, "edits_quote": edits_quote} if plan["edits"] else approval

def rename_approval(home, plan, quote):
    new, sources = plan["new"], plan["removes"] + plan["inbox"]
    if len(sources) != 1:
        sys.exit(f"A yes in chat covers exactly one skill being adopted; {UNIT_FILE} lists {len(sources)}. "
                 "Several sources make it a merge, which takes the full path.")
    src, same_name = sources[0], home / "inbox" / new.name
    if same_name.exists() and src != same_name:
        sys.exit(f"{same_name} is in the inbox under the staged name; list it under \"inbox\" in {UNIT_FILE}.")
    if src in plan["inbox"] and not is_local(src):
        sys.exit(f"{src.name} has no origin record saying it is local (fetched, forged, or unknown), "
                 "so it takes the full path, not a yes in chat.")
    changed = not_a_rename(src, new)
    if changed:
        sys.exit(f"A yes in chat covers only a rename, and these staged files differ from {src} by more: "
                 f"{', '.join(changed)}. Changed text takes the full path.")
    return {"kind": "chat", "quote": quote, "source": str(src)}

# ---------- carrying the unit out ----------

STEPS = ("removed the old skills", "placed the new skill", "wrote the edits", "kept the inbox items",
         "kept the unit", "kept the reviews")

def do_step(step, plan, live_dir, entry, home, approval):
    if step == STEPS[0]:
        for d in plan["removes"]:
            if d.is_symlink():
                d.unlink()
            else:
                shutil.rmtree(d)
    elif step == STEPS[1] and plan["new"]:
        shutil.move(str(plan["new"]), str(live_dir / plan["new"].name))
    elif step == STEPS[2]:
        for e in plan["edits"]:
            e["target"].parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(e["staged"], e["target"])  # content only: the target keeps its own mode
    elif step == STEPS[3]:
        for item in plan["inbox"]:  # already copied into the entry and checked
            shutil.rmtree(item)
            o.origin_path(item.parent, item.name).unlink(missing_ok=True)
    elif step == STEPS[4]:
        shutil.move(str(plan["stage"]), str(entry / "unit"))
    elif step == STEPS[5]:
        consume_review(home, plan["id"], entry)

def consume_review(home, unit_id, entry):
    """Move the unit's review pages and feedback into the entry: its own review ids exactly, <id>, <id>-spec
    and <id>-diff, so the record of both approvals is in the history and neither can be used again. Another
    unit whose id merely starts with this one keeps its reviews."""
    ids = "|".join(re.escape(o.review_id(unit_id) + s) for s in ("", "-spec", "-diff"))
    files = [p for p in (home / "reviews").glob("*") if re.fullmatch(rf"(?:{ids})-r\d+\..+", p.name)]
    if files:
        (entry / "reviews").mkdir(exist_ok=True)
    for p in files:
        shutil.move(str(p), str(entry / "reviews" / p.name))

def touched_names(plan, live_dir):
    """Live skills whose files an edit changes (a neighbour's sharpened description). The edit rules allow only
    <dotdir>/skills/<skill>/... inside a tool folder, so the skill is the third path part."""
    live_keys = [name_key(live_dir.parent.name), name_key(live_dir.name)]
    return sorted({Path(e["path"]).parts[2] for e in plan["edits"]
                   if [name_key(p) for p in Path(e["path"]).parts[:2]] == live_keys})

def skill_digests(names, live_dir):
    return {n: o.skill_digest(live_dir / n) for n in names if (live_dir / n).is_dir()}

def carry_out(plan, live_dir, entry, home, approval, record):
    for step in STEPS:
        try:
            do_step(step, plan, live_dir, entry, home, approval)
        except OSError as e:
            sys.exit(f"apply stopped part way, at \"{step}\": {e}. {entry / h.ENTRY_FILE} still says 'started' "
                     f"and lists the steps done: {', '.join(record['steps_done']) or 'none'}. Everything this unit "
                     f"touches is in {entry}: before/ holds every old version and after/ every new one. Finish the "
                     "remaining steps by hand from there, or put the old versions back, then run scan --record.")
        record["steps_done"].append(step)
        h.save_record(entry, record)

def entry_key(plan, approval, previous):
    staged = o.digest(plan["new"]) if plan["new"] else ""
    return json.dumps([plan["unit"].read_text(encoding="utf-8"), staged, approval, previous], sort_keys=True)

def cmd_apply(a):
    """Put one approved unit live: check everything, record the whole before and after, then swap."""
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    project = Path(os.path.abspath(Path(a.live).expanduser())).parent.parent
    plan = unit_plan(home, live_dir, project, a.id)
    if a.edits_approved_in_chat and not a.approved_in_chat:
        sys.exit("--edits-approved-in-chat goes with --approved-in-chat; with --review the page covers the edits.")
    approval = chat_approval(home, plan, a.approved_in_chat, a.edits_approved_in_chat) if a.approved_in_chat \
        else review_approval(home, a.id, a.review, plan)
    had_cache, previous = o.load_cache(home) is not None, h.last_complete(home)
    touched = touched_names(plan, live_dir)
    entry = h.new_entry(home, a.id, entry_key(plan, approval, previous))
    try:
        copies = h.record_before_and_after(plan, entry)
    except OSError as e:
        sys.exit(f"Could not record the unit in {entry} ({e}); nothing live was changed.")
    record = {"format": h.FORMAT, "entry": entry.name, "id": a.id, "kind": plan["kind"], "state": "started",
              "previous": previous, "started": h.precise_now(), "approval": approval,
              "added": plan["new"] and plan["new"].name,
              "removed": [d.name for d in plan["removes"]], "inbox": [p.name for p in plan["inbox"]],
              "restore_of": plan["restore_of"], **copies, "touched_before": skill_digests(touched, live_dir),
              "steps_done": []}
    h.save_record(entry, record)
    carry_out(plan, live_dir, entry, home, approval, record)
    record = {**record, "state": "complete", "completed": h.precise_now(),
              "touched_after": skill_digests(touched, live_dir)}
    h.save_record(entry, record)
    o.refresh_cache(home, live_dir, seed_all=not had_cache)
    json.dump(record, sys.stdout, indent=1)
    print()

def add_apply_parser(sub):
    p = sub.add_parser("apply", help="put one approved unit live")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", required=True, help=f"the unit; its folder is HOME/staging/ID, with {UNIT_FILE}")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--review", help="the review id (ID or ID-something) whose latest round must be approved")
    how.add_argument("--approved-in-chat", metavar="QUOTE",
                     help="a simple adoption or an exact restore: the person's yes, quoted")
    p.add_argument("--edits-approved-in-chat", metavar="QUOTE",
                   help="with --approved-in-chat: the person's separate yes to the exact edits of other files")
    p.set_defaults(fn=cmd_apply)
