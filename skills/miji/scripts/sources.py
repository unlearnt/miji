"""miji sources: repositories of skills cloned into MIJIDIR/local/sources/ and kept, so they can be updated with
git pull. Python 3 stdlib only; imported by organizer.py, which provides `source ...` and `original-diff`.

The script does all the reading: the agent never opens a file inside a source, because a tool may load a
`.claude/skills` folder or a `CLAUDE.md` it finds below the project once a file there is read. Nothing in a
source is ever run (source_git.py). Skills leave a source only through `source take`, which copies one skill
folder to the inbox as an original with an origin record, leaving the repository's tool files behind.
"""
import difflib, json, os, re, shutil, sys, tempfile, time, unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import organizer as o
import source_git as g
from cases import STARTUP_FILES, TOOL_DIRS, local_dir

SOURCES_FILE = "sources.json"
SOURCES_DIR = "sources"
LICENSE_NAMES = re.compile(r"^(LICEN[CS]E|COPYING)(\.[A-Za-z0-9]+)?$", re.I)
REMOTE = re.compile(r"^(https://|ssh://|git@[\w.-]+:)[^\s]+$")
USERINFO = re.compile(r"^(?P<scheme>[a-z][a-z0-9+.-]*)://(?P<user>[^/@]*)@", re.I)
LOCK_WAIT_SECONDS = 30
LOCK_POLL_SECONDS = 0.05
SKILL_OWN_PLACES = ("assets", "references", "scripts")  # a startup-named file here is the skill's own content
LICENSE_LINE_MAX = 80
LICENSE_READ_BYTES = 64 * 1024  # the first line is near the start; a huge file is not read whole

# ---------- the record ----------

def record_file(home):
    return home / SOURCES_FILE

def check_entry(path, s):
    """Every field a command uses is checked before use: the file is committed, so anyone may have edited it."""
    if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not o.valid_skill_name(s["name"]):
        shown = s.get("name") if isinstance(s, dict) else s
        sys.exit(f"{path}: an entry has no valid name ({shown!r}); a source's name is lowercase words joined by "
                 "hyphens. Fix or remove that entry.")
    if not g.COMMIT.match(str(s.get("commit", ""))):
        sys.exit(f"{path}: the commit of {s['name']} ({s.get('commit')!r}) is not a commit id (40 or 64 hex "
                 "digits). Put back the recorded commit, or remove the source and add it again.")
    return s

def read_sources(home):
    path = record_file(home)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"sources": []}
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON ({e}). Fix it by hand or remove the broken line.")
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        sys.exit(f"{path} must hold {{\"sources\": [...]}}.")
    return [check_entry(path, s) for s in data["sources"]]

def write_sources(home, sources):
    """Committed, so a teammate can fetch the same thing: names, addresses, commits, never home paths."""
    path = record_file(home)
    fd, tmp = tempfile.mkstemp(prefix=".sources-", suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps({"sources": sorted(sources, key=lambda s: s["name"])}, indent=1) + "\n")
    os.replace(tmp, path)

def try_lock(fd):
    """Take the operating system's lock on the open lock file without waiting; False when another process holds
    it. The lock ends with the process that holds it, however it stops, so none is ever left stale."""
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False

@contextmanager
def locked(home):
    """One command at a time changes sources.json or the clones' folder names. The lock file lives in the
    git-ignored local folder, holds the owner's process number for the message, and is never removed: whoever
    holds the operating system's lock on it owns it."""
    lock = local_dir(home) / (SOURCES_FILE + ".lock")
    fd = os.open(lock, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o644)
    try:
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while not try_lock(fd):
            if time.monotonic() > deadline:
                sys.exit(f"{lock} is held by another miji command (process {lock_owner(lock)}). Wait for it to "
                         "finish, then run this again.")
            time.sleep(LOCK_POLL_SECONDS)
        os.ftruncate(fd, 0)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f"{os.getpid()}\n".encode())
        yield
    finally:
        os.close(fd)  # releases the lock

def lock_owner(lock):
    try:
        return lock.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"

def recorded(home, name):
    entry = next((s for s in read_sources(home) if s["name"] == name), None)
    if not entry:
        sys.exit(f"No source named {name}. `organizer.py source list` shows them.")
    return entry

def find_source(home, name):
    entry = recorded(home, name)
    clone = sources_root(home) / name
    if not (clone / ".git").is_dir():
        sys.exit(f"The clone of {name} is missing ({clone}). Fetch it at the recorded commit with "
                 f"`organizer.py source restore {name}`.")
    return entry, clone

def sources_root(home):
    return local_dir(home, SOURCES_DIR)

