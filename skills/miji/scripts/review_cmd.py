"""miji review: build one review page, and optionally serve it until the person answers. Python 3 stdlib only.

Imported by organizer.py, which provides the `review` command. Each page records the sha256 of every file it
showed, and which of them are executable, so `apply` can tell whether anything changed after the person saw it.
"""
import argparse, difflib, json, os, secrets, sys, time, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from organizer import (DEFAULT_WAIT_SECONDS, IDLE_SOCKET_SECONDS, MAX_FEEDBACK_BYTES, NONCE_BYTES,
                       SECONDS_PER_MINUTE, file_sha, is_executable, is_under, note_times, now_stamp, project_of,
                       record_path, refuse_source_paths, render, review_dir, review_id, round_number, same_folder)

class ReviewItem(argparse.Action):
    """Collect --doc/--diff/--added/--removed in command-line order, tagged with their kind (the option's const)."""
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, [*(getattr(namespace, self.dest) or []), (self.const, *values)])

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

def build_docs(items, project):
    """The page's documents, the sha256 of every file shown and which of them are executable, so apply can tell if
    one changed afterwards, and each pair shown as a diff (old, new)."""
    docs, shown, executable, diffs = [], {}, set(), []
    for kind, label, *paths in items:
        files = [must_exist(p, f"--{kind}") for p in paths]
        shown.update({record_path(f, project): file_sha(f) for f in files})
        executable.update(record_path(f, project) for f in files if is_executable(f))
        docs.append({"label": label, "lines": RENDER[kind]([file_text(f) for f in files])})
        if kind == "diff":
            diffs.append([record_path(f, project) for f in files])
    return docs, shown, sorted(executable), diffs

def announce(url, timeout, should_open):
    print(f"Review page, waiting up to {timeout // SECONDS_PER_MINUTE} min for the person to submit: {url}", flush=True)
    if not (should_open and webbrowser.open(url)):
        print("No browser was opened from here. Give the person this URL. If this runs on another machine, "
              "127.0.0.1 is not reachable from theirs; show the content in chat instead.", flush=True)

