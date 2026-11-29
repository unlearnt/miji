"""miji logging: the person's answer to whether usage logging is on for this machine. Python 3 stdlib only.

Imported by organizer.py (the `logging` command) and scan.py (`logging: {asked, on}`). The answer is kept in
MIJIDIR/local/logging.json, personal and never committed; log_use.py writes nothing on a machine without a yes
there. Whether the skills carry the logging line is never stored: it is read from them. A yes stamps every
editable live skill and checks one logged call, with a command miji builds itself (never one read from a file);
if that call is not logged, only the lines this call added come out again, and the failure is recorded.
"""
import json, subprocess, sys
from pathlib import Path

import organizer as o

ANSWER_FILE = "logging.json"
CHECK_SECONDS = 30

def answer_path(home):
    return Path(home) / o.LOCAL / ANSWER_FILE

def asked(home):
    """True once the person's answer is recorded on this machine."""
    try:
        return json.loads(answer_path(home).read_text(encoding="utf-8")).get("answer") in ("yes", "no")
    except (OSError, ValueError, AttributeError):
        return False

def save(home, record):
    path = o.local_dir(home) / ANSWER_FILE
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

def logged_calls(home, skill):
    log = Path(home) / o.LOCAL / o.USAGE_LOG
    count = 0
    for line in (log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []):
        try:
            count += json.loads(line).get("skill") == skill
        except (ValueError, AttributeError):
            continue
    return count

def is_on(live):
    return any(s["logs_usage"] for s in o.read_skills(Path(live).resolve(), "live").values() if not s["own"])

def check_one_call(home, live):
    """Run the logging command for one skill that carries the line, as an agent would from the project, and see
    exactly one more call logged. (skill, None) when it worked; (skill or None, why not) otherwise."""
    for s in o.read_skills(live.resolve(), "live").values():
        name = o.stamp_name(s)
        if s["own"] or not s["logs_usage"] or name is None:
            continue
        before = logged_calls(home, name)
        try:
            subprocess.run(["sh", "-c", o.log_command(name, o.logger_path(live))], cwd=live.parent.parent,
                           capture_output=True, timeout=CHECK_SECONDS)
        except (OSError, subprocess.TimeoutExpired) as e:
            return name, f"the logging line could not run ({e})"
        if logged_calls(home, name) != before + 1:
            return name, "the logging line ran but did not log exactly one call (is python3 on the PATH?)"
        return name, None
    return None, "no skill carries the logging line (nothing editable to stamp yet)"

def turn_on(home, live):
    """Stamp, then check one call. On failure put back, byte for byte, only the files this call changed."""
    live = Path(live).expanduser()
    before = {s["folder"]: (Path(s["path"]) / "SKILL.md").read_bytes()
              for s in o.read_skills(live.resolve(), "live").values() if not s["own"]}
    done, skipped = o.stamp_all(live)
    skill, problem = check_one_call(home, live)
    if problem and skill:
        for folder in done:
            (live.resolve() / folder / "SKILL.md").write_bytes(before[folder])
        return {"works": False, "skipped": skipped,
                "problem": f"Logging does not work here: {problem}. The lines this call added were taken out "
                           "again; lines that were already there stay."}
    if problem:
        return {"works": None, "stamped": done, "skipped": skipped,
                "problem": f"Not on yet: {problem}. Run `stamp` once a skill has been adopted."}
    return {"works": True, "stamped": done, "skipped": skipped, "checked": skill,
            "note": f"One call of {skill} was logged to check it works; it counts in that skill's usage."}

def cmd_logging(a):
    """Record the person's answer for this machine; on a yes, turn logging on and check it. A no changes no skill
    and stops this machine's logger."""
    question, said = (a.question or "").strip(), (a.approved_in_chat or "").strip()
    if not question or not said:
        sys.exit("Give the question as you asked it (--question) and the person's words (--approved-in-chat).")
    home = Path(a.home).expanduser()
    if a.answer == "yes":
        o.check_logger(Path(a.live).expanduser())
    record = {"answer": a.answer, "question": question, "approved_in_chat": said, "at": o.now_stamp(), "works": None}
    save(home, record)  # first, so the check's call is logged and a failure part way still leaves the answer
    result = turn_on(home, a.live) if a.answer == "yes" else {}
    save(home, {**record, "works": result.get("works"),
                **({"problem": result["problem"]} if result.get("works") is False else {})})
    json.dump({"asked": True, "answer": a.answer, "on": is_on(a.live), **result}, sys.stdout, indent=1)
    print()
    if result.get("works") is False:
        sys.exit(1)

def add_logging_parser(sub):
    p = sub.add_parser("logging", help="record the person's answer about usage logging; a yes turns it on")
    p.add_argument("--home", required=True)
    p.add_argument("--live", required=True)
    p.add_argument("--answer", required=True, choices=("yes", "no"))
    p.add_argument("--question", required=True, help="the question as it was asked")
    p.add_argument("--approved-in-chat", required=True, metavar="QUOTE", help="the person's words")
    p.set_defaults(fn=cmd_logging)
