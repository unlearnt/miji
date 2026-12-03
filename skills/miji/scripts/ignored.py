"""miji ignored: what the person keeps out of git stays out of miji's committed history unless they say so. Python 3
stdlib only; used by apply.py (the one check, where a unit's files are copied into its history entry), batch.py,
review_cmd.py (the line a page opens with), callers.py, family.py and scan.py.

Every file a unit is about to copy into its entry is asked about at the place it came from: each file of a skill it
removes (through a link, where the link leads), each inbox item's files, and each file it edits (before and after).
When git ignores any of them, the unit needs its page, and the page says at its top which files and that approving
puts their text into MIJIDIR/history/, which is committed; otherwise `apply` refuses and copies nothing. A skill that
came back unchanged adds nothing the history does not hold already, so it needs no such page.
"""
import os, sys
from pathlib import Path

import organizer as o

def ignored_paths(project):
    import family as fm
    return {Path(p) for p in fm.ignored_by_git(project)}

def is_ignored(path, ignored):
    """True when git ignores this file: it, or a folder above it, is among the ignored paths."""
    real = Path(os.path.normpath(path))
    return real in ignored or any(p in ignored for p in real.parents)

def git_ignored_skill(folder, ignored):
    """A skill git ignores: its SKILL.md is ignored (directly, or by its folder or one above)."""
    return is_ignored(Path(folder) / "SKILL.md", ignored)

def came_back_unchanged(home, plan, d):
    import returned
    back = returned.removals(home)
    return (plan["kind"] == "archive" and plan.get("returned") and d.name in back
            and o.skill_digest(d) in returned.known_digests(home, d.name, back[d.name]))

def files(home, plan, project, ignored=None):
    """The files of this unit, as the project names them, that git ignores and whose text the entry would hold."""
    ignored = ignored_paths(project) if ignored is None else ignored
    out = []
    for d in plan["removes"]:
        if not came_back_unchanged(home, plan, d):
            out += [Path(os.path.realpath(f)) for f in o.entry_files(d)]
    out += [f for item in plan["inbox"] for f in o.entry_files(item)]
    out += [e["target"] for e in plan["edits"]]
    return sorted({o.record_path(f, project) for f in out if is_ignored(f, ignored)})

def skills(home, plan, project, ignored, edits=None):
    """[(skill, the skill put live in its place or None, the ignore file the unit's edit rewrites to cover it or
    None)] of the removed skills git ignores whole."""
    new = plan["new"].name if plan["new"] else None
    path = f"{plan['live_dir'].parent.name}/{plan['live_dir'].name}/{new}"
    covers = lambda e: any(not x.strip().startswith("#") and x.strip().strip("/") == path
                           for x in Path(e["staged"]).read_text(encoding="utf-8", errors="replace").splitlines())
    keeps = next((e["path"] for e in (plan["edits"] if edits is None else edits)
                  if Path(e["path"]).name == ".gitignore" and new and covers(e)), None)
    return [(d.name, new, keeps) for d in plan["removes"]
            if git_ignored_skill(Path(os.path.realpath(d)), ignored) and not came_back_unchanged(home, plan, d)]

def notice(home, plans, project):
    """(the ignored files of these units, the plain sentences their page opens with)."""
    ignored = ignored_paths(project)
    found = sorted({f for p in plans for f in files(home, p, project, ignored)})
    edits = [e for p in plans for e in p["edits"]]  # a family's edits are all with its last member
    whole = [x for p in plans for x in skills(home, p, project, ignored, edits)]
    lines = [f"{name} is ignored by git: approving puts its text into MIJIDIR/history/, which is committed"
             + (f", and the unit's edit of {keeps} keeps the live {new} ignored." if new and keeps else
                f", and the live {new} is no longer covered by the old ignore rule." if new else ".")
             for name, new, keeps in whole]
    if found:
        lines.append(f"Git ignores {', '.join(found)}: approving puts {'its' if len(found) == 1 else 'their'} text "
                     "into MIJIDIR/history/, which is committed.")
    return found, lines + repository_lines(plans, project) + put_back_lines(plans, project)

def repository_lines(plans, project):
    """One plain line for each repository (a .git, folder or file) inside a skill whose copy an entry keeps: git
    records it as a link to another repository and commits nothing inside it, so a restore works only here."""
    found = set()
    for p in plans:
        for d in (*p["removes"], *p["inbox"], *([p["new"]] if p["new"] else [])):
            for f in o.entry_files(d):
                rel = f.relative_to(d).parts
                if ".git" in rel:
                    found.add(o.record_path(Path(d).joinpath(*rel[:rel.index(".git")]), project))
    return [f"a repository is kept inside {path}: git will not commit what is inside it, so a restore of it works "
            "only on this machine." for path in sorted(found)]

def put_back_lines(plans, project):
    """One plain line for each node_modules or repository (.git) a restore puts back, with how many files it holds:
    a review page never shows their files."""
    out = []
    for p in (p for p in plans if p["kind"] == "restore" and p["new"]):
        found = {}
        for f in o.entry_files(p["new"]):
            rel = f.relative_to(p["new"]).parts
            at = next((i for i, part in enumerate(rel) if part in o.KEPT_APART), None)
            if at is not None:
                found[rel[:at + 1]] = found.get(rel[:at + 1], 0) + 1
        live = Path(p["live_dir"]) / p["new"].name
        out += [f"this restore puts back {o.record_path(live.joinpath(*rel), project)} ({n} file{'s' if n > 1 else ''})"
                ", which the page does not show." for rel, n in sorted(found.items())]
    return out

def check_copy(home, plan, project, approval):
    """Before anything is copied into the entry: every git-ignored file is named by the page the unit was approved
    on (its `ignored_notice`). A yes in chat names none."""
    found = files(home, plan, project)
    missing = sorted(set(found) - set((approval or {}).get("ignored_notice") or []))
    if missing:
        sys.exit(f"{plan['id']}: git ignores {', '.join(missing)}, and this unit would put that text into the committed "
                 "history. That takes the unit's page, which says so at its top: build it with `review` (a new round "
                 "if one was built before) and have the person approve it. Nothing was copied.")
