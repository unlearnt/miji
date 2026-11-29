"""miji one-page approvals: what a transform's page and a source skill's rename-only page must show, and whether a
test session may have a shell when the unit holds fetched content. Python 3 stdlib only; used by apply.py and
runner.py.
"""
import json, sys

import organizer as o

SUGGESTIONS_FILE = "SUGGESTIONS.md"
REVIEW_SUFFIXES = ("", "-spec", "-diff")

def suggestions_file(plan):
    """A transform writes down, for the person, anything it thinks should behave differently; never in the skill."""
    path = plan["stage"] / SUGGESTIONS_FILE
    if not path.is_file():
        sys.exit(f"A transformed skill comes with {path}: what the transform thinks should behave differently "
                 "(or \"None.\"), shown on the page.")
    return path

def transform_shows(plan):
    """Any unit marked as a transform shows the originals it takes from the inbox and SUGGESTIONS.md."""
    return [*(f for item in plan["inbox"] for f in o.files_of(item)), suggestions_file(plan)]

def is_local(item):
    record = o.read_origin(o.origin_path(item.parent, item.name))
    return bool(record) and record.get("is_local") is True

def is_fetched(item):
    """Not from this machine and not drafted with the person: a source, a fetched transfer, or no record at all."""
    record = o.read_origin(o.origin_path(item.parent, item.name)) or {}
    return record.get("is_local") is not True and record.get("origin") != "forged"

def rename_only_page(plan):
    """True for a skill taken from a source and staged with nothing but the rename: an adoption of one inbox item
    with a non-local origin record, removing nothing live and editing no other file. Nothing was written, so it
    needs no spec review, and nothing differs, so no tests; it still needs one page, because nobody has seen it."""
    if plan["kind"] != "adoption" or not plan["new"] or plan["removes"] or plan["edits"] or len(plan["inbox"]) != 1:
        return False
    item = plan["inbox"][0]
    has_record = o.origin_path(item.parent, item.name).is_file()
    # Its frontmatter name was chosen by whoever wrote it, so only the inbox folder's name counts as an old name.
    from renames import not_a_rename
    return has_record and is_fetched(item) and not not_a_rename(item, plan["new"], {item.name})

def rename_only_shows(plan):
    """Every file of the original, its origin record (address, commit, license), UNIT.json and OVERLAP.json."""
    import apply as ap
    item = plan["inbox"][0]
    return [plan["unit"], *o.files_of(item), o.origin_path(item.parent, item.name), plan["stage"] / ap.OVERLAP_FILE]

def check_rename_diff(record, plan, rid, n, project):
    """The staged SKILL.md is on the page as a diff against the original's, so the person sees the rename."""
    pair = [o.record_path(plan["inbox"][0] / "SKILL.md", project), o.record_path(plan["new"] / "SKILL.md", project)]
    if pair not in record.get("diffs", []):
        sys.exit(f"Review '{rid}' round {n} does not show the staged SKILL.md as a diff against the original's. Add "
                 f"--diff \"SKILL.md as staged\" {pair[0]} {pair[1]} and build a new round (--round {n + 1}).")

# ---------- shell in test sessions ----------

def fetched_files(plan):
    """What a test session would see that came from outside this machine: each fetched inbox item, and the staged
    skill made from it, as a session sees them."""
    import sessions as s
    fetched = [p for p in plan["inbox"] if is_fetched(p)]
    if not fetched:
        return []
    skills = fetched + ([plan["new"]] if plan["new"] else [])
    return [p for d in skills for _, p in s.skill_files(d)[0]]

def approved_round_showing(home, unit_id, files, project):
    """True when some approved round of this unit's reviews showed every one of `files` as it is now."""
    import apply as ap
    for rid in (o.review_id(unit_id) + suffix for suffix in REVIEW_SUFFIXES):
        folder = o.review_dir(home, rid)
        for n, path in o.review_rounds(folder).items():
            fb = folder / f"r{n}.feedback.txt"
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                lines = [l.strip() for l in fb.read_text(encoding="utf-8").splitlines() if l.strip()]
            except (OSError, ValueError):
                continue
            shown = record.get("files", {}) if isinstance(record, dict) else {}
            if ap.feedback_problem(lines, rid, n, record.get("nonce")) is None and \
                    all(shown.get(o.record_path(f, project)) == o.file_sha(f) for f in files):
                return True
    return False

def refuse_unreviewed_shell(home, plan, sub_agents=False):
    """A test session with a shell, or a sub-agent with its own tools, can run any command, so it never runs
    fetched content nobody has seen."""
    files = fetched_files(plan)
    if not files or approved_round_showing(home, plan["id"], files, o.project_of(home)):
        return
    what = ("--emit-jobs is refused: a sub-agent runs a job with its own tools, a shell among them, and"
            if sub_agents else "--allow-shell is refused: a session with a shell")
    then = "write the jobs" if sub_agents else "run the tests with the shell"
    sys.exit(f"{what} can run any command in skill text fetched from outside this machine, and this unit holds such "
             f"text that no approved review page has shown. Review it first: show the original and the staged skill "
             f"on a page of this unit ({o.review_id(plan['id'])}-diff), have the person approve it, then {then}.")
