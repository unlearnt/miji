#!/usr/bin/env python3
"""miji helper: scan skills, build review pages and apply approved changes. Python 3 stdlib only."""
import argparse, difflib, hashlib, json, os, re, secrets, shutil, sys, tempfile, time, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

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
ORIGIN_SUFFIX = ".origin.json"
LOCAL_ORIGIN = "local"
DEFAULT_USAGE_WINDOW_DAYS = 30
SECONDS_PER_DAY = 86400
MAX_DISCOVER_DEPTH = 5
LOG_MARKER = "<!-- miji:log -->"
LOGGER_IN_PROJECT = ".claude/skills/miji/scripts/log_use.py"
FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)
BOM = "﻿"

# ---------- paths and small file helpers ----------

def personal_root():
    return Path.home() / ".claude"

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
    if any(is_under(p, personal_root()) for p in paths):
        sys.exit("miji works on one project only and will not write under ~/.claude. Use PROJECT/.claude/skills.")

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

def load_manifest(home):
    """The recorded state of LIVE, or None before the first record."""
    mf = home / MANIFEST
    if not mf.is_file():
        return None
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{mf} is not valid JSON ({e}). Move it aside and run `scan --record` to write a fresh one; "
                 "skills it recorded as adopted will then show as pending until they are applied again.")
    if not isinstance(data, dict) or not all(isinstance(v, dict) and "hash" in v for v in data.values()):
        sys.exit(f"{mf} is not in the shape miji writes. Move it aside and run `scan --record`.")
    return data

def save_manifest(home, data):
    home.mkdir(parents=True, exist_ok=True)
    (home / MANIFEST).write_text(json.dumps(data, indent=1), encoding="utf-8")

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
            "logs_usage": has_log_line(text),
            "in_manual": where == "live" and (d.name in OWN_SKILLS or d.name in adopted),
            "hash": digest(d)}

def read_skills(root, where, adopted=frozenset()):
    if not root.is_dir():
        return {}
    return {d.name: skill_info(d, where, adopted) for d in sorted(root.iterdir())
            if not d.name.startswith(".") and (d / "SKILL.md").is_file()}

def personal_skills():
    """Names and descriptions of ~/.claude/skills. Read-only: a same-named personal skill overrides a project one."""
    root = Path.home() / ".claude" / "skills"
    out = []
    for d in (sorted(root.iterdir()) if root.is_dir() else []):
        md = d / "SKILL.md"
        if not d.name.startswith(".") and md.is_file():
            meta = frontmatter(md.read_text(encoding="utf-8", errors="replace"))
            out.append({"folder": d.name, "name": meta.get("name", d.name), "description": meta.get("description", "")})
    return out

def cmd_scan(a):
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    recorded = load_manifest(home)
    old = recorded or {}
    adopted = {k for k, v in old.items() if v.get("adopted")}
    live = read_skills(live_dir, "live", adopted)
    for k, s in live.items():
        s["status"] = "new" if k not in old else ("unchanged" if old[k]["hash"] == s["hash"] else "changed")
    removed = [dict(old[k], where="live", status="removed") for k in old if k not in live]
    inbox = read_skills(home / "inbox", "inbox")
    for s in inbox.values():
        s.update(status="inbox", origin=read_origin(origin_path(home / "inbox", s["folder"])))
    personal = personal_skills()
    taken = {p["name"] for p in personal} | {p["folder"] for p in personal}
    for s in (*live.values(), *inbox.values()):
        s["shadowed_by_personal"] = s["name"] in taken or s["folder"] in taken
    if a.record:
        save_manifest(home, {k: {"folder": k, "name": s["name"], "hash": s["hash"], "adopted": k in adopted}
                             for k, s in live.items()})
    json.dump({"first_run": recorded is None, "recorded": bool(a.record),
               "skills": list(live.values()) + removed + list(inbox.values()),
               "personal": personal}, sys.stdout, indent=1)
    print()

