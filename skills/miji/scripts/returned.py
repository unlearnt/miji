"""miji returned: skills that come back after a unit took them out, and the person's standing answers about them
(ADR 0007). Python 3 stdlib only; imported by organizer.py (the `standing` command), scan.py, apply.py and
sources.py (`original-diff --returned`).

A tool that regenerates its own skills puts back what miji merged away, archived or renamed. A pending live skill
whose name a complete entry took out has come back: unchanged when its digest is the one that entry recorded.
MIJIDIR/standing.json is committed: {"format": 1, "answers": [{"skills": [...], "question": <the question asked>,
"approved_in_chat": <the person's answer>, "recorded": <time>}]}, each answer saying that these skills are removed again whenever they come back
unchanged. It never covers a changed skill.
"""
import json, os, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

import flow as fl
import history as h
import organizer as o

STANDING_FILE = "standing.json"
FORMAT = 1
DECISIONS = {"merge": "merged into {}", "adoption": "adopted as {}", "archive": "archived"}

# ---------- what came back ----------

def removals(home):
    """{skill: {entry, decision, into, digest, removed_in, copy}}: for each skill a complete unit took out of the
    skills folder or the inbox under a name it did not put back (unless a later entry put that name live again),
    what was decided about it (`entry`, `decision`, the skill it went `into`), and the version last taken out
    (`digest`, and its `copy` in the entry `removed_in`). Archiving a returned copy again repeats the earlier
    decision, so that decision is carried forward however many times the skill comes back."""
    found = {}
    for entry, r in h.complete_entries(home):
        added = r.get("added")
        found.pop(added, None)
        if r["kind"] not in DECISIONS:
            continue
        repeated = repeated_in(entry, r)
        for name, copy in [*((n, f"before/skills/{n}") for n in r.get("removed", [])),
                           *((n, f"before/inbox/{n}") for n in r.get("inbox", []))]:
            digest = r.get("skills_before", {}).get(name) or inbox_digest(entry, copy)
            if name == added or not digest:
                continue
            last = {"digest": digest, "removed_in": entry.name, "copy": copy}
            first = found[name] if name in repeated and name in found else \
                {"entry": entry.name, "decision": DECISIONS[r["kind"]].format(added), "into": added}
            found[name] = {**first, **last}
    return found

def repeated_in(entry, r):
    """The skills an entry's approval says it removed again as returned. ENTRY.json is committed, so anyone may have
    edited it: an approval of another shape stops the command, naming the file."""
    approval = r.get("approval")
    found = approval.get("returned", []) if isinstance(approval, dict) else [] if approval is None else None
    if not isinstance(found, list) or not all(isinstance(x.get("skill"), (str, type(None)))
                                              for x in found if isinstance(x, dict)):
        sys.exit(f"{entry / h.ENTRY_FILE}: \"approval\" is an object whose \"returned\" lists {{\"skill\": <name>, ...}}; "
                 "it holds something else. It is committed: put back the last good version from git.")
    return {x.get("skill") for x in found if isinstance(x, dict)}

def known_digests(home, name, r):
    """The version last taken out, and each earlier version of it that a unit's edit replaced while it was pending
    (a caller rewritten by a rename): a tool that puts back its own text has put back the same skill, unchanged."""
    known = {r["digest"]}
    pairs = [(x.get("touched_before", {}).get(name), x.get("touched_after", {}).get(name))
             for _, x in h.complete_entries(home)]
    grown = True
    while grown:
        new = {b for b, a in pairs if a in known and b and b not in known}
        known, grown = known | new, bool(new)
    return known

def inbox_digest(entry, copy):
    folder = entry / copy
    return o.skill_digest(folder) if copy.startswith("before/inbox/") and (folder / "SKILL.md").is_file() else None

def described(r, manual):
    """The decision as it reads now: what was decided, and, when the skill it went into has left the manual
    since, that too."""
    into = r.get("into")
    return r["decision"] + (f"; {into} is no longer in the manual" if into and into not in manual else "")

