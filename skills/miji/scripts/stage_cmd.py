"""miji stage: the first copy of a skill in a unit's staging folder, so no step asks the agent for a shell copy.
Python 3 stdlib only; imported by organizer.py, which provides the `stage` command.

    stage --home MIJIDIR --live LIVE --id <unit> --skill <name in LIVE> [--as fa-<name>] [--resolve-link]

The skill is copied from LIVE (or, with --inbox, from the inbox) to MIJIDIR/staging/<unit>/<name or --as>/, without links, caches or version-control
folders, into a temporary folder beside it and then renamed into place, so a failure leaves nothing half-made. With
--as (a pending skill adopted in the same unit) the copy's frontmatter name is set too. The same copy already there
changes nothing; a different one is refused: staged work is never overwritten.

A pending skill that is a link (an installer's link to a shared copy) is copied, with --resolve-link, from the folder
the link resolves to, as plain files with their modes: refused when that folder holds a link, or lies outside the
project; a skill elsewhere on the machine is transferred from that place
as a source instead. The live link itself stays until `apply`, which takes it out with the rest of the unit's
`remove` and leaves what it led to.
"""
import json, os, shutil, sys, tempfile
from pathlib import Path

import caller_edits as ce
import organizer as o

def links_in(src):
    return [p for p in src.rglob("*") if p.is_symlink()]

def refuse_special(src):
    """A named pipe, socket or device inside a skill: refused with a message, never copied."""
    odd = [p for p in src.rglob("*") if not p.is_symlink() and not (p.is_file() or p.is_dir())]
    if odd:
        sys.exit(f"{odd[0]} is not a plain file or folder (a named pipe, socket or device); a skill holds only "
                 "plain files, so it is not copied.")

def copy_into(src, dest, name, mapping=None):
    """A copy of `src` at `dest`, made beside it and renamed in, with the frontmatter name `name` when given. With
    `mapping` ({old name: new name}: a rename, and the names the history renamed) every certain reference in it to an
    old name is rewritten too, by the rule a family uses."""
    tmp = Path(tempfile.mkdtemp(prefix=".staging-", dir=dest.parent))
    try:
        shutil.copytree(src, tmp / "skill", ignore=shutil.ignore_patterns(*o.SKIP, "*.pyc"))
        if name:
            from transfer import with_name
            md = tmp / "skill" / "SKILL.md"
            text, bom, nl = o.read_md(md)
            o.write_md(md, with_name(text, name), bom, nl)
        rewritten = []
        if mapping:
            import family as fm
            import renames as rn
            rewritten = fm.rewrite_copy(tmp / "skill", dest.name, name, rn.substitution(mapping), set(mapping))[0]
        os.replace(tmp / "skill", dest)
        return rewritten
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def same_as_copy(src, dest, name, mapping=None):
    """(whether the staged copy is exactly what staging `src` again would make, the lines the rename rewrote)."""
    probe = Path(tempfile.mkdtemp(prefix=".compare-", dir=dest.parent))
    try:
        rewritten = copy_into(src, probe / dest.name, name, mapping)
        return o.skill_digest(probe / dest.name) == o.skill_digest(dest), rewritten
    finally:
        shutil.rmtree(probe, ignore_errors=True)

FIRST = "staged.json"  # callers.STAGED_RECORD; in callers/: a skill staged under its own name, as `stage` made it

def record_first(stage, src, dest, since=True):
    """The source and the copy, by digest, and which history entries were complete then (as copy.json keeps them for
    a rename's copy). A skill staged from LIVE (an improvement) is recorded without that moment, so it is never
    checked for calls renamed since (callers.staged_since)."""
    import caller_edits as ce
    import history as h
    ce.folder(stage).mkdir(parents=True, exist_ok=True)
    moment = {"since": h.complete_names(Path(stage).parent.parent)} if since else {}
    (ce.folder(stage) / FIRST).write_text(json.dumps({
        "source_digest": o.skill_digest(src), "copy_digest": o.skill_digest(dest), **moment}, indent=1),
        encoding="utf-8")

def renamed_only(src, dest, mapping):
    """True when the staged copy, with the rule's rewrites of `mapping` (the names the history renamed), is what
    staging `src` makes now: the source changed since only by those renames (a caller edit of a unit applied since)."""
    if not mapping:
        return False
    probe = Path(tempfile.mkdtemp(prefix=".compare-", dir=dest.parent))
    try:
        import family as fm
        import renames as rn
        shutil.copytree(dest, probe / "then")
        fm.rewrite_copy(probe / "then", dest.name, None, rn.substitution(mapping), set(mapping))
        copy_into(src, probe / "now", None, mapping)  # a skill kept under its name: no --as
        return o.skill_digest(probe / "then") == o.skill_digest(probe / "now")
    finally:
        shutil.rmtree(probe, ignore_errors=True)

