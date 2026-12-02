"""miji batch: the one page for a family staged by `family stage`, and applying its members. Python 3 stdlib only;
used by family.py, review_cmd.py (`review --batch`) and apply.py (`apply --batch`).

Every member is checked before any is applied, with every gate a single adoption has, plus: the page showed
everything of every member, each member and each edit differs from what it replaces only by the family's renames,
and the family's overlap evidence names, for each member, its closest skills outside the family. Then the members
are applied in order, each as its own history entry naming the batch and holding a copy of the batch's page,
feedback and files. A batch that stops part way is run again: members with a complete entry for this batch and
this approval are skipped.
"""
import json, os, shutil, sys
from pathlib import Path

import apply as ap
import family as fm
import flow as fl
import history as h
import organizer as o
import renames as rn

ADDED_FILE = "ADDED.md"  # the rewrites the agent added by hand, written when the page is built and shown on it
# (LEFT.md and FOLLOWUP.md are written again then too, so they show the batch as the agent left it)
OVERLAP_FORM = '{"members": {"<new name>": {"closest": [...]}}}, one entry per member'

def read_batch(home, batch):
    folder = fm.staging(home) / o.unit_id(batch, "--batch")
    path = folder / fm.BATCH_FILE
    if folder.is_symlink() or not path.is_file():
        sys.exit(f"No batch at {folder} ({fm.BATCH_FILE} is missing). Stage a family with `family stage`.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON ({e}). Stage the family again.")
    members = data.get("members") if isinstance(data, dict) and data.get("kind") == "family" else None
    if not isinstance(members, list) or len(members) < 2 or not all(isinstance(m, str) for m in members) \
            or len(set(members)) != len(members):
        sys.exit(f'{path} must be {{"kind": "family", "members": [two or more unit ids]}}.')
    return folder, [o.unit_id(m, f"{path} member") for m in members]

def member_of(plan, batch):
    """(source folder, "remove" | "inbox") of a member, which is an adoption of one pending skill in this batch."""
    sources = [(d, "remove") for d in plan["removes"]] + [(p, "inbox") for p in plan["inbox"]]
    if plan["kind"] != "adoption" or len(sources) != 1 or plan["batch"] != batch:
        sys.exit(f"{plan['unit']}: a member of {batch} is an adoption of one skill, with \"batch\": \"{batch}\".")
    if plan.get("addresses") is not None:
        sys.exit(f"{plan['unit']}: a family member is only renamed, so it addresses no observation; take "
                 "\"addresses\" out and improve the skill in a unit of its own once it is adopted.")
    src, where = sources[0]
    if not (src / "SKILL.md").is_file():
        sys.exit(f"{plan['id']}: {src} has no SKILL.md (a removal that stopped part way?). Put back its old version "
                 "from the history entry that holds it, or finish that member by hand as its message said, then run "
                 "this again.")
    if where == "inbox":
        origin = o.read_origin(o.origin_path(src.parent, src.name))
        if not origin or origin.get("origin") == "forged":
            sys.exit(f"{src.name} has no original from this machine or a source; it takes its own unit.")
    if plan["new"].name != o.adopted_name(src.name):
        sys.exit(f"{plan['id']}: {src.name} is adopted as {o.adopted_name(src.name)} in a family, not "
                 f"{plan['new'].name}; another name takes its own unit.")
    return src, where

def plans_of(home, live_dir, project, batch, only=None):
    _, members = read_batch(home, batch)
    plans = [ap.unit_plan(home, live_dir, project, mid) for mid in members if only is None or mid in only]
    return [(plan, *member_of(plan, batch)) for plan in plans]

def mapping_of(members, applied=()):
    """{old name: new name} of every member: those still staged and, on a run that resumes, those already
    applied (`applied`: (source copy kept in the entry, where, new name))."""
    return fm.name_map([*((s, w, p["new"].name) for p, s, w in members), *applied])

def check_staged(home, live_dir, project, batch):
    """What `family stage` wrote (and the agent then changed) is what apply will accept: every member a plain
    adoption, only renamed. Returns (the members, the rewrites the agent added)."""
    members = plans_of(home, live_dir, project, batch)
    return members, check_renames_only(members, mapping_of(members), live_dir)