def where_to_fold(r, manual):
    into = r.get("into")
    if into and into in manual:
        return f"fold what is worth having into {into} as an improvement"
    return (f"nothing it went into is in the manual now ({described(r, manual)}): ask the person which skill, if "
            "any, should take what is new, and fold that in as an improvement; otherwise")

def annotate(home, live):
    """Mark each pending live skill that came back; returns how many did."""
    found, manual = removals(home), h.manual(home)
    count = 0
    for s in live.values():
        r = None if s["own"] or s["in_manual"] else found.get(s["folder"])
        if r:
            s["returned"] = {"entry": r["entry"], "decision": described(r, manual),
                             "unchanged": s["hash"] in known_digests(home, s["folder"], r)}
            count += 1
    return count

def returned_skills(home, plan):
    """Each skill this archive removes, checked to be a returned, unchanged skill against the history."""
    if plan["inbox"] or plan["edits"]:
        sys.exit('An archive marked "returned": true removes only live skills that came back, and edits nothing.')
    found, manual, out = removals(home), h.manual(home), []
    for d in plan["removes"]:
        r = found.get(d.name)
        if not r:
            sys.exit(f"{d.name} did not come back: no complete unit took it out. Archive it through its own page.")
        if o.skill_digest(d) not in known_digests(home, d.name, r):
            sys.exit(f"{d.name} came back changed since {r['removed_in']} ({described(r, manual)}). A changed "
                     "skill is an update: transform it, show what its author changed (`organizer.py original-diff "
                     f"--returned {d.name}`), {where_to_fold(r, manual)} archive the copy on its page.")
        out.append({"skill": d.name, "entry": r["entry"], "decision": r["decision"]})
    return out

def chat_approval(home, plan, quote):
    """Nothing new is decided, so a yes in chat repeats what an earlier unit decided."""
    found = returned_skills(home, plan)
    return {"kind": "chat", "quote": quote, "returned": found,
            "repeats": "; ".join(f"{x['skill']} {x['decision']} in {x['entry']}" for x in found)}

def standing_approval(home, plan):
    """No question at all: every skill is returned, unchanged and covered by a standing answer."""
    if plan["kind"] != "archive" or not plan["returned"]:
        sys.exit('--standing applies only an archive marked "returned": true in UNIT.json.')
    found = returned_skills(home, plan)
    answers = read_standing(home)["answers"]
    cover = {x["skill"]: next((a for a in answers if x["skill"] in a["skills"]), None) for x in found}
    missing = sorted(k for k, a in cover.items() if a is None)
    if missing:
        sys.exit(f"No standing answer covers {', '.join(missing)}: ask the person (a yes in chat covers this "
                 "archive), and ask once whether such copies should be removed without asking from now on.")
    used = [a for i, a in enumerate(answers) if a in cover.values() and a not in answers[:i]]
    return {"kind": "standing", "answers": used, "returned": found,
            "repeats": "; ".join(f"{x['skill']} {x['decision']} in {x['entry']}" for x in found)}

def standing_report(approval):
    """What to tell the person after a standing answer removed skills, with how to undo the answer. The unit is live
    by now, so nothing here may raise: a skill no answer names is reported without one."""
    lines = []
    for x in approval.get("returned", []):
        answer = next((a for a in approval.get("answers", []) if x["skill"] in a.get("skills", [])), None)
        said = (f" under the standing answer of {answer.get('recorded')} (\"{answer.get('approved_in_chat')}\")"
                if answer else " under a standing answer")
        lines.append(f"{x['skill']} came back unchanged and was removed again{said}. If it was put back on purpose, "
                     f"drop the answer with `organizer.py standing remove --home MIJIDIR --live LIVE --skill {x['skill']}` "
                     "and restore it.")
    return " ".join(lines)

# ---------- the standing answers ----------