def wait_for_feedback(page, timeout, should_open):
    """Serve the page on localhost until the person submits; return the feedback text, or None on timeout.
    The random token in the path stops other web pages from posting a forged approval. It does not stop
    anything on this machine that knows the URL, the agent included."""
    token, received, served = secrets.token_urlsafe(16), [], []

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
            served[:] = served or [now_stamp()]
            self.reply(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            length = self.headers.get("Content-Length") or ""
            size = int(length) if length.isdigit() else 0
            if self.path != f"/{token}/feedback" or not 0 < size <= MAX_FEEDBACK_BYTES:
                return self.reply(400)
            text = self.rfile.read(size).decode("utf-8", errors="replace")
            self.reply(204)  # first: the main loop stops once the answer is received, and the reply must be out by then
            received.append((text, now_stamp()))

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.timeout = 1
    announce(f"http://127.0.0.1:{server.server_port}/{token}/", timeout, should_open)
    deadline = time.monotonic() + timeout
    try:
        while not received and time.monotonic() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    return (*received[0], served[0] if served else None) if received else (None, None, None)

def summary_lines(lines):
    """The three plain lines at the top of every page: what changes, what is removed, what to look at."""
    if any(not l.strip() or "\n" in l for l in lines):
        sys.exit("--summary takes three plain one-line sentences: what changes, what is removed, and what the "
                 "person should look at.")
    return [" ".join(l.split()) for l in lines]

def refuse_linked_paths(paths, home):
    """A page shows no file that is a link, or that is reached through a link below MIJIDIR, LIVE or the project:
    either may lead anywhere on this machine. The walk starts below MIJIDIR and LIVE as given, so a dot folder or
    skills folder that is itself a link (to dotfiles, or `.claude/skills` to `../.agents/skills`) is fine. A
    skill folder directly in LIVE that is a link (an installer's link to a shared copy, which scan reports) is
    shown through its link; a link inside it is not."""
    h = Path(os.path.abspath(Path(home).expanduser()))
    live, project = h.parent / "skills", h.parent.parent
    for p in paths:
        q = Path(os.path.abspath(Path(p).expanduser()))
        rooted = any(r in q.parents for r in (h, live))
        inside = rooted or is_under(q, project)
        for c in (q, *q.parents):
            if c in (h, live) or (not rooted and inside and same_folder(c, project)):
                break
            if c.is_symlink() and not (c.parent == live and (c / "SKILL.md").is_file()):
                sys.exit(f"{p} is a link or is reached through one ({c}), and its real path is {q.resolve()}. A "
                         "review page shows only plain files: copy what the person should see to a plain file "
                         "and show that.")
            if not inside:
                break

def unit_edits(plan, items):
    """The page's items with every staged edit of the unit shown (`review` adds each one not given), and none of a
    staged edit that is no longer there (a rename's rewrite moved with its caller)."""
    if plan is None:
        return items
    edits = Path(os.path.abspath(plan["stage"] / "edits"))
    gone = lambda p: Path(os.path.abspath(p)).is_relative_to(edits) and not Path(p).is_file()
    kept = [i for i in items if not any(gone(p) for p in i[2:])]
    given = {Path(os.path.abspath(p)) for i in kept for p in i[2:]}
    more = [("diff", f"{e['path']} (edit)", str(e["target"]), str(e["staged"])) if e["target"].is_file() else
            ("added", f"{e['path']} (edit)", str(e["staged"])) for e in plan["edits"]
            if Path(os.path.abspath(e["staged"])) not in given]
    return [*kept, *more]

def with_results(home, rid, plan, items):
    """On a unit's diff page, the test results in its staging folder are shown when they were made for the unit as it
    is now, and left out with one line when they were not; with none, nothing is said (ADR 0008)."""
    if plan is None or not review_id(rid).endswith("-diff"):
        return items, []
    import history as h
    import shown_results as sr
    return sr.page_items(home, plan, plan["live_dir"], h.manual(home), items)

def batch_items(home, a):
    import batch as bt
    if a.id != f"{a.batch}-diff":
        sys.exit(f"A batch's page is {a.batch}-diff; pass --id {a.batch}-diff.")
    items, ignored, notice = bt.page_items(home, a.batch)
    given = a.items or []
    return ([*items[:1], *given, *items[1:]] if items and items[0][1] == "Callers" else [*given, *items]), ignored, notice

def unit_items(home, a):
    """The page's items for one unit: CALLERS.md first, every staged edit, and the unit's current test results."""
    import callers
    shown, ignored, notice, plan = callers.check_review(home, review_id(a.id))
    import added as ad
    agents = ad.write_for_unit(home, plan)
    items = [*([("doc", "Callers", str(shown))] if shown else []),
             *([("doc", ad.LABEL, str(agents))] if agents else []), *unit_edits(plan, a.items or [])]
    items, stale = with_results(home, a.id, plan, items)
    import cases
    old = cases.leftovers(plan["new"]) if plan and plan.get("new") else []
    return items, ignored, [*notice, *stale, *old]

def refuse_linked_results(home, a):
    """A unit (or a batch's members) whose staging folder holds a link at a results name is refused."""
    import shown_results as sr
    rid = review_id(a.id)
    units = [next((rid[:-len(s)] for s in ("-spec", "-diff") if rid.endswith(s)), rid)]
    if a.batch:
        import batch as bt
        units += list(bt.read_batch(home, a.batch)[1])
    for unit in units:
        if (home / "staging" / unit).is_dir():
            sr.refuse_linked_evidence(home / "staging" / unit)

def cmd_review(a):
    home = Path(a.home).expanduser()
    refuse_linked_results(home, a)
    summary = summary_lines(a.summary)
    import reviews as rv
    rv.check_merge_spec(home, a.id, a.items or [])
    a.items, ignored, notice = batch_items(home, a) if a.batch else unit_items(home, a)
    import history as h
    import shown_results as sr
    a.items, stale = sr.current_given(home, a.items, h.manual(home))
    notice = [*notice, *(s for s in stale if s not in notice)]
    summary = [*summary, *notice]
    shown_paths = [p for _, _, *paths in a.items or [] for p in paths] + ([a.changes] if a.changes else [])
    refuse_source_paths(home, shown_paths)
    refuse_linked_paths(shown_paths, home)
    docs, shown, executable, diffs = build_docs(a.items or [], project_of(home))
    changes = []
    if a.changes:
        try:
            changes = json.loads(must_exist(a.changes, "--changes").read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            sys.exit(f"--changes file is not valid JSON: {e}")
    rid, nonce = review_id(a.id), secrets.token_hex(NONCE_BYTES)
    data = {"id": rid, "round": a.round, "nonce": nonce, "title": a.title, "summary": summary, "docs": docs,
            "changes": changes, "post": None}
    out = review_dir(home, rid) / f"r{a.round}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".feedback.txt").unlink(missing_ok=True)  # feedback on an earlier build of this round is void
    out.write_text(render(data), encoding="utf-8")
    record = {"id": rid, "round": a.round, "nonce": nonce, "files": shown, "executable": executable, "diffs": diffs,
              "title": a.title, "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              **({"batch": a.batch} if a.batch else {}), **({"ignored_notice": ignored} if ignored else {})}
    out.with_suffix(".json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    import shown_results as sr
    sr.keep_shown_copy(home, shown_paths, out.parent / f"r{a.round}-shown")
    if not a.wait:
        print(out)
        if not a.no_open:
            webbrowser.open(out.resolve().as_uri())
        return
    feedback, answered, served = wait_for_feedback(render({**data, "post": "feedback"}), a.timeout, not a.no_open)
    note_times(out.with_suffix(".json"), served, answered)
    if feedback is None:
        sys.exit(f"NO FEEDBACK after {a.timeout}s. Ask the person, or run the review again.")
    out.with_suffix(".feedback.txt").write_text(feedback, encoding="utf-8")
    print(feedback)


def add_review_parser(sub):
    r = sub.add_parser("review")
    r.add_argument("--home", required=True)
    r.add_argument("--id", required=True)
    r.add_argument("--round", type=round_number, default=1)
    r.add_argument("--title", required=True)
    r.add_argument("--summary", nargs=3, required=True, metavar=("CHANGES", "REMOVED", "LOOK_AT"),
                   help="three plain lines: what changes, what is removed, what the person should look at")
    r.add_argument("--doc", nargs=2, action=ReviewItem, const="doc", dest="items", metavar=("LABEL", "PATH"))
    r.add_argument("--diff", nargs=3, action=ReviewItem, const="diff", dest="items", metavar=("LABEL", "OLD", "NEW"))
    r.add_argument("--added", nargs=2, action=ReviewItem, const="added", dest="items", metavar=("LABEL", "NEW"),
                   help="a file that does not exist on the live side yet")
    r.add_argument("--removed", nargs=2, action=ReviewItem, const="removed", dest="items", metavar=("LABEL", "OLD"),
                   help="a file that is going away")
    r.add_argument("--changes")
    r.add_argument("--batch", help="a family staged by `family stage`: every member's rename, rewritten line and "
                   "edit is added to the page")
    r.add_argument("--no-open", action="store_true")
    r.add_argument("--wait", action="store_true", help="serve the page and block until the person submits feedback")
    r.add_argument("--timeout", type=int, default=DEFAULT_WAIT_SECONDS, help="seconds to wait with --wait")
    r.set_defaults(fn=cmd_review)
