"""miji discover and transfer: list the skills in a folder, and copy one into the inbox. Python 3 stdlib only.

Imported by organizer.py, which provides the commands; run them as `organizer.py discover` and
`organizer.py transfer`.
"""
import json, os, re, shutil, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

import organizer as o
from organizer import (BOM, FRONTMATTER, LOCAL_ORIGIN, MAX_DISCOVER_DEPTH, MAX_SKILL_NAME, OWN_SKILLS,
                       PROJECT_DOTDIRS, SKIP, adopted_name, files_of, frontmatter, origin_path,
                       personal_skill_dirs, read_md, same_folder, symlinks_in, valid_skill_name, write_md)

def with_name(text, name):
    """SKILL.md text (LF, no BOM) with its frontmatter name set to `name`, a validated skill name."""
    m = FRONTMATTER.match(text)
    if not m:
        return f"---\nname: {name}\n---\n\n{text}"
    block, found = re.subn(r"(?m)^name:.*$", f"name: {name}", m.group(1), count=1)
    if not found:
        block = f"name: {name}\n{block}"
    return text[:m.start(1)] + block + text[m.end(1):]

def cmd_discover(a):
    """List every skill folder under a directory (such as a cloned repository) without the agent reading each one."""
    o.refuse_sources_anywhere([a.root])
    root = Path(a.root).expanduser().resolve()
    if not root.is_dir():
        sys.exit(f"Not a directory: {root}")
    if not os.access(root, os.R_OK | os.X_OK):
        sys.exit(f"{root} cannot be read, so no skill in it can be listed.")
    json.dump({"root": str(root), "skills": skill_list(root)}, sys.stdout, indent=1)
    print()

def skill_md_files(root):
    """Every SKILL.md under `root`, within the depth discover searches, found without following a link."""
    def unreadable(err):
        sys.exit(f"{err.filename} cannot be read, so the skills under it cannot be listed.")
    for d, dirs, names in os.walk(root, onerror=unreadable):
        rel = Path(d).relative_to(root)
        dirs[:] = sorted(n for n in dirs if n not in SKIP and len(rel.parts) < MAX_DISCOVER_DEPTH)
        if "SKILL.md" in names:
            yield Path(d) / "SKILL.md"

def skill_list(root):
    """Each skill folder under `root`: path, name, description, lines, files, symlinks. A SKILL.md that is a link
    is listed by its folder only: what it points to may be anywhere on this machine, so it is never read. So is
    one that is not a regular file with a single name (a FIFO would hang the read; a hard link may be any file)."""
    found = []
    for md in sorted(skill_md_files(root)):
        if not o.plain_file(md):
            what = "a symbolic link" if md.is_symlink() else "not a regular file with a single name"
            found.append({"path": str(md.parent), "folder": md.parent.name, "name": md.parent.name,
                          "description": "", "lines": 0, "files": 0, "symlinks": symlinks_in(md.parent),
                          "is_root": md.parent == root, "note": f"SKILL.md is {what}; not read"})
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        meta = frontmatter(text)
        found.append({"path": str(md.parent), "folder": md.parent.name, "name": meta.get("name", md.parent.name),
                      "description": meta.get("description", ""), "lines": len(text.splitlines()),
                      "files": sum(1 for _ in o.unlinked_files_of(md.parent)), "symlinks": symlinks_in(md.parent),
                      "is_root": md.parent == root})
    return found

def local_skill_folders(home):
    """Where a transfer by name looks, all on this machine: every personal skills folder, then the project's
    other skill folders (the layouts the manual does not use). LIVE itself is never a source."""
    h = Path(os.path.abspath(Path(home).expanduser()))
    project, live = h.parent.parent, h.parent / "skills"
    folders = [*personal_skill_dirs(), *(project / d / "skills" for d in PROJECT_DOTDIRS if d != h.parent.name)]
    return [f for f in folders if not same_folder(f, live)]

def in_local_skill_folder(given, home):
    """True for a skill directly in one of those folders (often itself a link to a shared copy)."""
    parent = Path(os.path.abspath(given)).parent
    return any(f.is_dir() and parent.is_dir() and same_folder(parent, f) for f in local_skill_folders(home))

