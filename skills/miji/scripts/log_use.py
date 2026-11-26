#!/usr/bin/env python3
"""Append one line to the project's skill usage log. Usage: log_use.py SKILL_NAME

Called by the agent from a one-line instruction that miji adds to each project skill.
Prints nothing and always exits 0, so it costs no context and can never disturb the task.

The log goes to PROJECT/.claude/miji, worked out from where this script is installed
(PROJECT/.claude/skills/miji/scripts/log_use.py), not from the working directory, so a
subfolder with its own .git cannot send it somewhere else.
"""
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path

USAGE_LOG = "usage.jsonl"
MAX_SKILL_NAME = 128

def miji_home(script):
    """PROJECT/.claude/miji for a script at PROJECT/.claude/skills/miji/scripts/, else None.
    abspath, not resolve: a symlinked skills/miji must still log into the project it is linked from."""
    scripts = Path(os.path.abspath(script)).parent
    skills, claude = scripts.parent.parent, scripts.parent.parent.parent
    if skills.name != "skills" or claude.name != ".claude":
        return None
    return claude / "miji"

def main():
    try:
        name = sys.argv[1].strip() if len(sys.argv) > 1 else ""
        home = miji_home(__file__)
        personal = (Path.home() / ".claude").resolve()
        if not name or len(name) > MAX_SKILL_NAME or home is None:
            return
        real = home.resolve()
        if personal == real or personal in real.parents:
            return
        home.mkdir(parents=True, exist_ok=True)
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "skill": name}
        with (home / USAGE_LOG).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as e:  # logging must never break the skill that called it
        print(f"miji usage log skipped: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()
