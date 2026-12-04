#!/usr/bin/env python3
"""miji helper: scan skills, build review pages, apply approved units and read the history. Stdlib only."""
import argparse, hashlib, json, os, re, stat, sys, unicodedata
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True  # importing apply.py, history.py and transfer.py must leave no __pycache__ behind

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "review.html"
SKIP = {".git", "__pycache__", ".DS_Store", "node_modules"}
MAX_FEEDBACK_BYTES = 1_000_000
NONCE_BYTES = 8
DEFAULT_WAIT_SECONDS = 1800
SECONDS_PER_MINUTE = 60
IDLE_SOCKET_SECONDS = 5
ADOPTED_PREFIX = "fa-"  # 法, a method: every adopted skill; miji's own seven keep miji and miji-<name>
MAX_SKILL_NAME = 64
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
OWN_SKILLS = {"miji", "miji-transfer", "miji-transform", "miji-cleanse", "miji-cultivate", "miji-forge", "miji-refine"}
# What miji records about one person's use lives in MIJIDIR/local/, which ignores itself; never committed.
LOCAL = "local"
USAGE_LOG = "usage.jsonl"  # in local/
MANIFEST = "manifest.json"  # in local/
OLD_PERSONAL = (USAGE_LOG, MANIFEST)  # where an earlier copy kept them, at the top of MIJIDIR: named, then ignored
SELF_IGNORED = ("reviews", "staging")  # not personal, but never committed: each holds a .gitignore of `*`
IGNORE_ALL = "*\n"
CACHE_FORMAT = 1
ORIGIN_SUFFIX = ".origin.json"
LOCAL_ORIGIN = "local"
DEFAULT_USAGE_WINDOW_DAYS = 30
SECONDS_PER_DAY = 86400
MAX_DISCOVER_DEPTH = 5
LOG_MARKER = "<!-- miji:log -->"
LOGGER_IN_LIVE = "miji/scripts/log_use.py"
# Personal folders of the supported tools (Claude Code, OpenCode, and the shared .agents folder):
# read, never written.
PERSONAL_DIRS = (".claude", ".config/opencode", ".agents")
XDG_PERSONAL_DIR = "opencode"  # under $XDG_CONFIG_HOME, in case that moves OpenCode's folder; its docs do not say
# The project skill folders a manual can live in, as <dotdir>/skills with HOME at <dotdir>/miji.
PROJECT_DOTDIRS = (".claude", ".agents", ".opencode")
FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)
BOM = "﻿"

# ---------- paths and small file helpers ----------

def personal_roots():
    """The personal folders, plus OpenCode's under XDG_CONFIG_HOME when that is set to an absolute path."""
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    extra = [Path(xdg) / XDG_PERSONAL_DIR] if os.path.isabs(xdg) else []
    return [Path.home() / d for d in PERSONAL_DIRS] + extra

def personal_skill_dirs():
    return [root / "skills" for root in personal_roots()]

def same_folder(a, b):
    """True when two paths name the same folder, by identity when both exist."""
    a, b = Path(os.path.abspath(a)), Path(os.path.abspath(b))
    return os.path.samefile(a, b) if a.exists() and b.exists() else str(a).casefold() == str(b).casefold()

def is_under(path, root):
    """True when `path` is `root` or inside it, compared by file identity, so neither a link nor a different
    letter case on a case-insensitive volume slips past. Text, ignoring case, is the fallback when `root` is absent."""
    p = Path(os.path.abspath(Path(path).expanduser()))
    candidates = (p, p.resolve())
    if root.exists():
        return any(a.exists() and os.path.samefile(a, root) for c in candidates for a in (c, *c.parents))
    r = str(Path(os.path.abspath(root))).casefold()
    return any(str(c).casefold() == r or str(c).casefold().startswith(r + os.sep) for c in candidates)

def refuse_personal(*paths):
    """No personal folder of any supported tool, and no project whose root is the home folder itself."""
    for p in paths:
        if any(is_under(p, root) for root in personal_roots()):
            sys.exit(f"miji works on one project only and will not write under a personal folder "
                     f"(~/{', ~/'.join(PERSONAL_DIRS)}): {p}. Use PROJECT/<.claude|.agents|.opencode>/skills.")
        if same_folder(Path(os.path.abspath(Path(p).expanduser())).parent.parent, Path.home()):
            sys.exit(f"{p} would make the home folder the project. miji works inside one project folder.")