def find_by_name(name, home):
    found = []
    for folder in local_skill_folders(home):
        candidate = folder / name
        if (candidate / "SKILL.md").is_file() and not any(same_folder(candidate, f) for f in found):
            found.append(candidate)
    if len(found) > 1:
        sys.exit(f"A skill named '{name}' is in more than one place: {', '.join(map(str, found))}. "
                 "Ask the person which one they mean and pass its path as --source.")
    if not found:
        sys.exit(f"No skill folder at '{name}', and no skill of that name in "
                 f"{', '.join(map(str, local_skill_folders(home)))}.")
    return found[0]

def refuse_links_on_the_way(given):
    """Refuse a source that is a link, or that is reached through a link inside the git repository holding it.
    Links above the repository (such as /tmp on macOS) belong to the machine and are fine."""
    path = Path(os.path.abspath(given))
    links = []
    for folder in (path, *path.parents):
        is_repo_root = (folder / ".git").exists()
        # A linked repository root is the clone's location, not part of it, unless it is the source itself.
        if folder.is_symlink() and (folder == path or not is_repo_root):
            links.append(folder)
        if is_repo_root:
            break
    else:  # not inside a repository: only the source itself must not be a link
        links = [path] if path.is_symlink() else []
    if links:
        sys.exit(f"{', '.join(map(str, links))}: symbolic link on the way to {given}. Pass the real folder "
                 f"({given.resolve()}) after checking that it is the skill you mean.")

def transfer_source(source, home):
    """(path as given, resolved folder): a path to a skill folder, else a skill name searched for locally."""
    given = Path(source).expanduser()
    if not (given / "SKILL.md").is_file():
        if source != Path(source).name:
            sys.exit(f"No skill found at {given} (expected a folder containing SKILL.md).")
        given = find_by_name(source, home)
    if not in_local_skill_folder(given, home):
        refuse_links_on_the_way(given)
    src = given.resolve()
    links = symlinks_in(src)
    if links:
        sys.exit(f"{src} contains symbolic links ({', '.join(links)}). A link can point anywhere on this machine, "
                 "so miji does not copy one. Replace each link with the files it should hold, or leave this skill out.")
    return given, src

def refuse_the_skills_folder(given, src, home):
    """A skill in the skills folder is already pending or in the manual, also when reached through a link (a tool
    served the manual by a linked target): it is never transferred into the inbox."""
    live = Path(os.path.abspath(Path(home).expanduser())).parent / "skills"
    if live.is_dir() and o.is_under(src, live):
        how = " (reached through a link: a tool served the manual through a linked target)" \
            if Path(os.path.abspath(given)) != src else ""
        sys.exit(f"{given} is in the skills folder {live}{how}: a skill there is already pending or in the manual, "
                 "so it is not transferred.")

def transfer_name(rename, old):
    new = adopted_name(rename or old)
    if not valid_skill_name(new):
        sys.exit(f"'{new}' is not a valid skill name (lowercase letters, digits and hyphens, "
                 f"at most {MAX_SKILL_NAME} characters). Pass --as NAME to choose one.")
    return new

# A path that names someone's machine: under a home folder or a drive letter, at the start of the text or of a word.
MACHINE_PATH = re.compile(r"(?:^|[\s\"'(\[<=,;])(?:/Users/|/home/|[A-Za-z]:[\\/])")
NO_MACHINE_PATH = ("A path on this machine is not kept in the project, so --origin cannot hold one: describe where "
                   "the skill came from in words (for example \"my personal skills folder\"), or transfer the folder "
                   f"itself with miji-transfer (--source <the folder> --origin {LOCAL_ORIGIN}), which records a "
                   "folder outside the project without its path.")

def machine_path_in(text, project):
    """Whether free origin text holds a path on this machine; it is committed as typed, so it must not."""
    places = {str(f(p)) for p in (Path.home(), Path(project)) for f in (os.path.abspath, os.path.realpath)}
    return (any(p in text for p in places if p != str(Path(p).anchor))
            or "~/" in text or "~\\" in text or bool(MACHINE_PATH.search(text)))

def refuse_machine_path(text, home):
    """The one check for an origin given as text, made before anything is written; never echoes the path."""
    if text and machine_path_in(text, o.project_of(home)):
        sys.exit(NO_MACHINE_PATH)

