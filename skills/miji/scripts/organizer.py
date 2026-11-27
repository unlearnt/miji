#!/usr/bin/env python3
"""miji helper: scan skills, build review pages, apply approved units and read the history. Stdlib only."""
import argparse, difflib, hashlib, json, os, re, secrets, shutil, sys, tempfile, time, unicodedata, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.dont_write_bytecode = True  # importing apply.py, history.py and transfer.py must leave no __pycache__ behind

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "review.html"
SKIP = {".git", "__pycache__", ".DS_Store", "node_modules"}
MAX_FEEDBACK_BYTES = 1_000_000
NONCE_BYTES = 8
DEFAULT_WAIT_SECONDS = 1800
SECONDS_PER_MINUTE = 60
IDLE_SOCKET_SECONDS = 5
TRANSFER_PREFIX = "miji-"
MAX_SKILL_NAME = 64
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
OWN_SKILLS = {"miji", "miji-transfer", "miji-cleanse", "miji-cultivate", "miji-forge"}
USAGE_LOG = "usage.jsonl"
MANIFEST = "manifest.json"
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
    """HOME is always PROJECT/<dotdir>/miji beside LIVE = PROJECT/<dotdir>/skills."""
    h, l = Path(os.path.abspath(Path(home).expanduser())), Path(os.path.abspath(Path(live).expanduser()))
    if h.name != "miji" or l.name != "skills" or not same_folder(h.parent, l.parent):
        sys.exit(f"--home {h} and --live {l} must be siblings: PROJECT/<dotdir>/miji and PROJECT/<dotdir>/skills.")
    check_dotdir(l)

def installed_live():
    """The skills folder this script is installed in (PROJECT/<dotdir>/skills/miji/scripts/), or None when it
    runs from somewhere else, such as a checkout. abspath, not resolve: a linked install belongs to its project."""
    scripts = Path(os.path.abspath(__file__)).parent
    live = scripts.parent.parent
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

def files_of(folder):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not (set(p.relative_to(folder).parts) & SKIP):
            yield p

def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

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

# ---------- manifest and origin records ----------

def load_cache(home):
    """The manifest, a cache: None when it is missing, unreadable or not in this format's shape."""
    try:
        data = json.loads((home / MANIFEST).read_text(encoding="utf-8"))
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
    home.mkdir(parents=True, exist_ok=True)
    (home / MANIFEST).write_text(json.dumps(data, indent=1), encoding="utf-8")

def refresh_cache(home, live_dir, seed_all=False):
    """Bring the manifest in step after `apply`. With no manifest before, record every pending skill as seen."""
    data, _ = current_cache(home)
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
            "logs_usage": has_log_line(text, {d.name, meta.get("name", "")}),
            "in_manual": where == "live" and (d.name in OWN_SKILLS or d.name in adopted),
            "hash": digest(d)}

def read_skills(root, where, adopted=frozenset()):
    if not root.is_dir():
        return {}
    return {d.name: skill_info(d, where, adopted) for d in sorted(root.iterdir())
            if not d.name.startswith(".") and (d / "SKILL.md").is_file()}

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
    """(folder, scope) for every skill folder other than LIVE that a supported tool may read: the project's
    other layouts and the personal folders. Facts only; which copy wins depends on the tool."""
    project, dotdir = live.parent.parent, live.parent.name
    places = [(project / d / "skills", "project") for d in PROJECT_DOTDIRS if d != dotdir]
    places += [(d, "personal") for d in personal_skill_dirs()]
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
    return [{"folder": k, "name": k, "hash": v, "where": "live", "status": "removed", "in_manual": m}
            for k, v, m in gone]

