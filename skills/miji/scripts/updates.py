"""miji updates: checking a manual skill's origins for something newer, only when the person asks, and bringing one
update into the inbox. Python 3 stdlib only; used by organizer.py (`updates check`, `updates take`).

A scan never does this: reading a personal folder or asking a remote happens only here. `check` asks each source's
remote for its current commit without cloning (`git ls-remote`, with the settings every git command on a source
runs with) and compares each local origin's folder with the digest recorded when it was taken; it changes nothing.
`take` does the mechanical part of one update: a source is pulled and the same path taken again, a local folder is
transferred again, each as an untouched original in the inbox marked as an update of the skill; then it prints the
diff between the previous original and the new one. Nothing is staged or applied. `check --miji` is miji_version.py.
"""
import json, os, shutil, sys
from argparse import Namespace
from pathlib import Path

import organizer as o
import origins as og
import source_git as g
import sources as src

LS_REMOTE_TIMEOUT_SECONDS = 60
MAX_PARALLEL = 8
NEWER = ("newer", "changed")
NOT_FETCHED = "source moved, not fetched"
ELSEWHERE = "not on this machine"
NEXT = ("The update is an untouched original in the inbox, marked as an update of {skill}. Transform it "
        "(miji-transform), show the person what the author changed (the diff here), and fold it into {skill} as an "
        "improvement (miji's references/updates.md). Nothing was staged or applied.")
PULLED = (" The pull moved the source: sources.json now records commit {commit}, a committed file; it is committed "
          "with the rest when the person agrees.")
SAME = ("The new original is the same as the one {skill} was made from, so there is nothing to do; the inbox item was "
        "removed again.")

# ---------- asking a remote ----------

def remote_head(address):
    """The commit the remote's HEAD points at, asked without cloning; GitFailed when it cannot be reached."""
    return remote_tip(address)[0]

def remote_tip(address):
    """(commit, default branch or None) of the remote's HEAD, asked without cloning."""
    out = g.run(["ls-remote", g.UPLOAD_PACK, "--symref", "--", address, "HEAD"], timeout=LS_REMOTE_TIMEOUT_SECONDS)
    lines = out.splitlines()
    found = [line.split("\t")[0] for line in lines if line.endswith("\tHEAD") and not line.startswith("ref:")]
    branch = next((line.split("\t")[0][len("ref: refs/heads/"):] for line in lines
                   if line.startswith("ref: refs/heads/")), None)
    if not found or not g.COMMIT.match(found[0]):
        raise g.GitFailed(f"the remote answered without a HEAD commit ({out[:80]!r})")
    return found[0], branch

def source_state(home, entry):
    """{name, address, recorded, remote, status: moved | unchanged | unreachable, error?} for one source."""
    out = {"name": entry["name"], "address": entry["address"], "recorded": entry["commit"]}
    try:
        address = src.recorded_address(entry, home)
        head = remote_head(address)
    except SystemExit as e:  # a recorded folder that is no longer there
        return {**out, "remote": None, "status": "unreachable", "error": str(e.code)}
    except g.GitFailed as e:
        return {**out, "remote": None, "status": "unreachable", "error": str(e)}
    return {**out, "remote": head, "status": "unchanged" if head == entry["commit"] else "moved"}

def source_states(home, entries):
    """{name: state} of every source, asked side by side within one time limit; one that has not answered by then
    is unreachable."""
    from concurrent.futures import ThreadPoolExecutor, wait
    if not entries:
        return {}
    pool = ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(entries)))
    futures = {pool.submit(source_state, home, e): e for e in entries}
    wait(futures, timeout=LS_REMOTE_TIMEOUT_SECONDS + 5)
    pool.shutdown(wait=False, cancel_futures=True)
    late = {"remote": None, "status": "unreachable", "error": f"no answer within {LS_REMOTE_TIMEOUT_SECONDS} s"}
    return {e["name"]: f.result() if f.done() and not f.exception() else
            {"name": e["name"], "address": e["address"], "recorded": e["commit"], **late} for f, e in futures.items()}

