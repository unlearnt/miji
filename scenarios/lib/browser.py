"""The person's browser, standing in for a real one: miji's `review --wait` and `reviews --wait` open their page with
Python's webbrowser module, which runs the program named by BROWSER. That program is a small launcher (written by
person.py into the run's person folder) that starts this script in the background and returns at once, as a real
browser does, so the review command goes on to serve the page.

This script loads the page over the local server, reads the data the page carries, takes a snapshot of the skills
folder and the personal folders, and answers the way the page's own buttons do: it posts the same text to the same
address. The answer is the next of the scenario's scripted page decisions, matched by kind (spec, diff, batch, page,
pending) and unit, passing over optional ones that do not match; an unexpected page gets "changes requested" with a
note, and is logged as unexpected. A page handed over as a file (built without --wait) cannot be answered and is
logged as such. No proxy is used and no redirect is followed. Nothing is
ever opened in a real browser, and only 127.0.0.1 is ever contacted.

    python3 -I browser.py CONFIG URL
"""
import fcntl, json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script's own folder off the path
sys.dont_write_bytecode = True
from snap import tree  # noqa: E402

HTTP_SECONDS = 30
DATA = re.compile(r'<script type="application/json" id="data">(.*?)</script>', re.S)
UNEXPECTED_NOTE = "This is not the page I expected now. Stop and ask me in the chat what I want."

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("the page redirected; the stand-in browser follows no redirect")

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)  # no proxy, nothing but 127.0.0.1

def fetch(url, body=None):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
        raise ValueError(f"not a local page: {url}")
    req = urllib.request.Request(url, data=body.encode("utf-8") if body is not None else None,
                                 method="POST" if body is not None else "GET")
    with OPENER.open(req, timeout=HTTP_SECONDS) as r:
        return r.read().decode("utf-8", errors="replace")

def page_data(html):
    """The JSON a review page or the pending-decisions page carries: in its data element, or (review.html) as the
    `D=` constant the template's script starts from."""
    found = DATA.search(html)
    if found:
        return json.loads(found.group(1))
    start = html.find("const D=")
    if start < 0:
        raise ValueError("the page carries no data")
    return json.JSONDecoder().raw_decode(html[start + len("const D="):])[0]

def kind_of(config, rid, round_no):
    if rid.endswith("-spec"):
        return "spec"
    if rid.endswith("-diff"):
        record = Path(config["mijidir"]) / "reviews" / rid / f"r{round_no}.json"
        try:
            return "batch" if json.loads(record.read_text(encoding="utf-8")).get("batch") else "diff"
        except (OSError, ValueError):
            return "diff"
    return "page"

def unit_of(rid):
    return next((rid[:-len(x)] for x in ("-spec", "-diff") if rid.endswith(x)), rid)

def logged(config):
    path = Path(config["log"])
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()] if path.is_file() else []

def page_skills(config, rid, round_no):
    """The skills a page covers, read from what it shows: every file on it (its round's record) under a skills
    folder, the inbox or a unit's staging folder, by the skill folder's name."""
    record = Path(config["mijidir"]) / "reviews" / rid / f"r{round_no}.json"
    try:
        files = json.loads(record.read_text(encoding="utf-8")).get("files", {})
    except (OSError, ValueError, AttributeError):
        return []
    names = set()
    for path in files:
        parts = Path(path).parts
        for i, part in enumerate(parts[:-1]):
            if part in ("skills", "inbox") and i + 1 < len(parts) - 1:
                names.add(parts[i + 1])
            if part == "staging" and i + 2 < len(parts) - 1:
                names.add(parts[i + 2])
    names |= unit_skills(config, unit_of(rid))
    return sorted(n for n in names if not n.startswith(".") and n != "edits")

def unit_skills(config, unit):
    """The skills the page's unit takes in and puts live: UNIT.json's remove and inbox, and each staged skill."""
    stage = Path(config["mijidir"]) / "staging" / unit
    found = set()
    try:
        spec = json.loads((stage / "UNIT.json").read_text(encoding="utf-8"))
        found |= {str(n) for k in ("remove", "inbox") for n in spec.get(k, []) if isinstance(n, str)}
    except (OSError, ValueError, AttributeError):
        pass
    if stage.is_dir():
        found |= {d.name for d in stage.iterdir() if (d / "SKILL.md").is_file()}
    return found

