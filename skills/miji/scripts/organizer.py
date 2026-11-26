#!/usr/bin/env python3
"""miji helper: scan skills and build review pages. Python 3 stdlib only."""
import argparse, difflib, hashlib, json, re, secrets, shutil, sys, time, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "review.html"
SKIP = {".git", "__pycache__", ".DS_Store", "node_modules"}
MAX_FEEDBACK_BYTES = 1_000_000
DEFAULT_WAIT_SECONDS = 1800
IDLE_SOCKET_SECONDS = 5
TRANSFER_PREFIX = "miji-"
MAX_SKILL_NAME = 64
SKILL_NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
OWN_SKILLS = {"miji", "miji-transfer", "miji-cleanse", "miji-cultivate", "miji-forge"}
USAGE_LOG = "usage.jsonl"
DEFAULT_USAGE_WINDOW_DAYS = 30
SECONDS_PER_DAY = 86400
MAX_DISCOVER_DEPTH = 5
LOG_MARKER = "<!-- miji:log -->"
LOGGER = Path(__file__).resolve().parent / "log_use.py"
FRONTMATTER = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)

def refuse_personal(*paths):
    personal = (Path.home() / ".claude").resolve()
    if any(personal in (p.resolve(), *p.resolve().parents) for p in paths):
        sys.exit("miji works on one project only and will not write under ~/.claude. Use PROJECT/.claude/skills.")

def files_of(folder):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not (set(p.relative_to(folder).parts) & SKIP):
            yield p

def digest(folder):
    h = hashlib.sha256()
    for p in files_of(folder):
        h.update(p.relative_to(folder).as_posix().encode() + b"\0")
        h.update(p.read_bytes() + b"\0")
    return h.hexdigest()[:16]

def frontmatter(text):
    m = FRONTMATTER.match(text)
    meta, key = {}, None
    for line in (m.group(1).splitlines() if m else []):
        k = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if k:
            key, val = k.group(1), k.group(2).strip()
            meta[key] = "" if val in (">", "|", ">-", "|-", ">+", "|+") else val.strip("'\"")
        elif key and line.strip() and line[:1] in " \t":
            meta[key] = (meta[key] + " " + line.strip()).strip()
    return meta

def read_skills(root, where):
    out = {}
    if not root.is_dir():
        return out
    for d in sorted(root.iterdir()):
        md = d / "SKILL.md"
        if d.name.startswith(".") or not md.is_file():
            continue
        text = md.read_text(encoding="utf-8", errors="replace")
        meta = frontmatter(text)
        out[d.name] = {
            "folder": d.name, "where": where, "path": str(d),
            "name": meta.get("name", d.name), "description": meta.get("description", ""),
            "lines": len(text.splitlines()),
            "files": [p.relative_to(d).as_posix() for p in files_of(d)],
            "editable": not d.is_symlink() and not (d / ".git").exists(),
            "logs_usage": has_log_line(text),
            "in_manual": d.name in OWN_SKILLS or d.name.startswith(TRANSFER_PREFIX),
            "hash": digest(d)}
    return out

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
    home = Path(a.home).expanduser()
    mf = home / "manifest.json"
    first = not mf.is_file()
    old = {} if first else json.loads(mf.read_text(encoding="utf-8"))
    live_dir = Path(a.live).expanduser().resolve()
    refuse_personal(live_dir, home)
    live = read_skills(live_dir, "live")
    for k, s in live.items():
        s["status"] = "new" if k not in old else ("unchanged" if old[k]["hash"] == s["hash"] else "changed")
    removed = [dict(old[k], where="live", status="removed") for k in old if k not in live]
    inbox = read_skills(home / "inbox", "inbox")
    for s in inbox.values():
        s["status"] = "inbox"
    personal = personal_skills()
    taken = {p["name"] for p in personal} | {p["folder"] for p in personal}
    for s in (*live.values(), *inbox.values()):
        s["shadowed_by_personal"] = s["name"] in taken or s["folder"] in taken
    if a.record:
        home.mkdir(parents=True, exist_ok=True)
        keep = {k: {x: s[x] for x in ("folder", "name", "hash")} for k, s in live.items()}
        mf.write_text(json.dumps(keep, indent=1), encoding="utf-8")
    json.dump({"first_run": first, "recorded": bool(a.record),
               "skills": list(live.values()) + removed + list(inbox.values()),
               "personal": personal}, sys.stdout, indent=1)
    print()

def with_name(text, name):
    """Return SKILL.md text with its frontmatter name set to `name`."""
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
                      "files": sum(1 for _ in files_of(md.parent)), "is_root": md.parent == root})
    json.dump({"root": str(root), "skills": found}, sys.stdout, indent=1)
    print()