# ---------- each origin ----------

def path_changed(clone, origin, head):
    """Whether any file under the skill's path changed between the commit taken and `head` (renames count as a
    removal and an addition); None when the clone does not hold the commit taken."""
    if not g.has_commit(clone, origin["commit"]):
        return None
    try:
        files = g.run(["diff", "--name-only", "--no-renames", "--end-of-options", origin["commit"], head],
                      clone).splitlines()
    except g.GitFailed:
        return None
    path = origin["path"]
    return any(path == "." or f == path or f.startswith(path.rstrip("/") + "/") for f in files)

def source_origin_status(home, origin, states):
    state = states.get(origin.get("source"))
    if state is None:
        return "source removed"
    if state["status"] == "unreachable":
        return "unreachable"
    if state["remote"] == origin.get("commit"):
        return "unchanged"
    clone = src.sources_root(home) / origin["source"]
    if not (clone / ".git").is_dir() or not g.has_commit(clone, state["remote"]):
        return NOT_FETCHED
    if not g.has_path(clone, state["remote"], origin["path"]):
        return "gone from source"
    return "unchanged" if path_changed(clone, origin, state["remote"]) is False else "newer"

def located(home, origin):
    """(the folder a local origin was transferred from, the folder as the person gave it or None, how to name it in a
    message); None when only another machine knows it (a folder outside the project, transferred there)."""
    if origin.get("folder"):
        given = o.recorded_path(origin["given"], o.project_of(home)) if origin.get("given") else None
        return o.recorded_path(origin["folder"], o.project_of(home)), given, origin["folder"]
    import transfer as t
    found = t.local_place(home, origin.get("local_key"))
    return (*found, str(found[1])) if found else None

def label(origin):
    return origin.get("folder") or f"{origin.get('folder_name')} ({origin.get('place')})"

def local_status(home, origin):
    found = located(home, origin)
    if found is None:
        return ELSEWHERE if origin.get("local_key") else "gone"
    folder = found[0]
    if not (folder / "SKILL.md").is_file():
        return "gone"
    if not origin.get("digest"):
        return "no digest recorded"
    return "unchanged" if o.digest(folder.resolve()) == origin["digest"] else "changed"

def origin_status(home, origin, states):
    if origin["kind"] == "source":
        return source_origin_status(home, origin, states)
    if origin["kind"] == "local":
        return local_status(home, origin)
    return "not checked"

def cmd_check(a):
    home = Path(a.home).expanduser()
    if a.miji:
        import miji_version
        return miji_version.check(home, Path(a.live).expanduser())
    states = source_states(home, src.read_sources(home))
    skills, local, newer, not_fetched = {}, [], {}, {}
    for skill, found in og.of_manual(home).items():
        rows = [{"n": x["n"], "kind": x["kind"], "status": origin_status(home, x, states)} for x in found]
        skills[skill] = rows
        local += [{"skill": skill, "n": x["n"], "folder": label(x), "status": r["status"]}
                  for x, r in zip(found, rows) if x["kind"] == "local"]
        for found_in, wanted in ((newer, NEWER), (not_fetched, (NOT_FETCHED,))):
            if any(r["status"] in wanted for r in rows):
                found_in[skill] = [r["n"] for r in rows if r["status"] in wanted]
    return {"sources": list(states.values()), "local": local, "skills": skills, "newer": newer,
            "not_fetched": not_fetched, "statuses": STATUSES,
            "note": "Nothing was changed. `updates take --skill NAME [--origin N]` brings one update into the inbox."}

STATUSES = {"newer": "the source's files for this skill changed since it was taken",
            NOT_FETCHED: "the source has new commits; whether this skill changed is known only once they are fetched "
                         "(`updates take` fetches them first)",
            "gone from source": "the author removed or moved this skill in the source",
            "changed": "the local folder it was copied from is different now", "gone": "that folder is no longer there",
            "unchanged": "nothing newer", "unreachable": "the source could not be asked; this is not \"no update\"",
            "no digest recorded": "taken before miji recorded digests; it cannot tell",
            "source removed": "the source is no longer in sources.json", "not checked": "nothing outside to check",
            ELSEWHERE: "transferred from a folder outside the project on another machine, which alone knows the folder"}