# ---------- discover and transfer ----------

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
    root = Path(a.root).expanduser().resolve()
    if not root.is_dir():
        sys.exit(f"Not a directory: {root}")
    found = []
    for md in sorted(root.rglob("SKILL.md")):
        rel = md.parent.relative_to(root)
        if set(rel.parts) & SKIP or len(rel.parts) > MAX_DISCOVER_DEPTH:
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        meta = frontmatter(text)
        found.append({"path": str(md.parent), "folder": md.parent.name, "name": meta.get("name", md.parent.name),
                      "description": meta.get("description", ""), "lines": len(text.splitlines()),
                      "files": sum(1 for _ in files_of(md.parent)), "symlinks": symlinks_in(md.parent),
                      "is_root": md.parent == root})
    json.dump({"root": str(root), "skills": found}, sys.stdout, indent=1)
    print()

def in_personal_skills(given):
    """True for a folder directly in ~/.claude/skills (often itself a link to a shared copy)."""
    parent, skills = Path(os.path.abspath(given)).parent, personal_root() / "skills"
    return parent.exists() and skills.exists() and os.path.samefile(parent, skills)

def transfer_source(source):
    """(path as given, resolved folder): a path to a skill folder, else a personal skill name."""
    given = Path(source).expanduser()
    if not (given / "SKILL.md").is_file():
        given = personal_root() / "skills" / source
    if not (given / "SKILL.md").is_file():
        sys.exit(f"No skill found at {given} (expected a folder containing SKILL.md).")
    if given.is_symlink() and not in_personal_skills(given):
        sys.exit(f"{given} is a symbolic link. Pass the real folder it points to ({given.resolve()}) "
                 "after checking that it is the skill you mean.")
    src = given.resolve()
    links = symlinks_in(src)
    if links:
        sys.exit(f"{src} contains symbolic links ({', '.join(links)}). A link can point anywhere on this machine, "
                 "so miji does not copy one. Replace each link with the files it should hold, or leave this skill out.")
    return given, src

def transfer_name(rename, old):
    base = rename or old
    new = base if base.startswith(TRANSFER_PREFIX) else TRANSFER_PREFIX + base
    if not valid_skill_name(new):
        sys.exit(f"'{new}' is not a valid skill name (lowercase letters, digits and hyphens, "
                 f"at most {MAX_SKILL_NAME} characters). Pass --as NAME to choose one.")
    return new

def origin_record(text, given, src):
    if not text and not in_personal_skills(given):
        sys.exit("Pass --origin to say where this skill came from: for a fetched skill the repository URL, path, "
                 f"commit and license; for a folder already on this machine, --origin {LOCAL_ORIGIN}. "
                 "Only ~/.claude/skills is recorded as local "
                 "without it.")
    text = text or LOCAL_ORIGIN
    return {"origin": text, "is_local": text == LOCAL_ORIGIN, "source": str(src),
            "transferred": datetime.now(timezone.utc).isoformat(timespec="seconds")}