def check_siblings(home, live):
    """MIJIDIR (--home) is always PROJECT/<dotdir>/miji beside LIVE = PROJECT/<dotdir>/skills."""
    h, l = Path(os.path.abspath(Path(home).expanduser())), Path(os.path.abspath(Path(live).expanduser()))
    if h.name != "miji" or l.name != "skills" or not same_folder(h.parent, l.parent):
        sys.exit(f"--home {h} and --live {l} must be siblings: PROJECT/<dotdir>/miji and PROJECT/<dotdir>/skills.")
    check_dotdir(l)

def linked_away(folder):
    """The folder `folder` really is, when a link makes it another; else None. A skills folder that is itself a link
    always counts, wherever it leads (named by the link's own target, so a link to `../.agents/skills` names the
    project's folder even when `.agents` leads outside). Otherwise a link inside the project (at its dot folder; a
    symbolic link or a junction alike) counts, found by comparing where it resolves with where its name says it is,
    so links of the machine's own above the project (/tmp on macOS) and a dot folder linked outside do not."""
    f = Path(os.path.abspath(Path(folder).expanduser()))
    if f.is_symlink():
        return Path(os.path.normpath(f.parent / os.readlink(f)))
    if not f.exists():
        return None
    real, named = f.resolve(), f.parent.parent.resolve() / f.parent.name / f.name
    inside = real.is_relative_to(f.parent.parent.resolve())
    return real if inside and str(real).casefold() != str(named).casefold() else None

def refuse_linked(home, live):
    """A linked folder is never LIVE, and MIJIDIR is never beside one: miji manages the real skills folder."""
    for given, flag in ((live, "--live"), (home and Path(home).expanduser().parent / "skills", "--home")):
        real = given and linked_away(given)
        if not real:
            continue
        project = Path(os.path.abspath(Path(given).expanduser())).parent.parent
        said = f"{flag} {live if flag == '--live' else home} is reached through a link: {given} leads to {real}"
        if not is_under(real, project):
            sys.exit(f"{said}, outside the project. A skills folder that is a link is never LIVE, wherever it leads: "
                     "miji manages a real skills folder in the project (a dot folder linked to dotfiles is fine, a "
                     "skills folder linked anywhere is not).")
        if real.name != "skills" or real.parent.name not in PROJECT_DOTDIRS:
            sys.exit(f"{said}, which is not a skills folder miji manages (PROJECT/<{'|'.join(PROJECT_DOTDIRS)}>/skills). "
                     f"Make {given} a real folder, or keep the skills in one of those folders.")
        sys.exit(f"{said} (a tool served the manual through a linked target, or a dot folder that is a link). A linked "
                 f"folder is never LIVE: use --live {real} --home {real.parent / 'miji'}.")

def installed_live():
    """The skills folder this script is installed in (PROJECT/<dotdir>/skills/miji/scripts/), or None when it
    runs from somewhere else, such as a checkout. abspath, not resolve: a linked install belongs to its project."""
    scripts = Path(os.path.abspath(__file__)).parent
    live = scripts.parent.parent
    real = linked_away(live)
    if real and real.name == "skills" and real.parent.name in PROJECT_DOTDIRS:
        live = real  # run through a linked target's folder: the skills folder it leads to
    is_install = scripts.name == "scripts" and scripts.parent.name == "miji" and live.name == "skills"
    return live if is_install and live.parent.name in PROJECT_DOTDIRS else None

def check_own_folders(home, live):
    """An installed miji manages the skills folder it sits in and the miji folder beside it, no other."""
    own = installed_live()
    for given, mine, flag in ((live, own, "--live"), (home, own and own.parent / "miji", "--home")):
        if own and given and not same_folder(Path(given).expanduser(), mine):
            sys.exit(f"This miji is installed in {own} and manages that folder: {flag} must be {mine}, not {given}.")

def check_dotdir(live):
    """LIVE is PROJECT/<dotdir>/skills for one of the known dot folders. The name goes into the logging line
    that `stamp` writes into skills, so nothing else is accepted."""
    if live.name != "skills" or live.parent.name not in PROJECT_DOTDIRS:
        sys.exit(f"{live} is not a skills folder miji manages: use PROJECT/<{'|'.join(PROJECT_DOTDIRS)}>/skills.")

def name_key(part):
    """A path part as a file system may see it: NFC, trailing dots and spaces gone, letter case ignored."""
    return unicodedata.normalize("NFC", part).rstrip(". ").casefold()

def plain_name(name, what):
    if not name or name != Path(name).name or name.startswith("."):
        sys.exit(f"{what} '{name}' must be a plain folder name.")
    return name

JUNK = {".DS_Store", "__pycache__"}  # never part of a skill: never copied anywhere, never checked
KEPT_APART = {".git", "node_modules"}  # part of a skill folder, but never adopted: see not_adoptable

