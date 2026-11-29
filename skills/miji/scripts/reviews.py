"""miji reviews: one page listing every decision waiting for the person. Python 3 stdlib only.

Imported by organizer.py, which provides the `reviews` command. All state is in MIJIDIR/reviews/<review id>/:
a review is waiting for the person when its latest round has no feedback, and its unit waits on the agent when
that feedback asks for changes. Nothing depends on a server that is no longer running.
"""
import json, os, re, secrets, sys, time, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import organizer as o

INDEX_TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "reviews.html"
INDEX = "index.html"
PLAIN_ID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
DECISIONS = ("approved", "changes-requested")
STAMP = "%Y-%m-%dT%H:%M:%SZ"
DEFAULT_GRACE_SECONDS = 20

# ---------- what is waiting ----------

def decision_of(fb):
    if not fb.is_file():
        return None
    lines = [l.strip() for l in fb.read_text(encoding="utf-8", errors="replace").splitlines()]
    return next((l.split(":", 1)[1].strip() for l in lines if l.startswith("DECISION:")), "unknown")

def unit_of(rid):
    return next((rid[:-len(s)] for s in o.REVIEW_SUFFIXES if rid.endswith(s)), rid)

def kind_of(home, rid):
    if rid.endswith("-spec"):
        return "spec"
    if rid.endswith("-diff"):
        return "diff"
    try:
        kind = json.loads((home / "staging" / rid / "UNIT.json").read_text(encoding="utf-8")).get("kind")
    except (OSError, ValueError, AttributeError):
        return "candidates"  # a page that belongs to no unit, such as miji-cultivate's list of finds
    return "archive list" if kind == "archive" else str(kind)

def review_state(home, folder):
    """The latest round of one review: what it is, when it was built, and the person's decision, if any."""
    rounds = o.review_rounds(folder)
    if not rounds:
        return None
    n = max(rounds)
    try:
        record = json.loads(rounds[n].read_text(encoding="utf-8"))
    except ValueError:
        record = {}
    record = record if isinstance(record, dict) else {}
    built = record.get("built") or datetime.fromtimestamp(rounds[n].stat().st_mtime, timezone.utc).strftime(STAMP)
    rid = folder.name
    unit_review = rid.endswith(o.REVIEW_SUFFIXES)
    return {"review": rid, "unit": unit_of(rid), "title": str(record.get("title") or rid), "kind": kind_of(home, rid),
            "round": n, "built": str(built), "nonce": record.get("nonce"), "link": f"{rid}/r{n}.html",
            "decision": decision_of(folder / f"r{n}.feedback.txt"),
            "staged": not unit_review or (home / "staging" / unit_of(rid)).is_dir()}

def all_reviews(home):
    root = home / "reviews"
    folders = sorted(p for p in root.iterdir() if p.is_dir() and not p.is_symlink() and PLAIN_ID.fullmatch(p.name)) \
        if root.is_dir() else []
    return [s for s in (review_state(home, f) for f in folders) if s]

def waiting(states):
    """Reviews waiting for the person. The reviews of a unit whose staging folder is gone (abandoned) are not:
    they are leftovers the agent may remove."""
    return [s for s in states if s["decision"] is None and s["staged"]]

def leftovers(states):
    return [s["review"] for s in states if not s["staged"]]

def on_agent(states):
    return [s for s in states if s["decision"] == "changes-requested"]

def unit_wait(waits, unit):
    """The review of this unit waiting for the person (the most recently built), or None."""
    mine = sorted((s for s in waits if s["unit"] == unit), key=lambda s: s["built"])
    return {"review": mine[-1]["review"], "round": mine[-1]["round"], "since": mine[-1]["built"]} if mine else None

# ---------- a merge's spec accounts for what it absorbs ----------

ABSORBED = re.compile(r"^#{2,}\s+Absorbed:\s*(\S+)\s*$", re.M)
ACCOUNT_WORDS = ("kept", "dropped", "contradicts")

