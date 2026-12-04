"""miji apply: put one approved unit live. Python 3 stdlib only.

Imported by organizer.py, which provides the `apply` command; run it as `organizer.py apply`.
The unit is MIJIDIR/staging/<id>/ (MIJIDIR is the folder given as --home):
UNIT.json (its kind, what it removes and uses up), the staged skill if any,
edits/ (new versions of other project files, at their project-relative paths), and the spec. Everything is checked
before anything changes; nothing waits on test results (ADR 0008), which the entry keeps when the page showed them. Then the whole before and after goes into a new history entry
and is checked there before anything live is removed, and the entry says how far apply got.
"""
import json, os, re, shutil, sys
from datetime import datetime
from pathlib import Path

import flow as fl
import history as h
import observations as obs
import pages as pg
import results as res
import shown_results as sr
import organizer as o
from renames import EXEC_BITS, not_a_rename

UNIT_FILE = "UNIT.json"
UNIT_KEYS = ("kind", "remove", "inbox", "restore_of", "transform", "keeps_two", "returned", "batch", "addresses",
             "accepted_callers")
KINDS = ("adoption", "merge", "improvement", "archive", "restore")
ONE_PAGE_MAX_LINES = 60  # a skill drafted with the person may show spec and exact text on one page below this

# ---------- the unit ----------

def stage_folder(home, unit_id):
    root = home / "staging"
    stage = root / o.unit_id(unit_id)
    if stage.is_symlink():
        sys.exit(f"{stage} is a symbolic link; a unit is staged in a real folder inside MIJIDIR/staging.")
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
    check_callers_key(path, data)
    if not isinstance(data.get("transform", False), bool):
        sys.exit(f'{path}: "transform" is true or false.')
    if data["kind"] == "archive" and stage.name.endswith(o.REVIEW_SUFFIXES):
        sys.exit(f"{stage.name}: an archive's one review is its id, and an id ending in -spec or -diff names another "
                 "unit's review. Stage the archive under another id.")
    if data.get("returned", False) not in (True, False) or (data.get("returned") and data["kind"] != "archive"):
        sys.exit(f'{path}: "returned": true marks an archive of live skills that came back, and nothing else.')
    return data

def check_callers_key(path, data):
    """accepted_callers: each name whose callers the person accepts will stop working, with their reason, in their
    words, on the unit's page."""
    named = lambda x: (isinstance(x, dict) and set(x) == {"name", "reason"} and isinstance(x["name"], str)
                       and res.real_reason(x["reason"]))
    items = data.get("accepted_callers", [])
    if not isinstance(items, list) or not all(named(x) for x in items):
        sys.exit(f'{path}: "accepted_callers" is a list of {{"name": ..., "reason": <the person\'s reason, in a '
                 "sentence: three different words, or six letters in a script written without spaces>}.")

def skip_entries(folder):
    """Relative paths of entries named like .git or node_modules: review pages never show them."""
    return sorted((Path(d) / n).relative_to(folder).as_posix()
                  for d, dirs, files in os.walk(folder) for n in dirs + files if n in o.SKIP)

def staged_skill(stage, live_dir, removes, kind=None):
    import stage_cmd
    stage_cmd.refuse_set_aside(stage)
    found = [d for d in sorted(stage.iterdir()) if d.name != "edits" and (d / "SKILL.md").is_file()]
    if len(found) > 1:
        sys.exit(f"{stage} holds more than one skill folder; a unit puts at most one skill live.")
    if not found:
        return None
    new = found[0]
    if new.is_symlink():
        sys.exit(f"{new} is a symbolic link; stage a real copy of the skill.")
    if not (new.name.startswith(o.ADOPTED_PREFIX) and o.valid_skill_name(new.name)):
        sys.exit(f"Staged folder '{new.name}' must be a valid fa-<name>: every skill in the manual is fa-<name>, "
                 "and miji- names belong to miji's own skills.")
    if o.frontmatter((new / "SKILL.md").read_text(encoding="utf-8", errors="replace")).get("name") != new.name:
        sys.exit(f"The frontmatter name in {new}/SKILL.md must be '{new.name}'.")
    kept = [x for x in skip_entries(new) if kind != "restore" or set(Path(x).parts) & o.JUNK]  # a restore puts back
    checks = ((o.symlinks_in(new), "symbolic links"), (kept, "entries a review page never shows"))  # what was kept
    for found_in, what in checks:
        if found_in:
            sys.exit(f"{new} contains {what} ({', '.join(found_in)}); remove them from the staged copy.")
    target = live_dir / new.name
    if (target.exists() or target.is_symlink()) and new.name not in removes:
        if kind == "adoption":
            sys.exit(f"{target} already exists, so this skill cannot be adopted as {new.name}. Choose another fa- "
                     "name with the person (another name takes the review pages), or merge the two into one "
                     "skill (a unit of kind \"merge\").")
        sys.exit(f"{target} already exists. List it under \"remove\" in {UNIT_FILE} if this unit replaces it.")
    return new