# ---------- addresses ----------

def check_credentials(url):
    m = USERINFO.match(url)
    if m and (m["scheme"].lower() != "ssh" or ":" in m["user"]):
        sys.exit("The address holds credentials (a token, user name or password), which would be committed in "
                 "sources.json. Give it without them: git uses your credential helper or ssh key.")

def clone_address(url, home):
    """(what git is given, what the record keeps, a note). A remote address as given; a local folder by its
    file:// form, recorded relative to the project or the home folder."""
    if url.startswith("-"):
        sys.exit(f"{url!r} is not an address: it would be read as an option.")
    check_credentials(url)
    if REMOTE.match(url):
        return url, url, None
    path, project = Path(url).expanduser(), o.project_of(home)
    if not url.strip() or not readable_folder(path):
        sys.exit(f"{url!r} is not an address miji fetches from: an https:// or ssh:// git address, git@host:path, "
                 "or a folder on this machine you can read.")
    if o.same_folder(path, project):
        sys.exit(f"{path} is this project itself; a source is another repository.")
    if o.is_under(path, sources_root(home)):
        sys.exit(f"{path} is inside miji's sources folder; a clone is not a source of its own.")
    kept = o.record_path(path, project)
    note = (f"Recorded as {kept}, an absolute path on this machine (the folder is outside the home folder and the "
            "project), so a teammate cannot fetch it from sources.json.") if os.path.isabs(kept) else None
    return path.resolve().as_uri(), kept, note

def readable_folder(path):
    try:
        return path.is_dir() and os.access(path, os.R_OK | os.X_OK)
    except OSError:
        return False

def recorded_address(entry, home):
    """What git is given to fetch a recorded source again: a remote address, or the recorded folder."""
    address = str(entry.get("address", ""))
    if REMOTE.match(address):
        return clone_address(address, home)[0]
    path = Path(address).expanduser()
    return clone_address(str(path if path.is_absolute() else o.project_of(home) / path), home)[0]

def rewrite_note(given, clone):
    used = g.address_used(clone)
    if used and used != given:
        return ("git fetched it from another address than the one given (a url.insteadOf rule in your git "
                "configuration rewrote it); sources.json keeps the address as given, which may differ from what "
                "a teammate fetches.")
    return None

def plain_file_in(clone, path):
    """A regular file with a single name (see o.plain_file) that lies inside the clone: anything else may point
    anywhere on this machine (a committed `LICENSE -> ../../../../../.env`, a hard link), so it is never read."""
    return o.plain_file(path) and o.is_under(path.resolve(), clone.resolve())

def license_of(clone):
    return next((p.name for p in sorted(clone.iterdir()) if LICENSE_NAMES.match(p.name) and plain_file_in(clone, p)),
                None)

def one_line(text, limit):
    """Text as one printable line: control, format (bidi, zero-width) and other unseen characters removed,
    whitespace runs made one space, cut to `limit` characters."""
    kept = "".join(" " if c.isspace() else c for c in text if c.isspace() or unicodedata.category(c)[0] != "C")
    line = " ".join(kept.split())
    return line if len(line) <= limit else line[:limit].rstrip() + "…"

def license_line(clone):
    """The first line of the license file, cleaned and cut, so the agent can tell the person what the file
    starts with without opening the clone. It is not a statement of the license."""
    name = license_of(clone)
    if not name:
        return None
    fd = os.open(clone / name, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as f:
        head = f.read(LICENSE_READ_BYTES).decode("utf-8", errors="replace")
    return next((l for l in (one_line(x, LICENSE_LINE_MAX) for x in head.splitlines()) if l), None)

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def source_name(text):
    if not text or not o.valid_skill_name(text):
        sys.exit(f"Source name {text!r} must be lowercase words joined by hyphens, like a skill name.")
    return text

# ---------- commands ----------

def refuse_taken_name(home, name):
    if any(s["name"] == name for s in read_sources(home)) or (sources_root(home) / name).exists():
        sys.exit(f"A source named {name} exists. Pull it, or remove it first.")

def place_clone(home, name, cloned, entry=None):
    """Move a finished clone into place and record it, under the lock."""
    with locked(home):
        if (sources_root(home) / name).exists():
            sys.exit(f"A clone of {name} appeared meanwhile; nothing was changed.")
        if entry:
            refuse_taken_name(home, name)
        os.replace(cloned, sources_root(home) / name)
        if entry:
            write_sources(home, [*read_sources(home), entry])

def cmd_add(a):
    home = Path(a.home).expanduser()
    given, kept, note = clone_address(a.url, home)  # the clone itself checks the address in a confined run
    name = source_name(a.name or re.sub(r"\.git$", "", given.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]).lower())
    refuse_taken_name(home, name)
    tmp = Path(tempfile.mkdtemp(prefix=".adding-", dir=sources_root(home)))
    try:
        clone = tmp / "clone"
        g.clone(given, clone)
        entry = {"name": name, "address": kept, "commit": g.head(clone), "fetched": now(),
                 "license": license_of(clone)}
        notes = [n for n in (note, rewrite_note(given, clone)) if n]
        place_clone(home, name, clone, entry)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {**entry, **({"note": " ".join(notes)} if notes else {})}

