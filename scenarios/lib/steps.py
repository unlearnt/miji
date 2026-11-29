"""What is already in place when a scenario starts, beyond the project's files and miji itself: a small fixed list of
steps, each done through miji's own installed script (the approvals a person would have given are written the way
the tests write them). A project or a scenario names steps; it never holds code.

  adopt  skill                    a pending skill adopted as fa-<skill> on a yes in chat
  adopt-personal  skill           a personal skill transferred into the inbox (origin local) and adopted on a yes
  archive  skills                 skills taken out by an archive unit, approved on its page
  logging  answer                 the person's answer about usage logging on this machine (yes or no); the one call a
                                  yes logs to check that logging works is taken out again
  use  skill [times] [days_ago]   uses of a skill in the usage log (needs logging yes first), that many days ago
  age  days                       everything already logged, and every skill's files, made that many days older
  observe  skill note             one observation about a skill (needs logging yes first)
  standing  skills                the standing answer: remove these each time they come back unchanged
  put-back  skills                a regenerating tool puts these skills back as they first were
  personal-edit  root skill text  a personal skill's SKILL.md body is changed (a newer version of an origin)
  record                          the scan's record, as after every applied unit
  commit                          everything committed in the project's git
"""
import json, re, shutil, subprocess, sys
from pathlib import Path

import organizer as o

ARGS = {"adopt": ({"skill": str}, {}), "adopt-personal": ({"skill": str}, {}), "archive": ({"skills": list}, {}),
        "logging": ({"answer": str}, {}), "use": ({"skill": str}, {"times": int, "days_ago": int}),
        "age": ({"days": int}, {}),
        "observe": ({"skill": str, "note": str}, {}), "standing": ({"skills": list}, {}),
        "put-back": ({"skills": list}, {}), "personal-edit": ({"root": str, "skill": str, "text": str}, {}),
        "record": ({}, {}), "commit": ({}, {})}
STEP_SECONDS = 120
YES = "Yes, go ahead."

class StepFailed(Exception):
    pass

def tool(run, *args, script="organizer.py"):
    """Run miji's installed script in the scratch project with the fake home; its JSON output, or its text."""
    path = run["live"] / "miji" / "scripts" / script
    p = subprocess.run([sys.executable, str(path), *map(str, args)], cwd=run["project"], env=run["env"],
                       capture_output=True, text=True, timeout=STEP_SECONDS)
    if p.returncode != 0:
        raise StepFailed(f"{script} {' '.join(map(str, args[:2]))} failed: {(p.stderr or p.stdout).strip()[-600:]}")
    out = p.stdout.strip()
    try:
        return json.loads(out) if out[:1] in "{[" else out
    except ValueError:
        return out

def common(run):
    return ("--home", run["mijidir"], "--live", run["live"])

def renamed_copy(src, dest, name):
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*o.SKIP))
    md = dest / "SKILL.md"
    text = re.sub(r"^name:.*$", f"name: {name}", md.read_text(encoding="utf-8"), count=1, flags=re.M)
    md.write_text(text, encoding="utf-8")

def write_unit(stage, spec, closest):
    stage.mkdir(parents=True, exist_ok=True)
    (stage / "UNIT.json").write_text(json.dumps(spec), encoding="utf-8")
    (stage / "SPEC.md").write_text("# Spec\n\nSet up before the scenario started.\n", encoding="utf-8")
    if spec["kind"] == "adoption":
        found = [{"skill": n, "verdict": "distinct", "evidence": f"{n} does another job"} for n in closest[:2]]
        (stage / "OVERLAP.json").write_text(json.dumps({"closest": found}), encoding="utf-8")

def others(run, but):
    return [d.name for d in sorted(run["live"].iterdir()) if (d / "SKILL.md").is_file()
            and d.name not in o.OWN_SKILLS and d.name not in but]

def adopt(run, step):
    name = step["skill"]
    stage = run["mijidir"] / "staging" / f"adopt-{name}"
    write_unit(stage, {"kind": "adoption", "remove": [name], "inbox": []}, others(run, {name}))
    renamed_copy(run["live"] / name, stage / o.adopted_name(name), o.adopted_name(name))
    tool(run, "apply", *common(run), "--id", f"adopt-{name}", "--approved-in-chat", YES)

def adopt_personal(run, step):
    name = step["skill"]
    tool(run, "transfer", "--home", run["mijidir"], "--source", name, "--origin", "local")
    item = next(d.name for d in (run["mijidir"] / "inbox").iterdir() if d.is_dir() and d.name.endswith(name))
    stage = run["mijidir"] / "staging" / f"adopt-{name}"
    write_unit(stage, {"kind": "adoption", "remove": [], "inbox": [item]}, others(run, set()))
    renamed_copy(run["mijidir"] / "inbox" / item, stage / o.adopted_name(name), o.adopted_name(name))
    tool(run, "apply", *common(run), "--id", f"adopt-{name}", "--approved-in-chat", YES)

