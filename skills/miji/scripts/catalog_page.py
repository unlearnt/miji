"""miji catalog: MIJIDIR/CATALOG.md, written whole every time from the history, the live files, the flow and the scan,
with the words only a person-facing writer can supply taken from catalog-notes.json (catalog_notes.py). Python 3
stdlib only; imported by catalog.py. Same inputs, same bytes: dates come from the history and the notes, never the
clock, and paths are the project's own. A hand edit to the page is overwritten by the next render.
"""
import os
from pathlib import Path

import catalog as c
import catalog_notes as cn
import history as h
import organizer as o

CATALOG_FILE = "CATALOG.md"
NOT_WRITTEN = "(not written yet)"
UNGROUPED = cn.UNGROUPED
SHOWN_FOLDERS = ("references", "scripts")  # the files of a skill worth knowing about
MISSING_LINE = "- **Missing:** its folder was removed by hand and miji has not recorded that yet"
TAKEN_OUT = ("archive", "merge")  # the units whose removed skills are archived (an adoption only renames)
OWN_LINE = ("`miji`, `miji-transfer`, `miji-transform`, `miji-forge`, `miji-cultivate`, `miji-cleanse`, `miji-refine`: "
            "the skills that keep this catalog. Not part of your manual.")
HOW_TO = ("How to change this manual: install or copy a skill into `{live}/` and call the miji skill the way your "
          "tool calls skills (`/miji` in Claude Code, `@miji` in OpenCode); ask to \"transfer a skill from my personal "
          "skills\" (miji-transfer); ask to \"create a new skill\" (miji-forge); ask to \"cleanse unused skills\" "
          "(miji-cleanse); or ask to \"cultivate my most-used skills\" (miji-cultivate). Every change is listed in "
          "`changelog/README.md`.")

# ---------- small helpers ----------

def day(stamp):
    return (stamp or "")[:10]

def joined(items):
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"

def flat(text):
    return " ".join(str(text).split())

def no_tags(text):
    """Free text as the page shows it: an unclosed `<!--` (or any tag) in it cannot hide the rest of the page."""
    return text.replace("<", "&lt;")

def page_notes(value):
    """The notes with every text value given through no_tags; keys (skill names) are left as they are."""
    if isinstance(value, dict):
        return {k: page_notes(v) for k, v in value.items()}
    if isinstance(value, list):
        return [page_notes(v) for v in value]
    return no_tags(value) if isinstance(value, str) else value

def cell(text):
    return flat(text).replace("\\", "\\\\").replace("|", "\\|")

# ---------- the facts beyond catalog-data ----------

def pending_skills(home, live, manual):
    """Each skill in the skills folder or the inbox that is not in the manual (miji's own excepted): its name,
    whether it is active, its digest, and the project paths of same-named skills in other skills folders."""
    import scan
    project = live.parent.parent
    elsewhere = [(scope, t) for f, scope in scan.other_skill_folders(live) for t in scan.listed_skills(f)]
    found = [s for s in o.read_skills(live, "live", set(manual)).values() if not s["own"] and not s["in_manual"]]
    found += list(o.read_skills(home / "inbox", "inbox").values())
    return [{"name": s["folder"], "active": s["where"] == "live", "digest": s["hash"],
             "same_name_at": sorted(Path(os.path.relpath(x["path"], project)).as_posix()
                                    for x in scan.same_name_at(s, elsewhere))} for s in found]

def missing_skills(live, manual):
    """The skills in the manual whose folders the scan counts as removed: gone by hand, not recorded yet."""
    import scan
    present = o.read_skills(live, "live", set(manual))
    return {s["name"] for s in scan.scan_statuses(present, {"seen": {}, "adopted": manual})
            if s["in_manual"] and not s["own"]}

def elsewhere_names(live):
    import scan
    return sorted({t["name"] for f, scope in scan.other_skill_folders(live) if scope == "project"
                   for t in scan.listed_skills(f)})

def archived_skills(entries, present):
    """Each skill an archive or a merge took out and that is not back: when, the entry, and what it went into."""
    found = {}
    for i, (p, r) in enumerate(entries):
        if r["kind"] not in TAKEN_OUT:
            continue
        for name in [*r.get("removed", []), *r.get("inbox", [])]:
            if name != r.get("added"):
                found[name] = {"name": name, "order": i, "entry": p.name, "date": day(r.get("completed")),
                               "into": r.get("added")}
    return sorted((x for x in found.values() if x["name"] not in present), key=lambda x: (-x["order"], x["name"]))

