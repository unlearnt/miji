"""miji origins: where each skill in the manual came from, replayed from the history (GLOSSARY: Origin). Python 3
stdlib only; used by organizer.py (`origins`), catalog.py and updates.py. Nothing new is stored: every entry keeps
the inbox items it used up with their origin records, and the skills it took out.

A skill's origins are one per skill that went into it:
  source      a skill taken from a source: its name, address, path in it, the commit taken, the license's first line
  local       a folder on this machine it was transferred from, with the digest of that folder when it was taken
  draft       written with the person (miji-forge)
  in-project  a skill already in the project, adopted where it was
  other       an origin record that names something else (a `--origin` text), or no record at all
A merge gathers the origins of everything it takes in; a skill merged away passes its origins on. An improvement
that uses an inbox item (an update) replaces the origin it updates, or adds one. A restore brings back the origins
the restored version had in the entry it came from.
"""
import json, sys
from pathlib import Path

import history as h
import organizer as o

KEPT = {"source": ("source", "address", "path", "commit", "license", "license_line"), "local": ("folder", "given", "digest"),
        "draft": (), "other": ("text", "folder")}

TEXT_FIELDS = ("origin", "source", "given", "address", "path", "commit", "license", "license_line", "digest")

def readable(record):
    """The record has the shape miji writes: every field a command reads is text (or absent), and is_local is true
    or false. The record is committed, so anyone may have edited it; one that is not is never acted on."""
    return (isinstance(record, dict) and all(record.get(k) is None or isinstance(record[k], str) for k in TEXT_FIELDS)
            and isinstance(record.get("is_local", False), bool))

def from_record(record):
    """An origin from an inbox item's origin record (None when there was none)."""
    if record is None:
        return {"kind": "other", "text": "no origin record"}
    if not readable(record):
        return {"kind": "other", "text": "unreadable origin record"}
    if record.get("origin") == "source":
        return {"kind": "source", **{k: record.get(k) for k in KEPT["source"]}}
    if record.get("origin") == "forged":
        return {"kind": "draft"}
    if record.get("is_local") is True:
        given = {"given": record["given"]} if record.get("given") else {}
        return {"kind": "local", "folder": record.get("source"), **given, "digest": record.get("digest")}
    return {"kind": "other", "text": str(record.get("origin")), "folder": record.get("source")}

def of_item(entry, name):
    """The origin of an inbox item one entry used up, as its kept record says. An update taken by `updates take`
    also says which origin it replaces (`replaces`: the entry and item of that origin)."""
    record = o.read_origin(o.origin_path(entry / "before" / "inbox", name))
    found = {**from_record(record), "item": name, "entry": entry.name}
    replaces = record.get("replaces") if readable(record) else None
    if isinstance(replaces, dict) and all(isinstance(replaces.get(k), str) for k in ("entry", "item")):
        found["replaces"] = {"entry": replaces["entry"], "item": replaces["item"]}
    return found

def identity(origin):
    """What makes two origins the same place: an update replaces the origin it is an update of."""
    kind = origin["kind"]
    if kind == "source":
        return (kind, origin.get("source"), origin.get("path"))
    if kind in ("local", "in-project"):
        return (kind, origin.get("folder") or origin.get("skill"))
    return None  # a draft or an unknown origin is never the same as another

def with_update(origins, new):
    """`origins` with `new` in place of the one origin it updates: the one it names as replaced, else the first of
    the same place; or added at the end."""
    replaces = new.get("replaces")
    new = {k: v for k, v in new.items() if k != "replaces"}
    hit = next((i for i, x in enumerate(origins) if replaces and (x.get("entry"), x.get("item")) ==
                (replaces["entry"], replaces["item"])), None)
    key = identity(new)
    if hit is None and key is not None:
        hit = next((i for i, x in enumerate(origins) if identity(x) == key), None)
    if hit is None:
        return (*origins, new)
    return (*origins[:hit], new, *origins[hit + 1:])

def taken_in(entry, record, state):
    """The origins of what this entry put live: those of the skills it took out (a pending one was already in the
    project) and of the inbox items it used up."""
    found = ()
    for name in record.get("removed", []):
        found += state.get(name, ({"kind": "in-project", "skill": name, "entry": entry.name},))
    for name in record.get("inbox", []):
        found = (*found, {k: v for k, v in of_item(entry, name).items() if k != "replaces"})
    return found

def restored(record, sides):
    """The origins the restored version had in the entry it came from (one already in the project if it was not in
    the manual then)."""
    of = record.get("restore_of") if isinstance(record.get("restore_of"), dict) else {}
    skill, side = of.get("skill"), of.get("side")
    found = sides.get(of.get("entry"), {}).get(side, {}).get(skill)
    return found if found is not None else ({"kind": "in-project", "skill": skill, "entry": of.get("entry")},)

def replay(home):
    """{skill in the manual: (origin, ...)}, from the complete entries in order."""
    state, sides = {}, {}
    for entry, r in h.complete_entries(home):
        before, added = dict(state), r.get("added")
        if r["kind"] == "observed":  # a hand change: the skill keeps its origins, or leaves the manual
            new = state.get(added) if added else None
        elif r["kind"] == "restore" and added:
            new = restored(r, sides)
        elif r["kind"] == "improvement" and added in state:
            new = state[added]
            for name in r.get("inbox", []):
                new = with_update(new, of_item(entry, name))
        else:
            new = taken_in(entry, r, state) if added else None
        for name in r.get("removed", []):
            state.pop(name, None)
        if added and new is not None:
            state[added] = new
        sides[entry.name] = {"before": before, "after": dict(state)}
    return state

def numbered(origins):
    return [{"n": i, **x} for i, x in enumerate(origins, 1)]

def of_manual(home):
    """{skill: [origin with its number, ...]} for every skill in the manual."""
    manual, found = h.manual(home), replay(home)
    return {name: numbered(found.get(name, ())) for name in sorted(manual)}

def of_skill(home, skill):
    found = of_manual(home)
    if skill not in found:
        sys.exit(f"{skill} is not in the manual, so it has no recorded origins. `origins` lists every skill's.")
    return found[skill]

def cmd_origins(a):
    home = Path(a.home).expanduser()
    found = {a.skill: of_skill(home, a.skill)} if a.skill else of_manual(home)
    json.dump({"skills": found}, sys.stdout, indent=1)
    print()

def add_origins_parser(sub):
    p = sub.add_parser("origins", help="where each skill in the manual came from, from the history (read-only)")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--skill", help="only this skill")
    p.set_defaults(fn=cmd_origins)
