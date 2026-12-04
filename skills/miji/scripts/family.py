"""miji family: pending skills that call each other by name, adopted together (ADR 0001). Python 3 stdlib only;
imported by organizer.py (the `family` command), scan.py, review_cmd.py (`review --batch`) and apply.py
(`apply --batch`).

A batch is MIJIDIR/staging/<batch>/BATCH.json, {"kind": "family", "members": [unit ids]}, with one OVERLAP.json
for the whole family, {"members": {<new name>: {"closest": [...]}}, "pairs": [members compared, optional]}. Each
member is an ordinary adoption staged under its own id, <batch>-<new name> (member_id): the skill renamed fa-<name>, every reference to any member's old name
rewritten (renames.py says where a name is a reference), and the edits to every other file that calls a member (the
manual's skills, pending skills outside the batch, instructions files) under the last member's edits/, so they land
once every new name exists. Every other mention is listed as left as is. One page shows it all;
apply checks every member before it applies any.
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

import organizer as o
import renames as rn

BATCH_FILE = "BATCH.json"
MAX_TEXT_BYTES = 1_000_000  # a project file larger than this is not searched for names
INSTRUCTIONS_FILES = {"agents.md", "claude.md", "claude.local.md", "gemini.md"}
REPORTED_SKIPS = {"node_modules"}  # skipped like git's own folder, but its files are counted and reported
BUILD_FOLDERS = {"dist", "build", "out", "target", ".venv", "venv", ".tox", ".next", ".nuxt", "coverage", ".cache",
                 "vendor", ".gradle", ".mypy_cache", ".pytest_cache"}
GIT_SECONDS = 60
LEFT_LINES_PER_FILE = 5  # mentions left as is: lines shown per file, and in all; the rest are counted
LEFT_LINES_IN_ALL = 100
FOLLOWUP_MAX = 20  # entries on the page's "Left for a follow-up" list; the rest are counted
LEFT_FILE, FOLLOWUP_FILE = "LEFT.md", "FOLLOWUP.md"  # shown on the batch page

def staging(home):
    return home / "staging"

# ---------- who names whom ----------

def names_in_pending(home, live, skills):
    """For each pending skill, live or in the inbox, the other pending or manual skills it names."""
    import catalog
    candidates = {s["folder"] for s in skills if not s.get("own") and s.get("status") != "removed"}
    for s in skills:
        if s.get("own") or s.get("in_manual") or s.get("status") == "removed":
            continue
        s["names"] = catalog.mentioned(catalog.skill_text(Path(s["path"])), candidates - {s["folder"]})

# ---------- the members ----------

def member_source(home, live, name, manual):
    """(folder, "remove" | "inbox") of a pending skill that may join a family."""
    if name in o.OWN_SKILLS:
        sys.exit(f"{name} is one of miji's own tools, never part of the manual.")
    if name in manual:
        sys.exit(f"{name} is already in the manual; a family adopts pending skills.")
    d = live / o.plain_name(name, "--skill")
    if (d / "SKILL.md").is_file():
        if o.link_kind(d) == "submodule":
            sys.exit(f"{d} is a git submodule; miji leaves submodules alone.")
        return d, "remove"
    item = home / "inbox" / name
    if (item / "SKILL.md").is_file() and not item.is_symlink():
        origin = o.read_origin(o.origin_path(item.parent, name))
        if not origin or origin.get("origin") == "forged":
            sys.exit(f"{name} in the inbox has {'no origin record' if not origin else 'no original (a draft)'}: it "
                     "takes its own unit on the full path.")
        return item, "inbox"
    sys.exit(f"{name} is not a pending skill in {live} or the inbox.")

def old_names(src, where):
    """The names a member may be called by: as a rename on a yes reads them; a skill from a source only by its
    inbox folder's name, as on its own one page."""
    import pages
    return {src.name} if where == "inbox" and not pages.is_local(src) else rn.old_names_of(src)

def name_map(members):
    """{old name: new name} over every member; refused when one old name would mean two skills."""
    mapping = {}
    for src, where, new in members:
        for n in old_names(src, where):
            if mapping.get(n, new) != new:
                sys.exit(f"The name {n} is used by two members ({mapping[n]} and {new}); adopt them apart.")
            mapping[n] = new
    return mapping