# ---------- take ----------

def chosen(home, skill, n):
    found = og.of_skill(home, skill)
    if n is None:
        if len(found) > 1:
            listed = "; ".join(f"{x['n']}: {x['kind']} {x.get('source') or x.get('folder') or x.get('folder_name') or x.get('skill') or ''}"
                               for x in found)
            sys.exit(f"{skill} has {len(found)} origins ({listed}). Each is taken separately: pass --origin N.")
        n = 1
    origin = next((x for x in found if x["n"] == n), None)
    if origin is None:
        sys.exit(f"{skill} has no origin {n}; it has {len(found)}. `origins --skill {skill}` lists them.")
    if origin["kind"] not in ("source", "local"):
        sys.exit(f"Origin {n} of {skill} is {origin['kind']}: there is nothing to take from outside the project.")
    return origin

def previous_original(home, origin):
    item = home / "history" / origin["entry"] / "before" / "inbox" / origin["item"]
    if not item.is_dir():
        sys.exit(f"The history holds no original for this origin ({item}).")
    return item

def free(home, name):
    inbox = home / "inbox"
    if (inbox / name).exists() or o.origin_path(inbox, name).exists():
        sys.exit(f"{inbox / name} is already in the inbox: finish or archive that item first.")

def mark_update(home, name, skill, origin):
    """The origin record of the new original says which skill of the manual it is an update of, and which of its
    origins it replaces."""
    path = o.origin_path(home / "inbox", name)
    record = {**json.loads(path.read_text(encoding="utf-8")), "update_of": skill,
              "replaces": {"entry": origin["entry"], "item": origin["item"]}}
    path.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return record

def ready_to_pull(home, origin, clone):
    """Before anything changes: the source's default branch is the one the clone follows, and its newest commit still
    holds the skill. Stops with what the person can do otherwise."""
    entry = next(s for s in src.read_sources(home) if s["name"] == origin["source"])
    try:
        head, branch = remote_tip(src.recorded_address(entry, home))
        g.fetch(clone)
    except g.GitFailed as e:
        sys.exit(f"The source {origin['source']} could not be reached ({e}). Nothing was changed.")
    followed = g.followed_branch(clone)
    if branch and followed and branch != followed:
        sys.exit(f"The source's default branch is now {branch}; the clone follows {followed}. Remove the source and "
                 f"add it again (`source remove {origin['source']}`, then `source add`) to follow {branch}. Nothing "
                 "was changed; the skills taken from it keep their origins.")
    if not g.has_commit(clone, head):
        sys.exit(f"The source's newest commit {head} could not be fetched. Nothing was changed.")
    if not g.has_path(clone, head, origin["path"]):
        sys.exit(f"The author removed or moved this skill: the source's newest commit has no SKILL.md at "
                 f"{origin['path']}. Nothing was pulled or taken, and the skill keeps the version it has. Ask the "
                 "person what to do: keep it as it is, archive it, or take the skill's new place in the source as a "
                 "new origin.")

def take_source(home, origin):
    if not any(s["name"] == origin["source"] for s in src.read_sources(home)):
        sys.exit(f"The source {origin['source']} is no longer in sources.json. Add it again with `source add`.")
    _, clone = src.find_source(home, origin["source"])
    ready_to_pull(home, origin, clone)
    before = g.head(clone)
    src.cmd_pull(Namespace(home=str(home), name=origin["source"]))
    src.cmd_take(Namespace(home=str(home), name=origin["source"], skill=origin["path"], as_name=origin["item"]))
    after = g.head(clone)
    return PULLED.format(commit=after) if after != before else ""