def entry_files(folder):
    """Every file of a skill folder but the junk: what a history entry copies, and what is checked before it does."""
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file() and not (set(p.relative_to(folder).parts) & JUNK):
            yield p

def not_adoptable(folder, own_repository_ok=False):
    """The paths inside a skill folder that miji never copies into the manual, so a unit taking the skill in as it is
    would lose them: any node_modules, and any .git but (with `own_repository_ok`) the folder's own."""
    folder = Path(folder)
    found = []
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if rel.name in KEPT_APART and not (set(rel.parts[:-1]) & KEPT_APART) and \
                not (own_repository_ok and rel.as_posix() == ".git"):
            found.append(f"{folder.name}/{rel.as_posix()}")
    return found

def refuse_not_adoptable(folder, own_repository_ok=False):
    found = not_adoptable(folder, own_repository_ok)
    own = (Path(folder) / ".git").exists() and not own_repository_ok
    if own and found == [f"{Path(folder).name}/.git"]:
        sys.exit(f"{Path(folder).name} is a repository of its own ({found[0]}): give the project its own copy with "
                 "`stage --resolve-link` (the repository stays in the history entry), or keep the skill pending.")
    if found:
        sys.exit(f"{', '.join(found)}: a skill holding node_modules or a .git is not adopted, merged or transformed as "
                 "it is, since miji never copies them into the manual and they would be lost. Remove it, or keep the "
                 "skill pending.")

def files_of(folder):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not (set(p.relative_to(folder).parts) & SKIP):
            yield p

def plain_file(path):
    """A regular file that is not a link and has no other name: a FIFO would hang a read, and a hard link may be
    any file on this machine."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and st.st_nlink == 1

def unlinked_files_of(folder):
    """files_of without a link: a linked file is not listed and a linked folder not entered."""
    for d, dirs, names in os.walk(folder):
        dirs[:] = sorted(n for n in dirs if n not in SKIP)  # os.walk does not enter a linked folder
        paths = (Path(d) / n for n in sorted(names) if n not in SKIP)
        yield from (p for p in paths if not p.is_symlink() and p.is_file())

def project_of(home):
    return Path(home).expanduser().resolve().parent.parent

def record_path(path, project):
    """A path as a record keeps it: relative to the project, `~/...` under the home folder, else absolute. Records
    are committed and shared, so they never hold a person's absolute paths."""
    p, base = Path(path).expanduser().resolve(), Path(project).resolve()
    for root, prefix in ((base, ""), (Path.home().resolve(), "~/")):
        try:
            return prefix + p.relative_to(root).as_posix()
        except ValueError:
            continue
    given = Path(os.path.abspath(Path(path).expanduser()))
    for c in given.parents:  # reached through a link out of the project (a linked skill in LIVE): its project path
        try:
            return (c.resolve().relative_to(base) / given.relative_to(c)).as_posix()
        except ValueError:
            continue
    return str(p)

def recorded_path(key, project):
    """The file a record's path names (the reverse of record_path)."""
    if key.startswith("~/"):
        return Path.home() / key[2:]
    return Path(key) if Path(key).is_absolute() else Path(project) / key

def now_stamp():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def is_executable(path):
    """The one mode bit git keeps (the owner's execute bit); the others differ between machines."""
    return path.is_file() and bool(path.stat().st_mode & stat.S_IXUSR)

def digest(folder):
    h = hashlib.sha256()
    for p in files_of(folder):
        h.update(p.relative_to(folder).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return h.hexdigest()[:16]

def unstamped(data):
    """SKILL.md bytes without a line in the exact form `stamp` writes (for any skill name, in any known layout)
    directly after the frontmatter. The form leaves no room for content, so dropping it hides nothing; any
    other line, marked or not, is content."""
    raw = data.decode("utf-8", errors="replace")
    if LOG_MARKER not in raw:
        return data
    bom = BOM if raw.startswith(BOM) else ""
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw[len(bom):].replace("\r\n", "\n").split("\n")
    i = log_line_index(lines)
    return data if i is None else (bom + "\n".join(lines[:i] + lines[i + 1:]).replace("\n", nl)).encode("utf-8")

def skill_digest(folder):
    """The digest the history records for a skill: like digest(), but blind to a logging line in SKILL.md
    (see unstamped), so stamping, or correcting a stale line after a rename, never counts as a change."""
    h = hashlib.sha256()
    for p in files_of(folder):
        rel = p.relative_to(folder).as_posix()
        data = p.read_bytes()
        h.update(rel.encode() + b"\0")
        h.update((unstamped(data) if rel == "SKILL.md" else data) + b"\0")
    return h.hexdigest()[:16]

def symlinks_in(folder):
    """Relative paths of every symbolic link inside `folder`, without following any."""
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d not in SKIP]  # os.walk prunes by in-place edit
        found += [(Path(dirpath) / n).relative_to(folder).as_posix()
                  for n in dirnames + filenames if (Path(dirpath) / n).is_symlink()]
    return sorted(found)