def scope_of(parts, live):
    """"skill" for a file in a skill folder in LIVE or an instructions file; "project" for any other file."""
    keys = [o.name_key(p) for p in parts]
    in_live = keys[:2] == [o.name_key(live.parent.name), o.name_key(live.name)] and len(parts) >= 4
    return "skill" if in_live or keys[-1] in INSTRUCTIONS_FILES else "project"

def text_of(path):
    try:
        return path.read_bytes().decode("utf-8") if path.stat().st_size <= MAX_TEXT_BYTES else None
    except (OSError, UnicodeDecodeError):
        return None

def names_bytes(path, names):
    """True when a file that is not read as text holds one of the names as a whole word."""
    try:
        data = path.read_bytes()
    except OSError:
        return False
    return any(re.search(rb"(?<![\w-])" + re.escape(n.encode()) + rb"(?![\w-])", data) for n in names)

def not_read(path, rel, names):
    if not names_bytes(path, names):
        return []
    too_big = path.stat().st_size > MAX_TEXT_BYTES
    return [{"file": rel, "why": f"larger than {MAX_TEXT_BYTES} bytes" if too_big else "not UTF-8 text"}]

def skill_depth(parts, live):
    """How deep a project file is inside a skill folder of LIVE (0 at its top), or None when it is in none."""
    return len(parts) - 4 if scope_of(parts, live) == "skill" and len(parts) >= 4 and \
        [o.name_key(p) for p in parts[:2]] == [o.name_key(live.parent.name), o.name_key(live.name)] else None

def rewrite_file(rel, text, sub, names, scope, own=None, depth=None):
    """(new text, changed lines, mentions left as is) for one file. In a member's own SKILL.md (`own`, its new
    name) the frontmatter name line is set afterwards, so it is not listed."""
    kind = rn.kind_of(rel)
    out, changed = rn.rewrite_text(text, sub, kind, scope, own, depth)
    name_line = rn.name_line_index(out) if own else None
    skip = () if name_line is None else (name_line + 1,)
    return out, changed, [{"file": rel, "line": n, "text": x, "zone": z, "likely": k}
                          for n, x, z, k in rn.mentions(out, names, kind, scope, skip)]

def grouped(left):
    """The mentions left as is, by file: a count, how many look like references to the skill, and some lines,
    capped per file and in all so a common word never floods the output. The budget goes to likely lines in
    every file first, then to the others; `more` counts what is not shown."""
    files = {}
    for x in left:
        files.setdefault(x["file"], []).append(x)
    order = sorted(files, key=lambda f: (-sum(x["likely"] for x in files[f]), f))
    shown, budget = {f: [] for f in order}, LEFT_LINES_IN_ALL
    for likely in (True, False):
        for f in order:
            room = min(LEFT_LINES_PER_FILE - len(shown[f]), budget)
            pick = sorted((x for x in files[f] if x["likely"] == likely), key=lambda x: x["line"])[:max(0, room)]
            shown[f] += pick
            budget -= len(pick)
    return [{"file": f, "count": len(files[f]), "likely": sum(x["likely"] for x in files[f]),
             "lines": [{k: x[k] for k in ("line", "zone", "likely", "text")} for x in shown[f]],
             "more": len(files[f]) - len(shown[f])} for f in order]

def left_page(left):
    """LEFT.md: the likely references the rule left, by file and capped, for the person to see on the page."""
    groups = grouped([x for x in left if x["likely"]])
    out = ["# Mentions left as they are", "",
           "Mentions of a member's old name that are probably the skill, which the rule did not rewrite. The agent "
           "may have added some of these rewrites (see the rewrites added by the agent); the rest stay as they are.",
           ""]
    for g in groups:
        out += [f"## `{g['file']}` ({g['count']})", ""]
        out += [f"- line {x['line']} ({x['zone']}): `{x['text'].strip()}`" for x in g["lines"]]
        out += [f"- {g['more']} more: read the file" if g["more"] else "", ""]
    return "\n".join(out if groups else out + ["None."]) + "\n"