def added_text(added):
    if not added:
        return "# Rewrites added by the agent\n\nNone: every rewrite on this page was made by the rule.\n"
    lines = [f"- `{f}` line {n}:\n  - before: `{b.strip()}`\n  - after (added by the agent): `{a.strip()}`"
             for f, n, b, a in added]
    return ("# Rewrites added by the agent\n\nThe rule left these mentions as they were; the agent replaced the "
            "old name with the new one by hand. Check each one is a reference to the skill.\n\n" + "\n".join(lines) + "\n")

# ---------- the page ----------

def page_items(home, batch):
    """Everything the batch page shows, as review items: the batch and its overlap evidence; for each member its
    UNIT.json, its origin record when it came from the inbox, every file as a diff against the original, and every
    edit as a diff against the file it replaces."""
    given = Path(os.path.abspath(home))
    live_dir, project = (given.parent / "skills").resolve(), given.parent.parent
    folder, _ = read_batch(home, batch)
    overlap = folder / ap.OVERLAP_FILE
    if not overlap.is_file():
        sys.exit(f"Write {overlap} first: {OVERLAP_FORM}, each the two (or three) closest skills outside the family.")
    import caller_edits as ce
    for mid in read_batch(home, batch)[1]:
        ce.refresh_copy(fm.staging(home) / mid)
    staged_now = plans_of(home, live_dir, project, batch)
    for plan, _, _ in staged_now:
        ce.check_renames(plan, mapping_of(staged_now))
        ce.refresh(plan)  # rename edits made again on what is live, before the page shows them
    members, added = check_staged(home, live_dir, project, batch)
    import callers
    plans = [plan for plan, _, _ in members]
    callers.check(home, live_dir, project, plans, batch)
    shown_callers, calls = callers.write_page(home, live_dir, project, plans, folder)
    (folder / ADDED_FILE).write_text(added_text(added), encoding="utf-8")
    staged = [(src, plan["new"], {e["path"]: e["staged"] for e in plan["edits"]}) for plan, src, _ in members]
    manual = h.manual(home)
    searched = fm.searched_skills(home, live_dir, manual, [s.name for _, s, w in members if w == "remove"])
    fm.write_left_pages(folder, fm.left_now(home, live_dir, project, searched, staged, mapping_of(members)),
                        fm.not_changed(calls))
    items = [*([("doc", "Callers", str(shown_callers))] if shown_callers else []),
             ("doc", "Batch", str(folder / fm.BATCH_FILE)), ("doc", "Overlap evidence", str(overlap)),
             ("doc", "Rewrites added by the agent", str(folder / ADDED_FILE)),
             *(("doc", label, str(folder / name)) for label, name in (("Mentions left as they are", fm.LEFT_FILE),
                                                                      ("Left for a follow-up", fm.FOLLOWUP_FILE))
               if (folder / name).is_file())]
    for plan, src, where in members:
        new = plan["new"]
        items.append(("doc", f"{plan['id']}: UNIT.json", str(plan["unit"])))
        origin = o.origin_path(src.parent, src.name)
        if where == "inbox" and origin.is_file():
            items.append(("doc", f"{src.name}: where it came from", str(origin)))
        before = {p.relative_to(src).as_posix(): p for p in o.files_of(src)}
        after = {p.relative_to(new).as_posix(): p for p in o.files_of(new)}
        for rel in sorted(set(before) | set(after)):
            label = f"{src.name} → {new.name}: {rel}"
            items.append(("diff", label, str(before[rel]), str(after[rel])) if rel in before and rel in after else
                         ("removed", label, str(before[rel])) if rel in before else ("added", label, str(after[rel])))
        items += [edit_item(e, new.name) for e in plan["edits"] if not fm.pending_skill(Path(e["path"]).parts,
                                                                                       live_dir, manual)]
    callers_of = [edit_item(e, plan["new"].name, PENDING_GROUP) for plan, _, _ in members for e in plan["edits"]
                  if fm.pending_skill(Path(e["path"]).parts, live_dir, manual)]
    import ignored
    return (items + callers_of, *ignored.notice(home, plans, project))

