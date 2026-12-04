#!/usr/bin/env python3
"""Record one use of a project skill, or one observation about it. Usage:

    log_use.py SKILL_NAME                         one line in the usage log
    log_use.py SKILL_NAME --note - <<'NOTE'      one observation, its note the first non-empty line of
    <one line>                                    standard input (the stamped line's form: a quoted
    NOTE                                          here-document, so the shell changes nothing in it)
    log_use.py SKILL_NAME --note <words...>       the same, the note given as arguments (words after it are
                                                  joined); --note may also come before the name

Called by the agent from a one-line instruction that miji adds to each project skill. Prints nothing and always
exits 0, so it costs no context and can never disturb the task.

Both go to PROJECT/<dotdir>/miji/local/, which ignores itself in git: what is recorded about one person's use is
never committed and never sent anywhere. Nothing is written on a machine until its person has said yes to
logging (local/logging.json, written by `organizer.py logging`), and nothing after a no. Backticks are taken out
of a note (agents mark command names with them by habit); the here-document gave the shell nothing to run. The folder
is worked out from where this script is installed
(PROJECT/<dotdir>/skills/miji/scripts/log_use.py, with <dotdir> such as .claude or .opencode), not from the
working directory, so a subfolder with its own .git cannot send it somewhere else.
"""
import hashlib, json, os, re, select, sys, time, unicodedata
from datetime import datetime, timezone
from pathlib import Path

LOCAL = "local"
USAGE_LOG = "usage.jsonl"
OBSERVATIONS = "observations.jsonl"
ANSWER_FILE = "logging.json"
FROM_STDIN = "-"
MAX_STDIN_BYTES = 65536
STDIN_WAIT_SECONDS = 2  # a here-document is there at once; an open pipe with nothing in it is given up on
MAX_SKILL_NAME = 64
SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_NOTE = 200
CUT_MARK = " [cut]"
ID_HEX = 10
# The same lists as organizer.py. Personal folders are never written; a manual lives in one of the dot folders.
PERSONAL_DIRS = (".claude", ".config/opencode", ".agents")
XDG_PERSONAL_DIR = "opencode"
PROJECT_DOTDIRS = (".claude", ".agents", ".opencode")

def miji_home(script):
    """PROJECT/<dotdir>/miji for a script at PROJECT/<dotdir>/skills/miji/scripts/, else None.
    Only the skills folder is resolved, not skills/miji: a symlinked skills/miji must still log into the project it
    is linked from, and a skills folder reached through a link logs into the folder it leads to."""
    scripts = Path(os.path.abspath(script)).parent
    named = scripts.parent.parent
    if not (named.name == "skills" and named.parent.name in PROJECT_DOTDIRS):
        return None
    skills = named.resolve() if named.exists() else named  # a linked target's folder logs into the real one
    if skills.name != "skills" or skills.parent.name not in PROJECT_DOTDIRS:
        return None
    return skills.parent / "miji"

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

def one_line(note):
    """The note as one line, without backticks: every control or separator character (newlines included) becomes a space, runs of
    spaces become one, and a note longer than MAX_NOTE is cut and marked."""
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in note.replace("`", ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= MAX_NOTE else text[:MAX_NOTE - len(CUT_MARK)].rstrip() + CUT_MARK

def parse(args):
    """(skill, note or None), or None when the arguments are not one of the forms. The skill is the first argument,
    or the last when the first is --note; every other word is the note, joined, so an unquoted note loses none."""
    if "--note" not in args:
        return (args[0].strip(), None) if len(args) == 1 else None
    if len(args) < 3:
        return None
    skill = args[-1] if args[0] == "--note" else args[0]
    rest = args[1:-1] if args[0] == "--note" else args[1:]
    words = rest[:rest.index("--note")] + rest[rest.index("--note") + 1:] if "--note" in rest else rest
    return skill.strip(), " ".join(words)

def stdin_note():
    """The first non-empty line of standard input; empty when there is none, when it is a terminal, or when nothing
    arrives within STDIN_WAIT_SECONDS (an open pipe never closed must not hang the skill that called this)."""
    if sys.stdin is None or sys.stdin.isatty():
        return ""
    fd, chunks, deadline = sys.stdin.fileno(), [], time.monotonic() + STDIN_WAIT_SECONDS
    while sum(map(len, chunks)) < MAX_STDIN_BYTES:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            break
        chunk = os.read(fd, MAX_STDIN_BYTES)
        if not chunk:
            break
        chunks.append(chunk)
    text = b"".join(chunks)[:MAX_STDIN_BYTES].decode("utf-8", errors="replace")
    return next((line for line in text.splitlines() if line.strip()), "")

def local_folder(home):
    folder = home / LOCAL
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    return folder

def agreed(home):
    """True only when this machine's person said yes to logging and the check did not find it broken."""
    try:
        record = json.loads((home / LOCAL / ANSWER_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(record, dict) and record.get("answer") == "yes" and record.get("works") is not False

def entry_for(skill, note):
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if note is None:
        return USAGE_LOG, {"ts": ts, "skill": skill}
    key = "\0".join((skill, note, datetime.now(timezone.utc).isoformat())).encode("utf-8")
    entry = {"ts": ts, "skill": skill, "id": hashlib.sha256(key).hexdigest()[:ID_HEX]}
    return OBSERVATIONS, {**entry, "note": note}

def append(path, entry):
    """One JSON line, on a line of its own even when the file's last line was cut short."""
    starts_clean = True
    if path.is_file() and path.stat().st_size:
        with path.open("rb") as f:
            f.seek(-1, os.SEEK_END)
            starts_clean = f.read(1) == b"\n"
    with path.open("a", encoding="utf-8") as f:
        f.write(("" if starts_clean else "\n") + json.dumps(entry, ensure_ascii=False) + "\n")

def main():
    try:
        parsed = parse(sys.argv[1:])
        home = miji_home(__file__)
        if parsed is None or home is None:
            return
        skill, note = parsed
        note = None if note is None else one_line(stdin_note() if note == FROM_STDIN else note)
        if not SKILL_NAME.fullmatch(skill) or len(skill) > MAX_SKILL_NAME or note == "" or refused(home) \
                or not agreed(home):
            return
        name, entry = entry_for(skill, note)
        append(local_folder(home) / name, entry)
    except Exception:  # recording must never break or interrupt the skill that called it: nothing is printed
        return

if __name__ == "__main__":
    main()