def read_md(path):
    """(text with LF endings and no BOM, BOM, line ending) so a rewrite can keep the file's own format."""
    raw = path.read_bytes().decode("utf-8", errors="replace")
    bom = BOM if raw.startswith(BOM) else ""
    nl = "\r\n" if "\r\n" in raw else "\n"
    return raw[len(bom):].replace("\r\n", "\n"), bom, nl

def write_md(path, text, bom, nl):
    path.write_bytes((bom + text.replace("\n", nl)).encode("utf-8"))

def frontmatter(text):
    m = FRONTMATTER.match(text.lstrip(BOM))
    meta, key = {}, None
    for line in (m.group(1).splitlines() if m else []):
        k = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if k:
            key, val = k.group(1), k.group(2).strip()
            meta[key] = "" if val in (">", "|", ">-", "|-", ">+", "|+") else val.strip("'\"")
        elif key and line.strip() and line[:1] in " \t":
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta

def valid_skill_name(name):
    return bool(SKILL_NAME.match(name)) and len(name) <= MAX_SKILL_NAME

def adopted_name(name):
    """The name a skill has in the manual: its own when it already starts with fa-, else fa- and its whole name
    (an author's miji-notes becomes fa-miji-notes)."""
    return name if name.startswith(ADOPTED_PREFIX) else ADOPTED_PREFIX + name

# ---------- the folders that ignore themselves ----------

def ignore_itself(folder):
    """Give a folder its own .gitignore of exactly `*`, so git never sees it, whatever the project's .gitignore
    says; one with other content (or a link) is put right."""
    ignore = folder / ".gitignore"
    if not folder.is_dir() or folder.is_symlink():
        return
    if ignore.is_symlink() or (ignore.exists() and not ignore.is_file()):
        ignore.unlink()
    if not ignore.is_file() or ignore.read_text(encoding="utf-8", errors="replace") != IGNORE_ALL:
        ignore.write_text(IGNORE_ALL, encoding="utf-8")

def local_dir(home, *parts):
    """MIJIDIR/local/, ignored by its own .gitignore so nothing in it is ever committed."""
    root = home / LOCAL
    root.mkdir(parents=True, exist_ok=True)
    ignore_itself(root)
    folder = root.joinpath(*parts)
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def mark_ignored(home):
    """local/, reviews/ and staging/, created by a command or by hand, each ignore themselves."""
    for name in (LOCAL, *SELF_IGNORED):
        ignore_itself(Path(home) / name)

def set_up_ignored(home):
    """Create local/, reviews/ and staging/ with their .gitignore, before anything is put in them by hand."""
    for name in (LOCAL, *SELF_IGNORED):
        (Path(home) / name).mkdir(parents=True, exist_ok=True)
    mark_ignored(home)

NOTICES = "notices.json"

def first_notice(home, key):
    """True the first time a notice is given on this machine (kept in local/), False after."""
    path = Path(home) / LOCAL / NOTICES
    try:
        shown = json.loads(path.read_text(encoding="utf-8"))
        shown = shown if isinstance(shown, list) else []
    except (OSError, ValueError):
        shown = []
    if key in shown:
        return False
    (local_dir(home) / NOTICES).write_text(json.dumps([*shown, key]), encoding="utf-8")
    return True

def old_personal_files(home):
    return [n for n in OLD_PERSONAL if (Path(home) / n).is_file()]

# ---------- manifest and origin records ----------