def cmd_scan(a):
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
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
    if a.record:
        cache["seen"] = {k: s["hash"] for k, s in live.items() if k not in cache["adopted"]}
    if a.record or cache != old:
        save_cache(home, cache)
    import history as h
    json.dump({"first_run": old is None and not cache["entries"], "recorded": bool(a.record),
               "history_problems": h.history_problems(home),
               "skills": list(live.values()) + removed + list(inbox.values()),
               "elsewhere_in_project": [t for scope, t in elsewhere if scope == "project"],
               "personal": [{**t, "root": str(Path(t["path"]).parent)} for scope, t in elsewhere
                            if scope == "personal"]}, sys.stdout, indent=1)
    print()

# ---------- stamp ----------

def logger_path(live):
    """The logger's path from the project root, in this layout: <dotdir>/skills/miji/scripts/log_use.py."""
    return f"{live.parent.name}/{live.name}/{LOGGER_IN_LIVE}"

def log_line(name, logger):
    """The one instruction added to a skill so the agent logs each use. It finds the logger by walking up from
    wherever the session is, so it works from a subfolder, and stays silent and exits 0 when there is none."""
    cmd = (f'd=$PWD; until [ -f "$d/{logger}" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; '
           f'[ "$d" = / ] || python3 "$d/{logger}" {name}')
    return (f"{LOG_MARKER} Before anything else, run this once with the shell: `{cmd}` "
            "It records that this skill was used and prints nothing; if it fails, carry on.")

def stamp_line_pattern():
    """The line `stamp` writes, for any valid skill name, in any known layout."""
    name, logger = "SKILLNAMEPLACEHOLDER", "LOGGERPLACEHOLDER"
    loggers = "|".join(re.escape(f"{d}/skills/{LOGGER_IN_LIVE}") for d in PROJECT_DOTDIRS)
    return re.compile(re.escape(log_line(name, logger)).replace(name, r"[a-z0-9]+(?:-[a-z0-9]+)*")
                      .replace(logger, f"(?:{loggers})"))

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
    """log_line_index, only when the line is exactly what `stamp` writes for one of these names."""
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

def cmd_stamp(a):
    """Add (or with --remove, take out) the usage-logging line in every editable live skill."""
    live = Path(os.path.abspath(Path(a.live).expanduser()))
    if not a.remove:
        check_logger(live)
    live_dir = live.resolve()
    done, skipped = [], {}
    for s in read_skills(live_dir, "live").values():
        md = Path(s["path"]) / "SKILL.md"
        text, bom, nl = read_md(md)
        if a.remove and log_line_index(text.split("\n")) is None:
            continue
        reason = stamp_skip_reason(s, live_dir, a.remove)
        new = None if reason else stamped(text, None if a.remove else log_line(stamp_name(s), logger_path(live)))
        if reason or new is None:
            skipped[s["folder"]] = reason or "no frontmatter"
        elif new != text:
            write_md(md, new, bom, nl)
            done.append(s["folder"])
    json.dump({"updated": done, "skipped": skipped}, sys.stdout)
    print()

# ---------- usage ----------

def parse_time(ts):
    at = datetime.fromisoformat(ts[:-1] + "+00:00" if ts.endswith("Z") else ts)  # Python before 3.11 rejects Z
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)

def usage_entries(home):
    """Parsed lines of the usage log; lines that are not valid entries are skipped, times without a zone are UTC."""
    log = home / USAGE_LOG
    out = []
    for line in (log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []):
        try:
            e = json.loads(line)
            out.append({"skill": str(e["skill"]), "at": parse_time(e["ts"])})
        except (ValueError, KeyError, TypeError):
            continue
    return out

def usage_verdict(row, log_days, window):
    if row["folder"] in OWN_SKILLS:
        return "protected"
    if log_days is None:
        return "no-log"
    if not row["logs_usage"]:
        return "not-logged"
    if log_days < window:
        return "log-too-short"
    if row["days_since_changed"] < window:
        return "too-new"
    return "used" if row["calls_in_window"] else "unused"