def followup_page(left, held=()):
    """FOLLOWUP.md: references this batch cannot change (a frontmatter field where the name is marked as one, a
    project file), capped; then the calls miji does not change (`held`, from not_changed), by file and line."""
    front = [x for x in left if x["zone"] == "frontmatter" and x["likely"]]  # an ordinary word is not a reference
    files = {}
    for x in left:
        if x["zone"] == "project":
            files[x["file"]] = files.get(x["file"], 0) + 1
    items = [f"- `{x['file']}` line {x['line']}: `{x['text'].strip()}` (frontmatter)" for x in front]
    items += [f"- `{f}`: {n} mention{'s' if n > 1 else ''} (a project file)" for f, n in sorted(files.items())]
    out = ["# Left for a follow-up", "",
           "References this batch cannot change: a frontmatter field, or a file outside skill folders and "
           "instructions files. Change them by hand, or in an improvement unit afterwards.", "",
           *items[:FOLLOWUP_MAX], *([f"- and {len(items) - FOLLOWUP_MAX} more"] if len(items) > FOLLOWUP_MAX else [])]
    out = out if items else out + ["None."]
    if held:
        out += ["", "## Calls a name this batch takes away, not changed by miji: change by hand", "",
                *(f"- `{x['path']}` lines {', '.join(map(str, x['lines']))} ({x['why']})" for x in held)]
    return "\n".join(out) + "\n"

def write_left_pages(folder, left, held=()):
    (folder / LEFT_FILE).write_text(left_page(left), encoding="utf-8")
    (folder / FOLLOWUP_FILE).write_text(followup_page(left, held), encoding="utf-8")

def left_now(home, live, project, searched, members, mapping):
    """The mentions left as is as the batch is staged now, after the agent's own rewrites or undone ones:
    `members` is [(source folder, staged skill folder, {project path: staged edit})]. A project file without a
    staged edit is read as the rule would rewrite it."""
    sub, names, left, edits = rn.substitution(mapping), set(mapping), [], {}
    same = lambda x, z, own=None, depth=None: x  # what is staged is read as it is
    for src, new, staged in members:
        edits.update(staged)
        for f in o.files_of(new):
            rel = f.relative_to(new).as_posix()
            text = text_of(f)
            if text is not None:
                own = new.name if rel == "SKILL.md" else None
                left += rewrite_file(f"{src.name}/{rel}", text, same, names, "skill", own, rn.depth_in_skill(rel))[2]
    for path, parts in project_texts(project, home, live, searched, []):
        rel = "/".join(parts)
        text = text_of(edits[rel]) if rel in edits else text_of(path)
        if text is not None:
            left += rewrite_file(rel, text, same if rel in edits else sub, names, scope_of(parts, live), None,
                                 skill_depth(parts, live))[2]
    return left

def check_member(src, stage):
    found = o.not_adoptable(src)
    if found:
        sys.exit(f"{', '.join(found)}: a skill holding node_modules or a .git is not adopted as it is, since miji "
                 f"never copies them into the manual and they would be lost. Leave {src.name} out of the family, "
                 "remove it, or keep it pending.")
    links = o.symlinks_in(src)
    if links:
        sys.exit(f"{src} contains symbolic links ({', '.join(links)}); miji copies no link. Leave it out of the "
                 "family, or replace the links with real files.")
    if (stage / src.name).exists():
        sys.exit(f"{stage} exists already: finish or remove that unit first.")