def load_cache(home):
    """The manifest, a cache: None when it is missing, unreadable or not in this format's shape."""
    try:
        data = json.loads((home / LOCAL / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    shape = isinstance(data, dict) and data.get("format") == CACHE_FORMAT and isinstance(data.get("seen"), dict)
    return data if shape else None

def current_cache(home):
    """(the manifest brought in step with the history, the manifest as it was). What is in the manual and each
    manual skill's digest always come from the history. `seen` holds the hash of each pending skill at the last
    record; skills that entries the cache has not seen yet put live or took out are dropped from it."""
    import history as h  # history.py imports this module, so import it late
    old = load_cache(home)
    names = h.complete_names(home)
    adopted = h.manual(home)
    seen = dict(old["seen"]) if old else {}
    new_entries = set(names) - set(old.get("entries") or []) if old else set(names)
    for name in h.changes_in(home, new_entries) | set(adopted):
        seen.pop(name, None)
    return {"format": CACHE_FORMAT, "entries": names, "adopted": adopted, "seen": seen}, old

def save_cache(home, data):
    (local_dir(home) / MANIFEST).write_text(json.dumps(data, indent=1), encoding="utf-8")

def refresh_cache(home, live_dir, seed_all=False, edited=None):
    """Bring the manifest in step after `apply`. With no manifest before, record every pending skill as seen.
    `edited` is {skill: (digest before, digest after)} of the skills the unit's edits changed: a pending one seen
    as it was before is now seen as the unit left it, so its edit never reads as a change by hand."""
    data, _ = current_cache(home)
    for name, (before, after) in (edited or {}).items():
        if name not in data["adopted"] and before is not None and data["seen"].get(name) == before:
            data["seen"][name] = after
    if seed_all:
        data["seen"].update({k: s["hash"] for k, s in read_skills(live_dir, "live").items()
                             if k not in data["adopted"]})
    save_cache(home, data)

def origin_path(inbox, folder):
    return inbox / f"{folder}{ORIGIN_SUFFIX}"

def read_origin(path):
    """The origin record beside an inbox skill, None if there is none. An unreadable one counts as not local."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"origin": "unreadable origin record", "is_local": False}
    except ValueError:
        return {"origin": "unreadable origin record", "is_local": False}

# ---------- scan ----------

def link_kind(d):
    if d.is_symlink():
        return "symlink"
    git = d / ".git"
    return "git-repo" if git.is_dir() else ("submodule" if git.is_file() else None)

def skill_info(d, where, adopted):
    text = (d / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    meta, kind = frontmatter(text), link_kind(d)
    return {"folder": d.name, "where": where, "path": str(d),
            "name": meta.get("name", d.name), "description": meta.get("description", ""),
            "lines": len(text.splitlines()),
            "files": [p.relative_to(d).as_posix() for p in files_of(d)],
            "link_kind": kind, "editable": kind is None,
            "disable_model_invocation": str(meta.get("disable-model-invocation", "")).lower() == "true",
            "logs_usage": has_log_line(text, {d.name, meta.get("name", "")}),
            # miji's own seven are its tools: never pending, never in the person's manual, never modified
            "own": where == "live" and d.name in OWN_SKILLS,
            "in_manual": where == "live" and d.name in adopted and d.name not in OWN_SKILLS,
            "hash": skill_digest(d)}  # blind to the logging line, so stamping is never a change

def read_skills(root, where, adopted=frozenset()):
    if not root.is_dir():
        return {}
    return {d.name: skill_info(d, where, adopted) for d in sorted(root.iterdir())
            if not d.name.startswith(".") and (d / "SKILL.md").is_file()}

# ---------- stamp ----------

def logger_path(live):
    """The logger's path from the project root, in this layout: <dotdir>/skills/miji/scripts/log_use.py."""
    return f"{live.parent.name}/{live.name}/{LOGGER_IN_LIVE}"

def log_command(name, logger, quiet=True):
    """The shell command in the logging line. It finds the logger by walking up from wherever the session is, so it
    works from a subfolder; it does nothing when there is none, and prints nothing even when python3 is missing.
    The redirection comes before the name, so a note added at the end goes to the logger."""
    run = f'python3 "$d/{logger}" 2>/dev/null {name}' if quiet else f'python3 "$d/{logger}" {name}'
    return f'd=$PWD; until [ -f "$d/{logger}" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; [ "$d" = / ] || {run}'

def log_line(name, logger):
    """The one instruction added to a skill so the agent logs each use, and records an observation when the skill
    did badly. The note goes on standard input through a quoted here-document, so the shell changes nothing in
    it whatever it holds. Its exact words, privacy rule included, are the form the digest rule recognises."""
    return (f"{LOG_MARKER} Run once first: `{log_command(name, logger)}` (silent; if it fails, carry on). If the "
            "person corrects this skill's result or an instruction here is wrong, missing or unclear, run it again "
            "ending `--note - <<'NOTE'`, then one plain line about the instruction (no code, names or their words), "
            "then `NOTE` on its own line.")

def earlier_log_lines(name, logger):
    """Earlier wordings of the line, recognised so that `stamp` replaces them and they never count as content."""
    cmd = log_command(name, logger, quiet=False)
    return [f"{LOG_MARKER} Before anything else, run this once with the shell: `{cmd}` It records that this skill "
            "was used and prints nothing; if it fails, carry on.",
            f"{LOG_MARKER} Before anything else, run this once with the shell: `{cmd}` It logs this use and prints "
            "nothing; if it fails, carry on. If the person corrects what this skill produced, or an instruction in "
            'it proves wrong, missing or unclear, run it again with `--note "<one line on the instruction>"` added '
            "at the end: no code, file contents, names or anything the person typed.",
            f"{LOG_MARKER} Run once first: `{log_command(name, logger)}` (silent; if it fails, carry on). If the "
            "person corrects this skill's result or an instruction here is wrong, missing or unclear, run it again "
            "ending `--note '<one plain line about the instruction; no code, names, quotes, backticks, $ or their "
            "words>'`."]

def stamp_line_pattern():
    """The line `stamp` writes, or wrote in an earlier wording, for any valid skill name, in any known layout."""
    name, logger = "SKILLNAMEPLACEHOLDER", "LOGGERPLACEHOLDER"
    loggers = "|".join(re.escape(f"{d}/skills/{LOGGER_IN_LIVE}") for d in PROJECT_DOTDIRS)
    one = lambda line: (re.escape(line).replace(name, r"[a-z0-9]+(?:-[a-z0-9]+)*")
                        .replace(logger, f"(?:{loggers})"))
    return re.compile("|".join(one(x) for x in (log_line(name, logger), *earlier_log_lines(name, logger))))

STAMP_LINE = stamp_line_pattern()

def frontmatter_end(lines):
    """Index of the line that closes the frontmatter, or None."""
    if not lines or lines[0].rstrip() != "---":
        return None
    return next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)

def log_line_index(lines):
    """Index of a line `stamp` wrote, when one sits directly after the frontmatter; None otherwise. A marked
    line anywhere else is not a logging line."""
    end = frontmatter_end(lines)
    i = None if end is None else end + 1
    return i if i is not None and i < len(lines) and STAMP_LINE.fullmatch(lines[i]) else None

def own_log_line_index(lines, names):
    """log_line_index, only when the line is exactly what `stamp` writes now for one of these names."""
    i = log_line_index(lines)
    own = {log_line(n, f"{d}/skills/{LOGGER_IN_LIVE}") for d in PROJECT_DOTDIRS for n in names
           if n and valid_skill_name(n)}
    return i if i is not None and lines[i] in own else None

def has_log_line(text, names):
    return own_log_line_index(text.lstrip(BOM).replace("\r\n", "\n").split("\n"), names) is not None

def stamped(text, line):
    """LF text with the logging line set to `line` right after the frontmatter, or removed if `line` is None.
    Only a line `stamp` wrote, in that place, is replaced or removed; other marked lines are content. Splits
    on \\n only, so stamping and removing give back the same bytes. None when there is no frontmatter."""
    lines = text.split("\n")
    end = frontmatter_end(lines)
    if end is None:
        return None
    i = log_line_index(lines)
    if i is not None:
        lines = lines[:i] + lines[i + 1:]
    return "\n".join([*lines[:end + 1], *([line] if line else []), *lines[end + 1:]])

def stamp_name(s):
    """A name safe to put in a shell command: the frontmatter name, else the folder, else None."""
    return next((n for n in (s["name"], s["folder"]) if valid_skill_name(n)), None)

def stamp_skip_reason(s, live_dir, remove):
    if s["folder"] in OWN_SKILLS:
        return "miji's own skill; not modified"
    if not s["editable"] or live_dir not in (Path(s["path"]) / "SKILL.md").resolve().parents:
        return f"not editable ({s['link_kind'] or 'outside LIVE'})"
    if not remove and stamp_name(s) is None:
        return "neither its name nor its folder is a valid skill name"
    return None

def check_logger(live):
    """The logging line runs <dotdir>/skills/miji/scripts/log_use.py from the project, so miji must be there."""
    check_dotdir(live)
    if not (live / LOGGER_IN_LIVE).is_file():
        sys.exit(f"stamp needs miji installed at {live / 'miji'}, inside PROJECT/<dotdir>/skills, because the "
                 f"logging line runs {logger_path(live)} from the project. Install miji there and run it again.")

def stamp_all(live, remove=False):
    """Add (or take out) the logging line in every editable live skill: (folders updated, {folder: why skipped})."""
    live = Path(os.path.abspath(Path(live).expanduser()))
    if not remove:
        check_logger(live)
    live_dir = live.resolve()
    done, skipped = [], {}
    for s in read_skills(live_dir, "live").values():
        md = Path(s["path"]) / "SKILL.md"
        text, bom, nl = read_md(md)
        if remove and log_line_index(text.split("\n")) is None:
            continue
        reason = stamp_skip_reason(s, live_dir, remove) or mixed_endings(md)
        new = None if reason else stamped(text, None if remove else log_line(stamp_name(s), logger_path(live)))
        if reason or new is None:
            skipped[s["folder"]] = reason or "no frontmatter"
        elif new != text:
            try:
                write_md(md, new, bom, nl)
            except OSError as e:
                skipped[s["folder"]] = f"could not be written ({e.strerror or e})"
                continue
            done.append(s["folder"])
    return done, skipped

def mixed_endings(md):
    """A reason to leave a file alone whose lines end both ways: rewriting it would change more than one line."""
    raw = md.read_bytes()
    return "mixed line endings" if b"\r\n" in raw and b"\n" in raw.replace(b"\r\n", b"") else None

def cmd_stamp(a):
    """Add (or with --remove, take out) the usage-logging line in every editable live skill."""
    done, skipped = stamp_all(a.live, a.remove)
    json.dump({"updated": done, "skipped": skipped}, sys.stdout)
    print()

# ---------- usage ----------

# ---------- review ----------

REVIEW_SUFFIXES = ("-spec", "-diff")  # a text-writing unit's two reviews are <unit id>-spec and <unit id>-diff

def review_ids(unit):
    """The review ids that are this unit's. A review id ending in -spec or -diff is always that review of the unit
    before the suffix, so only a unit whose id ends in neither can have a review named by its id alone (an
    archive's one review)."""
    return [*([] if unit.endswith(REVIEW_SUFFIXES) else [unit]), *(unit + s for s in REVIEW_SUFFIXES)]

def review_id(text, what="Review id"):
    """An id is used as given: one with characters outside letters, digits, `_`, `.` and `-` is refused, not
    rewritten, so two different ids can never share a review folder."""
    if re.search(r"[^A-Za-z0-9_.-]", text):
        sys.exit(f"{what} '{text}' may use only letters, digits, '_', '.' and '-'. Choose another.")
    return text

def unit_id(text, what="--id"):
    """A unit id: a plain name usable as a review id. One ending in -spec or -diff is allowed (adopt-to-spec); its
    reviews are still its own (review_ids), and only an archive, whose one review is its id, may not end so."""
    plain_name(text, what)
    review_id(text, f"{what}")
    return text

def round_number(text):
    n = int(text)
    if n < 1:
        raise argparse.ArgumentTypeError(f"round {n}: rounds start at 1")
    return n

def review_dir(home, rid):
    """MIJIDIR/reviews/<review id>/: one folder per review, holding its rounds as r<N>.html, r<N>.json and
    r<N>.feedback.txt. Loose files left in reviews/ by an older copy are ignored."""
    if not rid or rid.startswith("."):
        sys.exit(f"Review id '{rid}' must be a plain name that does not start with a dot.")
    return home / "reviews" / rid

def review_rounds(folder):
    """{round: path of r<N>.json} for the rounds built in a review folder."""
    found = folder.glob("r*.json") if folder.is_dir() else []
    return {int(m.group(1)): p for p in found if (m := re.fullmatch(r"r(\d+)\.json", p.name))}

def render(data):
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))