PENDING_GROUP = "Skills not in this batch that call a member"  # they stay pending; only these lines change

def edit_item(e, new, group=None):
    label = f"{group}: {e['path']} (edit, with {new})" if group else f"{e['path']} (edit, with {new})"
    return ("diff", label, str(e["target"]), str(e["staged"])) if e["target"].is_file() else \
        ("added", label, str(e["staged"]))

# ---------- the checks ----------

def check_renames_only(members, mapping, live_dir):
    """Every member and edit differs from what it replaces only by the family's renames: those the rule makes
    (some may be undone), and, in skill folders and instructions files, any whole-word old name the agent
    replaced by its new name. Returns those added rewrites as (file, line, before, after)."""
    added, sub = [], rn.substitution(mapping)
    for plan, src, _ in members:
        bad, more = rn.renamed_files(src, plan["new"], mapping, allow_added=True)
        if bad:
            sys.exit(f"{plan['id']}: {', '.join(bad)} differ from {src} by more than the renames of the family's "
                     "names. A family is adopted together only when nothing but names changes: a member with other "
                     "changes goes through its own unit.")
        added += [(f"{src.name}/{rel}", n, b, a) for rel, n, b, a in more]
        for e in plan["edits"]:
            old = fm.text_of(e["target"]) if e["target"].is_file() else None
            new = fm.text_of(e["staged"])
            scope = fm.scope_of(Path(e["path"]).parts, live_dir)
            ok, more = (False, []) if old is None or new is None else rn.compare_lines(
                old, new, sub, mapping, rn.kind_of(e["path"]), scope, allow_added=scope == "skill",
                depth=fm.skill_depth(Path(e["path"]).parts, live_dir))
            if not ok:
                sys.exit(f"{plan['id']}: the edit of {e['path']} is not that file with the family's names rewritten; "
                         "any other change goes through its own unit.")
            added += [(e["path"], n, b, a) for n, b, a in more]
    return added

def check_added(folder, added, resumed):
    """The rewrites the agent added are exactly those the approved page listed in ADDED.md (on a run that
    resumes, those of the members still to apply are among them)."""
    path = folder / ADDED_FILE
    shown = path.read_text(encoding="utf-8") if path.is_file() else None
    wanted = added_text(added)
    entries = [x for x in wanted.split("\n- ")[1:]]
    if shown is None or (shown != wanted if not resumed else not all(f"\n- {x}" in shown for x in entries)):
        sys.exit(f"{path} does not list the rewrites the agent added as they are now staged. Build a new round of "
                 "the page with `review --batch` so the person sees each one, and have them approve it.")

def check_overlap(home, folder, members, live_dir, applied_names=()):
    path = folder / ap.OVERLAP_FILE
    try:
        found = json.loads(path.read_text(encoding="utf-8"))["members"]
        assert isinstance(found, dict)
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as e:
        sys.exit(f"{path} is not the family's overlap evidence ({e}). Write it as {OVERLAP_FORM}.")
    family = {n for plan, src, _ in members for n in (src.name, plan["new"].name)} | set(applied_names)
    others = ap.other_skills(home, live_dir, family)
    missing = [plan["new"].name for plan, _, _ in members if not isinstance(found.get(plan["new"].name), dict)]
    if missing:
        sys.exit(f"{path} has no entry for {', '.join(missing)}: {OVERLAP_FORM}.")
    return {plan["new"].name: ap.check_closest(path, found[plan["new"].name].get("closest"), others)
            for plan, _, _ in members}

def must_show(folder, members):
    import callers
    shown = [folder / fm.BATCH_FILE, folder / ap.OVERLAP_FILE, folder / ADDED_FILE,
             *(folder / n for n in (fm.LEFT_FILE, fm.FOLLOWUP_FILE, callers.PAGE_FILE) if (folder / n).is_file())]
    for plan, src, where in members:
        origin = o.origin_path(src.parent, src.name)
        shown += [plan["unit"], *o.files_of(src), *o.files_of(plan["new"]),
                  *([origin] if where == "inbox" and origin.is_file() else []),
                  *(e["staged"] for e in plan["edits"]), *(e["target"] for e in plan["edits"] if e["target"].is_file())]
    return shown