def untouched(stage, src, dest, mapping=None):
    """True when the staged copy is as `stage` left it and its source too, or changed since only by the history's
    renames (`mapping`): then a difference from a copy made now comes from the history alone (a skill it calls
    renamed since), and the copy may be made again."""
    import caller_edits as ce
    for name in (FIRST, ce.COPY):  # copy.json: a rename's copy, made again since (refresh_copy) or staged earlier
        try:
            rec = json.loads((ce.folder(stage) / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict):
            continue
        same_source = (rec.get("source_digest") == o.skill_digest(src) if name == FIRST else
                       (ce.folder(stage) / ce.SOURCE).is_dir()
                       and ce.contents(src) == ce.contents(ce.folder(stage) / ce.SOURCE))
        if rec.get("copy_digest") != o.skill_digest(dest):
            continue
        if same_source or (name == FIRST and renamed_only(src, dest, mapping)):
            return True
    return False

BEFORE = ".before"  # `.<name>.before`: the staged copy set aside while `stage` makes it again

def refuse_set_aside(stage):
    """Refused while the unit holds a `.<name>.before` folder: a `stage` that stopped part way while making the copy
    again left it. Nothing is removed on its own."""
    stage = Path(stage)
    found = sorted(p.name for p in stage.iterdir() if p.name.startswith(".") and p.name.endswith(BEFORE)
                   and len(p.name) > len(BEFORE) + 1) if stage.is_dir() and not stage.is_symlink() else []
    if found:
        sys.exit(f"{stage} holds {', '.join(found)}: the staged copy `stage` set aside while it made the copy again. "
                 "That `stage` stopped part way, so the unit is not as any command left it. With the person's yes, "
                 f"abandon the unit (`abandon --home MIJIDIR --live LIVE --id {stage.name} --approved-in-chat "
                 "\"<their words>\"`) and stage it again. Nothing was changed.")

def refuse_member(stage, command="stage"):
    """Refused for a unit whose UNIT.json names a batch: a family member is staged only by `family stage`, which
    rewrites the calls between members; `stage` or `callers` would give it its own rename alone."""
    try:
        batch = json.loads((Path(stage) / "UNIT.json").read_text(encoding="utf-8")).get("batch")
    except (OSError, ValueError, AttributeError):
        return
    if batch:
        import caller_edits as ce
        sys.exit(f"{Path(stage).name} is a member of the batch {batch}, staged by `family stage`: `{command}` would "
                 f"make its rewrites again with only its own rename, and the calls to the other members would go back "
                 f"to their old names. {ce.again(stage)} Nothing was changed.")

def remake(src, dest, name, mapping):
    """The staged copy made again from `src`, the old one put aside until the new one is in place."""
    aside = dest.parent / f".{dest.name}{BEFORE}"
    shutil.rmtree(aside, ignore_errors=True)
    dest.rename(aside)
    try:
        rewritten = copy_into(src, dest, name, mapping)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        aside.rename(dest)
        raise
    shutil.rmtree(aside, ignore_errors=True)
    return rewritten

def resolved(link, live):
    """The folder a linked pending skill leads to, when it is inside the project."""
    real, project = link.resolve(), Path(os.path.abspath(live)).parent.parent.resolve()
    own = [(Path(os.path.abspath(live)) / name).resolve() for name in sorted(o.OWN_SKILLS)]
    if any(o.is_under(real, folder) for folder in own):
        sys.exit(f"{link} leads to {real}, one of miji's own skills, which are never changed in a project.")
    if not o.is_under(real, project):  # a folder holding the link itself (the project) is refused below: a link
        sys.exit(f"{link} leads to {real}, outside the project: transfer the skill from that place as a source "
                 f"(`transfer --source {real}`), never through the link.")
    if links_in(real):
        sys.exit(f"{real} (where {link} leads) holds a link; a link may lead anywhere on this machine, so it is not "
                 "copied.")
    return real

def cmd_stage(a):
    home, live = Path(a.home).expanduser(), Path(a.live).expanduser()
    unit, skill = o.unit_id(a.id), o.plain_name(a.skill, "--skill")
    if skill in o.OWN_SKILLS:
        sys.exit(f"{skill} is one of miji's own skills, which are never changed in a project.")
    name = a.as_name or skill
    if not o.valid_skill_name(name):
        sys.exit(f"--as {name!r} is not a skill name: lowercase words joined by hyphens.")
    src = (home / "inbox" if a.inbox else live) / skill
    if src.is_symlink() and a.resolve_link and not a.inbox:
        src = resolved(src, live)
    if src.is_symlink() or (src.is_dir() and links_in(src)):
        sys.exit(f"{src} is a link or holds one; a link may lead anywhere on this machine, so it is not copied"
                 + ("." if a.resolve_link else " (a pending skill that is a link: --resolve-link copies what it leads to)."))
    if not (src / "SKILL.md").is_file():
        sys.exit(f"There is no skill {skill} in {src.parent}.")
    refuse_special(src)
    o.refuse_not_adoptable(src, own_repository_ok=a.resolve_link and not a.inbox)
    dest = home / "staging" / unit / name
    import abandon_cmd
    abandon_cmd.refuse_links(Path(os.path.abspath(home)), Path(os.path.abspath(dest)))
    refuse_set_aside(home / "staging" / unit)
    refuse_member(home / "staging" / unit)
    mapping = renaming(home, live, skill, name, a.inbox)
    every = ce.with_history(home, mapping, set() if a.inbox else set(mapping))  # and the names the history renamed: a call to one goes to the live name
    if dest.exists():
        ce.refresh_copy(home / "staging" / unit)  # an untouched copy whose source changed is made again
        same, rewritten = same_as_copy(src, dest, a.as_name, every)
        copied = not same and untouched(home / "staging" / unit, src, dest, every)
        if not same and not copied:
            sys.exit(f"{dest} is already staged and differs from {src}: staged work is never overwritten. Carry on "
                     "with it, or remove the unit and start again.")
        if copied:  # only the history gained a rename since: made again, with the call rewritten
            rewritten = remake(src, dest, a.as_name, every)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        rewritten = copy_into(src, dest, a.as_name, every)
        copied = True
    if copied and mapping:
        ce.record_copy(home / "staging" / unit, dest, src, mapping)
    elif copied:  # a skill kept under its name (an inbox item, or an improvement): what it was staged from
        record_first(home / "staging" / unit, src, dest, since=a.inbox)
    import cases
    out = {"staged": str(dest), "copied": copied, **({"leftovers": found} if (found := cases.leftovers(dest)) else {}),
           **({"rewritten": rewritten} if rewritten and not mapping else {}),
           **({"calls_to_gone": gone} if (gone := ce.calls_to_gone(home, dest, dest.name, {dest.name})) else {})}
    if mapping:  # a rename: its callers are rewritten as edits of this unit, as a family's are
        out = {**out, **callers_of_rename(home, live, unit, mapping, [] if a.inbox else [skill], dest, rewritten)}
    print(json.dumps(out, indent=1, ensure_ascii=False))

def renaming(home, live, skill, name, inbox):
    """{old name: new name} when this copy renames a pending skill (an adoption); {} otherwise."""
    import family as fm
    if name == skill:
        return {}
    src = (home / "inbox" if inbox else live) / skill
    return {n: name for n in fm.old_names(src, "inbox" if inbox else "remove") if n != name and n not in o.OWN_SKILLS}

def callers_of_rename(home, live, unit, mapping, sources, dest, rewritten):
    import family as fm
    live_dir, project = live.resolve(), Path(os.path.abspath(live)).parent.parent
    edits = home / "staging" / unit / "edits"
    staged = {p.relative_to(edits).as_posix(): p for p in edits.rglob("*") if p.is_file()} if edits.is_dir() else {}
    return fm.rename_callers(home, live_dir, project, unit, mapping, sources, dest, staged, rewritten)

def add_stage_parser(sub):
    p = sub.add_parser("stage", help="copy a skill from LIVE into a unit's staging folder, as its first staged copy")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", required=True, help="the unit")
    p.add_argument("--skill", required=True, help="the skill's folder name in LIVE")
    p.add_argument("--as", dest="as_name", help="the name to stage it under (fa-<name> for a pending skill)")
    p.add_argument("--inbox", action="store_true", help="copy the inbox item of that name instead of the live skill")
    p.add_argument("--resolve-link", action="store_true",
                   help="a pending skill that is a link: copy what it leads to, inside the project, as plain files")
    p.set_defaults(fn=cmd_stage)