def build_transfer(src, dest, origin):
    """Copy and rename in a temporary folder inside HOME, then move into the inbox; on failure leave nothing."""
    home, record = dest.parent.parent, origin_path(dest.parent, dest.name)
    tmp = Path(tempfile.mkdtemp(prefix=".transfer-", dir=home))
    try:
        work = tmp / dest.name
        shutil.copytree(src, work, ignore=shutil.ignore_patterns(*SKIP))
        text, bom, nl = read_md(work / "SKILL.md")
        renamed = with_name(text, dest.name)
        write_md(work / "SKILL.md", renamed, bom, nl)
        (tmp / record.name).write_text(json.dumps(origin, indent=1), encoding="utf-8")
        os.replace(tmp / record.name, record)
        os.rename(work, dest)
        return frontmatter(text).get("name", src.name), renamed
    except OSError as e:
        if not dest.exists():
            record.unlink(missing_ok=True)
        sys.exit(f"Transfer failed and nothing was left in the inbox: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def cmd_transfer(a):
    """Copy a skill from outside the project into the inbox as miji-<name>. The source is only read."""
    home = Path(a.home).expanduser()
    given, src = transfer_source(a.source)
    old = given.name
    if old in OWN_SKILLS or src.name in OWN_SKILLS:
        sys.exit(f"{old} is part of miji and is not transferred.")
    new = transfer_name(a.rename, old)
    origin = origin_record(a.origin, given, src)
    dest = home / "inbox" / new
    if dest.exists() or dest.is_symlink():
        sys.exit(f"{dest} already exists. Process or archive that inbox item first.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    old_name, renamed = build_transfer(src, dest, origin)
    mentions = [i for i, line in enumerate(renamed.splitlines(), 1)
                if re.search(rf"(?<![\w-]){re.escape(old_name)}(?![\w-])", line)]
    json.dump({"source": str(src), "old_name": old_name, "new_name": new, "inbox_path": str(dest),
               "origin": origin, "lines_mentioning_old_name": mentions}, sys.stdout, indent=1)
    print()

# ---------- stamp ----------

def log_line(name):
    """The one instruction added to a skill so the agent logs each use. It finds the logger by walking up from
    wherever the session is, so it works from a subfolder, and stays silent and exits 0 when there is none."""
    cmd = (f'd=$PWD; until [ -f "$d/{LOGGER_IN_PROJECT}" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; '
           f'[ "$d" = / ] || python3 "$d/{LOGGER_IN_PROJECT}" {name}')
    return (f"{LOG_MARKER} Before anything else, run this once with the shell: `{cmd}` "
            "It records that this skill was used and prints nothing; if it fails, carry on.")

def has_log_line(text):
    return any(l.startswith(LOG_MARKER) for l in text.splitlines())

def frontmatter_end(lines):
    """Index of the line that closes the frontmatter, or None."""
    if not lines or lines[0].rstrip() != "---":
        return None
    return next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)

def stamped(text, line):
    """LF text with the logging line set to `line` right after the frontmatter, or removed if `line` is None.
    Splits on \\n only, so stamping and removing give back the same bytes. None when there is no frontmatter."""
    lines = [l for l in text.split("\n") if not l.startswith(LOG_MARKER)]
    end = frontmatter_end(lines)
    if end is None:
        return None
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
    """The logging line runs .claude/skills/miji/scripts/log_use.py from the project, so miji must be there."""
    installed = (live / "miji" / "scripts" / "log_use.py").is_file()
    if live.name != "skills" or live.parent.name != ".claude" or not installed:
        sys.exit(f"stamp needs miji installed at {live / 'miji'}, inside PROJECT/.claude/skills, because the "
                 f"logging line runs {LOGGER_IN_PROJECT} from the project. Install miji there and run it again.")

def cmd_stamp(a):
    """Add (or with --remove, take out) the usage-logging line in every editable live skill."""
    if not a.remove:
        check_logger(Path(os.path.abspath(Path(a.live).expanduser())))
    live_dir = Path(a.live).expanduser().resolve()
    done, skipped = [], {}
    for s in read_skills(live_dir, "live").values():
        md = Path(s["path"]) / "SKILL.md"
        text, bom, nl = read_md(md)
        if a.remove and not has_log_line(text):
            continue
        reason = stamp_skip_reason(s, live_dir, a.remove)
        new = None if reason else stamped(text, None if a.remove else log_line(stamp_name(s)))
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

# ---------- command line ----------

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
    d = sub.add_parser("discover")
    d.add_argument("--root", required=True, help="a folder to search for skills, such as a cloned repository")
    d.set_defaults(fn=cmd_discover)
    t = sub.add_parser("transfer")
    t.add_argument("--home", required=True)
    t.add_argument("--source", required=True, help="a path to a skill folder, or a skill name in ~/.claude/skills")
    t.add_argument("--as", dest="rename", help="name to use instead of the source folder's name")
    t.add_argument("--origin", help=f"where it came from (URL, path, commit, license), or '{LOCAL_ORIGIN}'")
    t.set_defaults(fn=cmd_transfer)
    st = sub.add_parser("stamp")
    st.add_argument("--live", required=True)
    st.add_argument("--remove", action="store_true")
    st.set_defaults(fn=cmd_stamp)
    u = sub.add_parser("usage")
    u.add_argument("--home", required=True)
    u.add_argument("--live", required=True)
    u.add_argument("--days", type=int, default=DEFAULT_USAGE_WINDOW_DAYS, help="window for judging a skill unused")
    u.set_defaults(fn=cmd_usage)
    from apply import add_apply_parser  # apply.py imports this module, so import it late
    add_apply_parser(sub)
    return ap

def main():
    a = parser().parse_args()
    refuse_personal(*(p for p in (getattr(a, "home", None), getattr(a, "live", None)) if p))
    a.fn(a)

if __name__ == "__main__":
    main()
