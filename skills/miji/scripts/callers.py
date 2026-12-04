"""miji callers: a unit that takes a skill's name away leaves nothing calling that name (ADR 0001). Python 3 stdlib
only; used by apply.py, batch.py, review_cmd.py, stage_cmd.py, scan.py and family.py, and the `callers` command.

A unit takes a name away when it removes a live skill (a rename on adoption or in a family, a merge's `remove`, an
archive) and no skill in LIVE answers to that name afterwards. Where a new name replaces it (a rename, a merge), the
script rewrites every certain reference to it, by the rule renames.py rewrites, as edits of the unit: `stage --as`
and `family stage` do it as they stage, and `callers --id` does it for a unit staged by hand (a merge). Where nothing
replaces it (an archive), the agent proposes the edits. Before the page is built and again in `apply`, a certain
reference left in a skill in LIVE (the manual's, a pending one, the skill the unit puts live) or an instructions file
is refused unless the person accepted that name, with their reason, under "accepted_callers" in UNIT.json (a page
only). Likely mentions are never refused, and nor are lines no unit edits: a tool's own folder, another tool's skills
folder, an instructions file git ignores, and a pending skill that is a link or its own repository, that git ignores,
or that came back. Those are listed on the page and in the entry, a git-ignored file by its lines only. An archive of
skills that the history shows came back repeats an earlier decision, whose unit took the name away already.
"""
import json, os, sys
from pathlib import Path

import organizer as o
import renames as rn
from ignored import git_ignored_skill, ignored_paths

ACCEPT_KEY = "accepted_callers"
ACCEPT_FORM = '{"name": <the name>, "reason": <the person\'s reason, in a sentence>}'
SHOWN = 30  # lines named in a refusal; the rest are counted
PAGE_FILE = "CALLERS.md"  # written when a page is built, shown first on it
IGNORED_SKILL = "a pending skill ignored by git: its text is not put into the history, so miji does not change it"
IGNORED_FILE = "an instructions file ignored by git: its text is not put into the history, so miji does not change it"
OTHER_TOOL = "in another tool's skills folder, which miji does not serve or change"

# ---------- which names go ----------

def live_names(live_dir):
    return {d.name for d in live_dir.iterdir() if (d / "SKILL.md").is_file()} if live_dir.is_dir() else set()

def really_returned(home, plan):
    """An archive marked "returned" whose every skill the history shows was taken out by a unit before."""
    import returned
    back = returned.removals(home)
    return plan["kind"] == "archive" and plan.get("returned") and all(d.name in back for d in plan["removes"])

def vanished(live_dir, plans):
    """{old name: the name to call instead, or None} for every name these units take away from LIVE."""
    removes = [(d, p["new"].name if p["new"] else None) for p in plans for d in p["removes"]]
    after = (live_names(live_dir) - {d.name for d, _ in removes}) | {p["new"].name for p in plans if p["new"]}
    out = {}
    for d, new in removes:
        names = {d.name}
        if (d / "SKILL.md").is_file():
            names |= rn.old_names_of(d)
        out.update({n: new for n in names if n not in after and n not in o.OWN_SKILLS})
    return out

# ---------- skills no unit edits ----------

def held(home, live_dir, ignored=None):
    """{pending skill in LIVE: why} of those no unit edits: a link or a repository of its own, one git ignores (its
    owner chose not to commit it, and an edit would put its text into the committed history), or one that came back
    after a unit removed it (it is removed again, and an edit would make it look changed by its author)."""
    import history as h
    import returned
    ignored = ignored_paths(live_dir.parent.parent) if ignored is None else ignored
    manual, back, out = h.manual(home), returned.removals(home), {}
    for d in sorted(live_dir.iterdir()) if live_dir.is_dir() else []:
        if d.name in o.OWN_SKILLS or d.name in manual or not (d / "SKILL.md").is_file():
            continue
        kind = o.link_kind(d)
        if kind:
            out[d.name] = f"a pending skill that is a {kind}, which no unit edits in place"
        elif git_ignored_skill(d, ignored):
            out[d.name] = IGNORED_SKILL
        elif d.name in back:
            out[d.name] = "a pending skill that came back after a unit removed it; it is removed again, not edited"
    return out

# ---------- where they are called ----------

