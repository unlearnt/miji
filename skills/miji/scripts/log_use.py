#!/usr/bin/env python3
"""Append one line to the project's skill usage log. Usage: log_use.py SKILL_NAME

Called by the agent from a one-line instruction that miji adds to each project skill.
Prints nothing and always exits 0, so it costs no context and can never disturb the task.
"""
import json, sys
from datetime import datetime, timezone
from pathlib import Path

USAGE_LOG = "usage.jsonl"
MAX_SKILL_NAME = 128

def project_root(start):
    """Nearest folder at or above `start` containing .claude or .git, else `start`."""
    return next((d for d in (start, *start.parents) if (d / ".claude").is_dir() or (d / ".git").exists()), start)

def main():
    try:
        name = sys.argv[1].strip() if len(sys.argv) > 1 else ""
        home = project_root(Path.cwd().resolve()) / ".claude" / "miji"
        personal = (Path.home() / ".claude").resolve()
        if not name or len(name) > MAX_SKILL_NAME or personal in (home, *home.parents):
            return
        home.mkdir(parents=True, exist_ok=True)
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "skill": name}
        with (home / USAGE_LOG).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as e:  # logging must never break the skill that called it
        print(f"miji usage log skipped: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()
