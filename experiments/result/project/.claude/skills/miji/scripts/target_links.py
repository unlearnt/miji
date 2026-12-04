"""miji target links: the link a linked target needs, on this machine (ADR 0002). Python 3 stdlib only; used by
targets.py.

A link goes from the tool's own folder to the skills folder, relative, and only inside the project: never under a
personal folder, never through a link that leads out of the project, never over a real folder, a plain file or
another link. It is always a real symbolic link, committed with the project. Where one cannot be made (Windows
without Developer Mode, or a git that checks links out as plain files), miji says so and what the person can do,
and stops: it never copies the manual, and never makes another kind of link.
"""
import os, subprocess, sys
from pathlib import Path

import organizer as o

GIT_SECONDS = 30
SHOWN_ENTRIES = 20

HOW_TO_LINK = ("on Windows, turn on Developer Mode and run `git config core.symlinks true`, then check the folder "
               "out again (`git checkout -- {rel}`); elsewhere, find out why this file system refuses a link")

# ---------- what is there ----------

def is_link(path):
    return os.path.islink(path)

def link_above(project, rel):
    """The folder above `rel`, inside the project, that is a link, or None."""
    parts = Path(rel).parts
    return next((project.joinpath(*parts[:i]) for i in range(1, len(parts)) if is_link(project.joinpath(*parts[:i]))),
                None)

def state(project, live, rel):
    """linked (a link at the folder leads to the skills folder), linked-above (the folder is the skills folder
    through a link above it, which miji did not make), missing, elsewhere (a link leading anywhere else, or
    nowhere), real-folder or plain-file."""
    path = project / rel
    if is_link(path):
        return "linked" if path.exists() and os.path.samefile(path, live) else "elsewhere"
    if not path.exists():
        return "missing"
    if path.is_dir():
        return "linked-above" if os.path.samefile(path, live) else "real-folder"
    return "plain-file"

def above_note(project, live, rel):
    above = link_above(project, rel)
    return (f"{rel} is the skills folder through {above.relative_to(project).as_posix() if above else 'a link above it'}, "
            "a link miji did not make: the tool is served through it, and miji will not remove it")

def link_text(project, live, rel):
    """What the relative link holds, as git stores it."""
    return os.path.relpath(live, (project / rel).parent).replace(os.sep, "/")

def contents(folder):
    entries = sorted(p.name + ("/" if p.is_dir() else "") for p in folder.iterdir())
    skills = [e.rstrip("/") for e in entries if (folder / e.rstrip("/") / "SKILL.md").is_file()]
    shown = ", ".join(entries[:SHOWN_ENTRIES]) + (" ..." if len(entries) > SHOWN_ENTRIES else "")
    return f"{len(entries)} entries ({shown or 'none'}), {len(skills)} of them skills ({', '.join(skills) or 'none'})"

def problem(project, live, rel, found):
    """(what is wrong, what to do) for a linked target in state `found`; None when it is linked."""
    path = project / rel
    if found in ("linked", "linked-above"):
        return None
    if found == "missing":
        return (f"the link {rel} is not on this machine",
                "run `organizer.py target link`, which makes it (a teammate runs it after cloning when git did not "
                "make the link)")
    if found == "elsewhere":
        return (f"{rel} is a link that leads to {path.resolve()}, not to the skills folder",
                "miji leaves it as it is; if it should go, the person removes it, then `organizer.py target link`")
    if found == "real-folder":
        return (f"{rel} is a real folder holding {contents(path)}",
                "miji never merges, moves or deletes it. Its skills can be transferred into the inbox first "
                "(`miji-transfer`); once the person has removed the folder, run `organizer.py target link`")
    text = link_text(project, live, rel)
    holds = path.read_text(encoding="utf-8", errors="replace").strip() == text if path.stat().st_size < 4096 else False
    if holds:
        return (f"{rel} is a plain file holding the text of the link ({text}): git stored the link and this "
                "checkout did not make it (core.symlinks is off, as on Windows by default), so the tool is not served "
                "here", HOW_TO_LINK.format(rel=rel) + "; miji attempts nothing else")
    return (f"{rel} is a plain file, not a link", "miji does not replace it: look at it with the person")

def place_problem(project, live, home, rel):
    """Why a link may not be made or removed at `rel`, or None: under a personal folder, reached through a link that
    leads out of the project, inside MIJIDIR or inside the skills folder."""
    path = project / rel
    personal = [r for r in o.personal_roots() if o.is_under(path, r)]
    if personal:
        return f"{rel} leads into a personal folder ({personal[0]}); miji never writes there"
    for folder in (project.joinpath(*Path(rel).parts[:i]) for i in range(1, len(Path(rel).parts))):
        if (is_link(folder) or folder.exists()) and not o.is_under(folder.resolve(), project):
            return f"{rel} is reached through {folder}, a link that leads outside the project (to {folder.resolve()})"
    if not o.is_under(path, project):
        return f"{rel} leads outside the project"
    if o.is_under(path, home):
        return f"{rel} is inside MIJIDIR ({home}), which holds miji's records"
    if o.is_under(path, live) and not is_link(path) and not (path.exists() and os.path.samefile(path, live)):
        return f"{rel} is inside the skills folder itself"
    return None

# ---------- making and removing ----------

def make_link(link, live):
    """A relative symbolic link from `link` to the skills folder; nothing else is ever attempted."""
    os.symlink(os.path.relpath(live, link.parent), link, target_is_directory=True)

def remove_link(link):
    """Removes the link only, never what it leads to; None when done, else why it was left."""
    if not os.path.islink(link):
        return "it is no longer a link"
    try:
        os.unlink(link)
    except OSError as e:
        return f"it could not be removed ({e})"
    return None

def create(project, live, rel):
    """Makes the link, with any missing folders above it inside the project; on failure removes the folders it
    made and stops, never copying."""
    path = project / rel
    made = [d for d in reversed(path.parents) if o.is_under(d, project) and not d.exists()]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        make_link(path, live)
    except OSError as e:
        for d in reversed(made):
            try:
                d.rmdir()
            except OSError:
                break
        sys.exit(f"The link {rel} -> {link_text(project, live, rel)} could not be made: {e}. Nothing was made and "
                 "nothing was copied: a tool is served the manual through a link or not at all. What the person can "
                 f"do: {HOW_TO_LINK.format(rel=rel)}; then run `organizer.py target link`.")

# ---------- git ----------

def git_stores_links(project):
    """True where git stores and makes links here, False where core.symlinks is off, None outside git."""
    try:
        inside = subprocess.run(["git", "-C", str(project), "rev-parse", "--is-inside-work-tree"], capture_output=True,
                                text=True, timeout=GIT_SECONDS)
        if inside.returncode != 0:
            return None
        found = subprocess.run(["git", "-C", str(project), "config", "--get", "core.symlinks"], capture_output=True,
                               text=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return found.stdout.strip().lower() != "false"

def git_note(project, rel):
    stores = git_stores_links(project)
    if stores is None:
        return f"{rel} is a link on this machine only: the project is not in a git repository."
    if stores:
        return (f"git stores {rel} as a link: commit it like any other file, and a clone gets it. A teammate whose "
                "git does not make links (Windows by default) gets a plain file there, and `organizer.py target "
                "check` tells them what to do.")
    return (f"git here does not make links (core.symlinks is false): a checkout of {rel} becomes a plain file. "
            f"Commit the link from a machine where git makes links; here, {HOW_TO_LINK.format(rel=rel)}.")