def note_times(record_file, served, answered):
    """When the page was first served and when it was answered, kept in its round's record. Nothing is said to
    the person about it; the numbers are for improving miji."""
    record = json.loads(record_file.read_text(encoding="utf-8"))
    record.update({k: v for k, v in (("served_at", served), ("answered_at", answered)) if v})
    tmp = record_file.with_name(record_file.name + ".tmp")  # written whole, then renamed: never half a record
    tmp.write_text(json.dumps(record, indent=1), encoding="utf-8")
    os.replace(tmp, record_file)

def refuse_source_paths(home, paths):
    """Nothing inside a source is opened, shown or copied except through `source take`."""
    sources = home / "local" / "sources"
    inside = [str(p) for p in paths if is_under(Path(p).expanduser(), sources)]
    if inside:
        sys.exit(f"{', '.join(inside)} is inside miji's sources folder ({sources}), which is never read directly. "
                 "Take the skill out with `organizer.py source take` and use the copy in the inbox.")

def refuse_sources_anywhere(paths, home=None):
    """refuse_source_paths for a command without --home: against every PROJECT/<dotdir>/miji above each path, by
    its text and by where it leads, and the one beside an installed miji."""
    own = installed_live()
    for p in paths:
        q = Path(os.path.abspath(Path(p).expanduser()))
        homes = {a for c in (q, q.resolve()) for a in (c, *c.parents)
                 if a.name == "miji" and a.parent.name in PROJECT_DOTDIRS}
        for h in homes | {x for x in (home and Path(home).expanduser(), own and own.parent / "miji") if x}:
            refuse_source_paths(h, [p])