def cmd_restore(a):
    """Fetch a recorded source again at the commit in sources.json (a teammate's first fetch)."""
    home = Path(a.home).expanduser()
    entry = recorded(home, a.name)
    if (sources_root(home) / a.name).exists():
        sys.exit(f"The clone of {a.name} is already there; pull it, or remove the source first.")
    import confined
    confined.check_address(recorded_address(entry, home))
    tmp = Path(tempfile.mkdtemp(prefix=".adding-", dir=sources_root(home)))
    try:
        note = g.clone(recorded_address(entry, home), tmp / "clone", entry["commit"])
        place_clone(home, a.name, tmp / "clone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"source": a.name, "commit": entry["commit"], **({"note": note} if note else {})}

def cmd_list(a):
    home = Path(a.home).expanduser()
    return {"sources": [{**s, "cloned": (sources_root(home) / s["name"] / ".git").is_dir()} for s in read_sources(home)]}

def cmd_remove(a):
    """Remove a source's record and its clone, or a clone left without a record."""
    home, name = Path(a.home).expanduser(), source_name(a.name)
    with locked(home):
        sources = read_sources(home)
        clone = sources_root(home) / name
        if not any(s["name"] == name for s in sources) and not clone.exists():
            sys.exit(f"No source named {name}.")
        shutil.rmtree(clone, ignore_errors=True)
        write_sources(home, [s for s in sources if s["name"] != name])
    return {"removed": name, "note": "Skills taken from it stay where they are."}

def skills_in(clone):
    """The skill folders in a clone, as discover lists them, with paths relative to the clone."""
    import transfer as t
    return [{**s, "path": Path(s["path"]).relative_to(clone).as_posix() or "."} for s in t.skill_list(clone)]

def cmd_skills(a):
    _, clone = find_source(Path(a.home).expanduser(), a.name)
    return {"source": a.name, "skills": skills_in(clone)}

TOOL_DIR_KEYS = {o.name_key(d) for d in TOOL_DIRS}
SILENT = {".git"}  # the clone's own version control, never part of a skill
GIT_FILES = {".gitignore", ".gitattributes", ".gitmodules"}  # the repository's git settings, not the skill's


def left_behind(parts, at_root):
    """What of this path stays in the clone, as listed, or None to copy it. Tool folders at any depth; files a
    tool loads at session start, except inside the skill's own assets/, references/ or scripts/; and the
    repository's license when the skill is the whole repository (the origin record names it); and git's own
    files at any depth, since a `.gitignore` of `*` would hide the skill from the project's git."""
    keys = [o.name_key(p) for p in parts]
    folder = next((i for i, k in enumerate(keys[:-1]) if k in TOOL_DIR_KEYS), None)
    if folder is not None:
        return "/".join(parts[:folder + 1]) + "/"
    if keys[-1] in GIT_FILES or (keys[-1] in STARTUP_FILES and keys[0] not in SKILL_OWN_PLACES):
        return "/".join(parts)
    if at_root and len(parts) == 1 and LICENSE_NAMES.match(parts[0]):
        return parts[0]
    return None

def copy_original(src, dest, at_root):
    """Copy the skill folder, modes kept; return what was left behind."""
    behind = set()
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if not p.is_file():
            continue
        left = left_behind(rel.parts, at_root)
        if left:
            behind.add(left)
            continue
        if not o.plain_file(p):
            sys.exit(f"{rel} in the source is not a regular file with a single name (a hard link may be any file on "
                     "this machine); nothing was taken. Fetch the source again with `source remove` and `source add`.")
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest / rel)
    dest.mkdir(parents=True, exist_ok=True)
    return sorted(b for b in behind if b.rstrip("/").rsplit("/", 1)[-1] not in SILENT)

def taken_folder(clone, path):
    src = (clone / path).resolve()
    if not o.is_under(src, clone.resolve()):
        sys.exit(f"{path} is not inside the source.")
    if not (src / "SKILL.md").is_file():
        sys.exit(f"{path} in the source holds no SKILL.md. `organizer.py source skills` lists its skills.")
    links = o.symlinks_in(src)
    if links:
        sys.exit(f"{path} contains symbolic links ({', '.join(links)}); miji takes no skill with links.")
    return src