def accounted(text):
    """{skill: rows} of each `## Absorbed: <skill>` section's table, without its header and separator rows. A
    section runs to the next heading of its level or higher, so a `###` sub-heading inside it is fine; anything in
    a code fence does not count."""
    text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", text, flags=re.M | re.S)
    found = {}
    for m in ABSORBED.finditer(text):
        level = len(m.group(0)) - len(m.group(0).lstrip("#"))
        end = re.search(rf"^#{{1,{level}}}\s", text[m.end():], re.M)
        body = text[m.end():m.end() + end.start()] if end else text[m.end():]
        rows = [l.strip() for l in body.splitlines() if l.strip().startswith("|")]
        found[m.group(1)] = rows[2:] if len(rows) > 1 and set(rows[1]) <= set("|-: ") else []
    return found

def unaccounted(stage, spec):
    """The skills a merge takes in that SPEC.md in its staging folder does not account for."""
    path = stage / "SPEC.md"
    tables = accounted(path.read_text(encoding="utf-8", errors="replace") if path.is_file() else "")
    good = lambda rows: rows and all(any(w in r.lower() for w in ACCOUNT_WORDS) for r in rows)
    return [n for n in [*spec.get("remove", []), *spec.get("inbox", [])] if not good(tables.get(n, []))]

ACCOUNTING_FORM = ("For each skill the merge removes, add a section `## Absorbed: <skill>` with a table of every job "
                   "and every rule or guardrail in it, each marked kept (where), dropped (why) or contradicts (the "
                   "person's answer, quoted).")

def check_merge_spec(home, rid, items):
    """A merge's spec page is built only when SPEC.md has, for each skill the merge removes, a table of its jobs
    and rules, each marked kept, dropped or contradicts. Whether the table is complete is the agent's to answer
    for; it must have read each absorbed skill in full."""
    unit = rid[:-len("-spec")] if rid.endswith("-spec") else None
    try:
        spec = json.loads((home / "staging" / unit / "UNIT.json").read_text(encoding="utf-8")) if unit else {}
    except (OSError, ValueError):
        spec = {}
    if not isinstance(spec, dict) or spec.get("kind") != "merge":
        return
    missing = unaccounted(home / "staging" / unit, spec)
    if missing:
        sys.exit(f"{home / 'staging' / unit / 'SPEC.md'} does not account for {', '.join(missing)}. {ACCOUNTING_FORM}")

# ---------- the pages ----------

def index_data(states, served):
    rows = [{**{k: s[k] for k in ("review", "unit", "title", "kind", "round", "built")},
             "link": f"{s['review']}/" if served else s["link"]} for s in waiting(states)]
    agent = [{k: s[k] for k in ("unit", "review", "round", "built")} for s in on_agent(states)]
    return {"served": served, "waiting": rows, "on_agent": agent, "leftovers": leftovers(states),
            "written": datetime.now(timezone.utc).strftime(STAMP)}

def render_index(data):
    """Data goes in as JSON with every `<` escaped, and the page puts it on screen as text only."""
    return INDEX_TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data).replace("<", "\\u003c"))

def served_page(folder, n):
    """A built page, set to post its answer to this server and to link back to the index. A page built from an
    older template is served as it is, and then copies the answer for the chat instead of posting it."""
    html = (folder / f"r{n}.html").read_text(encoding="utf-8")
    prefix, suffix = o.TEMPLATE.read_text(encoding="utf-8").split("__DATA__")
    if html.startswith(prefix) and html.endswith(suffix):
        try:
            data = json.loads(html[len(prefix):len(html) - len(suffix)])
        except ValueError:
            data = None
        if isinstance(data, dict):
            return o.render({**data, "post": "feedback", "back": "../"})
    return html

def feedback_problem(state, body):
    lines = [l.strip() for l in body.splitlines() if l.strip()]
    head = f"MIJI REVIEW {state['review']} round {state['round']} nonce {state['nonce']}"
    if not state["nonce"] or not lines or lines[0] != head:
        return "This answer is not for the latest build of this review. Reload the page from the index."
    if len(lines) < 2 or lines[1] not in [f"DECISION: {d}" for d in DECISIONS]:
        return "This answer has no decision."
    return None