def rewrite_copy(folder, label, new, sub, names):
    """Rename a staged copy and rewrite, by the rule, every certain reference in it to an old name: its frontmatter
    name set to `new` when given, its own heading and calls included. Returns (rewritten lines, left as is, not
    read), each file named `<label>/<path>`. Used for a family member and for any skill `stage` copies."""
    import transfer
    rewritten, left, unread = [], [], []
    for f in o.files_of(folder):
        rel = f.relative_to(folder).as_posix()
        text = text_of(f)
        if text is None:
            unread += not_read(f, f"{label}/{rel}", names)
            continue
        out, changed, kept = rewrite_file(f"{label}/{rel}", text, sub, names, "skill",
                                          new if rel == "SKILL.md" else None, rn.depth_in_skill(rel))
        if rel == "SKILL.md" and new:  # no new name: the copy keeps its own (a skill staged without a rename)
            bom, nl = (o.BOM if out.startswith(o.BOM) else ""), ("\r\n" if "\r\n" in out else "\n")
            out = bom + transfer.with_name(out[len(bom):].replace("\r\n", "\n"), new).replace("\n", nl)
        if out != text:
            f.write_bytes(out.encode("utf-8"))
        rewritten += [{"file": f"{label}/{rel}", "line": n, "before": b, "after": a} for n, b, a in changed]
        left += kept
    return rewritten, left, unread

def stage_member(stage, src, new, where, batch, sub, names, mapping):
    """Copy, rename and rewrite one member into staging/<batch>-<new>/; returns (rewritten lines, left as is,
    not read)."""
    import caller_edits as ce
    shutil.copytree(src, stage / new, ignore=shutil.ignore_patterns(*o.SKIP))
    found = rewrite_copy(stage / new, src.name, new, sub, names)
    ce.record_copy(stage, stage / new, src, mapping)
    unit = {"kind": "adoption", "remove" if where == "remove" else "inbox": [src.name], "batch": batch}
    (stage / "UNIT.json").write_text(json.dumps(unit, indent=1), encoding="utf-8")
    return found

# ---------- references elsewhere in the project ----------

