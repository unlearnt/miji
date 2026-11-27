"""miji apply: put one approved unit live. Python 3 stdlib only.

Imported by organizer.py, which provides the `apply` command; run it as `organizer.py apply`.
The unit is HOME/staging/<id>/: UNIT.json (what it removes and uses up), the staged skill if any, and the
spec and test notes. Everything is checked before anything is changed, the old versions are archived and
the copies checked before anything live is removed, and APPLIED.json says how far it got.
"""
import json, os, re, shutil, sys
from datetime import datetime, timezone
from pathlib import Path

import organizer as o

UNIT_FILE = "UNIT.json"
UNIT_KEYS = ("remove", "inbox")
APPLY_RECORD = "APPLIED.json"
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

def unit_lists(stage):
    """(remove, inbox) from UNIT.json: the live skills this unit takes out and the inbox items it uses up."""
    path = stage / UNIT_FILE
    if not path.is_file():
        sys.exit(f'No {path}. Write it as {{"remove": [live skill names], "inbox": [inbox item names]}}.')
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")
    lists = [data.get(k, []) for k in UNIT_KEYS] if isinstance(data, dict) else None
    if lists is None or set(data) - set(UNIT_KEYS) or not all(
            isinstance(v, list) and all(isinstance(n, str) for n in v) for v in lists):
        sys.exit(f'{path} must be {{"remove": [names], "inbox": [names]}} and nothing else.')
    for key, names in zip(UNIT_KEYS, lists):
        twice = sorted({n for n in names if names.count(n) > 1})
        if twice:
            sys.exit(f'{path}: {", ".join(twice)} listed more than once under "{key}".')
    return lists

def skip_entries(folder):
    """Relative paths of entries named like .git or node_modules: review pages never show them."""
    return sorted((Path(d) / n).relative_to(folder).as_posix()
                  for d, dirs, files in os.walk(folder) for n in dirs + files if n in o.SKIP)

def staged_skill(stage, live_dir, removes):
    found = [d for d in sorted(stage.iterdir()) if (d / "SKILL.md").is_file()]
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
    """Links inside `folder` that are absolute or point outside it; an archive copy of those would not hold."""
    real = folder.resolve()
    return [rel for rel in o.symlinks_in(folder)
            if os.path.isabs(os.readlink(folder / rel)) or not o.is_under((folder / rel).resolve(), real)]

def live_source(live_dir, name):
    d = live_dir / o.plain_name(name, f'"remove" entry')
    if not (d.exists() or d.is_symlink()):
        sys.exit(f"'{name}' is not in {live_dir}.")
    if not d.is_dir():
        sys.exit(f"{d} is not a skill folder (or a link to one); apply only archives skill folders.")
    if name in o.OWN_SKILLS:
        sys.exit(f"{name} is part of miji and is not changed by apply.")
    if o.link_kind(d) == "submodule":
        sys.exit(f"{d} is a git submodule; miji leaves submodules alone.")
    leaving = [] if d.is_symlink() else links_leaving(d)
    if leaving:
        sys.exit(f"{d} has links pointing outside itself ({', '.join(leaving)}), which the archive copy could not "
                 "keep. Replace them with real files, or remove them, before applying.")
    return d

def inbox_item(home, name):
    p = home / "inbox" / o.plain_name(name, f'"inbox" entry')
    if not p.is_dir() or p.is_symlink():
        sys.exit(f"'{name}' is not a folder in {home / 'inbox'}.")
    return p