def later_merges(entries, skill):
    """The skills merged into this one after it first joined the manual."""
    adds = [r for _, r in entries if r.get("added") == skill]
    return [n for r in adds[1:] if r["kind"] == "merge"
            for n in sorted({*r.get("removed", []), *r.get("inbox", [])} - {skill})]

# ---------- one skill ----------

NOT_GIVEN = ("no origin record", "unreadable origin record")  # what origins.py says when no text was given

def origin_detail(x, kinds):
    """One origin on one line; `kinds` maps a history entry to its kind, for an origin an improvement brought in."""
    if x["kind"] == "other":
        text = flat(x.get("text") or "")
        if not text or text in NOT_GIVEN:
            return None
        text = no_tags(text)
        return f"improved with {text}" if kinds.get(x.get("entry")) == "improvement" else f"installed from {text}"
    if x["kind"] == "source":
        return (f"taken from {x.get('address')} at {x.get('commit')}, first line of the license file: "
                f"{no_tags(flat(x.get('license_line') or 'no license file'))}")
    if x["kind"] == "local":
        return (f"transferred from `{x['folder']}`" if x.get("folder") else
                f"transferred from {x.get('place')} `{x.get('folder_name')}`")
    return "written with you through miji-forge" if x["kind"] == "draft" else None

def origin_line(fact, entries):
    frm, how = fact["from"], fact["how"]
    head = {"adoption": f"adopted from {frm[0]}" if frm else "adopted",
            "merge": f"merged from {' + '.join(frm)}", "restore": "restored from the history"}.get(how, how)
    then = later_merges(entries, fact["name"])
    kinds = {p.name: r["kind"] for p, r in entries}
    details = [d for d in dict.fromkeys(origin_detail(x, kinds) for x in fact["origin"]) if d]
    return "; ".join([f"{head}, then {' + '.join(then)}" if then else head, *details])

def includes_line(folder, calls, manual):
    files = sorted(flat(p.relative_to(folder).as_posix()) for p in (o.files_of(folder) if folder.is_dir() else [])
                   if p.relative_to(folder).parts[0] in SHOWN_FOLDERS)
    named = [flat(n) if n in manual else f"{flat(n)} (pending)" for n in calls if n not in o.OWN_SKILLS]
    return "; ".join([", ".join(files) or "instructions only", *([f"calls {joined(named)}"] if named else [])])

def skill_entry(fact, note, live, manual, entries, missing):
    includes = (MISSING_LINE if fact["name"] in missing
                else f"- **Includes:** {includes_line(live / fact['name'], fact['mentions'], manual)}")
    lines = [f"### {fact['name']}", f"- **For:** {note.get('for', NOT_WRITTEN)}",
             f"- **Use it by saying:** {note.get('say', NOT_WRITTEN)}", includes,
             f"- **Origin:** {origin_line(fact, entries)}", f"- **Last changed:** {day(fact['last_changed'])}"]
    return lines + ([f"- **Note:** {no_tags(flat(fact['risk']))}"] if fact["risk"] else [])

# ---------- the sections ----------

def group_order(groups, notes):
    named = [g for g in notes["groups"] if g in groups]
    rest = sorted(g for g in groups if g not in named and g != UNGROUPED)
    return named + rest + ([UNGROUPED] if UNGROUPED in groups else [])

def manual_sections(facts, notes, live, manual, entries, missing):
    groups = {}
    for f in facts:
        groups.setdefault(notes["skills"].get(f["name"], {}).get("group", UNGROUPED), []).append(f)
    out = []
    for g in group_order(groups, notes):
        entries_text = ["\n".join(skill_entry(f, notes["skills"].get(f["name"], {}), live, manual, entries,
                                               missing))
                        for f in groups[g]]
        out.append(f"## {g}\n" + "\n\n".join(entries_text))
    return out

def flow_section(flow):
    if not flow or not flow["stages"]:
        return []
    rows = ["## Flow", "| Stage | What happens | Skill |", "| --- | --- | --- |"]
    for s in flow["stages"]:
        kept = f' (kept together: "{no_tags(cell(s["keep_two"]["reason"]))}")' if s["keep_two"] else ""
        skills = ", ".join(map(cell, s["skills"])) or "— (gap)"
        rows.append(f"| {no_tags(cell(s['name']))} | {no_tags(cell(s['does']))} | {skills}{kept} |")
    support = [f"Support: {', '.join(no_tags(flat(n)) for n in flow['support'])}"] if flow["support"] else []
    return ["\n".join(rows + ([""] + support if support else []))]

