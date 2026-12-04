"""miji history: the append-only record of the manual, and what is derived from it. Python 3 stdlib only.

Imported by organizer.py (the `history`, `restore`, `observe` and `migrate` commands and the format check)
and by apply.py (writing entries). Each entry is a folder MIJIDIR/history/<UTC timestamp>-<slug>-<suffix>/:

  ENTRY.json  the record: kind, state (started, then complete), the entry before it (`previous`), the steps
              done, the approval, the skills taken out and put live with their digests, and each edited file
              with its hash before and after
  before/     skills/<name>/ for every live skill removed or replaced, inbox/<item>/ with its origin record,
              and files/<path> for the old version of every other file edited
  after/      skills/<name>/ for the skill put live, and files/<path> for the new version of each edited file
  unit/       what was staged besides the skill: SPEC.md, UNIT.json, OVERLAP.json, RESULTS.json, RESULTS.md, changes.json (the edits are in before/ and after/)
  reviews/    the unit's review pages and feedback: the spec review and the one it was applied on

Most entries are units. Two kinds are not: `observed` (a change made by hand that miji found and recorded,
with no approval) and `migration` (the data as it was before `migrate`). A complete entry is never changed.
"""
import hashlib, heapq, json, os, shutil, sys
from datetime import datetime, timezone
from pathlib import Path

import organizer as o

FORMAT = 1  # the layout of HOME this miji reads and writes
FORMAT_FILE = "FORMAT"
HISTORY = "history"
ENTRY_FILE = "ENTRY.json"
SUFFIX_HEX = 8
STAMP = "%Y%m%dT%H%M%SZ"
NOT_UNITS = ("observed", "migration")  # entry kinds no review or yes in chat approved
# {format the data is in: step(home) that brings it to the next format}. Empty while there is only format 1.
MIGRATIONS = {}
# What miji's unreleased layout left in HOME. It has no FORMAT file and is not migrated automatically.
OLD_LAYOUT = ("archive", "manifest.json")
# Never copied into the committed history by `migrate`: personal data and caches.
NOT_KEPT = {HISTORY, *o.OLD_PERSONAL, *o.SELF_IGNORED, o.LOCAL}  # local/: personal, the cache and the clones
LISTS = ("removed", "inbox")
MAPS = ("skills_before", "skills_after", "touched_before", "touched_after")

# ---------- the format number ----------

def data_format(home):
    path = home / FORMAT_FILE
    if path.exists() and not path.is_file():
        sys.exit(f"{path} should be a file holding one format number, and it is not.")
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except ValueError:
        sys.exit(f"{path} should hold one format number. Put back the number it had, or ask for help.")

def refuse_old_layout(home):
    found = [name for name in OLD_LAYOUT if (home / name).exists()]
    if found:
        sys.exit(f"{home} holds data from miji's unreleased layout ({', '.join(found)}) and no {FORMAT_FILE} "
                 "file. That layout is not migrated automatically and has to be handled by hand: move the miji "
                 "folder aside (its archive and changelog are still your record), let miji set the project up "
                 "again, and bring back what you need.")

def check_format(home, write):
    """Stop unless MIJIDIR is in this miji's format. A fresh one gets the format number when a command writes."""
    found = data_format(home)
    if found is None:
        refuse_old_layout(home)
        if write:
            home.mkdir(parents=True, exist_ok=True)
            (home / FORMAT_FILE).write_text(f"{FORMAT}\n", encoding="utf-8")
    elif found < FORMAT:
        sys.exit(f"{home} holds format {found} data and this miji uses format {FORMAT}. Run "
                 f"`organizer.py migrate --home {home}` first.")
    elif found > FORMAT:
        sys.exit(f"{home} holds format {found} data, newer than this miji (format {FORMAT}). "
                 "Update miji in this project before running it.")

# ---------- entries ----------

def utc_stamp():
    return datetime.now(timezone.utc).strftime(STAMP)

def precise_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def entry_name(folder, stamp, slug, key):
    """<stamp>-<slug>-<suffix>, the suffix worked out from the entry's own content (`key`, which includes the
    entry before it), so two branches writing in the same second still choose different names."""
    name = f"{stamp}-{slug}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:SUFFIX_HEX]}"
    if (folder / name).exists():
        sys.exit(f"A history entry {name} already exists with the same content. Wait a second and run it again.")
    return name

def new_entry(home, slug, key):
    folder = home / HISTORY
    folder.mkdir(parents=True, exist_ok=True)
    entry = folder / entry_name(folder, utc_stamp(), slug, key)
    entry.mkdir()
    return entry