def calls_in(text, rel, mapping, scope, depth):
    """[(line number, line, name)] of every certain reference to one of the names in this text."""
    marks = {n: f"\0{n}\0" for n in mapping}
    _, changed = rn.rewrite_text(text, rn.substitution(marks), rn.kind_of(rel), scope, None, depth)
    return [(n, before, name) for n, before, after in changed for name in mapping if marks[name] in after]

def file_calls(path, rel, mapping, scope="skill", depth=None, why=None, private=False):
    """The certain calls in one file, each {file, line, name, why, text}; no text for a file git ignores."""
    import family as fm
    text = fm.text_of(path)
    return [] if text is None else [{"file": rel, "line": n, "name": name, "why": why,
                                     **({} if private else {"text": x.strip()})}
                                    for n, x, name in calls_in(text, rel, mapping, scope, depth)]

def file_likely(path, rel, mapping, scope, depth, calls):
    """Lines of a caller that name one of the names in a way the rule leaves, but that is probably the skill."""
    import family as fm
    text = fm.text_of(path)
    certain = {c["line"] for c in calls}
    return [] if text is None else [{"file": rel, "line": n, "text": x.strip()}
                                    for n, x, zone, likely in rn.mentions(text, set(mapping), rn.kind_of(rel), scope)
                                    if likely and n not in certain]

def skill_calls(folder, label, mapping, why=None, private=False):
    return [c for f in o.files_of(folder)
            for c in file_calls(f, f"{label}/{f.relative_to(folder).as_posix()}", mapping, "skill",
                                rn.depth_in_skill(f.relative_to(folder).as_posix()), why, private)]

def other_tool_skills(parts, live_dir):
    """True for a file in another tool's skills folder of this project (.agents/skills/x when LIVE is
    .claude/skills); a linked target's folder is not walked, so it never counts."""
    keys = [o.name_key(p) for p in parts]
    dotdirs = {o.name_key(d) for d in o.PROJECT_DOTDIRS}
    return len(parts) >= 4 and keys[0] in dotdirs and keys[1] == "skills" and keys[0] != o.name_key(live_dir.parent.name)

def survey(home, live_dir, project, mapping, plans):
    """(every certain call to one of the names after these units, as staged now, each with `why` None when a unit may
    edit it; the likely mentions in skills and instructions files that a unit may edit)."""
    import apply as ap
    import family as fm
    removed = {d.name for p in plans for d in p["removes"]}
    staged = {e["path"]: e["staged"] for p in plans for e in p["edits"]}
    touched = removed | {p["new"].name for p in plans if p["new"]}
    ignored = ignored_paths(project)
    kept = held(home, live_dir, ignored)
    searched = live_names(live_dir) - removed - set(kept) - o.OWN_SKILLS
    calls, likely, lone = [], [], []
    for p in plans:
        if p["new"]:
            calls += skill_calls(p["new"], o.record_path(p["new"], project), mapping)
    for path, parts in fm.project_texts(project, home, live_dir, searched, [], lone):
        rel, other = "/".join(parts), other_tool_skills(parts, live_dir)
        if not other and fm.scope_of(parts, live_dir) != "skill":
            continue
        depth = len(parts) - 4 if other else fm.skill_depth(parts, live_dir)
        why = OTHER_TOOL if other else ap.edit_rule_problem(list(parts), live_dir, touched)
        found = file_calls(staged.get(rel, path), rel, mapping, "skill", depth, why)
        calls += found
        likely += [] if why else file_likely(staged.get(rel, path), rel, mapping, "skill", depth, found)
    for name, why in sorted(kept.items()):
        if name not in removed:
            calls += skill_calls(live_dir / name, f"{live_dir.parent.name}/{live_dir.name}/{name}", mapping, why,
                                 private=why == IGNORED_SKILL)
    for path in lone:
        if path.name.lower() in fm.INSTRUCTIONS_FILES:
            calls += file_calls(path, path.relative_to(project).as_posix(), mapping, "skill", None, IGNORED_FILE,
                                private=True)
    return calls, likely

# ---------- the check ----------

def unit_renames(live_dir, plan):
    """{old name: new name} of everything this unit renames: a live skill it takes away for the skill it puts live,
    and an inbox item it adopts, under the names it may be called by."""
    import family as fm
    found = {k: v for k, v in vanished(live_dir, [plan]).items() if v}
    if plan["new"]:
        found |= {n: plan["new"].name for item in plan["inbox"] for n in fm.old_names(item, "inbox")
                  if n != plan["new"].name and n not in o.OWN_SKILLS}
    return found

