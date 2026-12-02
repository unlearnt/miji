"""miji abandon: take away a unit the person gave up, so no step asks the agent for a shell delete. Python 3 stdlib
only; imported by organizer.py, which provides the `abandon` command.

    abandon --home MIJIDIR --live LIVE --id <unit>

Removes, when present, exactly: MIJIDIR/staging/<unit>, MIJIDIR/reviews/<unit>, <unit>-spec and <unit>-diff, and
MIJIDIR/local/runs/<unit> (the transcripts and grader replies of its test runs).
Never the history, the catalog, the inbox or LIVE. It needs the person's words (--approved-in-chat). Refused for a
unit the history shows applied or half applied, or when an entry cannot be
read; for an id that is not a plain unit name; and when any folder on the way, or the folder itself, is a link. A
link inside a removed folder is removed, never followed. Prints what it removed.
"""
import json, os, shutil, sys
from pathlib import Path

import organizer as o

def unit_folders(home, unit):
    return [home / "staging" / unit, *(home / "reviews" / r for r in o.review_ids(unit)), home / o.LOCAL / "runs" / unit]

def refuse_applied(home, unit):
    import history as h
    unreadable = h.unreadable_names(home)
    if unreadable:
        sys.exit(f"History entries cannot be read ({', '.join(unreadable)}), so whether {unit} was applied cannot be "
                 "told; nothing was removed.")
    applied = [p.name for p, r in h.all_entries(home) if o.name_key(str(r.get("id"))) == o.name_key(unit)]
    if applied:
        sys.exit(f"{unit} was applied (or applying it started): {', '.join(applied)}. An applied unit is never "
                 "abandoned; a restore brings back what it changed.")

def refuse_links(home, folder):
    """Every folder from MIJIDIR down to `folder`, and `folder` itself, is a real folder (or absent)."""
    rel = folder.relative_to(home)
    for depth in range(1, len(rel.parts) + 1):
        step = home.joinpath(*rel.parts[:depth])
        if step.is_symlink():
            sys.exit(f"{step} is a link, which may lead anywhere on this machine; it is never followed. Nothing was "
                     "changed.")

def cmd_abandon(a):
    home = Path(os.path.abspath(Path(a.home).expanduser()))
    unit = o.unit_id(a.id)
    if home.is_symlink():
        sys.exit(f"{home} is a link; abandon never follows one.")
    words = (a.approved_in_chat or "").strip()
    if not words:
        sys.exit("Abandoning a unit removes its staged work: give the person's words with --approved-in-chat.")
    refuse_applied(home, unit)
    folders = unit_folders(home, unit)
    for folder in folders:
        refuse_links(home, folder)
    removed = []
    for folder in folders:
        if folder.is_dir():
            shutil.rmtree(folder)  # rmtree removes a link inside the folder and never follows it
            removed.append(o.record_path(folder, o.project_of(home)))
    print(json.dumps({"unit": unit, "removed": removed}))

def add_abandon_parser(sub):
    p = sub.add_parser("abandon", help="remove a unit the person gave up: its staging, review and test-run folders")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", required=True, help="the unit")
    p.add_argument("--approved-in-chat", metavar="QUOTE", help="the person's words agreeing to abandon it")
    p.set_defaults(fn=cmd_abandon)
