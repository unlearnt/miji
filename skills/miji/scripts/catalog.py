"""miji catalog-data, catalog and catalog-note: the facts of each skill in the manual, from the history and the
skill's own files; the catalog page written whole from them (catalog_page.py); the words only a person-facing writer
can supply (catalog_notes.py). Python 3 stdlib only; imported by organizer.py, apply.py and batch.py.

Names a skill mentions that no longer exist are listed as possibly stale, for the agent to check one by one.
"""
import json, os, re, shutil, sys
from pathlib import Path

import history as h
import organizer as o
from shape import requires_of

def touches(record, skill, live):
    keys = [o.name_key(k) for k in (live.parent.name, live.name, skill)]
    edited = any([o.name_key(k) for k in Path(e["path"]).parts[:3]] == keys for e in record.get("edits", []))
    return record.get("added") == skill or skill in record.get("removed", []) or edited

def marked(name):
    """Where a name is written as a name, whatever its form: a command (in backticks too, never a path such as
    ./name, /name.md or /name/x), a path part, in backticks, before the word skill, or a whole heading."""
    n = re.escape(name)
    return (rf"(?<![\w.])/{n}(?![\w/-]|\.\w)|(?<=[\w.-]/){n}(?=/)|`{n}`|(?<![\w-]){n}(?=\s+skill\b)"
            rf"|(?m:^#+ (?i:{n})\s*$)")

def mentioned(text, names, own_former=()):
    """The names the text uses as names, by the rule a rename uses (renames.name_pattern): a one-word name only
    where it is marked as a name, a name of several parts as a whole word. A skill's own former names count only
    where marked, so its plain description of its job is never taken for a name."""
    from renames import name_pattern
    return sorted(n for n in names
                  if re.search(marked(n) if n in own_former else name_pattern(n), text))

def skill_text(folder):
    """The skill's own text, without its test cases (their job names are not references)."""
    return "\n".join(p.read_bytes().decode("utf-8", errors="replace") for p in o.files_of(folder)
                     if p.relative_to(folder).parts[0] != "evals")

def facts(home, live, look_on_path=True):
    import origins
    entries = h.complete_entries(home)
    in_manual, where_from = h.manual(home), origins.of_manual(home)
    live_names = {d.name for d in live.iterdir() if (d / "SKILL.md").is_file()} if live.is_dir() else set()
    ever = {n for _, r in entries for n in [r.get("added"), *r.get("removed", []), *r.get("inbox", [])] if n}
    out = []
    for skill in sorted(in_manual):
        mine = [(p, r) for p, r in entries if touches(r, skill, live)]
        first = next(((p, r) for p, r in mine if r.get("added") == skill), (None, {}))
        text = skill_text(live / skill) if (live / skill).is_dir() else ""
        former = {n for _, r in mine for n in [*r.get("removed", []), *r.get("inbox", [])]}
        risk = next((r["approval"].get("risk") for _, r in reversed(mine)
                     if isinstance(r.get("approval"), dict) and isinstance(r["approval"].get("risk"), str)
                     and r["approval"]["risk"]), None)
        out.append({"name": skill,
                    "from": sorted(n for n in [*first[1].get("removed", []), *first[1].get("inbox", [])] if n != skill),
                    "risk": risk,
                    "requires": requires_of(live / skill, look_on_path) if (live / skill).is_dir() else [],
                    "how": first[1].get("kind"), "origin": where_from.get(skill, []),
                    "entry": mine[-1][0].name if mine else None,
                    "last_changed": mine[-1][1].get("completed") if mine else None,
                    "mentions": mentioned(text, live_names - {skill}),
                    "possibly_stale": mentioned(text, ever - live_names - {skill}, former)})
    return out

def requires_table(skills):
    """Each outside program the skills appear to call (detected, check each), who needs it, and whether it is
    installed on this machine."""
    table = {}
    for s in skills:
        for prog in s["requires"]:
            table.setdefault(prog, {"skills": [], "installed": shutil.which(prog) is not None})["skills"].append(s["name"])
    return table

def cmd_catalog_data(a):
    home, live = Path(a.home).expanduser(), Path(a.live).expanduser()
    skills = facts(home, live)
    import flow as fl
    json.dump({"skills": skills, "requires": requires_table(skills), "flow": fl.catalog_flow(home, live)},
              sys.stdout, indent=1)
    print()

# ---------- the page and its notes ----------

def write_catalog(home, live):
    """Write the catalog whole; returns the render's report."""
    import catalog_notes as cn
    import catalog_page as cp
    text, report = cp.page(home, live)
    cn.replace_file(home, cp.CATALOG_FILE, text)
    return report

