"""miji caller edits: an edit the script staged to rewrite a caller is a set of rewrites, not a frozen copy of the
file. Python 3 stdlib only; used by family.py (which writes the base records), apply.py and batch.py.

When `stage --as`, `family stage` or `callers --id` stages a caller's edit, it keeps the live file the edit was made
from under staging/<unit>/callers/base/<path>, and the names it rewrote in staging/<unit>/callers/renames.json. At
apply, an edit whose live file still matches its base is written as staged. One whose live file has changed since
(another unit renamed a name it also calls, or a hand change) is made again from the live file when it is exactly the
rule's rewrites of those names, which is what the person approved, so earlier changes are kept; any other edit whose
base changed is refused, and nothing is written. The entry records what was really written.
"""
import json, shutil, sys
from pathlib import Path

import renames as rn

FOLDER = "callers"  # staging/<unit>/callers/
RENAMES = "renames.json"

def folder(stage):
    return Path(stage) / FOLDER

def record(stage, rel, live_path, mapping):
    """Keep the live file a script-staged edit was made from, and the names the unit's rewrites cover."""
    base = folder(stage) / "base" / rel
    base.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(live_path, base)
    path = folder(stage) / RENAMES
    known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    path.write_text(json.dumps({**known, **mapping}, indent=1, sort_keys=True), encoding="utf-8")

def forget(stage, rel):
    (folder(stage) / "base" / rel).unlink(missing_ok=True)

def reset(stage, mapping):
    """Start the unit's record of renamed names afresh, as the rewrites are staged again."""
    folder(stage).mkdir(parents=True, exist_ok=True)
    (folder(stage) / RENAMES).write_text(json.dumps(mapping, indent=1, sort_keys=True), encoding="utf-8")

def check_renames(plan, allowed):
    """The names the staged rewrites cover are the unit's own ({old: new} it renames), each to its own new name."""
    bad = sorted(k for k, v in renames_of(plan["stage"]).items() if allowed.get(k) != v)
    if bad:
        sys.exit(f"{plan['id']}: {FOLDER}/{RENAMES} names {', '.join(bad)}, which this unit does not rename so. Run "
                 f"`callers --id {plan['id']}` to stage its rewrites again from the live files.")

def renames_of(stage):
    path = folder(stage) / RENAMES
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

def base_of(stage, rel):
    path = folder(stage) / "base" / rel
    return path if path.is_file() else None

def text(path):
    import family as fm
    return fm.text_of(path) if path is not None and Path(path).is_file() else None

def pure(old, new, rel, mapping, live_dir):
    """`new` is `old` with only the rule's rewrites of the names in `mapping`."""
    import family as fm
    parts = Path(rel).parts
    return old is not None and new is not None and rn.compare_lines(
        old, new, rn.substitution(mapping), mapping, rn.kind_of(rel), fm.scope_of(parts, live_dir),
        depth=fm.skill_depth(parts, live_dir))[0]

def rewritten(live, rel, mapping, live_dir):
    import family as fm
    parts = Path(rel).parts
    return rn.rewrite_text(live, rn.substitution(mapping), rn.kind_of(rel), fm.scope_of(parts, live_dir), None,
                           fm.skill_depth(parts, live_dir))[0]

def base_rel(e):
    return e.get("base_rel", e["path"])

def pure_rename(plan, e):
    """True for a script-staged edit that is exactly the rule's rewrites of its base: it may be made again."""
    base = base_of(plan["stage"], base_rel(e))
    return base is not None and pure(text(base), text(e["staged"]), base_rel(e), renames_of(plan["stage"]),
                                     plan["live_dir"])

def moved(plan, e):
    """True when the file a script-staged edit was made from is no longer what is live."""
    base = base_of(plan["stage"], base_rel(e))
    return base is not None and text(base) != text(e["target"])

def followed(plan, e):
    """The edit, pointed at where its caller is now: a skill folder a unit renamed since it was staged is followed
    to the name it went to (the history says which); None when the caller is gone (archived). An edit whose file is
    still there, or that the script did not stage, is returned as it is."""
    if Path(e["target"]).exists() or base_of(plan["stage"], base_rel(e)) is None:
        return e
    import organizer as o
    import returned
    live = plan["live_dir"]
    parts = Path(e["path"]).parts
    if len(parts) < 4 or [o.name_key(p) for p in parts[:2]] != [o.name_key(live.parent.name), o.name_key(live.name)]:
        return None
    into = (returned.removals(Path(plan["stage"]).parent.parent).get(parts[2]) or {}).get("into")
    target = live / into / Path(*parts[3:]) if into else None
    if target is None or not target.is_file():
        return None
    return {**e, "path": "/".join((*parts[:2], into, *parts[3:])), "target": target, "base_rel": base_rel(e)}