def ignored_by_git(project):
    """Paths git ignores in the project (folders as one path each), or none when it is not a git work tree."""
    try:
        p = subprocess.run(["git", "-C", str(project), "ls-files", "--others", "--ignored", "--exclude-standard",
                            "--directory", "-z"], capture_output=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return set()
    if p.returncode != 0:
        return set()
    return {os.path.normpath(project / x.rstrip("/")) for x in p.stdout.decode("utf-8", "replace").split("\0") if x}

def skipped_folder(here, n, home, live, searched, ignored):
    """Why the folder is not searched, when it is reported ("build folder", "ignored by git"); "" when it is
    skipped silently (git's own folder, MIJIDIR, a skill folder in LIVE not in `searched`); None when it is
    searched. LIVE and its skill folders are searched whatever git says (an ignored pending skill is held apart,
    callers.held); inside a skill folder, what git ignores is not."""
    path = here / n
    if n in o.SKIP - REPORTED_SKIPS or o.same_folder(path, home) or (o.same_folder(here, live) and n not in searched):
        return ""
    if o.is_under(live, path) or o.same_folder(here, live):
        return None
    if o.is_under(path, live):
        return "ignored by git" if os.path.normpath(path) in ignored else None
    return ("build folder" if n in BUILD_FOLDERS | REPORTED_SKIPS else
            "ignored by git" if os.path.normpath(path) in ignored else None)

def count_files(folder):
    return sum(len(files) for _, _, files in os.walk(folder))

def project_texts(project, home, live, searched, skipped, lone_files=None):
    """(path, parts) of every project file that may name a member: not MIJIDIR, not git's or a package
    manager's folders, not build folders or what git ignores (LIVE and its skill folders excepted), and in LIVE only
    the skill folders named in `searched` (the manual's, and the pending skills a unit may edit). Each folder not
    searched for a reason worth reporting is added to `skipped` with how many files it holds; each single file git
    ignores, and each instructions file git ignores at a known place even in a folder not searched, to `lone_files`
    when given."""
    ignored = ignored_by_git(project)
    known = known_instructions(project, ignored)
    for d, dirs, names in os.walk(project):
        here = Path(d)
        why = {n: skipped_folder(here, n, home, live, searched, ignored) for n in dirs}
        skipped += [{"folder": (here / n).relative_to(project).as_posix(), "why": w,
                     "files": count_files(here / n)} for n, w in sorted(why.items()) if w]
        dirs[:] = sorted(n for n in dirs if why[n] is None)
        lone = [n for n in names if os.path.normpath(here / n) in ignored or os.path.normpath(here / n) in known]
        known -= {os.path.normpath(here / n) for n in lone}
        if lone:
            skipped.append({"folder": here.relative_to(project).as_posix() or ".", "why": "ignored by git",
                            "files": len(lone)})
            if lone_files is not None:
                lone_files += [here / n for n in sorted(lone) if (here / n).is_file() and not (here / n).is_symlink()]
        for n in sorted(set(names) - set(lone)):
            p = here / n
            if n not in o.SKIP and not p.is_symlink() and not o.same_folder(here, live):
                yield p, p.relative_to(project).parts
    if lone_files is not None:  # in a folder git ignores, which is not searched
        lone_files += [Path(f) for f in sorted(known)]

def known_instructions(project, ignored):
    """The instructions files git ignores (themselves, or a folder above them) at the places a layout keeps them:
    the project's top and each tool's own folder. They are looked at whatever git says, by their lines only."""
    import ignored as ig
    paths = {Path(x) for x in ignored}
    found = set()
    for d in (project, *(project / x for x in o.PROJECT_DOTDIRS)):
        if not d.is_dir() or d.is_symlink():
            continue
        found |= {os.path.normpath(d / n) for n in os.listdir(d) if n.lower() in INSTRUCTIONS_FILES
                  and (d / n).is_file() and not (d / n).is_symlink() and ig.is_ignored(d / n, paths)}
    return found

def searched_skills(home, live, manual, sources):
    """The skill folders in LIVE a rename searches for callers: the manual's and every pending one but `sources`
    (the skills renamed or removed) and those no unit edits (callers.held)."""
    import callers
    held = callers.held(home, live)
    pending = callers.live_names(live) - set(manual) - set(held) - o.OWN_SKILLS
    return set(manual) | (pending - set(sources))

def pending_skill(parts, live, manual):
    """True for a file inside a pending skill folder in LIVE."""
    keys = [o.name_key(p) for p in parts[:2]]
    return keys == [o.name_key(live.parent.name), o.name_key(live.name)] and len(parts) >= 4 and parts[2] not in manual

def stage_edits(project, home, live, mapping, sources, touched, unit, skipped, staged=None):
    """Stage, under staging/<unit>/edits/, the edit of every project file holding a certain reference to an old name
    in `mapping` ({old: new}): the manual's skills, pending skills (but `sources` and those no unit edits) and
    instructions files by the rule's prose zones, any other file only where it names a skills-folder path. The
    rewrite is made on the live file, whose copy is kept as the edit's base (caller_edits), never on an earlier
    staged rewrite; an edit the agent staged by hand (`staged`, with no base kept) keeps its change, and the
    rewrite is made on it. A script-staged edit holding more than the rule's rewrites of its base (a rewrite the
    agent added by hand) is left as it is. Returns (edits, files no unit may edit, mentions left as is, files not
    read, the edits left as they are)."""
    import apply as ap
    import caller_edits as ce
    import history as h
    manual, sub, names, staged = h.manual(home), rn.substitution(mapping), set(mapping), staged or {}
    stage = staging(home) / unit
    ce.reset(stage, mapping)
    edits, refused, left, unread, made, kept_edits = [], [], [], [], set(), []
    for path, parts in project_texts(project, home, live, searched_skills(home, live, manual, sources), skipped):
        rel = "/".join(parts)
        by_hand = rel in staged and ce.base_of(stage, rel) is None
        if rel in staged and not by_hand and holds_more(stage, rel, staged[rel], mapping, live):
            kept_edits.append({"path": rel, "why": kept_why(rel, unit, stage)})
            made.add(rel)  # left as it is: never removed below
            continue
        text = text_of(staged[rel] if by_hand else path)
        if text is None:
            unread += not_read(path, rel, names)
            continue
        out, changed, kept = rewrite_file(rel, text, sub, names, scope_of(parts, live), None, skill_depth(parts, live))
        left += kept
        if not changed:
            continue
        problem = ap.edit_rule_problem(list(parts), live, touched)
        if problem:
            refused.append({"path": rel, "why": problem, "lines": [n for n, _, _ in changed]})
            continue
        target = stage / "edits" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(out.encode("utf-8"))
        shutil.copymode(path, target)
        if not by_hand:
            ce.record(stage, rel, path, mapping)
            made.add(rel)
        edits.append({"unit": unit, "path": rel, "pending": pending_skill(parts, live, manual),
                      "rewritten": [{"line": n, "before": b, "after": a} for n, b, a in changed]})
    for rel in (r for r in staged if r not in made and ce.base_of(stage, r) is not None):  # staged again: no longer
        Path(staged[rel]).unlink(missing_ok=True)                                       # needed, or moved
        ce.forget(stage, rel)
    return edits, refused, left, unread, kept_edits

def holds_more(stage, rel, staged_path, mapping, live):
    """True for a script-staged edit that is not exactly the rule's rewrites of the file it was made from (its base):
    the agent added a rewrite to it by hand."""
    import caller_edits as ce
    return not ce.pure(ce.text(ce.base_of(stage, rel)), ce.text(staged_path), rel, mapping, live)

def kept_why(rel, unit, stage):
    import caller_edits as ce
    return (f"{rel}: the staged edit holds more than the rule's rewrites of the file it was made from (a rewrite added "
            f"by hand), so it was left as it is. If its live file has changed since, `apply` refuses it. "
            + ce.callers_step(stage, f"Then remove it from edits/, run `callers --id {unit}`, and add your rewrites "
                              "again."))

def not_changed(calls):
    """The calls miji does not change (callers.survey), by file: path, why, lines; never a git-ignored file's text."""
    by = {}
    for c in (c for c in calls if c["why"] is not None):
        by.setdefault((c["file"], c["why"]), []).append(c["line"])
    return [{"path": f, "why": why, "lines": sorted(set(lines))} for (f, why), lines in sorted(by.items())]

def split_edits(edits):
    strip = lambda e: {k: v for k, v in e.items() if k != "pending"}
    return ([strip(e) for e in edits if not e["pending"]], [strip(e) for e in edits if e["pending"]])

def rename_callers(home, live, project, unit, mapping, sources, new=None, staged=None, rewritten=None):
    """What a unit that renames does to its callers, the same for a single adoption, a merge and (by its parts) a
    family: every caller's certain reference to an old name in `mapping` staged as an edit of `unit`. `new` is the
    staged skill, already renamed (`rewritten`: the lines that changed in it); a call left in it to an old name is
    listed, never rewritten (in a merged skill it would become a call to itself). Returns what changed and what is
    left, for the agent to show."""
    import callers
    names, skipped, left, unread = set(mapping), [], [], []
    touched = set(sources) | ({new.name} if new is not None else set())
    edits, refused, kept, missed, as_is = stage_edits(project, home, live, mapping, sources, touched, unit, skipped,
                                                      staged) if mapping else ([], [], [], [], [])
    # (a unit that renames nothing: only what its edits were made against)
    plan = {"kind": "adoption", "removes": [live / s for s in sources if (live / s).is_dir()], "new": new,
            "edits": [{"path": e["path"], "staged": staging(home) / unit / "edits" / e["path"]} for e in edits] +
                     [{"path": k, "staged": v} for k, v in (staged or {}).items() if k not in {e["path"] for e in edits}]}
    calls, likely = callers.survey(home, live, project, mapping, [plan]) if mapping else ([], [])
    mine = o.record_path(new, project) + "/" if new is not None else None
    in_new = [c for c in calls if mine and c["why"] is None and c["file"].startswith(mine)]
    likely = [*({"file": c["file"], "line": c["line"], "text": c.get("text", ""), "in_the_staged_skill": True}
                for c in in_new), *likely]
    others, pending = split_edits(edits)
    import caller_edits as ce
    stale = ce.record_targets(staging(home) / unit, project)  # what the printed lines were made against, for a yes
    return {"unit": unit, "renamed": mapping, "rewritten": rewritten or [], "edits": others, "pending_callers": pending,
            "lines_changed": sum(len(e["rewritten"]) for e in edits), "likely_in_callers": likely,
            "not_changed": refused + not_changed(calls), "left_as_is": grouped(left + kept),
            "not_read": unread + missed, "not_searched": skipped, **({"not_restaged": as_is} if as_is else {}),
            **({"not_recorded": stale} if stale else {})}

# ---------- family stage ----------

def member_id(batch, new):
    """<batch>-<new name>."""
    return f"{batch}-{new}"

def planned_members(home, live, names, manual, batch):
    """Every member checked, and every folder the batch will create free, before anything is written."""
    if len(names) < 2 or len(set(names)) != len(names):
        sys.exit("A family is two or more different pending skills that name each other.")
    members = [(*member_source(home, live, n, manual), o.adopted_name(n)) for n in names]
    news = [new for _, _, new in members]
    twice = sorted({n for n in news if news.count(n) > 1})
    if twice:
        sys.exit(f"Two members would both be named {', '.join(twice)}; adopt one of them on its own first.")
    for src, where, new in members:
        taken = [p for p in (live / new, home / "inbox" / new) if (p.exists() or p.is_symlink()) and p != src]
        if taken:
            sys.exit(f"{new} is taken ({taken[0]}): {src.name} cannot be adopted under it in this family.")
    ids = [o.unit_id(member_id(batch, new), "a member's unit id") for _, _, new in members]
    taken = [i for i in (batch, *ids) if (staging(home) / i).exists() or (staging(home) / i).is_symlink()]
    if taken:
        sys.exit(f"{staging(home) / taken[0]} exists already: finish or remove that unit first.")
    for src, _, _ in members:
        check_member(src, staging(home))
    name_map(members)
    return members, ids

def stage_all(home, live, project, manual, members, ids, batch):
    import caller_edits as ce
    removed = {n for src, where, _ in members if where == "remove" for n in old_names(src, where)}
    sub = rn.substitution(ce.with_history(home, name_map(members), removed))  # a call to a name the history renamed: live name
    names = {n for src, where, _ in members for n in old_names(src, where)}
    out, left, unread, skipped = [], [], [], []
    for (src, where, new), mid in zip(members, ids):
        (staging(home) / mid).mkdir(parents=True)
        rewritten, kept, missed = stage_member(staging(home) / mid, src, new, where, batch, sub, names,
                                               name_map(members))
        gone = ce.calls_to_gone(home, staging(home) / mid / new, src.name, {n for _, _, n in members})
        out.append({"unit": mid, "from": src.name, "to": new, "rewritten": rewritten,
                    **({"calls_to_gone": gone} if gone else {})})
        left, unread = left + kept, unread + missed
    sources = [src.name for src, where, _ in members if where == "remove"]
    touched = {n for src, _, new in members for n in (src.name, new)}
    edits, refused, kept, missed, _ = stage_edits(project, home, live, name_map(members), sources, touched, ids[-1],
                                                  skipped)  # with the last member: every new name exists by then
    (staging(home) / batch).mkdir()
    (staging(home) / batch / BATCH_FILE).write_text(json.dumps({"kind": "family", "members": ids}, indent=1),
                                                          encoding="utf-8")
    left += kept
    write_left_pages(staging(home) / batch, left)
    others, pending = split_edits(edits)
    return {"batch": batch, "members": out, "edits": others, "pending_callers": pending, "not_editable": refused,
            "left_as_is": grouped(left), "left_as_is_total": len(left), "not_read": unread + missed,
            "not_searched": skipped, "may_belong": may_belong(home, live, members)}

def may_belong(home, live, members):
    """Pending skills, in LIVE or the inbox, that name a member or are named by one but are not members: a plain
    suggestion that they may belong in the family. Names as the scan reads them (catalog.mentioned)."""
    import catalog
    import history as h
    olds = {src.name: old_names(src, where) for src, where, _ in members}
    texts = {src.name: catalog.skill_text(src) for src, _, _ in members}
    manual, out = h.manual(home), []
    for root in (live, home / "inbox"):
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            if not (d / "SKILL.md").is_file() or d.name in olds or d.name in manual or d.name in o.OWN_SKILLS:
                continue
            names = catalog.mentioned(catalog.skill_text(d), {n for ns in olds.values() for n in ns})
            named_by = sorted(m for m, text in texts.items() if catalog.mentioned(text, {d.name}))
            if names or named_by:
                out.append({"skill": d.name, "names": names, "named_by": named_by})
    return out

def after_staging(home, live, project, plans):
    """What `family stage` adds once the batch is staged: the calls miji does not change, by file, and the members
    git ignores, with what approving them means."""
    import callers
    mapping = callers.vanished(live, plans)
    calls, likely = callers.survey(home, live, project, mapping, plans) if mapping else ([], [])
    import ignored
    _, notice = ignored.notice(home, plans, project)
    return {"not_changed": not_changed(calls), "likely_in_callers": likely,
            **({"ignored_by_git": notice} if notice else {})}

def staged_sources(home, batch):
    """[(member unit id, its pending skill, " --inbox" or "")] of each member of the batch still staged."""
    try:
        members = json.loads((staging(home) / batch / BATCH_FILE).read_text(encoding="utf-8"))["members"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    out = []
    for mid in (m for m in members if isinstance(m, str)):
        try:
            unit = json.loads((staging(home) / mid / "UNIT.json").read_text(encoding="utf-8"))
            out.append((mid, *((unit["remove"][0], "") if unit.get("remove") else (unit["inbox"][0], " --inbox"))))
        except (OSError, ValueError, TypeError, IndexError, KeyError, AttributeError):
            continue
    return out

def restage_remedy(home, batch):
    """For a message that refuses a member: abandon each unit of the batch still staged, with the person's yes, and
    stage the family again (or, with one member left, that skill alone)."""
    found = staged_sources(home, batch)
    abandon = lambda unit: f"`abandon --home MIJIDIR --live LIVE --id {unit} --approved-in-chat \"<their words>\"`"
    steps = ", ".join(abandon(u) for u in (*(mid for mid, _, _ in found), batch))
    if len(found) >= 2:
        again = (f"`family stage --home MIJIDIR --live LIVE --batch {batch} "
                 f"{' '.join(f'--skill {name}' for _, name, _ in found)}`")
    elif found:
        _, name, inbox = found[0]
        again = (f"stage the skill alone (`stage --home MIJIDIR --live LIVE --id adopt-{name}{inbox} --skill {name} "
                 f"--as {o.adopted_name(name)}`), since a family is two or more skills")
    else:
        again = "stage what is left of it again"
    return (f"With the person's yes, abandon each unit of the batch: {steps}. Then run {again}, build the page again "
            "and have the person approve it.")

def cmd_family_stage(a):
    import batch as bt
    import history as h
    home, live = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    project = Path(os.path.abspath(Path(a.live).expanduser())).parent.parent
    batch = o.unit_id(a.batch, "--batch")
    manual = h.manual(home)
    members, ids = planned_members(home, live, a.skill, manual, batch)
    try:
        result = stage_all(home, live, project, manual, members, ids, batch)
        plans, _ = bt.check_staged(home, live, project, batch)
        result = {**result, **after_staging(home, live, project, [p for p, _, _ in plans])}
    except BaseException:  # leave nothing half-staged: what was written is this command's own
        for i in (*ids, batch):
            shutil.rmtree(staging(home) / i, ignore_errors=True)
        raise
    belong = (f" The skills under may_belong name a member or are named by one: say so to the person; one that "
              "needs only the rename can join the family (stage it again with one more --skill)."
              if result["may_belong"] else "")
    json.dump({**result, "next": f"Read the rewritten lines and the mentions left as is. Write "
                                 f"{staging(home) / batch / 'OVERLAP.json'}, then build the page with "
                                 f"`review --id {batch}-diff --batch {batch}`.{belong}"}, sys.stdout, indent=1,
              ensure_ascii=False)
    print()

def add_family_parser(sub):
    p = sub.add_parser("family", help="pending skills that name each other, adopted together")
    s = p.add_subparsers(dest="family_cmd", required=True)
    st = s.add_parser("stage", help="stage a rename-only family as one batch of adoptions")
    st.add_argument("--home", required=True)
    st.add_argument("--live", required=True)
    st.add_argument("--batch", required=True, help="the batch id; its page is <batch>-diff")
    st.add_argument("--skill", action="append", required=True, help="a member, in the order they are applied")
    st.set_defaults(fn=cmd_family_stage)