def cmd_usage(a):
    """Summarise the usage log per skill so the agent never has to read the log itself."""
    home, now = Path(a.home).expanduser(), datetime.now(timezone.utc)
    entries = usage_entries(home)
    days_ago = lambda t: int((now - t).total_seconds() // SECONDS_PER_DAY)
    log_days = days_ago(min(e["at"] for e in entries)) if entries else None

    def stats(names):
        hits = [e["at"] for e in entries if e["skill"] in names]
        return {"calls": len(hits), "calls_in_window": sum(days_ago(t) < a.days for t in hits),
                "days_since_last_call": days_ago(max(hits)) if hits else None}

    live, matched = [], set()
    for s in read_skills(Path(a.live).expanduser(), "live").values():
        names = {s["name"], s["folder"]}
        matched |= names
        changed = datetime.fromtimestamp((Path(s["path"]) / "SKILL.md").stat().st_mtime, timezone.utc)
        row = {"name": s["name"], "folder": s["folder"], "logs_usage": s["logs_usage"],
               "days_since_changed": days_ago(changed), **stats(names)}
        live.append({**row, "verdict": usage_verdict(row, log_days, a.days)})
    others = sorted({e["skill"] for e in entries} - matched)
    json.dump({"log_days": log_days, "window_days": a.days, "calls_logged": len(entries),
               "live": sorted(live, key=lambda r: (r["calls_in_window"], r["calls"])),
               "not_in_project": [{"name": n, **stats({n})} for n in others]}, sys.stdout, indent=1)
    print()

# ---------- review ----------

class ReviewItem(argparse.Action):
    """Collect --doc/--diff/--added/--removed in command-line order, tagged with their kind (the option's const)."""
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, [*(getattr(namespace, self.dest) or []), (self.const, *values)])

def review_id(text):
    return re.sub(r"[^A-Za-z0-9_.-]", "-", text)

def must_exist(p, flag):
    path = Path(p).expanduser()
    if not path.is_file():
        sys.exit(f"{flag}: no file at {path}. For a file that is new use --added LABEL NEW; "
                 "for one that is going away use --removed LABEL OLD.")
    return path

def file_text(path):
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return f"(binary file, {len(data)} bytes, sha256 {file_sha(path)[:16]})"

def plain_lines(text):
    return [{"n": i, "t": t, "c": ""} for i, t in enumerate(text.splitlines(), 1)]

def diff_lines(old, new):
    a, b, out = old.splitlines(), new.splitlines(), []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out += [{"n": j + 1, "t": b[j], "c": ""} for j in range(j1, j2)]
        else:
            out += [{"n": i + 1, "t": a[i], "c": "del"} for i in range(i1, i2)]
            out += [{"n": j + 1, "t": b[j], "c": "add"} for j in range(j1, j2)]
    return out

RENDER = {"doc": lambda t: plain_lines(t[0]), "diff": lambda t: diff_lines(t[0], t[1]),
          "added": lambda t: diff_lines("", t[0]), "removed": lambda t: diff_lines(t[0], "")}

def build_docs(items):
    """The page's documents, and the sha256 of every file shown, so apply can tell if one changed afterwards."""
    docs, shown = [], {}
    for kind, label, *paths in items:
        files = [must_exist(p, f"--{kind}") for p in paths]
        shown.update({str(f.resolve()): file_sha(f) for f in files})
        docs.append({"label": label, "lines": RENDER[kind]([file_text(f) for f in files])})
    return docs, shown

def render(data):
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))

def announce(url, timeout, should_open):
    print(f"Review page, waiting up to {timeout // SECONDS_PER_MINUTE} min for the person to submit: {url}", flush=True)
    if not (should_open and webbrowser.open(url)):
        print("No browser was opened from here. Give the person this URL. If this runs on another machine, "
              "127.0.0.1 is not reachable from theirs; show the content in chat instead.", flush=True)