def listed(title, lines):
    return [f"## {title}\n" + "\n".join(lines)] if lines else []

def overlap_lines(notes, manual):
    shown = sorted((x for x in notes["overlaps"] if set(x["skills"]) <= set(manual)), key=lambda x: x["skills"])
    return [f"- {joined(f'`{n}`' for n in x['skills'])}: {x['reason']}" for x in shown]

def pending_line(p, notes):
    parts = ["active, in the skills folder" if p["active"] else "in the inbox, not active"]
    check = notes["pending"].get(p["name"])
    if check and check["digest"] == p["digest"]:
        parts.append(f"checked {check['date']}: {check['checked']}")
    parts += [f"another skill of the same name is at `{flat(x)}`; see which one your tool loads"
              for x in p["same_name_at"]]
    return f"- `{flat(p['name'])}`: {' · '.join(parts)}"

def archived_line(x, notes):
    reason = notes["archived"].get(x["name"])
    why = (f"merged into `{x['into']}`" + (f" ({reason})" if reason else "")) if x["into"] else (reason or "archived")
    return f"- `{x['name']}`: {x['date']}, {why}. Restore from history entry `{x['entry']}`."

def header(entries, in_manual, pending, archived, live):
    updated = day(entries[-1][1].get("completed")) if entries else ""
    counts = f"{in_manual} skills in your manual · pending: {len(pending)} · archived: {len(archived)}"
    return [f"# Skills catalog\n{f'Updated {updated} · ' if updated else ''}{counts}",
            HOW_TO.format(live=f"{live.parent.name}/{live.name}")]

# ---------- the page ----------

def gather(home, live):
    entries, manual = h.complete_entries(home), h.manual(home)
    pending = pending_skills(home, live, manual)
    present = set(manual) | {p["name"] for p in pending}
    facts = c.facts(home, live, look_on_path=False)  # the same page on every machine
    import flow as fl
    return {"entries": entries, "manual": manual, "pending": pending, "facts": facts, "notes": page_notes(cn.read(home)),
            "archived": archived_skills(entries, present), "missing": missing_skills(live, manual),
            "flow": fl.catalog_flow(home, live),
            "requires": c.requires_table(facts)}

def text_of(d, live):
    notes, pending = d["notes"], d["pending"]
    waiting = [p for p in pending if p["name"] not in notes["not_adopted"]]
    sections = [*header(d["entries"], len(d["manual"]) - len(d["missing"]), pending, d["archived"], live),
                *manual_sections(d["facts"], notes, live, d["manual"], d["entries"], d["missing"]),
                *flow_section(d["flow"]),
                *listed("Overlaps to watch", overlap_lines(notes, d["manual"])),
                "## Pending\n" + ("\n".join(pending_line(p, notes) for p in waiting) or "Nothing pending."),
                *listed("Not adopted", [f"- `{flat(p['name'])}`: {notes['not_adopted'][p['name']]}" for p in pending
                                        if p["name"] in notes["not_adopted"]]),
                *listed("Archived", [archived_line(x, notes) for x in d["archived"]]),
                *listed("Not managed here", [f"- `{flat(n)}`" for n in elsewhere_names(live)]),
                *listed("Requires", [f"- `{prog}`: needed by {', '.join(v['skills'])}"
                                     for prog, v in sorted(d["requires"].items())]),
                f"## miji's own tools\n{OWN_LINE}"]
    return "\n\n".join(sections) + "\n"

def report(d):
    """What the agent acts on: skills with no note, notes written before the skill last changed, pending skills
    not checked since they last changed, and names a skill uses that no longer exist."""
    notes, names = d["notes"], [f["name"] for f in d["facts"]]
    checked = lambda p: notes["pending"].get(p["name"], {}).get("digest") == p["digest"]
    return {"written": CATALOG_FILE, "needs_lines": [n for n in names if n not in notes["skills"]],
            "reread": [n for n in names if n in notes["skills"]
                       and notes["skills"][n]["entry"] != cn.last_change(d["entries"], n)],
            "not_checked": sorted(p["name"] for p in d["pending"]
                                  if p["name"] not in notes["not_adopted"] and not checked(p)),
            "possibly_stale": {f["name"]: f["possibly_stale"] for f in d["facts"] if f["possibly_stale"]}}

def page(home, live):
    """(the page's text, the report), from what is recorded and live now."""
    d = gather(home, live)
    return text_of(d, live), report(d)