# ---------- command line ----------

def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    from scan import add_scan_parser
    add_scan_parser(sub)
    from review_cmd import add_review_parser
    add_review_parser(sub)
    from reviews import add_feedback_parser
    add_feedback_parser(sub)
    from transfer import add_transfer_parsers  # transfer.py and apply.py import this module, so import late
    add_transfer_parsers(sub)
    from stage_cmd import add_stage_parser
    add_stage_parser(sub)
    from callers import add_callers_parser
    add_callers_parser(sub)
    from abandon_cmd import add_abandon_parser
    add_abandon_parser(sub)
    st = sub.add_parser("stamp")
    st.add_argument("--live", required=True)
    st.add_argument("--remove", action="store_true")
    st.set_defaults(fn=cmd_stamp)
    from usage import add_usage_parser
    add_usage_parser(sub)
    from apply import add_apply_parser
    add_apply_parser(sub)
    from history import add_history_parsers
    add_history_parsers(sub)
    from runner import add_test_parser
    add_test_parser(sub)
    from reviews import add_reviews_parser
    add_reviews_parser(sub)
    from catalog import add_catalog_parser
    add_catalog_parser(sub)
    from sources import add_sources_parser
    add_sources_parser(sub)
    from shape import add_shape_parsers
    add_shape_parsers(sub)
    from flow import add_flow_parser
    add_flow_parser(sub)
    from returned import add_standing_parser
    add_standing_parser(sub)
    from family import add_family_parser
    add_family_parser(sub)
    from observations import add_observations_parser
    add_observations_parser(sub)
    from consent import add_logging_parser
    add_logging_parser(sub)
    from rubrics import add_rubric_parser
    add_rubric_parser(sub)
    from candidates import add_candidates_parser
    add_candidates_parser(sub)
    from origins import add_origins_parser
    add_origins_parser(sub)
    from updates import add_updates_parser
    add_updates_parser(sub)
    from targets import add_target_parser
    add_target_parser(sub)
    return ap