def save_record(entry, record):
    (entry / ENTRY_FILE).write_text(json.dumps(record, indent=1), encoding="utf-8")

def valid(record):
    """The record has the shape miji writes; anything else is reported, never trusted."""
    if not isinstance(record, dict) or record.get("state") not in ("started", "complete"):
        return False
    if not isinstance(record.get("kind"), str) or not isinstance(record.get("previous"), (str, type(None))):
        return False
    strings = lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)
    mapping = lambda v: isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())
    edits = record.get("edits", [])
    return (all(strings(record.get(k, [])) for k in LISTS) and all(mapping(record.get(k, {})) for k in MAPS)
            and isinstance(edits, list) and all(isinstance(e, dict) and isinstance(e.get("path"), str) for e in edits))

def read_record(entry):
    try:
        data = json.loads((entry / ENTRY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if valid(data) else None

def replay_order(found):
    """Entries in the order they were applied: each after the one it names as `previous`. Entries that follow
    the same one (two branches) go by their start time, then name."""
    names = {p.name for p, _ in found}
    children, roots = {}, []
    for p, r in found:
        parent = r.get("previous")
        item = (str(r.get("started", "")), p.name, p, r)
        (children.setdefault(parent, []) if parent in names else roots).append(item)
    heap, ordered = list(roots), []
    heapq.heapify(heap)
    while heap:
        _, name, p, r = heapq.heappop(heap)
        ordered.append((p, r))
        for child in children.get(name, []):
            heapq.heappush(heap, child)
    reached = {p.name for p, _ in ordered}
    stray = sorted((str(r.get("started", "")), p.name, p, r) for p, r in found if p.name not in reached)
    return ordered + [(p, r) for _, _, p, r in stray]  # a broken chain (a cycle) still replays, by time

def unreached(found):
    """Entries the `previous` chain never reaches from a start, as in a cycle."""
    names = {p.name for p, _ in found}
    starts = [p.name for p, r in found if r.get("previous") not in names]
    children = {}
    for p, r in found:
        children.setdefault(r.get("previous"), []).append(p.name)
    seen, todo = set(), list(starts)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo += children.get(name, [])
    return sorted(names - seen)

def entry_folders(home):
    folder = home / HISTORY
    return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []

def all_entries(home):
    """(folder, record) for every readable entry, in replay order."""
    return replay_order([(p, r) for p in entry_folders(home) if (r := read_record(p)) is not None])

def unreadable_names(home):
    return [p.name for p in entry_folders(home) if read_record(p) is None]

def history_problems(home):
    """Entries that cannot be read, and entries the `previous` chain never reaches (they still replay)."""
    found = [(p, r) for p in entry_folders(home) if (r := read_record(p)) is not None]
    return sorted(unreadable_names(home) + unreached(found))

def complete_entries(home):
    return [(p, r) for p, r in all_entries(home) if r["state"] == "complete"]

def complete_names(home):
    return [p.name for p, _ in complete_entries(home)]

def last_complete(home):
    found = complete_names(home)
    return found[-1] if found else None

# ---------- what the history says ----------

def manual(home):
    """{skill: digest} for every skill in the manual, replayed from the complete entries in order."""
    state = {}
    for _, r in complete_entries(home):
        for name in r.get("removed", []):
            state.pop(name, None)
        state.update(r.get("skills_after", {}))
        state.update({k: v for k, v in r.get("touched_after", {}).items() if k in state})
    return state

def changes_in(home, names):
    """Every skill the named entries put live, took out or used up."""
    found = set()
    for p, r in complete_entries(home):
        if p.name in names:
            found |= {*r.get("removed", []), *r.get("inbox", []), *r.get("skills_after", {})}
    return found

def reviewed_versions(home, skill):
    """Digests of this skill as an approved unit put it in the manual. An edit by a unit to one of its files
    counts only when the version it edited was itself reviewed. Versions recorded by an `observed` entry, or
    only ever seen while the skill was pending, are not among them."""
    reviewed = set()
    for _, r in complete_entries(home):
        if r["kind"] in NOT_UNITS:
            continue
        if skill in r.get("skills_after", {}):
            reviewed.add(r["skills_after"][skill])
        if skill in r.get("touched_after", {}) and r.get("touched_before", {}).get(skill) in reviewed:
            reviewed.add(r["touched_after"][skill])
    return reviewed

def touches(record, skill):
    names = {*record.get("removed", []), *record.get("inbox", []), *record.get("skills_before", {}),
             *record.get("skills_after", {}), *record.get("touched_after", {})}
    return skill in names or record.get("added") == skill

# ---------- the history command ----------

def summary(entry, record):
    keys = ("kind", "state", "id", "previous", "added", "removed", "inbox", "started", "completed")
    return {"entry": entry.name, **{k: record.get(k) for k in keys},
            "edits": [e["path"] for e in record.get("edits", [])]}

def cmd_history(a):
    """List entries, newest first (optionally only those touching one skill), or show one entry."""
    home = Path(a.home).expanduser()
    if a.entry:
        entry = home / HISTORY / o.plain_name(a.entry, "--entry")
        record = read_record(entry)
        if record is None:
            sys.exit(f"No readable history entry {entry}.")
        files = sorted(p.relative_to(entry).as_posix() for p in entry.rglob("*") if p.is_file())
        json.dump({"entry": entry.name, "record": record, "files": files}, sys.stdout, indent=1)
    else:
        listed = [summary(p, r) for p, r in reversed(all_entries(home)) if not a.skill or touches(r, a.skill)]
        json.dump({"count": len(listed), "entries": listed, "unreadable": unreadable_names(home),
                   "problems": history_problems(home)},
                  sys.stdout, indent=1)
    print()

# ---------- restore: stage a recorded version as a new unit ----------

def recorded_side(entry, skill, side):
    sides = [s for s in ("before", "after") if (entry / s / "skills" / skill / "SKILL.md").is_file()]
    if side and side not in sides or not sides:
        sys.exit(f"{entry.name} has no {side or 'recorded'} version of {skill}"
                 f"{' (it has: ' + ', '.join(sides) + ')' if sides else ''}. Use `history --skill` to find one.")
    if not side and len(sides) > 1:
        sys.exit(f"{entry.name} holds {skill} both before and after; pass --side before or --side after.")
    return side or sides[0]

def stage_version(src, stage, skill):
    """Copy the recorded version into staging. A version from before the skill joined the manual is staged
    as fa-<name>, with its frontmatter name set, so it joins the manual as an adoption would."""
    name = o.adopted_name(skill)
    copy_skill(src, stage / name)
    if name != skill:
        import transfer
        md = stage / name / "SKILL.md"
        text, bom, nl = o.read_md(md)
        o.write_md(md, transfer.with_name(text, name), bom, nl)
    return name

def cmd_restore(a):
    """Stage a restore unit from one version of a skill recorded in an entry, ready for `apply`."""
    home, live = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    entry = home / HISTORY / o.plain_name(a.entry, "--entry")
    record = read_record(entry)
    if not record or record["state"] != "complete":
        sys.exit(f"{entry} is not a complete history entry.")
    skill = o.plain_name(a.skill, "--skill")
    if skill in o.OWN_SKILLS:
        sys.exit(f"{skill} is one of miji's own skills, never part of the manual, so it is not restored.")
    side = recorded_side(entry, skill, a.side)
    stage = home / "staging" / o.unit_id(a.id or f"restore-{skill}")
    if stage.exists():
        sys.exit(f"{stage} already exists. Finish or remove that unit first, or pass another --id.")
    stage.mkdir(parents=True)
    name = stage_version(entry / side / "skills" / skill, stage, skill)
    replaces = [name] if (live / name).exists() or (live / name).is_symlink() else []
    origin = {"entry": entry.name, "side": side, "skill": skill, **({"renamed_from": skill} if name != skill else {})}
    unit = {"kind": "restore", "remove": replaces, "inbox": [], "restore_of": origin}
    (stage / "UNIT.json").write_text(json.dumps(unit, indent=1), encoding="utf-8")
    needs_review = name != skill or o.skill_digest(stage / name) not in reviewed_versions(home, name)
    warning = {"warning": f"This will replace the live {name} with a version from before it joined the manual; "
                          "it needs both reviews."} if replaces and name != skill else {}
    json.dump({"unit": stage.name, "staged": str(stage / name), "replaces": replaces,
               "needs_review": needs_review, **warning, **origin}, sys.stdout, indent=1)
    print()

# ---------- writing entries ----------

def copy_skill(src, dst):
    """Copy a skill folder (following it if it is a link) and check the copy: everything but the junk (.DS_Store,
    __pycache__), so an archived skill's node_modules or .git is kept and a restore puts it back. What the entry holds
    is exactly what ignored.files checks before it is copied (organizer.entry_files)."""
    shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns(*o.JUNK))
    if o.digest(dst) != o.digest(src):
        sys.exit(f"The copy {dst} does not match {src}; nothing live was changed.")
    return o.skill_digest(dst)

def copy_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if o.file_sha(dst) != o.file_sha(src):
        sys.exit(f"The copy {dst} does not match {src}; nothing live was changed.")
    return o.file_sha(dst)

def copy_inbox(items, entry):
    for item in items:
        copy_skill(item, entry / "before" / "inbox" / item.name)
        record = o.origin_path(item.parent, item.name)
        if record.is_file():
            copy_file(record, entry / "before" / "inbox" / record.name)

def record_before_and_after(plan, entry):
    """Everything the unit will touch, old and new, copied into the entry and checked, before anything live
    or in the inbox changes. Returns the parts of the record this fills in."""
    before = {d.name: copy_skill(d, entry / "before" / "skills" / d.name) for d in plan["removes"]}
    project = plan["live_dir"].parent.parent
    links = {d.name: o.record_path(os.readlink(d), project) if os.path.isabs(os.readlink(d)) else os.readlink(d)
             for d in plan["removes"] if d.is_symlink()}
    copy_inbox(plan["inbox"], entry)
    after = {plan["new"].name: copy_skill(plan["new"], entry / "after" / "skills" / plan["new"].name)} \
        if plan["new"] else {}
    edits = []
    for e in plan["edits"]:
        old = copy_file(e["target"], entry / "before" / "files" / e["path"]) if e["target"].is_file() else None
        edits.append({"path": e["path"], "before_sha": old,
                      "after_sha": copy_file(e["staged"], entry / "after" / "files" / e["path"])})
    return {"skills_before": before, "symlink_targets": links, "skills_after": after, "edits": edits}

# ---------- observe: record a change made by hand ----------

def last_recorded_version(home, live, skill, dest):
    """Rebuild the version of `skill` the history last recorded: the newest full copy of it, with the files
    of later edits that changed it laid over."""
    keys = [o.name_key(k) for k in (live.parent.name, live.name, skill)]
    inside = lambda path: [o.name_key(k) for k in Path(path).parts[:3]] == keys and len(Path(path).parts) > 3
    base, later = None, []
    for p, r in complete_entries(home):
        if (p / "after" / "skills" / skill / "SKILL.md").is_file():
            base, later = p / "after" / "skills" / skill, []
        later += [(p, e["path"]) for e in r.get("edits", []) if inside(e["path"])]
    if base is None:
        sys.exit(f"The history holds no copy of {skill}.")
    shutil.copytree(base, dest, symlinks=True)
    for p, path in later:  # matched like the edit rules match names, letter case and spelling ignored
        copy_file(p / "after" / "files" / path, dest.joinpath(*Path(path).parts[3:]))
    return o.skill_digest(dest)

def observed_record(home, live, skill, entry, digest, current):
    """Copy the last recorded version and what is there now into the entry; on any mismatch remove it."""
    rebuilt = last_recorded_version(home, live, skill, entry / "before" / "skills" / skill)
    if rebuilt != digest:
        shutil.rmtree(entry)
        sys.exit(f"The version of {skill} rebuilt from the history (digest {rebuilt}) does not match the digest "
                 f"the history records ({digest}), so the history has been altered or is incomplete. "
                 "Nothing was recorded; look at the entries that touched it (`history --skill`).")
    after = {skill: copy_skill(current, entry / "after" / "skills" / skill)} if current else {}
    return {"format": FORMAT, "entry": entry.name, "id": f"observed-{skill}", "kind": "observed",
            "state": "started", "previous": last_complete(home), "started": precise_now(), "approval": None,
            "added": skill if current else None, "removed": [] if current else [skill], "inbox": [], "edits": [],
            "skills_before": {skill: rebuilt}, "skills_after": after}

def cmd_observe(a):
    """Append an `observed` entry for a skill in the manual that was changed or removed by hand."""
    home, live = Path(a.home).expanduser(), Path(os.path.abspath(Path(a.live).expanduser()))
    skill = o.plain_name(a.skill, "--skill")
    if skill in o.OWN_SKILLS:
        sys.exit(f"{skill} is one of miji's own tools, not part of the manual. A change to it means miji was "
                 "updated, a missing one that miji is incomplete (reinstall it); there is nothing to observe.")
    recorded = manual(home)
    if skill not in recorded:
        sys.exit(f"{skill} is not in the manual, so there is no recorded version to compare with.")
    current = live / skill
    exists = (current / "SKILL.md").is_file()
    if exists and o.skill_digest(current) == recorded[skill]:
        sys.exit(f"{skill} is as the history recorded it; there is nothing to record.")
    key = json.dumps([skill, recorded[skill], o.skill_digest(current) if exists else None, last_complete(home)])
    entry = new_entry(home, f"observed-{skill}", key)
    try:
        record = observed_record(home, live, skill, entry, recorded[skill], current if exists else None)
    except OSError as e:
        shutil.rmtree(entry, ignore_errors=True)
        sys.exit(f"Could not record {skill} ({e}); nothing was recorded.")
    except SystemExit:  # a copy that did not check out: leave no half-made entry behind
        shutil.rmtree(entry, ignore_errors=True)
        raise
    save_record(entry, record)
    record = {**record, "state": "complete", "completed": precise_now()}
    save_record(entry, record)
    if not exists:
        import flow
        flow.forget(home, [skill])
    import catalog  # the entry is complete: the catalog is written whole, and a failure to write it is only reported
    record = {**record, "catalog": catalog.render_after(home, live)}
    json.dump(record, sys.stdout, indent=1)
    print()

# ---------- migrate ----------

def keep_old_data(home, entry):
    """Copy MIJIDIR's committed data into the entry before a migration step touches any of it. Personal data and
    caches (the usage log, reviews, staging, the manifest) are left out."""
    for p in sorted(home.iterdir()):
        if p.name not in NOT_KEPT:
            target = entry / "before" / "home" / p.name
            target.parent.mkdir(parents=True, exist_ok=True)
            (shutil.copytree if p.is_dir() else shutil.copy2)(p, target)

def cmd_migrate(a):
    """Bring MIJIDIR's data up to this miji's format, one step at a time, keeping the old data in the history."""
    home = Path(a.home).expanduser()
    found = data_format(home)
    if found is None:
        refuse_old_layout(home)
        print(f"Nothing to migrate: {home} has not been set up yet.")
        return
    if found >= FORMAT:
        check_format(home, write=False)
        print(f"Format {FORMAT}: up to date.")
        return
    missing = [v for v in range(found, FORMAT) if v not in MIGRATIONS]
    if missing:
        sys.exit(f"This miji has no step from format {missing[0]}, so {home} cannot be migrated by it. "
                 "Nothing was changed.")
    entry = new_entry(home, f"migrate-{found}-to-{FORMAT}", json.dumps([found, FORMAT, last_complete(home)]))
    record = {"format": FORMAT, "kind": "migration", "state": "started", "previous": last_complete(home),
              "from": found, "to": FORMAT, "started": precise_now(), "steps_done": []}
    keep_old_data(home, entry)
    save_record(entry, record)
    for version in range(found, FORMAT):
        MIGRATIONS[version](home)
        (home / FORMAT_FILE).write_text(f"{version + 1}\n", encoding="utf-8")
        record["steps_done"].append(f"{version} -> {version + 1}")
        save_record(entry, record)
    save_record(entry, {**record, "state": "complete", "completed": precise_now()})
    print(f"Migrated {home} from format {found} to {FORMAT}. The old data is kept in {entry}.")

# ---------- command line ----------

def add_history_parsers(sub):
    h = sub.add_parser("history", help="list the history, or show one entry (read-only)")
    h.add_argument("--home", required=True)
    h.add_argument("--skill", help="only entries that touched this skill")
    h.add_argument("--entry", help="show this entry's record and files")
    h.set_defaults(fn=cmd_history)
    r = sub.add_parser("restore", help="stage a restore unit from a version recorded in the history")
    r.add_argument("--home", required=True)
    r.add_argument("--live", required=True)
    r.add_argument("--entry", required=True)
    r.add_argument("--skill", required=True)
    r.add_argument("--side", choices=("before", "after"), help="needed when the entry holds both")
    r.add_argument("--id", help="the unit id (default restore-<skill>)")
    r.set_defaults(fn=cmd_restore)
    ob = sub.add_parser("observe", help="record a hand change to a skill in the manual (no approval)")
    ob.add_argument("--home", required=True)
    ob.add_argument("--live", required=True)
    ob.add_argument("--skill", required=True)
    ob.set_defaults(fn=cmd_observe)
    m = sub.add_parser("migrate", help="bring MIJIDIR's data up to this miji's format")
    m.add_argument("--home", required=True)
    m.set_defaults(fn=cmd_migrate)