def take_name(a, src, clone):
    name = a.as_name or (src.name if src != clone.resolve() else None)
    if not name or not o.valid_skill_name(name):
        sys.exit(f"Give the skill a plain name with --as (lowercase words joined by hyphens); {name!r} is not one.")
    if name in o.OWN_SKILLS:
        sys.exit(f"{name} is the name of one of miji's own skills. Pass --as with another name.")
    return name

def cmd_take(a):
    home = Path(a.home).expanduser()
    entry, clone = find_source(home, a.name)
    src = taken_folder(clone, a.skill)
    name = take_name(a, src, clone)
    inbox = home / "inbox"
    dest, origin_file = inbox / name, o.origin_path(inbox, name)
    if dest.exists() or origin_file.exists():
        sys.exit(f"{dest} already exists: finish or archive that inbox item first.")
    inbox.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".taking-", dir=home))
    try:
        behind = copy_original(src, tmp / name, src == clone.resolve())
        record = {"origin": "source", "source": entry["name"], "address": entry["address"],
                  "path": src.relative_to(clone.resolve()).as_posix() or ".", "commit": g.head(clone),
                  "license": license_of(clone), "license_line": license_line(clone), "left_behind": behind,
                  "is_local": False, "taken": now()}
        origin_file.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")  # first: never an item alone
        try:
            os.replace(tmp / name, dest)
        except OSError as e:
            origin_file.unlink(missing_ok=True)
            sys.exit(f"Could not place {dest} ({e}); nothing was taken.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    note = ("An untouched original: miji-transform rewrites it in staging." if not behind else
            f"An original with the repository's tool files left behind ({', '.join(behind)}); the rest is as its "
            "author wrote it. miji-transform rewrites it in staging.")
    return {"inbox": name, "origin": record, "left_behind": behind, "note": note}

def taken_paths(home, source):
    """Skill paths of this source that were taken before: origin records in the inbox and in the history."""
    found = set()
    records = list((home / "inbox").glob("*.origin.json")) + list((home / "history").glob("*/before/inbox/*.origin.json"))
    for path in records:
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(r, dict) and r.get("source") == source and isinstance(r.get("path"), str):
            found.add(r["path"])
    return found

def cmd_pull(a):
    home = Path(a.home).expanduser()
    entry, clone = find_source(home, a.name)
    import confined
    if confined.active():  # the address on record, and the clone's own (checked again by every git call)
        confined.check_address(recorded_address(entry, home))
    old = entry["commit"]
    g.pull(clone)
    new = g.head(clone)
    with locked(home):  # the record follows the clone before anything else can fail
        write_sources(home, [{**s, "commit": new, "fetched": now(), "license": license_of(clone)}
                             if s["name"] == a.name else s for s in read_sources(home)])
    files = g.changed_files(clone, old, new)
    taken = taken_paths(home, a.name)
    skill_paths = {s["path"] for s in skills_in(clone)} | taken
    inside = lambda f, p: p == "." or f == p or f.startswith(p.rstrip("/") + "/")
    changed = sorted(skill_paths if files is None else {p for p in skill_paths for f in files if inside(f, p)})
    note = "A changed skill that was taken comes in again with `source take`, as a pending update."
    if files is None:
        note = f"The previous commit {old} is not in the clone, so every skill is listed as changed. " + note
    return {"source": a.name, "previous": old, "commit": new,
            "changed": [{"path": p, "taken": p in taken} for p in changed], "note": note}

# ---------- what the author changed ----------

def last_original(home, skill):
    """The untouched original the history last recorded for a skill of the manual: the newest inbox item taken
    from a source that went into it; for a skill that never had one, the inbox item of the newest entry that put
    it live, else the version that entry took out of the skills folder."""
    import history as h
    entries = [(e, r) for e, r in reversed(h.complete_entries(home)) if r.get("added") == skill]
    for entry, record in entries:
        for name in record.get("inbox", []):
            item = entry / "before" / "inbox" / name
            if item.is_dir() and (o.read_origin(o.origin_path(item.parent, name)) or {}).get("origin") == "source":
                return name, item
    for entry, record in entries:
        for name, where in [(n, "inbox") for n in record.get("inbox", [])] + [(n, "skills") for n in record.get("removed", [])]:
            if (entry / "before" / where / name).is_dir():
                return name, entry / "before" / where / name
    sys.exit(f"The history holds no original of {skill}.")

