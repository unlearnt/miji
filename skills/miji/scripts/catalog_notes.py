"""miji catalog-note: the words of the catalog only a person-facing writer can supply, kept in
MIJIDIR/catalog-notes.json (committed). Python 3 stdlib only; imported by catalog.py and catalog_page.py.

  {"format": 1,
   "skills":      {skill in the manual: {"for", "say", "group", "entry": the history entry it was written against}},
   "groups":      [group names, in the order the page shows them],
   "overlaps":    [{"skills": [two or more skills in the manual, sorted], "reason"}],
   "pending":     {pending skill: {"checked": the note, "date": YYYY-MM-DD, "digest": the skill's digest then}},
   "not_adopted": {pending skill: the reason it stays pending},
   "archived":    {archived skill: the reason it was taken out}}

Every value is one line of text. The file is read with its shape checked, since anyone may edit it.
"""
import json, os, re, sys, tempfile
from datetime import datetime, timezone

import history as h

NOTES_FILE = "catalog-notes.json"
FORMAT = 1
MAX_CHARS = 300
UNGROUPED = "Not described yet"  # the page's heading for skills with no note (catalog_page.py)
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")
MAPS = ("skills", "pending", "not_adopted", "archived")
SKILL_KEYS = {"for", "say", "group", "entry"}
PENDING_KEYS = {"checked", "date", "digest"}

def empty():
    return {"format": FORMAT, "skills": {}, "groups": [], "overlaps": [], "pending": {}, "not_adopted": {},
            "archived": {}}

def is_text(v):
    return isinstance(v, str) and bool(v.strip()) and not CONTROL.search(v)

def entries_ok(value, keys):
    return isinstance(value, dict) and all(isinstance(v, dict) and set(v) == keys and all(map(is_text, v.values()))
                                           for v in value.values())

def shape_problem(data):
    """Why this is not a notes record, or None."""
    if not isinstance(data, dict) or data.get("format") != FORMAT or set(data) - set(empty()):
        return f"it holds {{\"format\": {FORMAT}}} and only {', '.join(sorted(set(empty()) - {'format'}))}"
    full = {**empty(), **data}
    if not entries_ok(full["skills"], SKILL_KEYS) or not entries_ok(full["pending"], PENDING_KEYS):
        return "each note under \"skills\" and \"pending\" holds its fields as lines of text"
    if not all(isinstance(full[k], dict) and all(map(is_text, full[k].values())) for k in ("not_adopted", "archived")):
        return "\"not_adopted\" and \"archived\" map a skill to its reason"
    if not (isinstance(full["groups"], list) and all(map(is_text, full["groups"]))):
        return "\"groups\" is a list of group names"
    if not (isinstance(full["overlaps"], list) and all(
            isinstance(x, dict) and set(x) == {"skills", "reason"} and is_text(x["reason"])
            and isinstance(x["skills"], list) and all(map(is_text, x["skills"])) for x in full["overlaps"])):
        return "\"overlaps\" is a list of {\"skills\", \"reason\"}"
    return None

def read(home):
    """The notes, or empty ones when there is no file yet. A file that cannot be read stops with how to fix it."""
    path = home / NOTES_FILE
    if path.is_symlink():
        sys.exit(f"{NOTES_FILE} in MIJIDIR is a symbolic link; the notes are read only from a file of their own. "
                 "Remove the link, then put back the last good version from git or write the notes again with "
                 "`catalog-note`.")
    if not path.exists():
        return empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{NOTES_FILE} in MIJIDIR cannot be read ({e}). It is committed: put back the last good version "
                 "from git, or remove it and write the notes again with `catalog-note`.")
    problem = shape_problem(data)
    if problem:
        sys.exit(f"{NOTES_FILE} in MIJIDIR: {problem}. Put back the last good version from git, or fix it by hand.")
    return {**empty(), **data}

def replace_file(home, name, text):
    """Write MIJIDIR/<name> whole through a temporary file in MIJIDIR: whatever stood there, a link included, is
    replaced, never written through."""
    try:
        home.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{name}-", suffix=".tmp", dir=home)
    except OSError as e:
        sys.exit(f"{home / name} cannot be written ({e.strerror}): make {home} a folder you can write to, then "
                 f"{run_again(name)}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, home / name)
    except OSError as e:
        os.unlink(tmp)
        sys.exit(f"{home / name} cannot be written ({e.strerror}): remove or rename what is there, then "
                 f"{run_again(name)}.")

def run_again(name):
    """What writes this file again: the same `catalog-note` for the notes, `catalog` for the page."""
    return "run the same `catalog-note` command again" if name == NOTES_FILE else "run `catalog` to write it"

def save(home, data):
    replace_file(home, NOTES_FILE, json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n")

def line(text, what):
    """One line of text for the page: not empty, no control characters, at most MAX_CHARS."""
    text = (text or "").strip()
    if not text:
        sys.exit(f"{what} is empty; give it in words.")
    if CONTROL.search(text):
        sys.exit(f"{what} holds a line break or another control character; give it as one plain line.")
    if len(text) > MAX_CHARS:
        sys.exit(f"{what} is {len(text)} characters long; keep it to {MAX_CHARS}.")
    return text

def known(name, names, what):
    if name not in names:
        shown = ", ".join(sorted(names)) or "none"
        sys.exit(f"{name} is not {what}. Those are: {shown}.")
    return name

def last_change(entries, skill):
    """The last of the complete entries that changed the skill itself; an entry that only edits its files (a caller
    rewrite) does not count."""
    found = [p.name for p, r in entries if r.get("added") == skill or skill in r.get("removed", [])]
    return found[-1] if found else None

def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def group(text, what):
    """A group name: one line, and never the heading the page gives skills with no note."""
    text = line(text, what)
    if text.casefold() == UNGROUPED.casefold():
        sys.exit(f"\"{UNGROUPED}\" is the heading the catalog gives skills with no note yet, so give {what} "
                 "another name.")
    return text

def with_skill(notes, a, home, manual):
    name = known(a.skill, manual, "in the manual")
    note = {"for": line(a.for_, "--for"), "say": line(a.say, "--say"), "group": group(a.group, "--group"),
            "entry": last_change(h.complete_entries(home), name)}
    return {**notes, "skills": {**notes["skills"], name: note}}

def with_groups(notes, groups):
    order = [group(g, "--groups") for g in groups]
    if len(set(order)) != len(order):
        sys.exit("--groups names a group twice; give each once, in the order the page shows them.")
    return {**notes, "groups": order}

def with_overlap(notes, names, reason, manual):
    if len(set(names)) < 2:
        sys.exit("--overlap names two or more different skills in the manual.")
    skills = sorted({known(n, manual, "in the manual") for n in names})
    kept = [x for x in notes["overlaps"] if sorted(x["skills"]) != skills]
    return {**notes, "overlaps": [*kept, {"skills": skills, "reason": line(reason, "--reason")}]}

def with_check(notes, name, text, digests):
    """A pending skill's check note, with the digest it was written against: a change makes it unchecked again."""
    note = {"checked": line(text, "--checked"), "date": today(), "digest": digests[known(name, digests, "pending")]}
    return {**notes, "pending": {**notes["pending"], name: note}}

def with_reason(notes, key, name, reason, names, what):
    return {**notes, key: {**notes[key], known(name, names, what): line(reason, "--reason")}}
