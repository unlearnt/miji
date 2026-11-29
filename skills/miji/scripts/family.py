"""miji family: pending skills that call each other by name, adopted together (ADR 0001). Python 3 stdlib only;
imported by organizer.py (the `family` command), scan.py, review_cmd.py (`review --batch`) and apply.py
(`apply --batch`).

A batch is MIJIDIR/staging/<batch>/BATCH.json, {"kind": "family", "members": [unit ids]}, with one OVERLAP.json
for the whole family, {"members": {<new name>: {"closest": [...]}}}. Each member is an ordinary adoption staged
under its own id, <batch>-<new name> (member_id): the skill renamed fa-<name>, every reference to any member's old name
rewritten (renames.py says where a name is a reference), and the edits to the manual's skills and other project
files that name a member under its edits/. Every other mention is listed as left as is. One page shows it all;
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

def followup_page(left):
    """FOLLOWUP.md: references this batch cannot change (a frontmatter field where the name is marked as one, a
    project file), capped."""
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
    return "\n".join(out if items else out + ["None."]) + "\n"

def write_left_pages(folder, left):
    (folder / LEFT_FILE).write_text(left_page(left), encoding="utf-8")
    (folder / FOLLOWUP_FILE).write_text(followup_page(left), encoding="utf-8")

def left_now(home, live, project, manual, members, mapping):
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
    for path, parts in project_texts(project, home, live, manual, []):
        rel = "/".join(parts)
        text = text_of(edits[rel]) if rel in edits else text_of(path)
        if text is not None:
            left += rewrite_file(rel, text, same if rel in edits else sub, names, scope_of(parts, live), None,
                                 skill_depth(parts, live))[2]
    return left

def check_member(src, stage):
    links = o.symlinks_in(src)
    if links:
        sys.exit(f"{src} contains symbolic links ({', '.join(links)}); miji copies no link. Leave it out of the "
                 "family, or replace the links with real files.")
    if (stage / src.name).exists():
        sys.exit(f"{stage} exists already: finish or remove that unit first.")

def stage_member(stage, src, new, where, batch, sub, names):
    """Copy, rename and rewrite one member into staging/<batch>-<new>/; returns (rewritten lines, left as is,
    not read)."""
    import transfer
    shutil.copytree(src, stage / new, ignore=shutil.ignore_patterns(*o.SKIP))
    rewritten, left, unread = [], [], []
    for f in o.files_of(stage / new):
        rel = f.relative_to(stage / new).as_posix()
        text = text_of(f)
        if text is None:
            unread += not_read(f, f"{src.name}/{rel}", names)
            continue
        out, changed, kept = rewrite_file(f"{src.name}/{rel}", text, sub, names, "skill",
                                          new if rel == "SKILL.md" else None, rn.depth_in_skill(rel))
        if rel == "SKILL.md":
            bom, nl = (o.BOM if out.startswith(o.BOM) else ""), ("\r\n" if "\r\n" in out else "\n")
            out = bom + transfer.with_name(out[len(bom):].replace("\r\n", "\n"), new).replace("\n", nl)
        if out != text:
            f.write_bytes(out.encode("utf-8"))
        rewritten += [{"file": f"{src.name}/{rel}", "line": n, "before": b, "after": a} for n, b, a in changed]
        left += kept
    unit = {"kind": "adoption", "remove" if where == "remove" else "inbox": [src.name], "batch": batch}
    (stage / "UNIT.json").write_text(json.dumps(unit, indent=1), encoding="utf-8")
    return rewritten, left, unread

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

def skipped_folder(here, n, home, live, manual, ignored):
    """Why the folder is not searched, when it is reported ("build folder", "ignored by git"); "" when it is
    skipped silently (git's own folder, MIJIDIR, a pending skill); None when it is searched."""
    path = here / n
    if n in o.SKIP - REPORTED_SKIPS or o.same_folder(path, home) or (o.same_folder(here, live) and n not in manual):
        return ""
    if o.is_under(live, path) or o.is_under(path, live):
        return None
    return ("build folder" if n in BUILD_FOLDERS | REPORTED_SKIPS else
            "ignored by git" if os.path.normpath(path) in ignored else None)

def count_files(folder):
    return sum(len(files) for _, _, files in os.walk(folder))

def project_texts(project, home, live, manual, skipped):
    """(path, parts) of every project file that may name a member: not MIJIDIR, not git's or a package
    manager's folders, not build folders or what git ignores (LIVE excepted), and in LIVE only the manual's
    skills (pending skills stay as they are until adopted). Each folder not searched for a reason worth
    reporting is added to `skipped` with how many files it holds."""
    ignored = ignored_by_git(project)
    for d, dirs, names in os.walk(project):
        here = Path(d)
        why = {n: skipped_folder(here, n, home, live, manual, ignored) for n in dirs}
        skipped += [{"folder": (here / n).relative_to(project).as_posix(), "why": w,
                     "files": count_files(here / n)} for n, w in sorted(why.items()) if w]
        dirs[:] = sorted(n for n in dirs if why[n] is None)
        lone = [n for n in names if os.path.normpath(here / n) in ignored]
        if lone:
            skipped.append({"folder": here.relative_to(project).as_posix() or ".", "why": "ignored by git",
                            "files": len(lone)})
        for n in sorted(set(names) - set(lone)):
            p = here / n
            if n not in o.SKIP and not p.is_symlink() and not o.same_folder(here, live):
                yield p, p.relative_to(project).parts

def owner_of(changed, members):
    """The first member (in order) whose new name a rewritten line now holds."""
    after = "\n".join(a for _, _, a in changed)
    return next(new for _, _, new in members if re.search(rf"(?<![\w-]){re.escape(new)}(?![\w-])", after))

def stage_edits(project, home, live, manual, members, sub, batch, skipped):
    """Stage the edit of every project file naming a member under the first member it names. Returns (edits,
    files that name a member but no unit may edit, mentions left as is, files not read)."""
    import apply as ap
    touched = {n for src, _, new in members for n in (src.name, new)}
    names = {n for src, where, _ in members for n in old_names(src, where)}
    edits, refused, left, unread = [], [], [], []
    for path, parts in project_texts(project, home, live, manual, skipped):
        rel = "/".join(parts)
        text = text_of(path)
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
        unit = member_id(batch, owner_of(changed, members))
        target = staging(home) / unit / "edits" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(out.encode("utf-8"))
        shutil.copymode(path, target)
        edits.append({"unit": unit, "path": rel, "rewritten": [{"line": n, "before": b, "after": a}
                                                                 for n, b, a in changed]})
    return edits, refused, left, unread

# ---------- family stage ----------

def member_id(batch, new):
    """<batch>-<new name>, with -unit after a name that ends like a review id (fa-to-spec), which no unit id may."""
    mid = f"{batch}-{new}"
    return mid + "-unit" if mid.endswith(o.REVIEW_SUFFIXES) else mid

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
    sub = rn.substitution(name_map(members))
    names = {n for src, where, _ in members for n in old_names(src, where)}
    out, left, unread, skipped = [], [], [], []
    for (src, where, new), mid in zip(members, ids):
        (staging(home) / mid).mkdir(parents=True)
        rewritten, kept, missed = stage_member(staging(home) / mid, src, new, where, batch, sub, names)
        out.append({"unit": mid, "from": src.name, "to": new, "rewritten": rewritten})
        left, unread = left + kept, unread + missed
    edits, refused, kept, missed = stage_edits(project, home, live, manual, members, sub, batch, skipped)
    (staging(home) / batch).mkdir()
    (staging(home) / batch / BATCH_FILE).write_text(json.dumps({"kind": "family", "members": ids}, indent=1),
                                                          encoding="utf-8")
    left += kept
    write_left_pages(staging(home) / batch, left)
    return {"batch": batch, "members": out, "edits": edits, "not_editable": refused, "left_as_is": grouped(left),
            "left_as_is_total": len(left), "not_read": unread + missed, "not_searched": skipped}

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
        bt.check_staged(home, live, project, batch)
    except BaseException:  # leave nothing half-staged: what was written is this command's own
        for i in (*ids, batch):
            shutil.rmtree(staging(home) / i, ignore_errors=True)
        raise
    json.dump({**result, "next": f"Read the rewritten lines and the mentions left as is. Write "
                                 f"{staging(home) / batch / 'OVERLAP.json'}, then build the page with "
                                 f"`review --id {batch}-diff --batch {batch}`."}, sys.stdout, indent=1,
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