def unit_plan(home, live_dir, unit_id):
    stage = stage_folder(home, unit_id)
    removes, inbox = unit_lists(stage)
    plan = {"stage": stage, "unit": stage / UNIT_FILE, "new": staged_skill(stage, live_dir, removes),
            "removes": [live_source(live_dir, n) for n in removes],
            "inbox": [inbox_item(home, n) for n in inbox]}
    if not (plan["new"] or plan["removes"] or plan["inbox"]):
        sys.exit(f"Nothing to apply: no staged skill and nothing listed in {plan['unit']}.")
    return plan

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
    if rid != unit_rid and not rid.startswith(unit_rid + "-"):
        sys.exit(f"Review '{rid}' does not belong to unit '{unit_id}': its id must be '{unit_rid}' "
                 f"or start with '{unit_rid}-'.")
    n, record, source = check_approved(home, rid)
    must = [plan["unit"]]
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
    as a name: a command (/plan, with nothing before the slash), a path part (skills/plan/), in backticks,
    followed by the word skill, or a whole heading (# plan, in any letter case). In plain prose, quotes included (and/or, the
    plan's scope, "plan"), it is left as the word it probably is."""
    word, before, after = re.escape(name), r"(?<![\w-])", r"(?![\w-])"
    if not name.isalpha():
        return f"{before}{word}{after}"
    command, path_part = rf"(?<=/)(?<![\w.-]/){word}{after}", rf"(?<=/){word}(?=/)"
    ticked = rf"(?<=`){word}{after}|{before}{word}(?=`)"
    return rf"{command}|{path_part}|{ticked}|{before}{word}(?=\s+skill\b)|(?<=# )(?i:{word})(?=\s*$)"

def rename_only(old_text, new_text, old_names, new_name, name_line=None):
    """True when the texts match once every old name (see name_pattern) is read as the new one, apart from the
    frontmatter name line (index `name_line`), which may become `name: <new>`."""
    a, b = old_text.split("\n"), new_text.split("\n")
    names = re.compile("|".join(name_pattern(n) for n in sorted(old_names)))
    return len(a) == len(b) and all(
        names.sub(new_name, x) == names.sub(new_name, y) or (i == name_line and y == f"name: {new_name}")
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
    name_line = name_line_index(old_text) if rel == "SKILL.md" else None
    return rename_only(old_text, new_text, old_names, new_name, name_line)

def not_a_rename(src, new):
    """Files of the staged skill that differ from the source by more than the rename, mode included."""
    old_names = old_names_of(src)
    before = {p.relative_to(src).as_posix(): p for p in o.files_of(src)}
    after = {p.relative_to(new).as_posix(): p for p in o.files_of(new)}
    bad = sorted(set(before) ^ set(after))
    bad += [rel for rel in sorted(set(before) & set(after))
            if not same_but_renamed(before[rel], after[rel], rel, old_names, new.name)]
    return bad

def chat_approval(home, plan, quote):
    """A yes in chat covers one simple adoption: one local source, renamed, nothing else changed."""
    new, sources = plan["new"], plan["removes"] + plan["inbox"]
    if not new:
        sys.exit("An archive-only unit needs its spec approved on a review page; pass --review.")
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

# ---------- archive, swap, record ----------

def new_archive(home, unit_id):
    base = home / "archive" / f"{datetime.now().strftime('%Y-%m-%d')}-{unit_id}"
    path, n = base, 1
    while path.exists():
        n += 1
        path = base.with_name(f"{base.name}-{n}")
    path.mkdir(parents=True)
    return path

def snapshot(removes, dest):
    """Copy each live folder into the archive and check the copy; return symlink targets, which are not copied."""
    links = {}
    for d in removes:
        if d.is_symlink():
            links[d.name] = os.readlink(d)
            continue
        copy = dest / "live" / d.name
        shutil.copytree(d, copy, symlinks=True)
        if o.digest(copy) != o.digest(d):
            sys.exit(f"The archive copy {copy} does not match {d}; nothing live was changed.")
    return links

def swap(plan, live_dir, dest):
    for d in plan["removes"]:
        if d.is_symlink():
            d.unlink()
        else:
            shutil.rmtree(d)
    if plan["new"]:
        shutil.move(str(plan["new"]), str(live_dir / plan["new"].name))
    for item in plan["inbox"]:
        (dest / "inbox").mkdir(exist_ok=True)
        record = o.origin_path(item.parent, item.name)
        shutil.move(str(item), str(dest / "inbox" / item.name))
        if record.exists():
            shutil.move(str(record), str(dest / "inbox" / record.name))
    shutil.move(str(plan["stage"]), str(dest / "staging"))

def consume_review(home, approval, dest):
    """Move the approved review's pages and feedback into the archive, so that approval cannot be used again."""
    rid = approval.get("review")
    files = [p for p in (home / "reviews").glob(f"{rid}-r*") if re.match(rf"{re.escape(rid)}-r\d+\.", p.name)]
    if files:
        (dest / "reviews").mkdir(exist_ok=True)
    for p in files:
        shutil.move(str(p), str(dest / "reviews" / p.name))

def updated_manifest(manifest, live_dir, plan):
    """Without a manifest yet, this is the first record: all of LIVE, as `scan --record` would write it."""
    base = manifest if manifest is not None else {
        k: {"folder": k, "name": s["name"], "hash": s["hash"], "adopted": False}
        for k, s in o.read_skills(live_dir, "live").items()}
    kept = {k: v for k, v in base.items() if k not in {d.name for d in plan["removes"]}}
    if plan["new"]:
        name = plan["new"].name
        kept[name] = {"folder": name, "name": name, "hash": o.digest(live_dir / name), "adopted": True}
    return kept

def save_record(dest, record):
    (dest / APPLY_RECORD).write_text(json.dumps(record, indent=1), encoding="utf-8")

def finish(home, live_dir, plan, approval, manifest, dest):
    try:
        swap(plan, live_dir, dest)
        if approval["kind"] == "review":
            consume_review(home, approval, dest)
        o.save_manifest(home, updated_manifest(manifest, live_dir, plan))
    except OSError as e:
        sys.exit(f"apply stopped part way: {e}. {dest / APPLY_RECORD} still says 'started'. The old version(s) "
                 f"are safe in {dest / 'live'}; LIVE, the inbox and staging may be partly moved, and the manifest "
                 "was not updated. Compare LIVE with that record, restore from the archive or finish by hand, "
                 "then run scan --record.")

def cmd_apply(a):
    """Put one approved unit live: check everything, archive what it replaces, swap the staged skill in."""
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    manifest = o.load_manifest(home)
    plan = unit_plan(home, live_dir, a.id)
    approval = chat_approval(home, plan, a.approved_in_chat) if a.approved_in_chat else \
        review_approval(home, a.id, a.review, plan)
    dest = new_archive(home, a.id)
    try:
        links = snapshot(plan["removes"], dest)
    except OSError as e:
        sys.exit(f"Could not archive the old version(s) ({e}); nothing live was changed. Partial copy: {dest}")
    record = {"id": a.id, "state": "started", "approval": approval, "archive": str(dest),
              "added": plan["new"] and plan["new"].name, "removed": [d.name for d in plan["removes"]],
              "symlink_targets": links, "inbox_archived": [p.name for p in plan["inbox"]]}
    save_record(dest, record)
    finish(home, live_dir, plan, approval, manifest, dest)
    record = {**record, "state": "complete", "applied": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "kept": sorted(p.name for p in (dest / "staging").iterdir())}
    save_record(dest, record)
    json.dump(record, sys.stdout, indent=1)
    print()

def add_apply_parser(sub):
    p = sub.add_parser("apply", help="put one approved unit live")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", required=True, help=f"the unit; its folder is HOME/staging/ID, with {UNIT_FILE}")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--review", help="the review id (ID or ID-something) whose latest round must be approved")
    how.add_argument("--approved-in-chat", metavar="QUOTE", help="a simple adoption: the person's yes, quoted")
    p.set_defaults(fn=cmd_apply)