def accepted_of(plans):
    return [x for p in plans for x in p.get(ACCEPT_KEY) or []]

def checked_plans(home, plans):
    """The units the check applies to: all but an archive of skills the history shows came back."""
    return [p for p in plans if not really_returned(home, p)]

def refusal(must, mapping, where, stage):
    instead = lambda n: f"now {mapping[n]}" if mapping[n] else "gone"
    names = ", ".join(f"{n} ({instead(n)})" for n in sorted({c["name"] for c in must}))
    lines = [f"  {c['file']} line {c['line']}: {c.get('text', '')} ({c['name']})" for c in must[:SHOWN]]
    more = [f"  and {len(must) - SHOWN} more"] if len(must) > SHOWN else []
    renamed = any(mapping[c["name"]] for c in must)
    import caller_edits as ce
    how = (ce.callers_step(stage, f"Run `callers --id {where}`, which rewrites each call to the name that replaces "
                           "it, and show the edits.") + " " if renamed else "")
    return "\n".join([f"{where} takes away the name {names}, and these lines would still call it:", *lines, *more,
                      f"{how}For a name nothing replaces (an archive), stage an edit at that path under the unit's "
                      "edits/ that calls the skill to use instead, or change the staged skill. If the person accepts "
                      f"that a line stops working, name the name under \"{ACCEPT_KEY}\" in UNIT.json, {ACCEPT_FORM}; "
                      "that takes the unit's page."])

def gone_names(home, live_dir):
    """Names a complete unit took out of the skills folder and that no live skill answers to now."""
    import returned
    return set(returned.removals(home)) - live_names(live_dir) - o.OWN_SKILLS

def gained(plans, names, live_dir):
    """The calls to these names a unit's edits would add: per edited file and name, more certain calls in what is
    written than in the live file. Calls that are there already are not this unit's doing."""
    import family as fm
    found = []
    for p in plans:
        for e in p["edits"]:
            parts = Path(e["path"]).parts
            if fm.scope_of(parts, live_dir) != "skill":
                continue
            count = lambda path: [name for _, _, name in calls_in(fm.text_of(path) or "", e["path"], names, "skill",
                                                                     fm.skill_depth(parts, live_dir))]
            now, after = count(e["target"]) if e["target"].is_file() else [], count(e["staged"])
            found += [(e["path"], n) for n in sorted(set(after)) if after.count(n) > now.count(n)]
    return found

STALE_KINDS = ("adoption", "merge", "improvement")  # units whose staged skill is a copy made at some moment