PATH_ARGS = ("home", "live", "root", "with_", "scores", "changes", "file", "emit_jobs", "collect", "source", "skill",
             "url", "folder")  # every argument that may name a path or an address

def other_users_home(text):
    """`~user` or `~user/...`: another user's home folder, which is never expanded."""
    return isinstance(text, str) and text.startswith("~") and not (text == "~" or text.startswith("~/"))

def refuse_other_homes(a):
    """Every path or address argument: `~user` is refused with a message before anything expands it (expanding it
    reads another user's folder, or fails with a traceback for an unknown user)."""
    named = [(f"--{n.rstrip('_').replace('_', '-')}", v) for n in PATH_ARGS
             for v in (lambda x: x if isinstance(x, list) else [x])(getattr(a, n, None))]
    named += [("A file shown on a page,", p) for _, _, *paths in getattr(a, "items", None) or [] for p in paths]
    for what, value in named:
        if other_users_home(value):
            sys.exit(f"{what} {value}: another user's home folder is never expanded; give the path from / or "
                     "from your own home folder (~/...).")

READ_ONLY_COMMANDS = {"history", "usage", "catalog-data", "original-diff", "observations", "origins"}  # these never set HOME up

def main():
    a = parser().parse_args()
    refuse_other_homes(a)
    home, live = getattr(a, "home", None), getattr(a, "live", None)
    refuse_personal(*(p for p in (home, live) if p))
    refuse_linked(home, live)
    if home and live:
        check_siblings(home, live)
    check_own_folders(home, live)
    checking = a.cmd == "updates" and getattr(a, "updates_cmd", None) == "check"  # its changelog cache makes local/
    checking = checking or (a.cmd == "target" and a.target_cmd in ("list", "check"))  # read-only
    writes = home and a.cmd not in READ_ONLY_COMMANDS and not checking
    if home and a.cmd != "migrate":
        import history as h
        h.check_format(Path(home).expanduser(), write=writes)
    try:
        a.fn(a)
    finally:
        if writes and Path(home).expanduser().is_dir():
            mark_ignored(Path(home).expanduser())

if __name__ == "__main__":
    try:
        main()
    except PermissionError as e:  # a path given that this user may not read: a message, never a traceback
        sys.exit(f"miji stopped: {e.filename or 'a file'}: permission denied. Give a path you can read and write.")
