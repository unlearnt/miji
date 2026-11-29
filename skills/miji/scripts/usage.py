"""miji usage: the usage log summarised per skill, so the agent never reads the log itself. Python 3 stdlib only.

Imported by organizer.py, which provides the `usage` command.
"""
import json, sys
from datetime import datetime, timezone
from pathlib import Path

from organizer import DEFAULT_USAGE_WINDOW_DAYS, LOCAL, OWN_SKILLS, SECONDS_PER_DAY, USAGE_LOG, read_skills

def parse_time(ts):
    at = datetime.fromisoformat(ts[:-1] + "+00:00" if ts.endswith("Z") else ts)  # Python before 3.11 rejects Z
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)

def usage_entries(home):
    """Parsed lines of the usage log; lines that are not valid entries are skipped, times without a zone are UTC."""
    log = home / LOCAL / USAGE_LOG
    out = []
    for line in (log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []):
        try:
            e = json.loads(line)
            out.append({"skill": str(e["skill"]), "at": parse_time(e["ts"])})
        except (ValueError, KeyError, TypeError):
            continue
    return out

def usage_verdict(row, log_days, window):
    if row["folder"] in OWN_SKILLS:
        return "protected"
    if log_days is None:
        return "no-log"
    if not row["logs_usage"]:
        return "not-logged"
    if log_days < window:
        return "log-too-short"
    if row["days_since_changed"] < window:
        return "too-new"
    return "used" if row["calls_in_window"] else "unused"

def cmd_usage(a):
    """Summarise the usage log per skill so the agent never has to read the log itself."""
    home, now = Path(a.home).expanduser(), datetime.now(timezone.utc)
    entries = usage_entries(home)
    days_ago = lambda t: int((now - t).total_seconds() // SECONDS_PER_DAY)
    log_days = days_ago(min(e["at"] for e in entries)) if entries else None

    def stats(names):
        hits = [e["at"] for e in entries if e["skill"] in names]
        return {"calls": len(hits), "calls_in_window": sum(days_ago(t) < a.days for t in hits),
                "days_since_last_call": days_ago(max(hits)) if hits else None}

    live, own, matched = [], [], set()  # miji's own tools are listed apart, as scan counts them
    for s in read_skills(Path(a.live).expanduser(), "live").values():
        names = {s["name"], s["folder"]}
        matched |= names
        changed = datetime.fromtimestamp((Path(s["path"]) / "SKILL.md").stat().st_mtime, timezone.utc)
        row = {"name": s["name"], "folder": s["folder"], "logs_usage": s["logs_usage"],
               "days_since_changed": days_ago(changed), **stats(names)}
        rows = own if s["folder"] in OWN_SKILLS else live
        rows.append({**row, "verdict": usage_verdict(row, log_days, a.days)})
    others = sorted({e["skill"] for e in entries} - matched)
    logged = [r for r in live if r["logs_usage"]]
    # Logging is on, the log is older than the window, and not one logged skill was called in it: far more
    # likely the logging line is not being run (no POSIX shell, no python3) than that nothing was used.
    dead = (bool(logged) and log_days is not None and log_days >= a.days
            and not any(r["calls_in_window"] for r in logged))
    by_verdict = {}
    for r in live:
        by_verdict[r["verdict"]] = by_verdict.get(r["verdict"], 0) + 1
    json.dump({"log_days": log_days, "window_days": a.days, "calls_logged": len(entries), "log_looks_dead": dead,
               "counts": {"live": len(live), "own_tools": len(own), "by_verdict": by_verdict},
               "live": sorted(live, key=lambda r: (r["calls_in_window"], r["calls"])), "own_tools": own,
               "not_in_project": [{"name": n, **stats({n})} for n in others]}, sys.stdout, indent=1)
    print()

def add_usage_parser(sub):
    u = sub.add_parser("usage")
    u.add_argument("--home", required=True)
    u.add_argument("--live", required=True)
    u.add_argument("--days", type=int, default=DEFAULT_USAGE_WINDOW_DAYS, help="window for judging a skill unused")
    u.set_defaults(fn=cmd_usage)