def cmd_transfer(a):
    """Copy a skill from outside the project into the inbox as miji-<name>. The source is only read."""
    home = Path(a.home).expanduser()
    refuse_personal(home)
    given = Path(a.source).expanduser()
    src = given if given.is_dir() else Path.home() / ".claude" / "skills" / a.source
    if not (src / "SKILL.md").is_file():
        sys.exit(f"No skill found at {src} (expected a folder containing SKILL.md).")
    old = src.name
    if old in OWN_SKILLS:
        sys.exit(f"{old} is part of miji and is not transferred.")
    base = a.rename or old
    new = base if base.startswith(TRANSFER_PREFIX) else TRANSFER_PREFIX + base
    if not SKILL_NAME.match(new) or len(new) > MAX_SKILL_NAME:
        sys.exit(f"'{new}' is not a valid skill name (lowercase letters, digits and hyphens, "
                 f"at most {MAX_SKILL_NAME} characters). Pass --as NAME to choose one.")
    dest = home / "inbox" / new
    if dest.exists():
        sys.exit(f"{dest} already exists. Process or archive that inbox item first.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*SKIP))
    md = dest / "SKILL.md"
    text = md.read_text(encoding="utf-8", errors="replace")
    old_name = frontmatter(text).get("name", old)
    renamed = with_name(text, new)
    md.write_text(renamed, encoding="utf-8")
    mentions = [i for i, line in enumerate(renamed.splitlines(), 1)
                if re.search(rf"(?<![\w-]){re.escape(old_name)}(?![\w-])", line)]
    json.dump({"source": str(src), "old_name": old_name, "new_name": new, "inbox_path": str(dest),
               "lines_mentioning_old_name": mentions}, sys.stdout, indent=1)
    print()

def log_line(name, project):
    """The one instruction added to a skill so the agent logs each use. Kept to a single line."""
    where = LOGGER.relative_to(project).as_posix() if project in LOGGER.parents else str(LOGGER)
    return (f'{LOG_MARKER} Before anything else, run `python3 "{where}" {name}` once from the project root. '
            "It records that this skill was used and prints nothing; if it fails, carry on.")

def has_log_line(text):
    return any(l.startswith(LOG_MARKER) for l in text.splitlines())

def stamped(text, line):
    """SKILL.md text with the logging line set to `line` just after the frontmatter, or removed if `line` is None."""
    m = FRONTMATTER.match(text)
    head = ["---", *m.group(1).splitlines(), "---"] if m else []
    body = [l for l in text[m.end():].splitlines() if not l.startswith(LOG_MARKER)] if m else \
           [l for l in text.splitlines() if not l.startswith(LOG_MARKER)]
    while body and not body[0].strip():
        body = body[1:]
    middle = ([""] if head else []) + ([line, ""] if line else [])
    return "\n".join([*head, *middle, *body]) + "\n"

def cmd_stamp(a):
    """Add (or with --remove, take out) the usage-logging line in every editable live skill."""
    live_dir = Path(a.live).expanduser().resolve()
    refuse_personal(live_dir)
    project = live_dir.parent.parent
    done, skipped = [], []
    for s in read_skills(live_dir, "live").values():
        md = Path(s["path"]) / "SKILL.md"
        text = md.read_text(encoding="utf-8")
        if a.remove and not has_log_line(text):
            continue
        if not s["editable"] or live_dir not in md.resolve().parents:
            skipped.append(s["folder"])
            continue
        new = stamped(text, None if a.remove else log_line(s["name"], project))
        if new != text:
            md.write_text(new, encoding="utf-8")
            done.append(s["folder"])
    json.dump({"updated": done, "skipped_not_editable": skipped}, sys.stdout)
    print()

def usage_entries(home):
    """Parsed lines of the usage log; lines that are not valid entries are skipped."""
    log = home / USAGE_LOG
    out = []
    for line in (log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []):
        try:
            e = json.loads(line)
            out.append({"skill": str(e["skill"]), "at": datetime.fromisoformat(e["ts"])})
        except (ValueError, KeyError, TypeError):
            continue
    return out

def usage_verdict(skill, calls_in_window, log_days, window):
    if skill["folder"] in OWN_SKILLS:
        return "protected"
    if log_days is None:
        return "no-log"
    if log_days < window:
        return "log-too-short"
    if skill["days_since_changed"] < window:
        return "too-new"
    return "used" if calls_in_window else "unused"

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
        row = {"name": s["name"], "folder": s["folder"], "days_since_changed": days_ago(changed), **stats(names)}
        live.append({**row, "verdict": usage_verdict(row, row["calls_in_window"], log_days, a.days)})
    others = sorted({e["skill"] for e in entries} - matched)
    json.dump({"log_days": log_days, "window_days": a.days, "calls_logged": len(entries),
               "live": sorted(live, key=lambda r: (r["calls_in_window"], r["calls"])),
               "not_in_project": [{"name": n, **stats({n})} for n in others]}, sys.stdout, indent=1)
    print()

def read(p):
    p = Path(p).expanduser()
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""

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

def render(data):
    return TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))

def wait_for_feedback(page, timeout, should_open):
    """Serve the page on localhost until the person submits; return the feedback text, or None on timeout.
    The random token in the path stops other web pages from posting a forged approval."""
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
    url = f"http://127.0.0.1:{server.server_port}/{token}/"
    print(f"Review page: {url}", flush=True)
    if should_open:
        webbrowser.open(url)
    deadline = time.monotonic() + timeout
    try:
        while not received and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    return received[0] if received else None

def cmd_review(a):
    home = Path(a.home).expanduser()
    docs = [{"label": l, "lines": plain_lines(read(p))} for l, p in (a.doc or [])]
    docs += [{"label": l, "lines": diff_lines(read(o), read(n))} for l, o, n in (a.diff or [])]
    try:
        changes = json.loads(read(a.changes) or "[]") if a.changes else []
    except json.JSONDecodeError as e:
        sys.exit(f"--changes file is not valid JSON: {e}")
    rid = re.sub(r"[^A-Za-z0-9_.-]", "-", a.id)
    data = {"id": rid, "round": a.round, "title": a.title, "docs": docs, "changes": changes, "post": None}
    out = home / "reviews" / f"{rid}-r{a.round}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8")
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

def main():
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
    r.add_argument("--doc", nargs=2, action="append", metavar=("LABEL", "PATH"))
    r.add_argument("--diff", nargs=3, action="append", metavar=("LABEL", "OLD", "NEW"))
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
    t.add_argument("--source", required=True, help="a skill name in ~/.claude/skills, or a path to a skill folder")
    t.add_argument("--as", dest="rename", help="name to use instead of the source folder's name")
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
    a = ap.parse_args()
    a.fn(a)

if __name__ == "__main__":
    main()