# ---------- apply ----------

def under_approval(home, batch, rid, nonce, state):
    """{unit id: (entry, record)} of the members' entries in this state under this very approval (the last one
    of each)."""
    return {r["id"]: (e, r) for e, r in h.all_entries(home)
            if r["state"] == state and r.get("batch") == batch and isinstance(r.get("approval"), dict)
            and r["approval"].get("review") == rid and r["approval"].get("nonce") == nonce}

def applied_members(home, batch, rid, nonce):
    """The members applied already under this very approval."""
    return under_approval(home, batch, rid, nonce, "complete")

def moved(home, live_dir, entry, r):
    """True when anything of a member whose entry was left started has changed since: a step done, or its
    source no longer the version the entry copied."""
    if r.get("steps_done"):
        return True
    where, name = ("skills", r["removed"][0]) if r.get("removed") else ("inbox", r["inbox"][0])
    src = live_dir / name if where == "skills" else home / "inbox" / name
    kept = entry / "before" / where / name
    return not ((src / "SKILL.md").is_file() and (kept / "SKILL.md").is_file()
                and o.skill_digest(src) == o.skill_digest(kept))

def finish_by_hand(mid, entry, r):
    return (f"{mid} stopped part way: {entry / h.ENTRY_FILE} says 'started' (steps done: "
            f"{', '.join(r.get('steps_done', [])) or 'none, but its source has changed'}). Its before/ holds the old "
            "files and after/ the new ones. Running this batch again cannot finish it. Either finish that member "
            "by hand, as references/review-and-apply.md says for an entry left started (put the old versions back "
            "from before/ with the person, or take the new skill through as a fresh unit), or stage the members not "
            "yet applied as a new family with `family stage`.")

def retries(home, live_dir, batch, rid, nonce, done):
    """{unit id: entry} of members whose attempt under this approval stopped before anything of them moved: they
    are applied again, the new entry naming the one left started. Refused when anything did move."""
    out = {}
    for mid, (entry, r) in under_approval(home, batch, rid, nonce, "started").items():
        if mid in done:
            continue
        if moved(home, live_dir, entry, r):
            sys.exit(finish_by_hand(mid, entry, r))
        out[mid] = entry.name
    return out

def applied_sources(done):
    """(the source as its entry kept it, where, new name) of each member applied already."""
    out = []
    for entry, r in done.values():
        where, name = ("remove", r["removed"][0]) if r.get("removed") else ("inbox", r["inbox"][0])
        out.append((entry / "before" / ("skills" if where == "remove" else "inbox") / name, where, r["added"]))
    return out

def shown_part(record, must, project):
    """On a run that resumes, the page's record cut to the files of the members still to apply."""
    wanted = {Path(p).resolve() for p in must}
    return {**record, "files": {k: v for k, v in record.get("files", {}).items()
                                if o.recorded_path(k, project).resolve() in wanted}}

