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
    `mapping` ({old name: new name}, a rename) every certain reference in it to an old name is rewritten too, by the
    rule a family uses."""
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

def note_source(home, unit, name, source):
    """What each staged skill was staged from, for the verifier's count across units (verify_kept.py)."""
    import verify_kept
    path = verify_kept.staged_from_file(home, unit)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        found = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        found = {}
    path.write_text(json.dumps({**(found if isinstance(found, dict) else {}), name: source}), encoding="utf-8")

def same_as_copy(src, dest, name, mapping=None):
    """(whether the staged copy is exactly what staging `src` again would make, the lines the rename rewrote)."""
    probe = Path(tempfile.mkdtemp(prefix=".compare-", dir=dest.parent))
    try:
        rewritten = copy_into(src, probe / dest.name, name, mapping)
        return o.skill_digest(probe / dest.name) == o.skill_digest(dest), rewritten
    finally:
        shutil.rmtree(probe, ignore_errors=True)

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
    mapping = renaming(home, live, skill, name, a.inbox)
    if dest.exists():
        import caller_edits as ce
        ce.refresh_copy(home / "staging" / unit)  # an untouched copy whose source changed is made again
        same, rewritten = same_as_copy(src, dest, a.as_name, mapping)
        if not same:
            sys.exit(f"{dest} is already staged and differs from {src}: staged work is never overwritten. Carry on "
                     "with it, or remove the unit and start again.")
        copied = False
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        rewritten = copy_into(src, dest, a.as_name, mapping)
        note_source(home, unit, name, skill)
        copied = True
        if mapping:
            import caller_edits as ce
            ce.record_copy(home / "staging" / unit, dest, src, mapping)
    out = {"staged": str(dest), "copied": copied}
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