def save_feedback(fb, body):
    """Written the moment it arrives, so an answer survives the command being stopped."""
    tmp = fb.with_name(fb.name + ".tmp")
    tmp.write_text(body, encoding="utf-8")
    os.replace(tmp, fb)

# ---------- the server ----------

def make_handler(home, token, waits, answered, stopped, index_html, served, busy):
    """Every request reads the review's state from disk again, so an answer given another way (in chat) or a round
    rebuilt meanwhile is seen."""
    prefix = f"/{token}/"
    fresh = lambda rid: review_state(home, home / "reviews" / rid) or waits[rid]

    class Handler(BaseHTTPRequestHandler):
        timeout = o.IDLE_SOCKET_SECONDS

        def log_message(self, *args):
            pass

        def reply(self, code, body=b"", ctype="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def rest(self):
            return self.path[len(prefix):] if self.path.startswith(prefix) else None

        def do_GET(self):
            rest = self.rest()
            if rest == "":
                return self.reply(200, index_html, "text/html; charset=utf-8")
            if rest == "status":
                status = {r: answered[r][0] if r in answered else fresh(r)["decision"] or "waiting" for r in waits}
                return self.reply(200, json.dumps(status).encode(), "application/json")
            rid = rest[:-1] if rest and rest.endswith("/") else None
            if rid not in waits:  # only the names of waiting reviews, so no other path can be reached
                return self.reply(404)
            served.setdefault(rid, o.now_stamp())
            page = served_page(home / "reviews" / rid, fresh(rid)["round"])
            self.reply(200, page.encode("utf-8"), "text/html; charset=utf-8")

        def do_POST(self):
            busy.append(self)  # the server does not stop while an answer is being saved and replied to
            try:
                self.answer_post()
            finally:
                busy.remove(self)

        def answer_post(self):
            rest = self.rest()
            if rest == "stop":
                stopped.append(True)
                return self.reply(204)
            rid = rest[:-len("/feedback")] if rest and rest.endswith("/feedback") else None
            length = self.headers.get("Content-Length") or ""
            size = int(length) if length.isdigit() else 0
            if rid not in waits:
                return self.reply(404)
            if not 0 < size <= o.MAX_FEEDBACK_BYTES:
                return self.reply(400)
            body = self.rfile.read(size).decode("utf-8", errors="replace")
            now = fresh(rid)
            fb = home / "reviews" / rid / f"r{now['round']}.feedback.txt"
            if rid in answered or fb.exists():
                return self.reply(409, b"This review already has an answer.")
            problem = feedback_problem(now, body)
            if problem:
                return self.reply(409, problem.encode())
            save_feedback(fb, body)
            o.note_times(fb.with_name(f"r{now['round']}.json"), served.get(rid), o.now_stamp())
            answered[rid] = (body.split("DECISION:", 1)[1].split()[0], body)
            self.reply(204)

    return Handler

def serve(home, states, timeout, should_open, grace=DEFAULT_GRACE_SECONDS):
    """One server on 127.0.0.1, one random token: the index at /<token>/ and each waiting review at
    /<token>/<review id>/. It stops when every review has an answer, the person stops it, or time runs out."""
    token, answered, stopped, served, busy = secrets.token_urlsafe(16), {}, [], {}, []
    waits = {s["review"]: s for s in waiting(states)}
    index_html = render_index(index_data(states, True)).encode("utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(home, token, waits, answered, stopped, index_html, served,
                                                                      busy))
    server.daemon_threads, server.timeout = True, 1  # one slow or idle connection never holds up the others
    done = lambda: all(r in answered or decision_of_latest(home, r) for r in waits)
    url = f"http://127.0.0.1:{server.server_port}/{token}/"
    print(f"Reviews page ({len(waits)} waiting), serving up to {timeout // o.SECONDS_PER_MINUTE} min: {url}", flush=True)
    if not (should_open and webbrowser.open(url)):
        print("No browser was opened from here. Give the person this URL.", flush=True)
    deadline = time.monotonic() + timeout
    try:
        while not stopped and not done() and time.monotonic() < deadline:
            server.handle_request()
        # Every review answered: stay up a little, so the last page's link back to the list still works.
        until = time.monotonic() + (grace if done() else 0)
        while time.monotonic() < until and not stopped:
            server.handle_request()
        finish = time.monotonic() + o.IDLE_SOCKET_SECONDS
        while busy and time.monotonic() < finish:  # a reply still going out is sent before the process ends
            time.sleep(0.05)
    finally:
        server.server_close()
    return waits, answered, bool(stopped)

