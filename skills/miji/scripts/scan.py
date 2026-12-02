"""miji scan: what is live, in the inbox and in staging, against the history. Python 3 stdlib only.

Imported by organizer.py, which provides the `scan` command. It prints each live and inbox skill with its status
since the last record, the units left in staging, problems in the history, and the numbers a run reports.
"""
import json, os, subprocess, sys
from pathlib import Path

from organizer import (LOCAL, OWN_SKILLS, PROJECT_DOTDIRS, SELF_IGNORED, current_cache, first_notice, frontmatter,
                       old_personal_files, origin_path, read_origin, read_skills, same_folder, save_cache,
                       set_up_ignored, skill_digest)

GIT_SECONDS = 60
SHOWN_PATHS = 20  # tracked files named in the notice; the rest are in `paths`

def listed_skills(folder):
    """Name, description and path of each skill folder directly in `folder`. Read-only."""
    out = []
    for d in (sorted(folder.iterdir()) if folder.is_dir() else []):
        md = d / "SKILL.md"
        if not d.name.startswith(".") and md.is_file():
            meta = frontmatter(md.read_text(encoding="utf-8", errors="replace"))
            out.append({"folder": d.name, "name": meta.get("name", d.name),
                        "description": meta.get("description", ""), "path": str(d)})
    return out

def other_skill_folders(live):
    """(folder, scope) for every skill folder in the project other than LIVE: its other layouts. Detection
    stays inside the project; personal folders are read only when the person asks to transfer from one."""
    project, dotdir = live.parent.parent, live.parent.name
    places = [(project / d / "skills", "project") for d in PROJECT_DOTDIRS if d != dotdir]
    return [(f, scope) for f, scope in places if f.is_dir() and not same_folder(f, live)]

def same_name_at(skill, elsewhere):
    names = {skill["name"], skill["folder"]}
    return [{"path": t["path"], "scope": scope} for scope, t in elsewhere if names & {t["name"], t["folder"]}]

def scan_statuses(live, cache):
    """Each live skill's status: a manual skill against the digest the history recorded for it, a pending
    one against its hash at the last record. Also the skills that are gone."""
    seen, adopted = cache["seen"], cache["adopted"]
    for k, s in live.items():
        if k in adopted:
            s["status"] = "unchanged" if skill_digest(Path(s["path"])) == adopted[k] else "changed"
        else:
            s["status"] = "new" if k not in seen else ("unchanged" if seen[k] == s["hash"] else "changed")
    gone = [(k, v, True) for k, v in adopted.items() if k not in live] + \
           [(k, v, False) for k, v in seen.items() if k not in live and k not in adopted]
    return [{"folder": k, "name": k, "hash": v, "where": "live", "status": "removed", "in_manual": m,
             "own": k in OWN_SKILLS} for k, v, m in gone]

def unfinished_units(home):
    """Units left in staging: a run starts by reporting them, so none is forgotten or applied twice."""
    found = []
    for stage in sorted(p for p in (home / "staging").iterdir() if p.is_dir()) if (home / "staging").is_dir() else []:
        try:
            kind = json.loads((stage / "UNIT.json").read_text(encoding="utf-8")).get("kind")
        except (OSError, ValueError, AttributeError):
            kind = "batch" if (stage / "BATCH.json").is_file() else None  # a family's members are units of their own
        skill = next((d.name for d in sorted(stage.iterdir()) if d.name != "edits" and (d / "SKILL.md").is_file()),
                     None)
        found.append({"id": stage.name, "kind": kind, "skill": skill})
    return found

def scan_counts(live, removed, inbox, unfinished):
    """The numbers a run reports, so nobody counts by hand. miji's own tools are counted apart: a change to
    one means miji was updated, a missing one that it is incomplete."""
    own = [s for s in live.values() if s["own"]]
    changed = [s for s in live.values() if s["status"] == "changed"]
    return {"manual": sum(s["in_manual"] for s in live.values()), "own_tools": len(own),
            "pending_live": sum(not s["in_manual"] and not s["own"] for s in live.values()),
            "pending_inbox": len(inbox), "changed": sum(not s["own"] for s in changed),
            "removed": sum(not s["own"] for s in removed), "own_tools_changed": sum(s["own"] for s in changed),
            "own_tools_missing": sum(s["own"] for s in removed), "unfinished_units": len(unfinished)}