def render_after(home, live):
    """Render once a unit, a batch or a note is recorded. A failure is reported, never raised: what was recorded
    stands."""
    try:
        return write_catalog(home, live)
    except SystemExit as e:
        why = str(e.code)
    except Exception as e:  # anything at all: the apply that called this is complete and must not fail now
        why = f"{type(e).__name__}: {e}"
    then = "" if "run `catalog`" in why else " Fix that, then run `catalog` to write it."
    return {"error": f"The catalog was not written: {why}{then}"}

def paths(a):
    return Path(a.home).expanduser(), Path(os.path.abspath(Path(a.live).expanduser()))

def cmd_catalog(a):
    home, live = paths(a)
    json.dump(write_catalog(home, live), sys.stdout, indent=1)
    print()

NOTE_NEEDS = {"skill": ("for_", "say", "group"), "groups": (), "overlap": ("reason",), "pending": ("checked",),
              "not_adopted": ("reason",), "archived": ("reason",)}
NOTE_EXTRAS = ("for_", "say", "group", "reason", "checked")

def flag(dest):
    return "--" + dest.rstrip("_").replace("_", "-")

def check_note_args(a):
    """The one thing noted, and only the options it takes."""
    what = next(k for k in NOTE_NEEDS if getattr(a, k) is not None)
    needs = NOTE_NEEDS[what]
    missing = [flag(k) for k in needs if getattr(a, k) is None]
    stray = [flag(k) for k in NOTE_EXTRAS if k not in needs and getattr(a, k) is not None]
    if missing or stray:
        takes = ", ".join(flag(k) for k in needs) or "no other option"
        sys.exit(f"{flag(what)} takes {takes}" + (f"; give {', '.join(missing)}" if missing else "")
                 + (f"; leave out {', '.join(stray)}" if stray else "") + ".")
    return what

def noted(a, home, live, notes):
    import catalog_notes as cn
    import catalog_page as cp
    what = check_note_args(a)
    manual = h.manual(home)
    pending = {p["name"]: p["digest"] for p in cp.pending_skills(home, live, manual)}
    if what == "skill":
        return cn.with_skill(notes, a, home, manual)
    if what == "groups":
        return cn.with_groups(notes, a.groups)
    if what == "overlap":
        return cn.with_overlap(notes, a.overlap, a.reason, manual)
    if what == "pending":
        return cn.with_check(notes, a.pending, a.checked, pending)
    if what == "not_adopted":
        return cn.with_reason(notes, what, a.not_adopted, a.reason, pending, "pending")
    present = set(manual) | set(pending)
    archived = {x["name"] for x in cp.archived_skills(h.complete_entries(home), present)}
    return cn.with_reason(notes, what, a.archived, a.reason, archived, "archived")

def cmd_catalog_note(a):
    import catalog_notes as cn
    home, live = paths(a)
    cn.save(home, noted(a, home, live, cn.read(home)))
    json.dump(render_after(home, live), sys.stdout, indent=1)
    print()

def add_note_parser(sub):
    n = sub.add_parser("catalog-note", help="the catalog's words a script cannot know; renders the catalog after")
    n.add_argument("--home", required=True)
    n.add_argument("--live", required=True)
    one = n.add_mutually_exclusive_group(required=True)
    one.add_argument("--skill", help="a skill in the manual: give --for, --say and --group")
    one.add_argument("--groups", nargs="+", metavar="GROUP", help="the order of the groups on the page")
    one.add_argument("--overlap", nargs="+", metavar="SKILL", help="skills in the manual kept apart: give --reason")
    one.add_argument("--pending", metavar="SKILL", help="a pending skill that was checked: give --checked")
    one.add_argument("--not-adopted", metavar="SKILL", help="a pending skill kept out on purpose: give --reason")
    one.add_argument("--archived", metavar="SKILL", help="an archived skill: give --reason")
    n.add_argument("--for", dest="for_", help="one line on what the skill does for the person")
    n.add_argument("--say", help="two or three requests that bring it in")
    n.add_argument("--group", help="the group it is listed under")
    n.add_argument("--reason")
    n.add_argument("--checked", help="what the check found, such as \"likely simple\" or \"overlaps fa-x\"")
    n.set_defaults(fn=cmd_catalog_note)

def add_catalog_parser(sub):
    c = sub.add_parser("catalog-data", help="the facts of each skill in the manual, for writing the catalog")
    c.add_argument("--home", required=True)
    c.add_argument("--live", required=True)
    c.set_defaults(fn=cmd_catalog_data)
    r = sub.add_parser("catalog", help="write the catalog page whole, from the history, the live files and the notes")
    r.add_argument("--home", required=True)
    r.add_argument("--live", required=True)
    r.set_defaults(fn=cmd_catalog)
    add_note_parser(sub)
