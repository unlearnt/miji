"""miji observations: short notes that a skill did badly in real use, recorded by log_use.py --note in
MIJIDIR/local/observations.jsonl (personal: never committed, never sent anywhere). Python 3 stdlib only.

Imported by organizer.py (the `observations` command), scan.py (open counts) and apply.py (an improvement's
"addresses"). The file only grows: an observation is {ts, skill, note, id}; addressing one appends
{id, addressed_by: <history entry>}. The history records the ids an entry addressed, never a note.
"""
import json, sys
from pathlib import Path

import organizer as o

OBSERVATIONS = "observations.jsonl"
ADDRESSABLE_KINDS = ("adoption", "merge", "improvement")  # the units that write a skill

def path_of(home):
    return Path(home) / o.LOCAL / OBSERVATIONS

REMINDER = ("A note stays on this machine. A spec, or anything else written from one, is about the skill's "
            "instruction and never copies the note's words.")
REFUSED = ("an earlier version of the logger refused a note holding a backtick or $(; record it again as one "
           "plain line about the instruction")

def read_refused(home):
    """{skill: how many notes the logger refused}."""
    path, counts = path_of(home), {}
    for line in (path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict) and e.get("refused") and isinstance(e.get("skill"), str):
            counts[e["skill"]] = counts.get(e["skill"], 0) + 1
    return counts

def read_all(home):
    """{id: {id, skill, date, note, addressed_by}} in the order recorded; lines that are not entries (a refused
    note among them) are skipped."""
    path, found = path_of(home), {}
    for line in (path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []):
        try:
            e = json.loads(line)
            if not isinstance(e, dict) or not isinstance(e.get("id"), str):
                continue
            if "addressed_by" in e:
                if e["id"] in found:
                    found[e["id"]]["addressed_by"] = str(e["addressed_by"])
            elif isinstance(e.get("skill"), str) and isinstance(e.get("note"), str):
                found[e["id"]] = {"id": e["id"], "skill": e["skill"], "date": str(e.get("ts", ""))[:10],
                                  "note": e["note"], "addressed_by": None}
        except ValueError:
            continue
    return found

def renamed(home):
    """{old name: name now} for skills a complete unit put live under another name (an adoption as fa-<name>, a
    merge), followed to the latest name, so an observation follows its skill."""
    import history as h
    step = {}
    for _, r in h.complete_entries(home):
        new = r.get("added")
        for old in (*r.get("removed", []), *r.get("inbox", [])):
            if new and old != new:
                step[old] = new
    out = {}
    for old in step:
        name, seen = step[old], {old}
        while name in step and name not in seen:
            seen.add(name)
            name = step[name]
        out[old] = name
    return out

def names_now(home, names):
    """The given names plus every earlier name the history renamed into one of them."""
    return set(names) | {old for old, new in renamed(home).items() if new in names}

def open_counts(home):
    """{skill: number of open observations}."""
    counts = {}
    for e in read_all(home).values():
        if not e["addressed_by"]:
            counts[e["skill"]] = counts.get(e["skill"], 0) + 1
    return counts

def annotate(home, skills):
    """Each present skill's open observations (by its folder or its name); returns their total."""
    counts, total, earlier = open_counts(home), 0, renamed(home)
    for s in skills:
        if s.get("status") == "removed":
            continue
        own = {s["folder"], s.get("name") or s["folder"]}
        names = own | ({old for old, new in earlier.items() if new in own} if s.get("where") == "live" else set())
        s["observations_open"] = sum(counts.get(n, 0) for n in names)
        total += s["observations_open"]
    return total

# ---------- the observations command ----------

def listing(home, skill=None, every=False):
    """Open observations per skill (and, with `every`, those addressed); a skill's earlier names count as it."""
    names = names_now(home, {skill}) if skill else None
    found = [e for e in read_all(home).values() if names is None or e["skill"] in names]
    skills = {}
    for e in found:
        if e["addressed_by"] and not every:
            continue
        row = skills.setdefault(skill or e["skill"], {"open": 0, "addressed": 0, "observations": []})
        row["addressed" if e["addressed_by"] else "open"] += 1
        shown = {k: e[k] for k in ("id", "date", "note")}
        row["observations"].append({**shown, "addressed_by": e["addressed_by"]} if every else shown)
    refused = {k: n for k, n in read_refused(home).items() if names is None or k in names}
    for k, n in refused.items():
        row = skills.setdefault(skill or k, {"open": 0, "addressed": 0, "observations": []})
        row.update(refused=row.get("refused", 0) + n, why_refused=REFUSED)
    addressed = sum(1 for e in found if e["addressed_by"])
    # The one command that shows a note's words: the reminder goes with them, and only when there are some.
    return {**({"reminder": REMINDER} if skills else {}), "skills": skills,
            "counts": {"open": len(found) - addressed, "addressed": addressed, "refused": sum(refused.values())}}

def cmd_observations(a):
    if a.skill is not None and not o.valid_skill_name(a.skill):
        sys.exit(f"--skill '{a.skill}' is not a skill name.")
    json.dump(listing(Path(a.home).expanduser(), a.skill, a.all), sys.stdout, indent=1, ensure_ascii=False)
    print()

def add_observations_parser(sub):
    p = sub.add_parser("observations", help="open observations per skill, recorded on this machine")
    p.add_argument("--home", required=True)
    p.add_argument("--skill", help="only this skill")
    p.add_argument("--all", action="store_true", help="also those already addressed")
    p.set_defaults(fn=cmd_observations)

# ---------- addressed by a unit ----------

def check_addresses(home, plan, addresses):
    """The ids a unit's UNIT.json says it addresses: each an open observation recorded on this machine for the
    skill the unit puts live or one it replaces. Returns them (an empty list when the unit names none)."""
    if addresses is None:
        return []
    where = plan["unit"]
    if not isinstance(addresses, list) or not all(isinstance(i, str) for i in addresses):
        sys.exit(f'{where}: "addresses" is a list of observation ids, from `observations`.')
    if not addresses:
        sys.exit(f'{where}: "addresses" lists no id; leave it out when the unit addresses no observation.')
    if plan["kind"] not in ADDRESSABLE_KINDS:
        article = "an" if plan["kind"][0] in "aeiou" else "a"
        sys.exit(f'{where}: {article} {plan["kind"]} addresses no observation (an adoption, a merge or an '
                 'improvement may); take "addresses" out.')
    twice = sorted({i for i in addresses if addresses.count(i) > 1})
    if twice:
        sys.exit(f'{where}: {", ".join(twice)} listed twice under "addresses".')
    found = read_all(home)
    skills = names_now(home, {plan["new"].name, *(d.name for d in plan["removes"]), *(p.name for p in plan["inbox"])})
    for i in addresses:
        e = found.get(i)
        if e is None:
            sys.exit(f"{where}: {i} is not an observation recorded on this machine (see `observations`).")
        if e["skill"] not in skills:
            sys.exit(f"{where}: {i} is an observation about {e['skill']}, which this unit neither puts live nor "
                     f"replaces ({', '.join(sorted(skills))}).")
        if e["addressed_by"]:
            sys.exit(f"{where}: {i} was already addressed by {e['addressed_by']}.")
    return list(addresses)

def mark_addressed(home, ids, entry):
    """Append one {id, addressed_by} line per id; nothing is ever deleted."""
    if ids:
        with (o.local_dir(home) / OBSERVATIONS).open("a", encoding="utf-8") as f:
            f.writelines(json.dumps({"id": i, "addressed_by": entry}) + "\n" for i in ids)