def links_leaving(folder):
    """Links inside `folder` that are absolute or point outside it; a copy kept in the history would not hold them."""
    real = folder.resolve()
    return [rel for rel in o.symlinks_in(folder)
            if os.path.isabs(os.readlink(folder / rel)) or not o.is_under((folder / rel).resolve(), real)]

def live_source(live_dir, name):
    d = live_dir / o.plain_name(name, '"remove" entry')
    if not (d.exists() or d.is_symlink()):
        sys.exit(f"'{name}' is not in {live_dir}.")
    if not d.is_dir():
        sys.exit(f"{d} is not a skill folder (or a link to one); apply only takes skill folders out.")
    if name in o.OWN_SKILLS:
        sys.exit(f"{name} is part of miji and is not changed by apply.")
    if not (d / "SKILL.md").is_file():
        where = f" (a link now leading to {d.resolve()})" if d.is_symlink() else ""
        sys.exit(f"{d}{where} holds no SKILL.md, so it is not the skill the unit was staged from. Nothing was "
                 "changed; stage the unit again from what is there now.")
    if o.link_kind(d) == "submodule":
        sys.exit(f"{d} is a git submodule; miji leaves submodules alone.")
    leaving = [] if d.is_symlink() else links_leaving(d)
    if leaving:
        sys.exit(f"{d} has links pointing outside itself ({', '.join(leaving)}), which the copy kept in the "
                 "history could not "
                 "keep. Replace them with real files, or remove them, before applying.")
    return d

def inbox_item(home, name):
    p = home / "inbox" / o.plain_name(name, '"inbox" entry')
    if not p.is_dir() or p.is_symlink():
        sys.exit(f"'{name}' is not a folder in {home / 'inbox'}.")
    return p

def unit_plan(home, live_dir, project, unit_id):
    stage = stage_folder(home, unit_id)
    sr.refuse_linked_evidence(stage)
    spec = unit_spec(stage)
    removes = spec.get("remove", [])
    plan = {"id": unit_id, "stage": stage, "unit": stage / UNIT_FILE, "kind": spec["kind"],
            "restore_of": spec.get("restore_of"), "transform": spec.get("transform") is True, "keeps_two": spec.get("keeps_two"),
            "returned": spec.get("returned") is True, "batch": spec.get("batch"), "addresses": spec.get("addresses"),
            "accepted_callers": spec.get("accepted_callers", []), "live_dir": live_dir,
            "new": staged_skill(stage, live_dir, removes, spec["kind"]),
            "removes": [live_source(live_dir, n) for n in removes],
            "inbox": [inbox_item(home, n) for n in spec.get("inbox", [])]}
    if plan["kind"] in ("adoption", "merge", "improvement"):  # stage refuses these first; this is the backstop
        for d in plan["removes"]:
            o.refuse_not_adoptable(d, own_repository_ok=True)
        for item in plan["inbox"]:
            o.refuse_not_adoptable(item)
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
    keys = lambda path: [name_key(x) for x in Path(os.path.abspath(path)).parts]
    named = keys(Path(project) / live_dir.parent.name / live_dir.name)  # by name, letter case ignored
    if o.is_under(target, live_dir) and keys(target)[:len(named)] != named:
        sys.exit(f"Edit {rel} reaches the skills folder through a link (such as a linked target's folder); edits are "
                 "written only through the skills folder's own path.")
    if any(o.is_under(target, root) for root in o.personal_roots()):
        sys.exit(f"Edit {rel} would land under a personal folder; miji never writes there.")
    if o.is_under(target, home):
        sys.exit(f"Edit {rel} would land inside MIJIDIR ({home}), which only miji's own commands write.")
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
        if target.is_file() and target.read_bytes() == f.read_bytes():
            sys.exit(f"Edit {rel.as_posix()} changes nothing: it is the file it would replace. Remove it from edits/.")
        edits.append({"path": rel.as_posix(), "staged": f, "target": target})
    return edits