def checked(a, home, live_dir, project):
    """Everything about the batch checked, before any member is applied: (members to apply, their flow
    stages, the overlap evidence, the approval, the members applied already)."""
    folder, ids = read_batch(home, a.batch)
    import caller_edits as ce
    remade = {mid: ce.refresh_copy(fm.staging(home) / mid) for mid in ids if (fm.staging(home) / mid).is_dir()}
    rid = o.review_id(f"{a.batch}-diff")
    extras = (a.approved_in_chat, getattr(a, "standing", False), a.edits_approved_in_chat,
              getattr(a, "risk", None), getattr(a, "risk_acknowledged", None))
    if any(extras) or a.review != rid:
        sys.exit(f"A batch is approved on its one page, and nothing else: pass --review {rid} alone.")
    n, record, source = ap.check_approved(home, rid)
    if record.get("batch") != a.batch:
        sys.exit(f"Review '{rid}' round {n} was not built with `review --batch {a.batch}`, so it may not show "
                 "everything of the batch. Build it that way (a new round) and have the person approve it.")
    done = applied_members(home, a.batch, rid, record.get("nonce"))
    again = retries(home, live_dir, a.batch, rid, record.get("nonce"), done)
    members = plans_of(home, live_dir, project, a.batch, only={m for m in ids if m not in done})
    before = applied_sources(done)
    must = must_show(folder, members)
    import shown_results as sr
    moving = {p for plan, _, _ in members for p in (*ce.may_change(plan, o.project_of(home), remade.get(plan["id"], set())),
                                                     *sr.evidence_paths(plan, o.project_of(home)))}
    ap.check_shown(shown_part(record, must, o.project_of(home)) if done else record, n, must, rid,
                   o.project_of(home), moving)
    members = [(ce.settle(plan, mapping_of(members, before)), s, w) for plan, s, w in members]  # before the checks
    check_added(folder, check_renames_only(members, mapping_of(members, before), live_dir), resumed=bool(done))
    overlap = check_overlap(home, folder, members, live_dir,
                            {n for s, _, new in before for n in (s.name, new)})
    stages, earlier, manual = [], [], h.manual(home)
    for plan, _, _ in members:
        stages.append(fl.check_unit(home, plan, manual, earlier))
        earlier.append((plan["new"].name, stages[-1], fl.sources_of(plan)))
    import callers
    called = callers.check(home, live_dir, project, [plan for plan, _, _ in members], a.batch)
    approval = {"kind": "batch", "batch": a.batch, "review": rid, "round": n, "nonce": record.get("nonce"),
                "recorded_from": source, "spec": "none: a family only renamed, nothing written",
                **({"ignored_notice": record["ignored_notice"]} if record.get("ignored_notice") else {})}
    import ignored
    for plan, _, _ in members:  # every member before any is applied
        ignored.check_copy(home, plan, project, approval)
    return folder, ids, members, stages, overlap, approval, done, again, called

def stopped(home, live_dir, approval, plan, why, live_now):
    batch, rid = approval["batch"], approval["review"]
    head = (f"The batch {batch} stopped at {plan['id']}: {why}\nEvery member was checked before any was applied, "
            f"and these are applied and live: {', '.join(live_now) or 'none'}. ")
    left = under_approval(home, batch, rid, approval["nonce"], "started").get(plan["id"])
    if left and moved(home, live_dir, *left):
        return head + finish_by_hand(plan["id"], *left)
    return head + (f"Nothing of {plan['id']} moved. Fix what stopped it (the message above), then run the same "
                   f"`apply --batch {batch} --review {rid}` again: the members applied already are skipped.")

def apply_batch(a, home, live_dir, project):
    folder, ids, members, stages, overlap, approval, done, again, called = checked(a, home, live_dir, project)
    rid, review = approval["review"], o.review_dir(home, approval["review"])
    keep = [(review, f"reviews/{rid}"), (folder, "batch")]  # the approval, kept with every member's entry
    applied, live_now = [], [r["added"] for _, r in done.values()]
    for (plan, _, _), stage in zip(members, stages):
        try:
            record = ap.commit(home, live_dir, {**plan, "keep_copies": keep},
                               {**approval, "overlap": overlap[plan["new"].name],
                                **({"retry_of": again[plan["id"]]} if plan["id"] in again else {})},
                               {"batch": a.batch, **({"flow_stage": stage} if stage else {}),
                                **({"callers": called} if called else {})})
        except (SystemExit, OSError) as e:
            sys.exit(stopped(home, live_dir, approval, plan, getattr(e, "code", None) or e, live_now))
        applied.append(record)
        live_now.append(record["added"])
    shutil.rmtree(review, ignore_errors=True)
    shutil.rmtree(folder, ignore_errors=True)
    json.dump({"batch": a.batch, "applied": applied, "skipped": [m for m in ids if m in done]}, sys.stdout, indent=1)
    print()