def may_change(plan, project, remade=()):
    """The files a page may have shown in an earlier state: those pure rename edits change (made again at apply), and
    the files of the staged copy and its source that refresh_copy found changed by renames since (`remade`, paths
    inside the skill), and no others."""
    import organizer as o
    found = {o.record_path(e["target"], project) for e in plan["edits"] if pure_rename(plan, e)}
    for d in (*([plan["new"]] if plan["new"] else []), *plan["removes"], *plan["inbox"]):
        found |= {o.record_path(Path(d) / rel, project) for rel in remade}
    return found

TARGETS = "targets.json"  # in callers/: each staged edit's live file, by digest, as the lines were last printed

def record_targets(stage, project):
    """What each file the unit edits holds now ({path: sha256, or None when it does not exist}), recorded when the
    lines to show are printed (`stage --as`, `callers --id`), so a yes in chat is tied to what was shown."""
    import organizer as o
    edits = Path(stage) / "edits"
    found = {p.relative_to(edits).as_posix(): None for p in edits.rglob("*") if p.is_file()} if edits.is_dir() else {}
    found = {rel: (o.file_sha(Path(project) / rel) if (Path(project) / rel).is_file() else None) for rel in found}
    folder(stage).mkdir(parents=True, exist_ok=True)
    (folder(stage) / TARGETS).write_text(json.dumps(found, indent=1, sort_keys=True), encoding="utf-8")

def check_chat_targets(plan):
    """On a yes in chat, each edit the agent wrote by hand (no base kept) was recorded when its lines were printed,
    and its live file is still what it was then."""
    import organizer as o
    path = folder(plan["stage"]) / TARGETS
    known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for e in plan["edits"]:
        if base_of(plan["stage"], base_rel(e)) is not None:
            continue
        rel = base_rel(e)
        if rel not in known:
            sys.exit(f"{plan['id']}: the edit of {rel} was not recorded when the lines were shown. Run `callers --id "
                     f"{plan['id']}` and show the lines it prints, then ask again. Nothing was written.")
        now = o.file_sha(e["target"]) if Path(e["target"]).is_file() else None
        if now != known[rel]:
            sys.exit(f"{plan['id']}: {rel} has changed since the edit's lines were shown, so applying it would undo "
                     f"the change. Write it again from the live file, run `callers --id {plan['id']}`, show it, and ask "
                     "again. Nothing was written.")

def settle(plan, allowed=None, in_chat=False):
    """The plan with each pure rename edit whose base has changed made again from the live file (an edit that then
    changes nothing is dropped); refused when any other edit's base changed. Nothing is written but the new staged
    copies under callers/applied/. `allowed` ({old: new}) is what the unit renames."""
    if allowed is not None:
        check_renames(plan, allowed)
    if in_chat:
        check_chat_targets(plan)
    edits = []
    for e in plan["edits"]:
        e = followed(plan, e) if pure_rename(plan, e) else e
        if e is None:  # its caller was archived since: nothing to rewrite
            continue
        if not moved(plan, e):
            edits.append(e)
            continue
        if not pure_rename(plan, e):
            sys.exit(f"{plan['id']}: the edit of {e['path']} was staged against a version that has changed since, and "
                     f"it holds more than the rename's rewrites. Run `callers --id {plan['id']}`, which stages the "
                     "rewrites again from the live files, then make your change on top and show the new edit. Nothing "
                     "was written.")
        live = text(e["target"])
        new = rewritten(live, e["path"], renames_of(plan["stage"]), plan["live_dir"])
        if live is None or new == live:
            continue
        out = folder(plan["stage"]) / "applied" / e["path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(new.encode("utf-8"))
        shutil.copymode(e["target"], out)
        edits.append({**e, "staged": out})
    return {**plan, "edits": edits}

def restage(plan, e, rel, target):
    """Write the rule's rewrites of the live `target` as the staged edit at `rel`, with its base; or remove the
    staged edit when there is nothing to rewrite there any more."""
    stage = Path(plan["stage"])
    live = text(target)
    new = rewritten(live, rel, renames_of(stage), plan["live_dir"]) if live is not None else None
    if new is None or new == live:
        return
    out = stage / "edits" / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(new.encode("utf-8"))
    shutil.copymode(target, out)
    record(stage, rel, target, {})

def refresh(plan):
    """Before a page is built: each pure rename edit whose file has changed, moved (its caller renamed since) or gone
    (its caller archived) is staged again from what is live, so the page shows what apply will write. Returns True
    when anything was restaged."""
    changed = False
    for e in plan["edits"]:
        if not pure_rename(plan, e):
            continue
        f = followed(plan, e)
        if f is not None and f["path"] == e["path"] and not moved(plan, e):
            continue
        Path(e["staged"]).unlink()
        forget(plan["stage"], e["path"])
        if f is not None:
            restage(plan, e, f["path"], f["target"])
        changed = True
    return changed

# ---------- the staged copy of a renamed skill ----------

COPY = "copy.json"  # in callers/: the staged copy's source and digest, and the history at that moment
SOURCE = "source"  # in callers/: the source as it was when the copy was made (every file but the junk)

def record_copy(stage, dest, src, mapping):
    """Keep what a rename's staged copy was made from: the source's files as they were, and which history entries
    were complete then, so that rewrites by units applied later can be told from any other change."""
    import history as h
    import organizer as o
    folder(stage).mkdir(parents=True, exist_ok=True)
    base = folder(stage) / SOURCE
    shutil.rmtree(base, ignore_errors=True)
    shutil.copytree(src, base, ignore=shutil.ignore_patterns(*o.JUNK))
    project = o.project_of(Path(stage).parent.parent)  # the history names files as the project does
    (folder(stage) / COPY).write_text(json.dumps({
        "name": Path(dest).name, "source": o.record_path(src, project), "copy_digest": o.skill_digest(dest),
        "mapping": mapping, "since": h.complete_names(Path(stage).parent.parent)}, indent=1), encoding="utf-8")

def renamed_since(home, since):
    """{old name: new name} that units completed after `since` (entry names) renamed or merged away."""
    import history as h
    found = {}
    for entry, r in h.complete_entries(home):
        if entry.name in since or not r.get("added"):
            continue
        found.update({n: r["added"] for n in (*r.get("removed", []), *r.get("inbox", [])) if n != r["added"]})
    return found

def to_live(home, renamed):
    """({old name: the name that is live now}, [names gone]): each rename followed through the history (renamed, then
    renamed or merged again) to where it ends; a chain that ends where nothing is live (archived) is not followed, and
    the name it ends at is listed as gone."""
    import callers
    live, found, gone = callers.live_names(Path(home).parent / "skills"), {}, []
    for name in renamed:
        end, seen = name, set()
        while end in renamed and end not in seen:
            seen.add(end)
            end = renamed[end]
        if end in live:
            found[name] = end
        else:
            gone.append(end)
    return found, sorted(set(gone))

def contents(folder):
    import organizer as o
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in o.entry_files(folder)}