def origin_record(text, given, src, home):
    """(the origin record, the key this call added under MIJIDIR/local/ or None): a failed build removes that key."""
    if not text and not in_local_skill_folder(given, home):
        sys.exit("Pass --origin to say where this skill came from: for a fetched skill the repository URL, path, "
                 f"commit and license; for a folder already on this machine, --origin {LOCAL_ORIGIN}. Only the "
                 "personal skills folders and this project's other skill folders are recorded as local without it.")
    text = text or LOCAL_ORIGIN
    project = o.project_of(home)
    found, as_given = o.record_path(src, project), given_path(given, project)
    if any(p.startswith(("~/", "/")) for p in (found, as_given)):  # outside the project: never a machine path
        key, is_new = keep_local_place(home, given, src)
        where = {"place": place_of(given), "folder_name": Path(os.path.abspath(given)).name, "local_key": key}
        added = key if is_new else None
    else:
        where, added = {"source": found, **({"given": as_given} if as_given != found else {})}, None
    return {"origin": text, "is_local": text == LOCAL_ORIGIN, **where,
            "transferred": datetime.now(timezone.utc).isoformat(timespec="seconds")}, added

# The origin record is committed, so a folder outside the project is named there only by the kind of place and its
# folder name; the full path is kept on this machine alone, in MIJIDIR/local/, under a key the record holds.
LOCAL_PLACES = "origins.json"
PERSONAL_PLACE, OTHER_PLACE = "a personal skills folder", "a folder outside the project"

def place_of(given):
    parent = Path(os.path.abspath(given)).parent
    return PERSONAL_PLACE if any(same_folder(parent, f) for f in personal_skill_dirs()) else OTHER_PLACE

def local_places(home):
    try:
        found = json.loads((Path(home) / o.LOCAL / LOCAL_PLACES).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}

def keep_local_place(home, given, src):
    """Keep, on this machine only, the folder a skill was transferred from; returns (the key the record holds,
    whether this call added it). A folder already kept keeps its key, so a transfer again or an `updates take` adds
    none: one key per folder."""
    import secrets
    place = {"source": str(src), "given": os.path.abspath(given)}
    known = local_places(home)
    found = next((k for k, v in known.items() if v == place), None)
    key = found or secrets.token_hex(8)
    write_local_places(home, {**known, key: place})
    return key, found is None

def forget_local_place(home, key):
    """Remove a key this machine kept, when the transfer that added it failed."""
    known = local_places(home)
    if key in known:
        write_local_places(home, {k: v for k, v in known.items() if k != key})