def standing_problem(data):
    if not isinstance(data, dict) or set(data) != {"format", "answers"} or data["format"] != FORMAT:
        return f'it holds {{"format": {FORMAT}, "answers": [...]}}'
    good = lambda a: (isinstance(a, dict) and set(a) == {"skills", "question", "approved_in_chat", "recorded"}
                      and isinstance(a["skills"], list) and a["skills"]
                      and all(isinstance(n, str) and o.valid_skill_name(n) for n in a["skills"])
                      and len(set(a["skills"])) == len(a["skills"])
                      and fl.answer_ok({"question": a["question"], "answer": a["approved_in_chat"]})
                      and isinstance(a["recorded"], str))
    if not isinstance(data["answers"], list) or not all(good(a) for a in data["answers"]):
        return ('each answer is {"skills": [skill names], "question": <the question asked>, "approved_in_chat": '
                '<the person\'s answer>, '
                '"recorded": <time>}')
    return None

def read_standing(home):
    path = home / STANDING_FILE
    if not path.exists():
        return {"format": FORMAT, "answers": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{path} is not valid JSON ({e}). It is committed: put back the last good version from git.")
    problem = standing_problem(data)
    if problem:
        sys.exit(f"{path}: {problem}. It is committed: put back the last good version from git.")
    return data

def write_standing(home, data):
    fd, tmp = tempfile.mkstemp(prefix=".standing-", suffix=".tmp", dir=home)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    os.replace(tmp, home / STANDING_FILE)

def cmd_standing(a):
    home = Path(a.home).expanduser()
    data = read_standing(home)
    names = [o.plain_name(n, "--skill") for n in a.skill or []]
    if a.standing_cmd == "add":
        own = sorted(set(names) & o.OWN_SKILLS)
        never = sorted(set(names) - set(removals(home)) - o.OWN_SKILLS)
        if own:
            sys.exit(f"{', '.join(own)}: miji's own tools, never removed by a unit.")
        if never:
            sys.exit(f"{', '.join(never)}: never taken out by a unit (or back in the manual since). A standing "
                     "answer covers skills a unit merged away, archived or renamed.")
        said = fl.answered(a.question, a.approved_in_chat, "A standing answer")
        answer = {"skills": sorted(set(names)), "question": said["question"], "approved_in_chat": said["answer"],
                  "recorded": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        data = {**data, "answers": [*data["answers"], answer]}
    elif a.standing_cmd == "remove":
        covered = {n for x in data["answers"] for n in x["skills"]}
        if set(names) - covered:
            sys.exit(f"No standing answer covers {', '.join(sorted(set(names) - covered))}.")
        kept = [{**x, "skills": [n for n in x["skills"] if n not in names]} for x in data["answers"]]
        data = {**data, "answers": [x for x in kept if x["skills"]]}
    if a.standing_cmd != "list":
        write_standing(home, data)
    json.dump(data, sys.stdout, indent=1, ensure_ascii=False)
    print()

def cmd_returned_diff(a):
    """What the author changed: the returned live skill against the version the unit took out."""
    import sources
    home = Path(a.home).expanduser()
    if not a.live:
        sys.exit("--returned needs --live LIVE, where the returned skill is.")
    name = o.plain_name(a.returned, "--returned")
    r = removals(home).get(name)
    current = Path(a.live).expanduser() / name
    if not r or not (current / "SKILL.md").is_file():
        sys.exit(f"{name} is not a skill that came back: no complete unit took it out, or it is not live now.")
    sources.print_tree_diff(home / "history" / r["removed_in"] / r["copy"], current, unstamp=True)

def add_standing_parser(sub):
    p = sub.add_parser("standing", help="the person's standing answers: skills removed again when they come back")
    s = p.add_subparsers(dest="standing_cmd", required=True)
    for cmd in ("add", "list", "remove"):
        c = s.add_parser(cmd)
        c.add_argument("--home", required=True)
        c.add_argument("--live", required=True)
        if cmd != "list":
            c.add_argument("--skill", action="append", required=True)
        if cmd == "add":
            c.add_argument("--approved-in-chat", metavar="QUOTE", required=True, help="the person's answer")
            c.add_argument("--question", help="the question you asked them, in one line")
        c.set_defaults(fn=cmd_standing, **({"skill": None} if cmd == "list" else {}))