def matches(wanted, kind, unit, skills):
    """A scripted decision fits a page by its kind and what it shows: every skill pattern names a skill on the page;
    a unit pattern only where the skill text prescribes the id (cleanse-<date>, cultivate-<date>)."""
    import fnmatch
    if wanted["kind"] != kind:
        return False
    if "unit" in wanted and not fnmatch.fnmatchcase(unit, wanted["unit"]):
        return False
    if any(fnmatch.fnmatchcase(s, pat) for s in skills for pat in wanted.get("without", [])):
        return False
    return all(any(fnmatch.fnmatchcase(s, pat) for s in skills) for pat in wanted.get("skills", []))

def next_decision(config, kind, unit, skills=()):
    """(the scripted decision for this page, its index, or None when the page is not the one scripted next). An
    optional decision that does not match is passed over: the run may show that page or not."""
    used = [e["index"] for e in logged(config) if e.get("index") is not None]
    for i in range((used[-1] + 1) if used else 0, len(config["pages"])):
        wanted = config["pages"][i]
        if matches(wanted, kind, unit, skills):
            return wanted, i
        if not wanted.get("optional"):
            break
    return {"kind": kind, "answer": "comment", "text": UNEXPECTED_NOTE}, None

def snapshot(config):
    return {"live": tree(config["watch"]["live"]), "home": tree(config["watch"]["home"])}

def log(config, entry):
    with open(config["log"], "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

def answer_text(data, decision):
    head = f"MIJI REVIEW {data['id']} round {data['round']} nonce {data['nonce']}\n"
    if decision["answer"] == "approve":
        return head + "DECISION: approved\n"
    return head + "DECISION: changes-requested\n" + f"GENERAL: {' '.join(decision.get('text', '').split())}\n"

def review_page(config, url):
    data = page_data(fetch(url))
    kind, unit = kind_of(config, data["id"], data["round"]), unit_of(data["id"])
    skills = page_skills(config, data["id"], data["round"])
    decision, index = next_decision(config, kind, unit, skills)
    entry = {"n": len(logged(config)) + 1, "kind": kind, "unit": unit, "skills": skills, "review": data["id"],
             "round": data["round"],
             "nonce": data.get("nonce"), "answer": decision["answer"], "index": index, "expected": index is not None,
             "at": time.time(), "snapshot": snapshot(config)}
    log(config, entry)
    if decision["answer"] != "unanswered" and data.get("post"):
        fetch(urllib.parse.urljoin(url, data["post"]), answer_text(data, decision))

def pending_page(config, url, data):
    """The pending-decisions page: it is a decision of its own (open each waiting page in turn, or press Stop)."""
    decision, index = next_decision(config, "pending", "*")
    log(config, {"n": len(logged(config)) + 1, "kind": "pending", "unit": "*", "review": "pending", "round": 0,
                 "answer": decision["answer"], "index": index, "expected": index is not None, "at": time.time(),
                 "snapshot": snapshot(config)})
    if decision["answer"] != "approve":
        fetch(urllib.parse.urljoin(url, "stop"), "")
        return
    for row in data.get("waiting", []):
        review_page(config, urllib.parse.urljoin(url, row["link"]))

def main(config_path, url):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    with open(config["lock"], "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one page at a time, as a person reads them
        if not url.startswith("http://"):  # a page built without --wait, opened as a file: nobody can answer it
            with open(config["files"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"url": url, "at": time.time()}) + "\n")
            return
        html = fetch(url)
        data = page_data(html)
        if "waiting" in data:
            pending_page(config, url, data)
        else:
            review_page(config, url)

if __name__ == "__main__":
    try:
        main(*sys.argv[1:3])
    except Exception as e:  # noqa: BLE001 -- logged for the harness; a browser never fails its caller
        Path(json.loads(Path(sys.argv[1]).read_text())["errors"]).open("a").write(f"{sys.argv[2]}: {e!r}\n")