def decision_of_latest(home, rid):
    state = review_state(home, home / "reviews" / rid)
    return state and state["decision"]

def write_index(home):
    states = all_reviews(home)
    (home / "reviews").mkdir(parents=True, exist_ok=True)
    index = home / "reviews" / INDEX
    index.write_text(render_index(index_data(states, False)), encoding="utf-8")
    return index, states

def cmd_reviews(a):
    import confined
    if a.no_open:
        confined.refuse("--no-open (a page built without being shown to the person's browser)")
    confined.check_browser()
    home = Path(a.home).expanduser()
    index, states = write_index(home)
    if not a.wait:
        print(index)
        if not a.no_open:
            webbrowser.open(index.resolve().as_uri())
        return
    if not waiting(states):
        print(f"No review is waiting for the person. Index: {index}")
        return
    waits, answered, stopped = serve(home, states, a.timeout, not a.no_open, a.grace)
    write_index(home)
    for _, text in answered.values():
        print(text.rstrip("\n") + "\n")
    still = sum(not decision_of_latest(home, r) for r in waits)
    why = " The person stopped for now." if stopped else " The wait timed out." if still else ""
    print(f"{still} review{'' if still == 1 else 's'} still waiting.{why}")

# ---------- a decision given in chat ----------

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
    home, rid = Path(a.home).expanduser(), o.review_id(a.id)
    record = o.review_dir(home, rid) / f"r{a.round}.json"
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
    fb = record.with_name(f"r{a.round}.feedback.txt")
    if fb.exists():
        set_aside_hand_saved(fb, a.decision)
    note = [f"GENERAL: {' '.join(a.note.split())}"] if a.note else []
    lines = [f"MIJI REVIEW {rid} round {a.round} nonce {nonce}", f"DECISION: {a.decision}", "SOURCE: chat", *note]
    fb.write_text("\n".join(lines) + "\n", encoding="utf-8")
    o.note_times(record, None, o.now_stamp())
    print(fb.read_text(encoding="utf-8"), end="")

def add_feedback_parser(sub):
    f = sub.add_parser("feedback", help="record a decision the person gave in chat for a built review page")
    f.add_argument("--home", required=True)
    f.add_argument("--id", required=True)
    f.add_argument("--round", type=o.round_number, required=True)
    f.add_argument("--decision", required=True, choices=("approved", "changes-requested"))
    f.add_argument("--note", help="the person's general note; only with changes-requested")
    f.set_defaults(fn=cmd_feedback)

def add_reviews_parser(sub):
    r = sub.add_parser("reviews", help="one page listing every review waiting for the person")
    r.add_argument("--home", required=True)
    r.add_argument("--wait", action="store_true", help="serve the index and every waiting review until answered")
    r.add_argument("--timeout", type=int, default=o.DEFAULT_WAIT_SECONDS, help="seconds to wait with --wait")
    r.add_argument("--grace", type=int, default=DEFAULT_GRACE_SECONDS,
                   help="seconds to keep serving after the last answer, so its link back to the list works")
    r.add_argument("--no-open", action="store_true")
    r.set_defaults(fn=cmd_reviews)