def staged_since(plan):
    """The history entries complete when the plan's copy was staged (the moment `stage` or `family stage`
    recorded), or None for a copy with no such record (an improvement staged from live, a merge staged by hand, a
    copy staged before the record existed): such a copy is never checked for calls renamed since."""
    import caller_edits as ce
    for name in (ce.COPY, STAGED_RECORD):
        try:
            rec = json.loads((ce.folder(plan["stage"]) / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and isinstance(rec.get("since"), list):
            return rec["since"]
    return None

def renamed_since_staged(home, plan):
    """{old name: the name live now} of the names units applied since the plan's copy was staged renamed; {} for a
    copy with no record of that moment. A name a live skill answers to now, and the unit's own, are left out; so is
    a name with nothing live in its place."""
    import caller_edits as ce
    since = staged_since(plan)
    if since is None:
        return {}
    found = ce.to_live(home, ce.renamed_since(home, set(since)))[0]
    own = set(unit_renames(plan["live_dir"], plan)) | {plan["new"].name} | live_names(plan["live_dir"]) | o.OWN_SKILLS
    return {k: v for k, v in found.items() if k not in own}

STAGED_RECORD = "staged.json"  # stage_cmd.FIRST

def stale_calls(home, plans, project):
    """[(plan, call, the name live now)]: each certain call left in a staged skill to a name renamed since it was
    staged."""
    out = []
    for p in (p for p in plans if p["new"] and p["kind"] in STALE_KINDS):
        names = renamed_since_staged(home, p)
        out += [(p, c, names[c["name"]]) for c in skill_calls(p["new"], o.record_path(p["new"], project), names)] \
            if names else []
    return out

def stale_remedy(home, plan):
    """What makes a staged copy again with the calls rewritten: for a family member, abandoning the batch and staging
    the family again; for a skill staged by `stage`, `stage` again; otherwise the agent rewrites each call."""
    if plan.get("batch"):
        import family as fm
        return fm.restage_remedy(home, plan["batch"])
    sources = [(d.name, "") for d in plan["removes"]] + [(i.name, " --inbox") for i in plan["inbox"]]
    by_hand = "rewrite each call in the staged skill to the name live now, and show it again"
    if len(sources) != 1:
        return by_hand[0].upper() + by_hand[1:] + "."
    (name, inbox), new = sources[0], plan["new"].name
    rename = f" --as {new}" if new != name else ""
    return (f"Run `stage --home MIJIDIR --live LIVE --id {plan['id']}{inbox} --skill {name}{rename}` again: a staged "
            f"copy nobody changed is made again with each call rewritten to the name live now. If the copy was "
            f"changed by hand, {by_hand}.")

def refuse_stale(home, plans, project, where):
    found = stale_calls(home, plans, project)
    if not found:
        return
    names = ", ".join(sorted({f"{c['name']} (now {now})" for _, c, now in found}))
    lines = [f"  {c['file']} line {c['line']}: {c.get('text', '')}" for _, c, _ in found[:SHOWN]]
    remedies = list(dict.fromkeys(stale_remedy(home, p) for p, _, _ in found))
    sys.exit("\n".join([f"{where}: the staged skill still calls {names}, which a unit in the history renamed:",
                         *lines, *remedies]))

def check(home, live_dir, project, plans, where):
    """Refuse while a staged skill still calls a name renamed since it was staged, or a certain reference to a name
    these units take away is left and not accepted; otherwise {"accepted": [...], "left": [listed lines]} for the
    history entry ({} when there is nothing to record)."""
    refuse_stale(home, plans, project, where)
    import caller_edits as ce
    stage = plans[0]["stage"]  # a family's members name one batch
    plans = checked_plans(home, plans)
    gone = gone_names(home, live_dir) - {p["new"].name for p in plans if p["new"]}  # a name a unit puts live again
    back = gained(plans, {n: None for n in gone}, live_dir) if gone else []
    if back:
        sys.exit(f"{where} would bring back calls to names a unit took away: "
                 + "; ".join(f"{name} in {path}" for path, name in back)
                 + ". " + ce.callers_step(stage, f"Run `callers --id {where}` to stage a rename's rewrites again from "
                                          "the live files; an edit you staged by hand, write again from the live "
                                          "file. Then show the new edits."))
    mapping = vanished(live_dir, plans) if plans else {}
    accepted = accepted_of(plans)
    stray = sorted({x["name"] for x in accepted} - set(mapping))
    if stray:
        sys.exit(f"{where}: \"{ACCEPT_KEY}\" names {', '.join(stray)}, which this unit does not take away. Name "
                 "only a name the unit removes.")
    if not mapping:
        return {}
    calls, _ = survey(home, live_dir, project, mapping, plans)
    names = {x["name"] for x in accepted}
    must = [c for c in calls if c["why"] is None and c["name"] not in names]
    if must:
        sys.exit(refusal(must, mapping, where, stage))
    listed = [c for c in calls if c["why"] is not None]
    return {k: v for k, v in (("accepted", accepted), ("left", listed)) if v}

# ---------- the page ----------

def page_text(calls, likely):
    """CALLERS.md: the likely mentions in callers first, then the calls miji does not change."""
    out = ["# Callers", "", "## Likely mentions in callers", "",
           "Lines that probably call a skill this unit renames or removes, which the rule leaves as they are. The "
           "agent may rewrite any of them; each rewrite it adds is listed as the agent's.", ""]
    out += [f"- `{x['file']}` line {x['line']}: `{x['text']}`" for x in likely] or ["None."]
    out += ["", "## Calls a name this unit takes away, not changed by miji: change by hand", ""]
    by_file = {}
    for c in (c for c in calls if c["why"] is not None):
        by_file.setdefault((c["file"], c["why"]), []).append(c)
    for (f, why), cs in sorted(by_file.items()):
        out.append(f"- `{f}` line{'s' if len(cs) > 1 else ''} {', '.join(str(c['line']) for c in cs)} ({why})")
        out += [f"  - line {c['line']}: `{c['text']}`" for c in cs if "text" in c]
    return "\n".join(out + ([] if by_file else ["None."])) + "\n"

def write_page(home, live_dir, project, plans, folder):
    """Write CALLERS.md into `folder`; returns (its path, the calls), or (None, []) when the units take no name away
    (an old CALLERS.md is then removed)."""
    plans = checked_plans(home, plans)
    mapping = vanished(live_dir, plans) if plans else {}
    path = folder / PAGE_FILE
    if not mapping:
        path.unlink(missing_ok=True)
        return None, []
    calls, likely = survey(home, live_dir, project, mapping, plans)
    path.write_text(page_text(calls, likely), encoding="utf-8")
    return path, calls

def renames_only(home, live_dir, plan):
    """True when the unit edits files and every edit is the file it was made from with only the rule's rewrites of
    the names the unit renames: what `stage --as` or `callers` wrote, which the yes in chat covers."""
    import caller_edits as ce
    mapping = unit_renames(live_dir, plan)
    if not plan["edits"] or not mapping:
        return False
    return all(ce.pure_rename(plan, e) if ce.base_of(plan["stage"], e["path"]) else
               ce.pure(ce.text(e["target"]), ce.text(e["staged"]), e["path"], mapping, live_dir)
               for e in plan["edits"])

def unit_of_review(home, rid):
    """The staged unit a diff page or an archive's page belongs to, or None (a spec page, or no unit)."""
    import apply as ap
    if rid.endswith("-spec"):
        return None
    unit = rid[:-len("-diff")] if rid.endswith("-diff") else rid
    return unit if (home / "staging" / unit / ap.UNIT_FILE).is_file() else None

def review_plan(home, rid):
    """(LIVE, project, plan) of the unit a page is built for, or None when there is none or `apply` would refuse it
    for another reason (left to `apply`)."""
    import apply as ap
    given = Path(os.path.abspath(home))
    live_dir, project = (given.parent / "skills").resolve(), given.parent.parent
    unit = unit_of_review(home, rid)
    if unit is None:
        return None
    import caller_edits as ce
    import stage_cmd
    stage_cmd.refuse_set_aside(home / "staging" / unit)  # named, not left for `apply` to call a stray folder
    try:
        ce.refresh_copy(home / "staging" / unit)
        plan = ap.unit_plan(home, live_dir, project, unit)
    except SystemExit:
        return None
    ce.check_renames(plan, unit_renames(live_dir, plan))
    try:
        if ce.refresh(plan):  # rename edits made again on what is live, before the page shows them
            plan = ap.unit_plan(home, live_dir, project, unit)
    except SystemExit:
        return None
    if rid == unit and plan["kind"] != "archive":
        return None
    return live_dir, project, plan

def check_review(home, rid):
    """Before a unit's diff page (or an archive's one page) is built: the same check `apply` makes, on what is staged
    now. Returns (CALLERS.md to show first on the page or None, the skills git ignores whose text approving puts into
    the history, the sentences the page opens with for them)."""
    found = review_plan(home, rid)
    if found is None:
        return None, [], [], None
    live_dir, project, plan = found
    check(home, live_dir, project, [plan], plan["id"])
    path, _ = write_page(home, live_dir, project, [plan], plan["stage"])
    import ignored
    return (path, *ignored.notice(home, [plan], project), plan)

# ---------- the `callers` command ----------

def cmd_callers(a):
    """Rewrite, as edits of a unit staged by hand (a merge, or an adoption staged before `stage` did this), every
    certain call to a name it takes away and that a new name replaces; print what changed and what is left."""
    import apply as ap
    import family as fm
    import stage_cmd
    home, live_dir = Path(a.home).expanduser(), Path(a.live).expanduser().resolve()
    project = Path(os.path.abspath(Path(a.live).expanduser())).parent.parent
    stage_cmd.refuse_member(home / "staging" / o.unit_id(a.id), "callers")
    plan = ap.unit_plan(home, live_dir, project, o.unit_id(a.id))
    mapping = unit_renames(live_dir, plan)
    out = fm.rename_callers(home, live_dir, project, plan["id"], mapping, [d.name for d in plan["removes"]],
                            plan["new"], {e["path"]: e["staged"] for e in plan["edits"]})
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    print()

def add_callers_parser(sub):
    p = sub.add_parser("callers", help="rewrite the calls to a name a unit takes away, as edits of the unit")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--id", required=True, help="the unit")
    p.set_defaults(fn=cmd_callers)
