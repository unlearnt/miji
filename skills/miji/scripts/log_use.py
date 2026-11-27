#!/usr/bin/env python3
"""Append one line to the project's skill usage log. Usage: log_use.py SKILL_NAME

Called by the agent from a one-line instruction that miji adds to each project skill.
Prints nothing and always exits 0, so it costs no context and can never disturb the task.

The log goes to PROJECT/<dotdir>/miji, worked out from where this script is installed
(PROJECT/<dotdir>/skills/miji/scripts/log_use.py, with <dotdir> such as .claude or .opencode),
not from the working directory, so a subfolder with its own .git cannot send it somewhere else.
"""
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path

USAGE_LOG = "usage.jsonl"
MAX_SKILL_NAME = 128
# The same lists as organizer.py. Personal folders are never written; a manual lives in one of the dot folders.
PERSONAL_DIRS = (".claude", ".config/opencode", ".agents")
XDG_PERSONAL_DIR = "opencode"
PROJECT_DOTDIRS = (".claude", ".agents", ".opencode")

def miji_home(script):
    """PROJECT/<dotdir>/miji for a script at PROJECT/<dotdir>/skills/miji/scripts/, else None.
    abspath, not resolve: a symlinked skills/miji must still log into the project it is linked from."""
    scripts = Path(os.path.abspath(script)).parent
    skills, dotdir = scripts.parent.parent, scripts.parent.parent.parent
    if skills.name != "skills" or dotdir.name not in PROJECT_DOTDIRS:
        return None
    return dotdir / "miji"

def refused(home):
    """True under any personal folder, or when the project would be the home folder itself."""
    user = Path.home()
    project = home.parent.parent
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    roots = [user / d for d in PERSONAL_DIRS] + ([Path(xdg) / XDG_PERSONAL_DIR] if os.path.isabs(xdg) else [])
    return any(is_under(home, root) for root in roots) or (
        project.exists() and user.exists() and os.path.samefile(project, user))

def is_under(path, root):
    """Same rule as organizer.py: compared by file identity, so a link or a letter-case variant on a
    case-insensitive volume cannot slip past; text ignoring case is the fallback when `root` is absent."""
    p = Path(os.path.abspath(path))
    candidates = (p, p.resolve())
    if root.exists():
        return any(a.exists() and os.path.samefile(a, root) for c in candidates for a in (c, *c.parents))
    r = str(Path(os.path.abspath(root))).casefold()
    return any(str(c).casefold() == r or str(c).casefold().startswith(r + os.sep) for c in candidates)

def main():
    try:
        name = sys.argv[1].strip() if len(sys.argv) > 1 else ""
        home = miji_home(__file__)
        if not name or len(name) > MAX_SKILL_NAME or home is None or refused(home):
            return
        home.mkdir(parents=True, exist_ok=True)
        entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "skill": name}
        with (home / USAGE_LOG).open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as e:  # logging must never break the skill that called it
        print(f"miji usage log skipped: {e}", file=sys.stderr)

if __name__ == "__main__":
    main()