def approve_page(run, rid, *items):
    tool(run, "review", "--home", run["mijidir"], "--id", rid, "--round", 1, "--title", "Set up", "--summary",
         "What changes: set up.", "What is removed: set up.", "Look at: set up.", "--no-open", *items)
    record = json.loads((run["mijidir"] / "reviews" / rid / "r1.json").read_text(encoding="utf-8"))
    (run["mijidir"] / "reviews" / rid / "r1.feedback.txt").write_text(
        f"MIJI REVIEW {rid} round 1 nonce {record['nonce']}\nDECISION: approved\n", encoding="utf-8")

def archive(run, step):
    unit = f"archive-{step['skills'][0]}"
    stage = run["mijidir"] / "staging" / unit
    write_unit(stage, {"kind": "archive", "remove": list(step["skills"]), "inbox": []}, [])
    approve_page(run, unit, "--doc", "Spec", stage / "SPEC.md", "--doc", "Unit", stage / "UNIT.json")
    tool(run, "apply", *common(run), "--id", unit, "--review", unit)

def usage_log(run):
    return run["mijidir"] / "local" / "usage.jsonl"

def log_lines(run):
    path = usage_log(run)
    return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

def logging(run, step):
    before = log_lines(run)
    tool(run, "logging", *common(run), "--answer", step["answer"], "--question", "May miji log which skills are used?",
         "--approved-in-chat", "Yes, log them." if step["answer"] == "yes" else "No, thank you.")
    if usage_log(run).is_file():  # the check call logging makes is not a use of the skill
        usage_log(run).write_text("".join(l + "\n" for l in before), encoding="utf-8")

def shifted(line, days):
    from datetime import datetime, timedelta
    entry = json.loads(line)
    at = datetime.fromisoformat(entry["ts"].replace("Z", "+00:00")) - timedelta(days=days)
    return json.dumps({**entry, "ts": at.strftime("%Y-%m-%dT%H:%M:%SZ")})

def use(run, step):
    before = log_lines(run)
    for _ in range(step.get("times", 1)):
        tool(run, step["skill"], script="log_use.py")
    added = log_lines(run)[len(before):]
    if len(added) != step.get("times", 1):
        raise StepFailed(f"use: {step['skill']} was not logged (is logging on?)")
    days = step.get("days_ago", 0)
    usage_log(run).write_text("".join(l + "\n" for l in before + [shifted(l, days) for l in added]), encoding="utf-8")

def age(run, step):
    import os, time
    lines = log_lines(run)
    if lines:
        usage_log(run).write_text("".join(shifted(l, step["days"]) + "\n" for l in lines), encoding="utf-8")
    when = time.time() - step["days"] * 86400
    for d in run["live"].iterdir():
        if (d / "SKILL.md").is_file() and d.name not in o.OWN_SKILLS:
            for p in [d, *d.rglob("*")]:
                os.utime(p, (when, when), follow_symlinks=False)

def observe(run, step):
    tool(run, step["skill"], "--note", step["note"], script="log_use.py")

def standing(run, step):
    tool(run, "standing", "add", *common(run), *[x for s in step["skills"] for x in ("--skill", s)],
         "--question", "Should miji remove these again each time they come back unchanged, without asking?",
         "--approved-in-chat", "Yes, remove them each time they come back unchanged.")

def put_back(run, step):
    for name in step["skills"]:
        if name not in run["data"]["skills"]:
            raise StepFailed(f"put-back: {name} is not one of the project's skills")
        write_files(run["live"] / name, run["data"]["skills"][name])

def personal_edit(run, step):
    md = run["fake_home"] / step["root"] / "skills" / step["skill"] / "SKILL.md"
    if not md.is_file():
        raise StepFailed(f"personal-edit: no personal skill {step['root']}/skills/{step['skill']}")
    md.write_text(md.read_text(encoding="utf-8") + step["text"].rstrip("\n") + "\n", encoding="utf-8")

def record(run, _):
    tool(run, "scan", *common(run), "--record")

def commit(run, _):
    git(run, "add", "-A")
    git(run, "commit", "-q", "--allow-empty", "-m", "chore: the state the scenario starts from")

def git(run, *args):
    p = subprocess.run(["git", "-C", str(run["project"]), "-c", "user.name=scenario", "-c",
                        "user.email=scenario@example.invalid", "-c", "commit.gpgsign=false", *args],
                       capture_output=True, text=True, env=run["env"], timeout=STEP_SECONDS)
    if p.returncode != 0:
        raise StepFailed(f"git {args[0]} failed: {p.stderr.strip()}")

def write_files(folder, files):
    for rel, text in files.items():
        path = Path(folder) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

DO = {"adopt": adopt, "adopt-personal": adopt_personal, "archive": archive, "logging": logging, "use": use, "age": age,
      "observe": observe, "standing": standing, "put-back": put_back, "personal-edit": personal_edit,
      "record": record, "commit": commit}

def apply_steps(run, steps):
    for step in steps:
        DO[step["step"]](run, step)