def annotate(home, live_dir, live, inbox):
    """What the flow, the history and the other skills say about each skill: its stage on the flow, and whether a
    pending one came back after a unit took it out, and which other skills a pending one names. Returns the counts these add."""
    import flow as fl
    flow_counts, places = fl.scan_facts(home, live_dir)
    for s in (*live.values(), *inbox.values()):
        if not s.get("own"):
            s["stage"] = places.get(s["folder"])
    import returned
    import family
    import observations
    family.names_in_pending(home, live_dir, [*live.values(), *inbox.values()])
    import ignored as ig
    ignored = ig.ignored_paths(live_dir.parent.parent)
    for s in live.values():
        if not s["own"] and not s["in_manual"]:
            s["git_ignored"] = ig.git_ignored_skill(Path(s["path"]), ignored)
    return {"flow": flow_counts, "returned": returned.annotate(home, live),
            "observations_open": observations.annotate(home, [*live.values(), *inbox.values()])}

def logging_state(home, live):
    """Whether the person was asked about usage logging on this machine, and whether it is on: read from the
    skills themselves, on when any editable live skill other than miji's own carries the logging line."""
    import consent
    return {"asked": consent.asked(home), "on": any(s["logs_usage"] for s in live.values() if not s["own"])}

def old_files(home):
    """The usage log or the manifest at the place an earlier copy kept them: named once, otherwise ignored."""
    found = [n for n in old_personal_files(home) if first_notice(home, f"old:{n}")]
    if not found:
        return {}
    paths = " ".join(str(home / n) for n in found)
    return {"old_files": {"paths": found, "note": f"{', '.join(found)} at the top of {home} were written by an "
                          "earlier miji: personal data that git can see and would commit. miji ignores them now. "
                          f"Remove them with `rm {paths}` (and `git rm --cached` on any that were committed)."}}

def tracked_personal(home, project):
    """Files git already tracks inside local/, reviews/ or staging/ (committed before they ignored themselves):
    named once, with how to stop tracking them."""
    folders = [str(home.resolve() / n) for n in (LOCAL, *SELF_IGNORED)]
    try:
        p = subprocess.run(["git", "-C", str(project), "ls-files", "-z", "--", *folders], capture_output=True,
                           timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    found = sorted(x for x in p.stdout.decode("utf-8", "replace").split("\0") if x) if p.returncode == 0 else []
    if not found or not first_notice(home, "tracked"):
        return {}
    shown = " ".join(found[:SHOWN_PATHS]) + (" ..." if len(found) > SHOWN_PATHS else "")
    return {"tracked_personal": {"paths": found, "note": "git already tracks these files in folders that are never "
                                 "to be committed. With the person's yes, stop tracking them from the project "
                                 f"folder with `git rm --cached -- {shown}` (they stay on disk) and commit that."}}

def targets_note(home, live):
    """One read-only line when targets.json calls for a link that is not in place on this machine."""
    import targets
    return targets.scan_note(home, Path(os.path.abspath(Path(live).expanduser())))

def cmd_scan(a):
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    set_up_ignored(home)
    cache, old = current_cache(home)
    live = read_skills(live_dir, "live", set(cache["adopted"]))
    removed = scan_statuses(live, cache)
    inbox = read_skills(home / "inbox", "inbox")
    for s in inbox.values():
        s.update(status="inbox", origin=read_origin(origin_path(home / "inbox", s["folder"])))
    elsewhere = [(scope, t) for f, scope in other_skill_folders(Path(os.path.abspath(Path(a.live).expanduser())))
                 for t in listed_skills(f)]
    for s in (*live.values(), *inbox.values()):
        s["same_name_at"] = same_name_at(s, elsewhere)
    extra_counts = annotate(home, live_dir, live, inbox)
    if a.record:
        cache["seen"] = {k: s["hash"] for k, s in live.items() if k not in cache["adopted"]}
    if a.record or cache != old:
        save_cache(home, cache)
    import history as h
    import reviews as rv
    waits, units = rv.waiting(rv.all_reviews(home)), unfinished_units(home)
    for u in units:
        u["review_waiting"] = rv.unit_wait(waits, u["id"])
    json.dump({"first_run": old is None and not cache["entries"], "recorded": bool(a.record),
               "logging": logging_state(home, live), **old_files(home),
               **tracked_personal(home, live_dir.parent.parent),
               **targets_note(home, a.live),
               "history_problems": h.history_problems(home), "unfinished_units": units,
               "skills": list(live.values()) + removed + list(inbox.values()),
               "elsewhere_in_project": [t for scope, t in elsewhere if scope == "project"],
               "counts": {**scan_counts(live, removed, inbox, units), "reviews_waiting": len(waits),
                          **extra_counts}},
              sys.stdout, indent=1)
    print()

def add_scan_parser(sub):
    s = sub.add_parser("scan")
    s.add_argument("--home", required=True)
    s.add_argument("--live", required=True)
    s.add_argument("--record", action="store_true")
    s.set_defaults(fn=cmd_scan)
