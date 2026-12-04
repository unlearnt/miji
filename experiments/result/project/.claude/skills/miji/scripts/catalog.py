"""miji catalog-data: the facts of each skill in the manual, from the history and the skill's own files, so the
catalog states only what is true. Python 3 stdlib only; imported by organizer.py.

The agent writes only each entry's "For" and "Use it by saying" lines; everything else comes from here. Names a
skill mentions that no longer exist are listed as possibly stale, for the agent to check one by one.
"""
import json, re, shutil, sys
from pathlib import Path

import history as h
import organizer as o
from shape import requires_of

def touches(record, skill, live):
    keys = [o.name_key(k) for k in (live.parent.name, live.name, skill)]
    edited = any([o.name_key(k) for k in Path(e["path"]).parts[:3]] == keys for e in record.get("edits", []))
    return record.get("added") == skill or skill in record.get("removed", []) or edited

def marked(name):
    """Where a name is written as a name, whatever its form: a command, a path part, in backticks, before the
    word skill, or a whole heading."""
    n = re.escape(name)
    return (rf"(?<![\w`])/{n}(?![\w-])|(?<=[\w.-]/){n}(?=/)|`{n}`|(?<![\w-]){n}(?=\s+skill\b)"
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

def facts(home, live):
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
                     if isinstance(r.get("approval"), dict) and r["approval"].get("risk")), None)
        out.append({"name": skill,
                    "from": sorted(n for n in [*first[1].get("removed", []), *first[1].get("inbox", [])] if n != skill),
                    "risk": risk,
                    "requires": requires_of(live / skill) if (live / skill).is_dir() else [],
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

def add_catalog_parser(sub):
    c = sub.add_parser("catalog-data", help="the facts of each skill in the manual, for writing the catalog")
    c.add_argument("--home", required=True)
    c.add_argument("--live", required=True)
    c.set_defaults(fn=cmd_catalog_data)