def wait_for_feedback(page, timeout, should_open):
    """Serve the page on localhost until the person submits; return the feedback text, or None on timeout.
    The random token in the path stops other web pages from posting a forged approval. It does not stop
    anything on this machine that knows the URL, the agent included."""
    token, received = secrets.token_urlsafe(16), []

    class Handler(BaseHTTPRequestHandler):
        timeout = IDLE_SOCKET_SECONDS

        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", ctype="text/plain"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != f"/{token}/":
                return self.reply(404)
            self.reply(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            length = self.headers.get("Content-Length") or ""
            size = int(length) if length.isdigit() else 0
            if self.path != f"/{token}/feedback" or not 0 < size <= MAX_FEEDBACK_BYTES:
                return self.reply(400)
            received.append(self.rfile.read(size).decode("utf-8", errors="replace"))
            self.reply(204)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 1
    announce(f"http://127.0.0.1:{server.server_port}/{token}/", timeout, should_open)
    deadline = time.monotonic() + timeout
    try:
        while not received and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    return received[0] if received else None

def cmd_review(a):
    home = Path(a.home).expanduser()
    docs, shown = build_docs(a.items or [])
    changes = []
    if a.changes:
        try:
            changes = json.loads(must_exist(a.changes, "--changes").read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            sys.exit(f"--changes file is not valid JSON: {e}")
    rid, nonce = review_id(a.id), secrets.token_hex(NONCE_BYTES)
    data = {"id": rid, "round": a.round, "nonce": nonce, "title": a.title, "docs": docs, "changes": changes,
            "post": None}
    out = home / "reviews" / f"{rid}-r{a.round}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".feedback.txt").unlink(missing_ok=True)  # feedback on an earlier build of this round is void
    out.write_text(render(data), encoding="utf-8")
    record = {"id": rid, "round": a.round, "nonce": nonce, "files": shown}
    out.with_suffix(".json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    if not a.wait:
        print(out)
        if not a.no_open:
            webbrowser.open(out.resolve().as_uri())
        return
    feedback = wait_for_feedback(render({**data, "post": "feedback"}), a.timeout, not a.no_open)
    if feedback is None:
        sys.exit(f"NO FEEDBACK after {a.timeout}s. Ask the person, or run the review again.")
    out.with_suffix(".feedback.txt").write_text(feedback, encoding="utf-8")
    print(feedback)

def set_aside_hand_saved(fb, decision):
    """A block saved by hand has no nonce, so `apply` can never accept it. Keep it beside the record this
    command writes, as long as it says the same thing; feedback that carries a nonce is never replaced."""
    if not fb.is_file():
        sys.exit(f"{fb} is not a file. Move it away and record the decision again.")
    lines = [l.strip() for l in fb.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
    if any(l.startswith("MIJI REVIEW") and " nonce " in l for l in lines):
        sys.exit(f"{fb} already holds feedback for this round. Build a new round for new feedback.")
    if any(l.startswith("GENERAL:") for l in lines):
        sys.exit(f"{fb} was saved by hand and carries a general note. Resolve the note with the person and "
                 "build a new round; a note is not a clean approval.")
    said = next((l.split(":", 1)[1].strip() for l in lines if l.startswith("DECISION:")), "nothing")
    if said != decision:
        sys.exit(f"{fb} was saved by hand and says {said}, not {decision}. Record what the person decided.")
    fb.replace(fb.with_name(fb.name.replace(".feedback.txt", ".feedback.hand-saved.txt")))

def cmd_feedback(a):
    """Record a decision the person gave in chat, after seeing the page's content there, for one built round.
    Marked SOURCE: chat. It is as easy to forge as any other feedback file; it exists so the honest path works."""
    home, rid = Path(a.home).expanduser(), review_id(a.id)
    record = home / "reviews" / f"{rid}-r{a.round}.json"
    if not record.is_file():
        sys.exit(f"No review page was built for '{rid}' round {a.round}. Run review first, so there is a record "
                 "of exactly what was shown.")
    try:
        nonce = json.loads(record.read_text(encoding="utf-8"))["nonce"]
    except (ValueError, KeyError, TypeError) as e:
        sys.exit(f"{record} has no usable nonce ({e}). Build a new round.")
    if a.decision == "approved" and a.note:
        sys.exit("A note on an approval means another round: record changes-requested with the note, "
                 "make the change, and build a new round.")
    fb = record.with_name(f"{rid}-r{a.round}.feedback.txt")
    if fb.exists():
        set_aside_hand_saved(fb, a.decision)
    note = [f"GENERAL: {' '.join(a.note.split())}"] if a.note else []
    lines = [f"MIJI REVIEW {rid} round {a.round} nonce {nonce}", f"DECISION: {a.decision}", "SOURCE: chat", *note]
    fb.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(fb.read_text(encoding="utf-8"), end="")

# ---------- command line ----------

def add_feedback_parser(sub):
    f = sub.add_parser("feedback", help="record a decision the person gave in chat for a built review page")
    f.add_argument("--home", required=True)
    f.add_argument("--id", required=True)
    f.add_argument("--round", type=int, required=True)
    f.add_argument("--decision", required=True, choices=("approved", "changes-requested"))
    f.add_argument("--note", help="the person's general note; only with changes-requested")
    f.set_defaults(fn=cmd_feedback)

def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--home", required=True)
    s.add_argument("--live", required=True)
    s.add_argument("--record", action="store_true")
    s.set_defaults(fn=cmd_scan)
    r = sub.add_parser("review")
    r.add_argument("--home", required=True)
    r.add_argument("--id", required=True)
    r.add_argument("--round", type=int, default=1)
    r.add_argument("--title", required=True)
    r.add_argument("--doc", nargs=2, action=ReviewItem, const="doc", dest="items", metavar=("LABEL", "PATH"))
    r.add_argument("--diff", nargs=3, action=ReviewItem, const="diff", dest="items", metavar=("LABEL", "OLD", "NEW"))
    r.add_argument("--added", nargs=2, action=ReviewItem, const="added", dest="items", metavar=("LABEL", "NEW"),
                   help="a file that does not exist on the live side yet")
    r.add_argument("--removed", nargs=2, action=ReviewItem, const="removed", dest="items", metavar=("LABEL", "OLD"),
                   help="a file that is going away")
    r.add_argument("--changes")
    r.add_argument("--no-open", action="store_true")
    r.add_argument("--wait", action="store_true", help="serve the page and block until the person submits feedback")
    r.add_argument("--timeout", type=int, default=DEFAULT_WAIT_SECONDS, help="seconds to wait with --wait")
    r.set_defaults(fn=cmd_review)
    add_feedback_parser(sub)
    from transfer import add_transfer_parsers  # transfer.py and apply.py import this module, so import late
    add_transfer_parsers(sub)
    st = sub.add_parser("stamp")
    st.add_argument("--live", required=True)
    st.add_argument("--remove", action="store_true")
    st.set_defaults(fn=cmd_stamp)
    u = sub.add_parser("usage")
    u.add_argument("--home", required=True)
    u.add_argument("--live", required=True)
    u.add_argument("--days", type=int, default=DEFAULT_USAGE_WINDOW_DAYS, help="window for judging a skill unused")
    u.set_defaults(fn=cmd_usage)
    from apply import add_apply_parser
    add_apply_parser(sub)
    from history import add_history_parsers
    add_history_parsers(sub)
    return ap

READ_ONLY_COMMANDS = {"history", "usage"}  # these never set HOME up

def main():
    a = parser().parse_args()
    home, live = getattr(a, "home", None), getattr(a, "live", None)
    refuse_personal(*(p for p in (home, live) if p))
    if home and live:
        check_siblings(home, live)
    check_own_folders(home, live)
    if home and a.cmd != "migrate":
        import history as h
        h.check_format(Path(home).expanduser(), write=a.cmd not in READ_ONLY_COMMANDS)
    a.fn(a)

if __name__ == "__main__":
    main()