def expected(base, mapping):
    """The base source with the rule's rewrites of `mapping`, file by file, as bytes."""
    out = {}
    for rel, data in contents(base).items():
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            out[rel] = data
            continue
        new = rn.rewrite_text(text, rn.substitution(mapping), rn.kind_of(rel), "skill", None,
                              rn.depth_in_skill(rel))[0] if mapping else text
        out[rel] = new.encode("utf-8")
    return out

def refresh_copy(stage):
    """When the staged copy is as the script made it and its source has changed since: the source must be what it was
    at staging with only the rule's rewrites of names that units applied since renamed. Then the copy is made again
    from it; any other change is refused, nothing written. Returns the files (paths inside the skill) that differ,
    which are all a page may have shown in an earlier state; an empty set when nothing changed."""
    import family as fm
    import organizer as o
    path = folder(stage) / COPY
    if not path.is_file():
        return set()
    rec = json.loads(path.read_text(encoding="utf-8"))
    home = Path(stage).parent.parent
    dest, src = Path(stage) / rec["name"], o.recorded_path(rec["source"], o.project_of(home))
    base = folder(stage) / SOURCE
    if not (dest / "SKILL.md").is_file() or not (src / "SKILL.md").is_file() or not base.is_dir():
        return set()
    now, then = contents(src), contents(base)
    if now == then:
        return set()
    mapping, gone = to_live(home, renamed_since(home, set(rec.get("since", []))))
    if expected(base, mapping) != now:
        left = (f" {', '.join(gone)} {'is' if len(gone) == 1 else 'are'} gone (nothing live answers to "
                f"{'it' if len(gone) == 1 else 'them'}), so a call to {'it' if len(gone) == 1 else 'them'} is left."
                if gone else "")
        sys.exit(f"{src.name} has changed since it was staged and shown, by more than the renames of units applied "
                 f"since.{left} Abandon the unit (`abandon --id {Path(stage).name}`, or its whole family) and stage "
                 "it again, then show it again. Nothing was written.")
    if o.skill_digest(dest) != rec["copy_digest"]:
        return set()  # the agent changed the copy: never overwritten (apply then refuses it as more than a rename)
    tmp = Path(stage) / f".{rec['name']}.again"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, ignore=shutil.ignore_patterns(*o.SKIP, "*.pyc"))
    fm.rewrite_copy(tmp, rec["name"], rec["name"], rn.substitution(rec["mapping"]), set(rec["mapping"]))
    shutil.rmtree(dest)
    tmp.rename(dest)
    record_copy(stage, dest, src, rec["mapping"])
    return {rel for rel in set(now) | set(then) if now.get(rel) != then.get(rel)}