def as_given(given, name, folder):
    """The folder as the person gave it on transfer (a personal skill that is a link), when it is not the recorded
    folder itself and still leads there; refused when it now leads elsewhere; None when there is none."""
    if given is None or Path(os.path.abspath(given)) == Path(os.path.abspath(folder)):
        return None
    if given.resolve() != folder.resolve():
        sys.exit(f"{given} no longer leads to {name}, the folder it was transferred from (it leads to "
                 f"{given.resolve()}), so it is not taken. Ask the person.")
    return given

def take_local(home, origin):
    import transfer as t
    found = located(home, origin)
    if found is None:
        sys.exit(f"{label(origin)} was transferred on another machine, which alone keeps where that folder is. Ask the "
                 "person for the folder and transfer it again (`transfer --source <folder>`); it arrives in the inbox "
                 "and is folded into the skill as an improvement (references/updates.md). Nothing was changed.")
    folder, given, name = found
    o.refuse_source_paths(home, [folder, *([given] if given else [])])
    if not (folder / "SKILL.md").is_file():
        sys.exit(f"{name} is gone, so there is no newer version to take. The skill keeps the version it has.")
    given = as_given(given, name, folder)
    if given is not None:
        folder = given
    elif not o.is_under(folder.resolve(), folder.parent.resolve()):
        sys.exit(f"{name} now leads outside the skills folder it was taken from (to {folder.resolve()}), "
                 "so it is not taken: a link there may point at anything on this machine. Ask the person.")
    if not t.in_local_skill_folder(folder, home):
        sys.exit(f"{name} is not in a personal skills folder or another skill folder of this project, "
                 "where a skill is transferred from on this machine. Transfer it by hand with the person if it is "
                 "really where the skill came from.")
    given, found = t.transfer_source(str(folder), home)
    o.refuse_source_paths(home, [found])
    dest = home / "inbox" / origin["item"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    t.build_transfer(found, dest, *t.origin_record(o.LOCAL_ORIGIN, given, found, home))
    return ""

def cmd_take(a):
    home = Path(a.home).expanduser()
    skill = o.plain_name(a.skill, "--skill")
    origin = chosen(home, skill, a.origin)
    old = previous_original(home, origin)
    free(home, origin["item"])
    pulled = (take_source if origin["kind"] == "source" else take_local)(home, origin)
    new = home / "inbox" / origin["item"]
    previous = o.record_path(old, o.project_of(home))
    if src.tree_bytes(old) == src.tree_bytes(new):
        shutil.rmtree(new)
        o.origin_path(home / "inbox", origin["item"]).unlink(missing_ok=True)
        return {"skill": skill, "origin": origin, "nothing_to_do": True, "previous": previous,
                "next": SAME.format(skill=skill) + pulled}
    record = mark_update(home, origin["item"], skill, origin)
    return {"skill": skill, "origin": origin, "inbox": origin["item"], "record": record, "previous": previous,
            "next": NEXT.format(skill=skill) + pulled, "diff": src.tree_diff(old, new)}

# ---------- command line ----------

def print_json(data):
    json.dump(data, sys.stdout, indent=1)
    print()

def add_updates_parser(sub):
    p = sub.add_parser("updates", help="check a manual's origins for something newer, or take one update (on request)")
    inner = p.add_subparsers(dest="updates_cmd", required=True)
    c = inner.add_parser("check", help="which sources moved and which local folders changed; changes nothing")
    c.add_argument("--home", required=True)
    c.add_argument("--live", required=True)
    c.add_argument("--miji", action="store_true", help="instead: is a newer release of miji itself out")
    c.set_defaults(fn=lambda a: print_json(cmd_check(a)))
    t = inner.add_parser("take", help="bring one origin's update into the inbox as an original; stages nothing")
    t.add_argument("--home", required=True)
    t.add_argument("--live", required=True)
    t.add_argument("--skill", required=True)
    t.add_argument("--origin", type=int, help="which origin (`origins --skill`), when the skill has several")
    t.set_defaults(fn=lambda a: print_json(cmd_take(a)))