def write_local_places(home, places):
    """Write MIJIDIR/local/origins.json whole through a temporary file beside it, then rename: a write that fails
    part way (a full disk) leaves the previous file as it was. Raises the OSError."""
    path = o.local_dir(Path(home)) / LOCAL_PLACES
    fd, tmp = tempfile.mkstemp(prefix=f".{LOCAL_PLACES}-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(places, indent=1))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

def local_place(home, key):
    """(the folder, the folder as the person gave it) this machine kept for an origin's key; None when it has none
    (the skill was transferred on another machine)."""
    found = local_places(home).get(key) if isinstance(key, str) else None
    if not isinstance(found, dict) or not all(isinstance(found.get(k), str) for k in ("source", "given")):
        return None
    return Path(found["source"]), Path(found["given"])

def given_path(given, project):
    """The folder as the person gave it, not resolved: a personal skill that is a link is recorded where it sits
    (`~/.claude/skills/<name>`), so an update is taken from there while it still leads to the same place."""
    p = Path(os.path.abspath(Path(given).expanduser()))
    for root, prefix in ((Path(os.path.abspath(project)), ""), (Path(os.path.abspath(Path.home())), "~/")):
        try:
            return prefix + p.relative_to(root).as_posix()
        except ValueError:
            continue
    return p.as_posix()

def left_behind(home, record, added_key):
    """Remove what a failed transfer wrote outside its temporary folder (the origin record, the key it added); each
    step that fails is named in a clause, inside MIJIDIR, never by its full path, so the failure is still said."""
    kept = ""
    try:
        record.unlink(missing_ok=True)
    except OSError as err:
        kept += (f". Its origin record {record.relative_to(home).as_posix()} in MIJIDIR could not be removed "
                 f"({err.strerror or err}); remove it by hand")
    if added_key:
        try:
            forget_local_place(home, added_key)
        except OSError as err:
            kept += (f". Its key {added_key} could not be removed from {o.LOCAL}/{LOCAL_PLACES} in MIJIDIR "
                     f"({err.strerror or err}); it points to nothing and may be removed by hand")
    return kept + "." if kept else ""

def build_transfer(src, dest, origin, added_key=None):
    """Copy and rename in a temporary folder inside MIJIDIR, then move into the inbox; on failure leave nothing, not
    even `added_key`, the key the origin record added under MIJIDIR/local/ (origin_record). The origin record gets
    the digest of the folder as it was copied, so a later check can tell it changed. Returns (the old name, the renamed SKILL.md text, the origin record)."""
    home, record, tmp = dest.parent.parent, origin_path(dest.parent, dest.name), None
    try:  # from the first step: whatever fails after the key was added removes it
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=".transfer-", dir=home))
        work = tmp / dest.name
        shutil.copytree(src, work, ignore=shutil.ignore_patterns(*SKIP))
        origin = {**origin, "digest": o.digest(src)}
        text, bom, nl = read_md(work / "SKILL.md")
        renamed = with_name(text, dest.name)
        write_md(work / "SKILL.md", renamed, bom, nl)
        (tmp / record.name).write_text(json.dumps(origin, indent=1), encoding="utf-8")
        os.replace(tmp / record.name, record)
        os.rename(work, dest)
        return frontmatter(text).get("name", src.name), renamed, origin
    except BaseException as e:
        kept = "" if dest.exists() else left_behind(home, record, added_key)  # said after the failure, never in its place
        if isinstance(e, OSError):
            sys.exit(f"Transfer failed and nothing was left in the inbox: {e}{kept}")
        if kept:
            print(kept[2:], file=sys.stderr)
        raise
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)

def cmd_transfer(a):
    """Copy a skill from outside the project into the inbox as fa-<name>. The source is only read."""
    home = Path(a.home).expanduser()
    refuse_machine_path(a.origin, home)
    given, src = transfer_source(a.source, home)
    o.refuse_source_paths(home, [src])
    refuse_the_skills_folder(given, src, home)
    old = given.name
    if old in OWN_SKILLS or src.name in OWN_SKILLS:
        sys.exit(f"{old} is part of miji and is not transferred.")
    if a.rename in OWN_SKILLS:
        sys.exit(f"{a.rename} is the name of one of miji's own skills. Pass --as with another name.")
    new = transfer_name(a.rename, old)
    dest = home / "inbox" / new
    if dest.exists() or dest.is_symlink():
        sys.exit(f"{dest} already exists. Process or archive that inbox item first.")
    origin, added_key = origin_record(a.origin, given, src, home)  # last: it keeps a folder outside the project in local/
    old_name, renamed, origin = build_transfer(src, dest, origin, added_key)
    mentions = [i for i, line in enumerate(renamed.splitlines(), 1)
                if re.search(rf"(?<![\w-]){re.escape(old_name)}(?![\w-])", line)]
    json.dump({"source": str(src), "old_name": old_name, "new_name": new, "inbox_path": str(dest),
               "origin": origin, "lines_mentioning_old_name": mentions}, sys.stdout, indent=1)
    print()

# ---------- command line ----------

def add_transfer_parsers(sub):
    d = sub.add_parser("discover")
    d.add_argument("--root", required=True, help="a folder to search for skills, such as a cloned repository")
    d.set_defaults(fn=cmd_discover)
    t = sub.add_parser("transfer")
    t.add_argument("--home", required=True)
    t.add_argument("--source", required=True, help="a path to a skill folder, or the name of a skill in a personal "
                   "skills folder or another skill folder of this project")
    t.add_argument("--as", dest="rename", help="name to use instead of the source folder's name")
    t.add_argument("--origin", help=f"where it came from (URL, path, commit, license), or '{LOCAL_ORIGIN}'")
    t.set_defaults(fn=cmd_transfer)