def original_of(home, skill, n=None):
    """(inbox name, folder) of the untouched original one origin of the skill came from, as the history kept it:
    the origin named by `n`, else the skill's only origin taken through the inbox. A skill that was only ever in
    the project falls back to the version an entry took out of the skills folder."""
    import origins as og
    found = og.of_skill(home, skill)
    taken = [x for x in found if x.get("item") and x.get("entry")]
    if n is not None:
        pick = next((x for x in found if x["n"] == n), None)
        if pick is None or pick not in taken:
            sys.exit(f"{skill} has no origin {n} with an original in the history; `origins --skill {skill}` lists them.")
    elif len(taken) > 1:
        sys.exit(f"{skill} has {len(taken)} origins with an original each: pass --origin N (`origins --skill {skill}`).")
    elif not taken:
        return last_original(home, skill)
    else:
        pick = taken[0]
    return pick["item"], home / "history" / pick["entry"] / "before" / "inbox" / pick["item"]

def tree_bytes(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}

def as_text(data):
    try:
        return None if b"\0" in data else data.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        return None

def cmd_original_diff(a):
    if bool(a.skill) == bool(a.returned):
        sys.exit("Name the skill in the manual with --skill, or a skill that came back with --returned.")
    if a.returned:
        import returned
        return returned.cmd_returned_diff(a)
    home = Path(a.home).expanduser()
    name, old = original_of(home, a.skill, a.origin)
    new = home / "inbox" / (a.original or name)
    if not new.is_dir():
        sys.exit(f"No new original of {a.skill} in the inbox ({new}). Take it from its source first.")
    print_tree_diff(old, new)

def print_tree_diff(old, new, unstamp=False):
    sys.stdout.write(tree_diff(old, new, unstamp))

def tree_diff(old, new, unstamp=False):
    """A unified diff of two skill folders, file by file; with `unstamp`, blind to the usage-logging line in
    SKILL.md, as a skill's digest is."""
    before, after = tree_bytes(old), tree_bytes(new)
    if unstamp:
        before, after = ({k: o.unstamped(v) if k == "SKILL.md" else v for k, v in side.items()}
                         for side in (before, after))
    out = []
    for rel in sorted(set(before) | set(after)):
        x, y = before.get(rel, b""), after.get(rel, b"")
        if x == y:
            continue
        tx, ty = as_text(x), as_text(y)
        if tx is None or ty is None:
            out.append(f"Binary files before/{rel} and after/{rel} differ\n")
        else:
            out += difflib.unified_diff(tx, ty, f"before/{rel}", f"after/{rel}")
    return "".join(out) or "The two versions are the same.\n"

def add_sources_parser(sub):
    p = sub.add_parser("source", help="repositories of skills kept in MIJIDIR/local/sources")
    s = p.add_subparsers(dest="source_cmd", required=True)
    add = s.add_parser("add")
    add.add_argument("--home", required=True)
    add.add_argument("--url", required=True, help="an https:// or ssh:// git address, git@host:path, or a folder")
    add.add_argument("--name")
    add.set_defaults(fn=lambda a: print_json(cmd_add(a)))
    ls = s.add_parser("list")
    ls.add_argument("--home", required=True)
    ls.set_defaults(fn=lambda a: print_json(cmd_list(a)))
    for cmd, fn in (("remove", cmd_remove), ("skills", cmd_skills), ("pull", cmd_pull), ("restore", cmd_restore)):
        c = s.add_parser(cmd)
        c.add_argument("--home", required=True)
        c.add_argument("name")
        c.set_defaults(fn=lambda a, fn=fn: print_json(fn(a)))
    t = s.add_parser("take", help="copy one skill out to the inbox as an original")
    t.add_argument("--home", required=True)
    t.add_argument("name")
    t.add_argument("--skill", required=True, help="the skill folder's path inside the source")
    t.add_argument("--as", dest="as_name", help="its name in the inbox (default: its folder name)")
    t.set_defaults(fn=lambda a: print_json(cmd_take(a)))
    d = sub.add_parser("original-diff", help="what the author changed between two originals of a skill")
    d.add_argument("--home", required=True)
    d.add_argument("--skill", help="the skill in the manual")
    d.add_argument("--returned", help="a skill that came back: diffed against the version a unit took out")
    d.add_argument("--live", help="with --returned: LIVE, where it is")
    d.add_argument("--original", help="the new original's inbox name, if not the one recorded")
    d.add_argument("--origin", type=int, help="which origin of a merged skill (`origins --skill`)")
    d.set_defaults(fn=cmd_original_diff)

def print_json(data):
    json.dump(data, sys.stdout, indent=1)
    print()
