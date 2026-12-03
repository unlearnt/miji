"""miji added: the rewrites the agent added by hand beyond the rule's, listed for the person in ADDED.md (ADR 0001).
Python 3 stdlib only; used by batch.py (a family's page and apply), review_cmd.py (a single unit's page) and apply.py
(a single unit's apply).

A family keeps ADDED.md in its batch folder; a single unit that renames keeps it in its staging folder, so either
way it is on the page and, once applied, in the entry. Each line is listed as what it is: an old name replaced by
the new one, or a new name put back to the old one.
"""
import re, sys
from pathlib import Path

import renames as rn

FILE = "ADDED.md"
LABEL = "Rewrites added by the agent"

def put_back(before, after, mapping):
    """True when the agent's change puts an old name back: somewhere on the line a new name became its old one."""
    from difflib import SequenceMatcher
    rx = re.compile(f"({rn.whole_words({*mapping, *mapping.values()}).pattern})")
    ta, tb = rx.split(before), rx.split(after)
    if len(ta) == len(tb):  # names replaced by names: the pieces line up one for one
        return any(mapping.get(y) == x for x, y in zip(ta[1::2], tb[1::2]))
    for op, i1, i2, j1, j2 in SequenceMatcher(None, ta, tb, autojunk=False).get_opcodes():
        if op == "replace" and any(mapping.get(y) == x for x, y in zip(ta[i1:i2], tb[j1:j2])):
            return True
    return False

def text(added, mapping):
    """ADDED.md: the agent's rewrites, those that replace an old name with the new one apart from those that put an
    old name back."""
    if not added:
        return f"# {LABEL}\n\nNone: every rewrite on this page was made by the rule.\n"
    item = lambda f, n, b, a: f"- `{f}` line {n}:\n  - before: `{b.strip()}`\n  - after (added by the agent): `{a.strip()}`"
    ahead = [item(*x) for x in added if not put_back(x[2], x[3], mapping)]
    back = [item(*x) for x in added if put_back(x[2], x[3], mapping)]
    out = [f"# {LABEL}\n"]
    if ahead:
        out.append("The rule left these mentions as they were; the agent replaced the old name with the new one by "
                   "hand. Check each one is a reference to the skill.\n\n" + "\n".join(ahead) + "\n")
    if back:
        out.append("## Old names put back\n\nThe agent replaced the new name with the old one on these lines: after "
                   "this unit, nothing may answer to the old name. Check each one is meant.\n\n" + "\n".join(back) + "\n")
    return "\n".join(out)

def check(path, added, mapping, resumed=False):
    """ADDED.md lists exactly the rewrites the agent added as they are staged now (on a run that resumes, those of
    the members still to apply are among them)."""
    shown = path.read_text(encoding="utf-8") if path.is_file() else None
    wanted = text(added, mapping)
    entries = wanted.split("\n- ")[1:]
    if shown is None or (shown != wanted if not resumed else not all(f"\n- {x}" in shown for x in entries)):
        sys.exit(f"{path} does not list the rewrites the agent added as they are now staged. Build a new round of "
                 "the page so the person sees each one, and have them approve it.")

# ---------- a single unit ----------

def of_unit(home, plan):
    """({old: new} the unit renames, [(file, line, before, after)] of the rewrites the agent added): in the staged
    copy of a skill adopted alone, and in each edit of a skill or an instructions file."""
    import callers
    import caller_edits as ce
    import family as fm
    live_dir = plan["live_dir"]
    mapping = callers.unit_renames(live_dir, plan)
    if not mapping:
        return mapping, []
    out, sources = [], plan["removes"] + plan["inbox"]
    if plan["new"] and len(sources) == 1:
        more = rn.renamed_files(sources[0], plan["new"], mapping, allow_added=True,
                                history=ce.history_renames(home)[0])[1]
        out += [(f"{sources[0].name}/{rel}", n, b, a) for rel, n, b, a in more]
    sub = rn.substitution(mapping)
    for e in plan["edits"]:
        parts = Path(e["path"]).parts
        old = fm.text_of(e["target"]) if Path(e["target"]).is_file() else None
        new = fm.text_of(e["staged"])
        if old is None or new is None or fm.scope_of(parts, live_dir) != "skill":
            continue
        ok, more = rn.compare_lines(old, new, sub, mapping, rn.kind_of(e["path"]), "skill", allow_added=True,
                                    depth=fm.skill_depth(parts, live_dir))
        out += [(e["path"], n, b, a) for n, b, a in more] if ok else []
    return mapping, out

def write_for_unit(home, plan):
    """Before a single unit's page: its ADDED.md written when the agent added a rewrite (or one is there already).
    Returns its path, or None."""
    if plan is None:
        return None
    mapping, added = of_unit(home, plan)
    path = Path(plan["stage"]) / FILE
    if not added and not path.is_file():
        return None
    path.write_text(text(added, mapping), encoding="utf-8")
    return path

def must_show(home, plan):
    """At a single unit's apply on its page: ADDED.md, when the agent added a rewrite or one is there already."""
    mapping, added = of_unit(home, plan)
    path = Path(plan["stage"]) / FILE
    return [path] if added or path.is_file() else []

def check_unit(home, plan):
    """ADDED.md, when there is one, lists exactly the rewrites the agent added as they are staged now."""
    mapping, added = of_unit(home, plan)
    path = Path(plan["stage"]) / FILE
    if added or path.is_file():
        check(path, added, mapping)

def record_for_chat(home, plan):
    """On a yes in chat: the rewrites the agent added, written into ADDED.md, which the entry keeps with the unit."""
    mapping, added = of_unit(home, plan)
    path = Path(plan["stage"]) / FILE
    if added or path.is_file():
        path.write_text(text(added, mapping), encoding="utf-8")