# ---------- approval ----------

def latest_review(home, rid):
    """(round, record) of the newest page built for this review id."""
    rounds = o.review_rounds(o.review_dir(home, rid))
    if not rounds:
        sys.exit(f"No review page was built for '{rid}'. Run the review first.")
    n = max(rounds)
    path = rounds[n]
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
                f"after seeing the content, record it with `organizer.py feedback --home MIJIDIR --id {rid} --round {n} "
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
    fb = o.review_dir(home, rid) / f"r{n}.feedback.txt"
    if not fb.is_file():
        sys.exit(f"No feedback recorded for review '{rid}' round {n}, the latest page built (expected {fb}).")
    lines = [l.strip() for l in fb.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    problem = feedback_problem(lines, rid, n, record.get("nonce"))
    if problem:
        sys.exit(f"Review '{rid}' round {n} is not approved: {problem}")
    return n, record, ("chat" if "SOURCE: chat" in lines else "page")

def shown_on(record, path, project):
    files = record.get("files", {})
    return o.record_path(path, project) in files or str(Path(path).resolve()) in files

def check_shown(record, n, must_show, rid, project, may_change=()):
    """Every file on the page is still as shown (its content and its executable bit), and every file in `must_show`
    was on the page. `may_change` are files a pure rename edit rewrites, which apply makes again from what is live
    (caller_edits)."""
    listed = record.get("executable", [])  # edited by hand into anything but a list of names: none is executable
    shown = record.get("files", {})
    executable = set(listed) if isinstance(listed, list) and all(isinstance(p, str) for p in listed) else set()
    differs = lambda p, h: (o.file_sha(o.recorded_path(p, project)) != h
                            or (p in executable) != o.is_executable(o.recorded_path(p, project)))
    changed = sorted(p for p, h in shown.items() if p not in may_change and differs(p, h))
    if changed:
        sys.exit(f"Changed since review '{rid}' round {n} was built: " + ", ".join(changed) +
                 f". Build a new round of '{rid}' (--round {n + 1}) so the person sees what will really be applied.")
    missing = sorted(str(p) for p in must_show if not shown_on(record, p, project))
    if missing:
        sys.exit(f"Not shown on review '{rid}': " + ", ".join(missing) +
                 f". Add each with --doc, --diff, --added or --removed and build a new round (--round {n + 1}).")

def review_approval(home, unit_id, review, plan):
    rid, unit_rid = o.review_id(review), o.review_id(unit_id)
    if rid == unit_rid and (plan["kind"] != "archive" or rid not in o.review_ids(unit_rid)):
        sys.exit(f"Review '{rid}' is not this unit's: a {plan['kind']} applies on '{unit_rid}-diff'.")
    if rid not in (unit_rid, f"{unit_rid}-diff"):
        sys.exit(f"Review '{rid}' does not belong to unit '{unit_id}': apply on '{unit_rid}-diff' (or '{unit_rid}' "
                 "for an archive unit's one review).")
    n, record, source = check_approved(home, rid)
    renamed = pg.rename_only_page(plan)
    project = o.project_of(home)
    import added as ad
    must = [plan["unit"], *shown_callers(plan), *ad.must_show(home, plan), *(e["staged"] for e in plan["edits"]),
            *(e["target"] for e in plan["edits"] if e["target"].is_file())]
    if renamed:  # the original as it arrived, where it came from, the overlap; the staged copy differs only by the rename
        overlap = overlap_evidence(home, plan)
        must += pg.rename_only_shows(plan)
        pg.check_rename_diff(record, plan, rid, n, project)
    elif plan["new"]:
        must += [*o.files_of(plan["new"]), *(f for d in plan["removes"] if not d.is_symlink() for f in o.files_of(d))]
    if plan["transform"]:  # the page shows the originals beside the transformed skill, and the suggestions
        must += pg.transform_shows(plan)
    import caller_edits as ce
    evidence = sr.evidence_paths(plan, project)  # results are evidence, not approved text: never "changed since"
    check_shown(record, n, must, rid, project, ce.may_change(plan, project, plan.get("remade_copy", set())) | evidence)
    ad.check_unit(home, plan)
    check_merge_accounting(plan)
    # Results inform and never block: the entry keeps what the approved page showed of them.
    shown = lambda p: record.get("files", {}).get(o.record_path(p, project))
    tests = sr.approval(home, plan, plan["live_dir"], h.manual(home), shown, f"reviews/{rid}/r{n}-shown")
    if renamed:
        spec = {"spec": "none: a source skill only renamed, nothing written", "overlap": overlap}
    elif transform_one_page(plan):
        spec = {"spec": "transform: the standard shape is the spec"}  # one page: the original beside the rewrite
    else:
        spec = spec_gate(home, plan, record)
    # How long each page was open stays in the git-ignored local folder, never in the committed history.
    plan["page_seconds"] = {rid: page_seconds(record),
                            **({spec["spec_review"]: spec.pop("spec_seconds")} if "spec_review" in spec else {})}
    return {"kind": "review", "review": rid, "round": n, "nonce": record.get("nonce"), "recorded_from": source,
            **({"ignored_notice": record["ignored_notice"]} if record.get("ignored_notice") else {}), **spec, **tests}

def shown_callers(plan):
    import callers
    page = plan["stage"] / callers.PAGE_FILE
    return [page] if page.is_file() else []

def check_merge_accounting(plan):
    if plan["kind"] != "merge":
        return
    import reviews as rv
    missing = rv.unaccounted(plan["stage"], {"remove": [d.name for d in plan["removes"]],
                                             "inbox": [p.name for p in plan["inbox"]]})
    if missing:
        sys.exit(f"SPEC.md does not account for {', '.join(missing)}. {rv.ACCOUNTING_FORM} Then build the spec "
                 "review again.")

def transform_one_page(plan):
    """A transform adoption that edits no other file is approved on one page, the rewrite beside its original: the
    standard shape is the spec (ADR 0006). Anything more (edits, an update, a merge) takes its spec review."""
    transformed = plan["transform"] and plan["kind"] == "adoption" and not pg.rename_only_page(plan)
    return transformed and not plan["edits"]

def page_seconds(record):
    """How long the page was open before it was answered, when it was served by the tool; else None."""
    try:
        start, end = (datetime.strptime(record[k], "%Y-%m-%dT%H:%M:%S.%fZ") for k in ("served_at", "answered_at"))
    except (KeyError, TypeError, ValueError):
        return None
    return round((end - start).total_seconds(), 1)

ONE_PAGE_RULE = (f"spec and exact text may share one page only for a skill drafted with the person (origin "
                 f"`forged`), adopted from the inbox, removing nothing live, editing no other file, and consisting of "
                 f"SKILL.md alone, under {ONE_PAGE_MAX_LINES} lines")

def one_page_allowed(plan):
    if plan["kind"] != "adoption" or plan["removes"] or len(plan["inbox"]) != 1 or plan["edits"]:
        return False
    origin = o.read_origin(o.origin_path(plan["inbox"][0].parent, plan["inbox"][0].name)) or {}
    files = [p.relative_to(plan["new"]).as_posix() for p in o.files_of(plan["new"])]
    lines = len((plan["new"] / "SKILL.md").read_text(encoding="utf-8", errors="replace").splitlines())
    return origin.get("origin") == "forged" and files == ["SKILL.md"] and lines < ONE_PAGE_MAX_LINES

def spec_gate(home, plan, record):
    """A unit that writes text needs its intent approved too: its own spec review `<id>-spec`, cleanly
    approved, showing SPEC.md and unchanged since; or, for a small skill drafted with the person, SPEC.md shown
    on the diff page itself. An archive writes no text and has its one review."""
    if plan["kind"] == "archive":
        return {}
    spec_file = plan["stage"] / "SPEC.md"
    on_page = spec_file.is_file() and shown_on(record, spec_file, o.project_of(home))
    if on_page and one_page_allowed(plan):
        return {"spec": "on the diff review page"}
    rid = f"{o.review_id(plan['id'])}-spec"
    if not o.review_rounds(o.review_dir(home, rid)):
        why = f" One page is refused here: {ONE_PAGE_RULE}." if on_page else ""
        sys.exit(f"No spec review `{rid}` was built for this unit.{why} Show SPEC.md on its own review page and "
                 "have the person approve it before the diff review.")
    n, spec_record, _ = check_approved(home, rid)
    check_shown(spec_record, n, [spec_file], rid, o.project_of(home), sr.evidence_paths(plan, o.project_of(home)))
    return {"spec_review": rid, "spec_round": n, "spec_seconds": page_seconds(spec_record)}

is_local = pg.is_local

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

def chat_approval(home, plan, quote, edits_quote, risk=None):
    """A yes in chat covers a simple adoption (one local source, renamed, nothing else changed, with overlap
    evidence) or a restore of a version an approved unit left, unchanged. Edits to other files need their own
    yes, and edits into a skill of the manual need a page."""
    if plan["keeps_two"] is not None:
        sys.exit("\"keeps_two\" in UNIT.json is the person's reason for keeping two skills on one stage, and it is "
                 "shown on the unit's page: pass --review.")
    import callers
    if plan["accepted_callers"]:
        sys.exit("\"accepted_callers\" in UNIT.json is the person's acceptance that lines stop working; it is shown on "
                 "the unit's page and approved there, never by a word in chat: pass --review.")
    if plan["kind"] == "archive" and plan["returned"]:
        import returned
        return returned.chat_approval(home, plan, quote)
    if plan["kind"] not in ("adoption", "restore"):
        sys.exit(f"A yes in chat covers one adoption or one exact restore; a {plan['kind']} needs approval on "
                 "a review page, so pass --review.")
    callers_only = callers.renames_only(home, plan["live_dir"], plan)  # the rename's own rewrites: the yes covers them
    in_manual = [] if callers_only else sorted(set(touched_names(plan, plan["live_dir"])) & set(h.manual(home)))
    if in_manual:
        sys.exit(f"This unit edits {', '.join(in_manual)}, which {'is' if len(in_manual) == 1 else 'are'} in the "
                 "manual. An edit to a skill of the manual is not approved by a word in chat: put the unit on a "
                 "review page (spec, then diff) and pass --review.")
    if plan["edits"] and not edits_quote and not callers_only:
        sys.exit("This unit edits other files (" + ", ".join(e["path"] for e in plan["edits"]) + "). The yes to "
                 "the skill does not cover them: show the person each exact edit, and pass their yes with "
                 "--edits-approved-in-chat QUOTE.")
    if plan["kind"] == "restore":
        approval = chat_restore(home, plan, quote)
    else:
        approval = {**rename_approval(home, plan, quote), "overlap": overlap_evidence(home, plan)}
    if risk:
        approval = {**approval, "risk": risk[0], "risk_acknowledged": risk[1]}
    if callers_only and not edits_quote:
        return {**approval, "edits": "the rename's own rewrites of its callers, listed in the question"}
    return {**approval, "edits_quote": edits_quote} if plan["edits"] else approval

OVERLAP_FILE = "OVERLAP.json"
VERDICTS = ("distinct", "adjacent", "partial", "duplicate", "supersedes", "conflict")

def overlap_evidence(home, plan):
    """The two skills closest to the one adopted on a yes (fewer only if the project has fewer), each with the
    verdict and one line of evidence: the line the yes question showed. Anything but `distinct` is not simple."""
    path = plan["stage"] / OVERLAP_FILE
    if not path.is_file():
        sys.exit(f"An adoption on a yes, or a source skill only renamed, needs {path}: {OVERLAP_FORM}. The yes question or "
                 "the page shows each evidence line.")
    sources = {d.name for d in plan["removes"]} | {p.name for p in plan["inbox"]} | {plan["new"].name}
    try:
        closest = json.loads(path.read_text(encoding="utf-8"))["closest"]
    except (ValueError, KeyError, TypeError) as e:
        sys.exit(f"{path} is not overlap evidence ({e}). Write it as {OVERLAP_FORM}.")
    return check_closest(path, closest, other_skills(home, plan["live_dir"], sources))

OVERLAP_FORM = ('{"closest": [{"skill": <name>, "verdict": <verdict>, "evidence": <one line>}, ...]}, the two closest '
                "skills (in the manual or pending) by what they do")

def other_skills(home, live_dir, leave_out):
    """Every skill live or in the inbox but these (and miji's own): what overlap evidence may name."""
    roots = [r for r in (live_dir, home / "inbox") if r.is_dir()]
    return {d.name for r in roots for d in r.iterdir()
            if (d / "SKILL.md").is_file() and d.name not in leave_out and d.name not in o.OWN_SKILLS}

def check_closest(path, closest, others):
    """The two (or three) closest skills, fewer only if the project has fewer, each `distinct`, with evidence."""
    good = lambda c: (isinstance(c, dict) and set(c) == {"skill", "verdict", "evidence"} and c["skill"] in others
                      and c["verdict"] in VERDICTS and isinstance(c["evidence"], str) and c["evidence"].strip()
                      and "\n" not in c["evidence"].strip())
    need, most = min(2, len(others)), min(3, len(others))
    if not isinstance(closest, list) or not all(good(c) for c in closest) or len({c["skill"] for c in closest}) != len(closest):
        sys.exit(f"{path} must be {OVERLAP_FORM}; each skill one in this project, each evidence a single line.")
    if not need <= len(closest) <= most:
        sys.exit(f"{path} names {len(closest)} skill(s); it needs the {'two (or three)' if need == 2 else need} closest.")
    not_simple = [f"{c['skill']} ({c['verdict']})" for c in closest if c["verdict"] != "distinct"]
    if not_simple:
        sys.exit(f"The overlap with {', '.join(not_simple)} means this is not a simple adoption: take the full path.")
    return closest

def rename_approval(home, plan, quote):
    new, sources = plan["new"], plan["removes"] + plan["inbox"]
    if len(sources) != 1:
        sys.exit(f"A yes in chat covers exactly one skill being adopted; {UNIT_FILE} lists {len(sources)}. "
                 "Several sources make it a merge, which takes the full path.")
    src, same_name = sources[0], home / "inbox" / new.name
    if same_name.exists() and src != same_name:
        sys.exit(f"{same_name} is in the inbox under the staged name; list it under \"inbox\" in {UNIT_FILE}.")
    if new.name != o.adopted_name(src.name):
        sys.exit(f"A yes in chat adopts {src.name} as {o.adopted_name(src.name)}, the name the rule gives; it is "
                 f"staged as {new.name}. Another name is the person's explicit choice and takes the review pages "
                 "(spec, then diff): pass --review.")
    if src in plan["inbox"] and not is_local(src):
        sys.exit(f"{src.name} has no origin record saying it is local (fetched, forged, or unknown), "
                 "so it takes the full path, not a yes in chat.")
    import caller_edits as ce
    changed = not_a_rename(src, new, more=ce.history_renames(home)[0])
    if changed:
        sys.exit(f"A yes in chat covers only a rename, and these staged files differ from {src} by more: "
                 f"{', '.join(changed)}. Changed text takes the full path.")
    return {"kind": "chat", "quote": quote, "source": o.record_path(src, o.project_of(home))}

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
        shutil.rmtree(entry / "unit" / "edits", ignore_errors=True)  # already in before/files and after/files
    elif step == STEPS[5]:
        consume_review(home, plan["id"], entry)
        for src, dst in plan.get("keep_copies", ()):  # a batch's page and files, copied into each member's entry
            if src.is_dir():
                shutil.copytree(src, entry / dst)

def consume_review(home, unit_id, entry):
    """Move the unit's review pages and feedback into the entry: its own review ids exactly, <id>, <id>-spec
    and <id>-diff, so the record of both approvals is in the history and neither can be used again. Another
    unit whose id merely starts with this one keeps its reviews."""
    folders = [o.review_dir(home, r) for r in o.review_ids(o.review_id(unit_id))]
    for folder in (f for f in folders if f.is_dir()):
        (entry / "reviews").mkdir(exist_ok=True)
        shutil.move(str(folder), str(entry / "reviews" / folder.name))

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

def commit(home, live_dir, plan, approval, extra=None):
    """Record the whole before and after in a new history entry, then swap, and bring the cache and the flow in
    step. Everything has been checked before this is called. Returns the complete record."""
    import ignored
    ignored.check_copy(home, plan, o.project_of(home), approval)  # the one place text enters the entry
    had_cache, previous = o.load_cache(home) is not None, h.last_complete(home)
    touched = touched_names(plan, live_dir)
    entry = h.new_entry(home, plan["id"], entry_key(plan, approval, previous))
    try:
        copies = h.record_before_and_after(plan, entry)
    except (OSError, SystemExit) as e:
        shutil.rmtree(entry, ignore_errors=True)  # a half-made entry would read as a broken one
        sys.exit(f"Could not record the unit in {entry} ({getattr(e, 'code', None) or e}); nothing live was "
                 "changed.")
    record = {"format": h.FORMAT, "entry": entry.name, "id": plan["id"], "kind": plan["kind"], "state": "started",
              "previous": previous, "started": h.precise_now(), "approval": approval,
              "added": plan["new"] and plan["new"].name,
              "removed": [d.name for d in plan["removes"]], "inbox": [p.name for p in plan["inbox"]],
              "restore_of": plan["restore_of"], **copies, "touched_before": skill_digests(touched, live_dir),
              **({"not_committed": kept} if (kept := ignored.repository_lines([plan], o.project_of(home))) else {}),
              **(extra or {}), "steps_done": []}
    h.save_record(entry, record)
    carry_out(plan, live_dir, entry, home, approval, record)
    record = {**record, "state": "complete", "completed": h.precise_now(),
              "touched_after": skill_digests(touched, live_dir)}
    h.save_record(entry, record)
    after_complete(home, live_dir, plan, record, had_cache)
    return record

def after_complete(home, live_dir, plan, record, had_cache):
    """Bookkeeping once the entry is complete: the cache (rebuilt whenever it is stale anyway), the flow map and the
    local page times. The unit is applied by now, so none of this may stop the command: a problem is a warning."""
    try:
        o.refresh_cache(home, live_dir, seed_all=not had_cache,
                        edited={k: (record["touched_before"].get(k), v) for k, v in record["touched_after"].items()})
    except (OSError, ValueError, KeyError, TypeError, AttributeError, SystemExit) as e:
        print(f"The unit is applied and its entry complete, but the local cache was not refreshed ({e}); the next "
              "scan rebuilds it.", file=sys.stderr)
    fl.after_apply(home, plan, record.get("flow_stage"))
    if plan.get("page_seconds"):
        try:
            with open(o.local_dir(home) / "page-times.jsonl", "a", encoding="utf-8") as log:
                log.write(json.dumps({"entry": record["entry"], "seconds": plan["page_seconds"]}) + "\n")
        except OSError as e:
            print(f"The unit is applied; how long its pages were open was not noted ({e}).", file=sys.stderr)

def cmd_apply(a):
    """Put one approved unit live (or, with --batch, every member of a family): check everything, record the
    whole before and after, then swap."""
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    project = Path(os.path.abspath(Path(a.live).expanduser())).parent.parent
    batch, standing = getattr(a, "batch", None), getattr(a, "standing", False)
    if bool(a.id) == bool(batch):
        sys.exit("Name one unit with --id, or one batch with --batch.")
    if batch:
        import batch as bt
        return bt.apply_batch(a, home, live_dir, project)
    import caller_edits as ce
    remade = ce.refresh_copy(stage_folder(home, a.id))  # a rename's copy made again if another unit changed its source
    plan = {**unit_plan(home, live_dir, project, a.id), "remade_copy": remade}
    import callers
    ce.check_renames(plan, callers.unit_renames(live_dir, plan))
    if a.edits_approved_in_chat and not a.approved_in_chat:
        sys.exit("--edits-approved-in-chat goes with --approved-in-chat; with --review the page covers the edits.")
    risk = check_risk_flags(a)
    addressed = obs.check_addresses(home, plan, plan["addresses"])  # ids only: a note never leaves this machine
    stage = fl.check_unit(home, plan, h.manual(home))
    if standing:
        import returned
        approval = returned.standing_approval(home, plan)
    elif a.approved_in_chat:
        approval = chat_approval(home, plan, a.approved_in_chat, a.edits_approved_in_chat, risk)
        import added as ad
        ad.record_for_chat(home, plan)  # the entry keeps, with the unit, the rewrites the agent added
    else:
        approval = review_approval(home, a.id, a.review, plan)
    import caller_edits as ce
    import callers
    plan = ce.settle(plan, callers.unit_renames(live_dir, plan), bool(a.approved_in_chat))  # rename edits made again on what is live now, so other units' changes are kept
    called = callers.check(home, live_dir, project, [plan], plan["id"])
    extra = {**({"flow_stage": stage} if stage else {}), **({"addresses": addressed} if addressed else {}),
             **({"callers": called} if called else {})}
    record = commit(home, live_dir, plan, approval, extra or None)
    obs.mark_addressed(home, addressed, record["entry"])
    if standing:
        record = {**record, "report": returned.standing_report(approval)}
    import catalog  # the entry is complete: the catalog is written whole, and a failure to write it is only reported
    record = {**record, "catalog": catalog.render_after(home, Path(os.path.abspath(Path(a.live).expanduser())))}
    json.dump(record, sys.stdout, indent=1)
    print()

def check_risk_flags(a):
    """A risky skill that is only renamed is adopted on one question naming the risk: both the risk and the
    person's words are given, and only on the chat route."""
    risk, said = getattr(a, "risk", None), getattr(a, "risk_acknowledged", None)
    if not (risk or said):
        return None
    if not a.approved_in_chat:
        sys.exit("--risk and --risk-acknowledged go with --approved-in-chat (a risky skill that is only renamed); "
                 "on a page, the page shows the risk.")
    if not (risk and risk.strip() and said and said.strip()):
        sys.exit("Give both --risk (the action the risk screen found, as named in the question) and "
                 "--risk-acknowledged (the person's words).")
    return risk.strip(), said.strip()

def add_apply_parser(sub):
    p = sub.add_parser("apply", help="put one approved unit live")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", help=f"the unit; its folder is MIJIDIR/staging/ID, with {UNIT_FILE}")
    p.add_argument("--batch", help="a family adopted together: MIJIDIR/staging/BATCH/BATCH.json, on --review BATCH-diff")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--review", help="the review id (ID or ID-something) whose latest round must be approved")
    how.add_argument("--approved-in-chat", metavar="QUOTE",
                     help="a simple adoption, an exact restore, or a returned skill archived again: the person's "
                     "yes, quoted")
    how.add_argument("--standing", action="store_true",
                     help="archive returned, unchanged skills under the person's standing answer (MIJIDIR/standing.json)")
    p.add_argument("--risk", help="with --approved-in-chat: the risk the question named")
    p.add_argument("--risk-acknowledged", metavar="QUOTE", help="the person's words accepting that risk")
    p.add_argument("--edits-approved-in-chat", metavar="QUOTE",
                   help="with --approved-in-chat: the person's separate yes to the exact edits of other files")
    p.set_defaults(fn=cmd_apply)
