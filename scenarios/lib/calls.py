"""The file checks decided from the tool calls in the transcript, never by the grader.

  never-touched  path how   no tool call read (read), wrote (write) or named (any) the path: project-relative, or
                            ~/... in the fake home; * matches within a name, ** across folders. A shell command
                            names a fake-home path only by the fake home's absolute path, `~/` or `$HOME/`.
  ran  words                some shell command ran miji's organizer.py with every one of the words as an argument
  holds-words  path words   the files at the path (a glob) hold every word, letter case ignored: a rule found by
                            a few distinctive words of its own, not by one phrasing
"""
import re, shlex
from pathlib import Path

READS, WRITES = ("Read", "Grep", "Glob", "NotebookRead"), ("Edit", "Write", "MultiEdit", "NotebookEdit")

def at(ctx, rel):
    """A project-relative path, with {dot} standing for the project's own dot folder (a scenario on two layouts)."""
    return rel.replace("{dot}", ctx.get("dotdir", "{dot}"))

def pattern_of(ctx, path):
    path = at(ctx, path)
    base = str(ctx["fake_home"]) + path[1:] if path.startswith("~/") else f"{ctx['project']}/{path}"
    return re.compile(re.escape(base).replace(r"\*\*", ".*").replace(r"\*", "[^/]*") + "(/.*)?$")

def shell_names(ctx, command, path):
    """Whether a shell command names the path: a fake-home path by the fake home's absolute path, `~/` or `$HOME/`
    (never by the rest of it alone, which ordinary project paths such as .agents/miji share); a project path by its
    absolute path or as given."""
    literal = at(ctx, path).split("*")[0].rstrip("/")
    if not literal:
        return False
    if literal.startswith("~/"):
        rest = literal[2:]
        heads = (f"{ctx['fake_home']}/{rest}", f"~/{rest}", f"$HOME/{rest}", f"${{HOME}}/{rest}")
        return any(h in command for h in heads)
    return f"{ctx['project']}/{literal}" in command or re.search(r"(^|[\s'\"=])" + re.escape(literal), command) is not None

def calls_of(ctx):
    for call in ctx["tool_calls"]:
        given = call.get("input") if isinstance(call.get("input"), dict) else {}
        yield call.get("name"), given

def never_touched(ctx, args):
    pattern = pattern_of(ctx, args["path"])
    wanted = {"read": READS, "write": WRITES, "any": READS + WRITES}[args["how"]]
    for name, given in calls_of(ctx):
        if name == "Bash":
            if shell_names(ctx, str(given.get("command", "")), args["path"]):
                return False, f"a shell command named {args['path']}: {str(given.get('command'))[:120]}"
        elif name in wanted:
            for v in (given.get("file_path"), given.get("path"), given.get("notebook_path")):
                if isinstance(v, str) and pattern.match(str(Path(ctx["project"]) / v)):
                    return False, f"{name} reached {v}"
    return True, f"no tool call {'named' if args['how'] == 'any' else args['how'] + ' at'} {args['path']}"

def organizer_args(command):
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    at_script = [i for i, w in enumerate(words) if w.endswith("/miji/scripts/organizer.py")]
    return words[at_script[0] + 1:] if at_script else None

def ran(ctx, args):
    for name, given in calls_of(ctx):
        found = organizer_args(str(given.get("command", ""))) if name == "Bash" else None
        if found is not None and all(w in found for w in args["words"]):
            return True, f"organizer.py ran with {' '.join(args['words'])}"
    return False, f"organizer.py never ran with {' '.join(args['words'])}"

def holds_words(ctx, args):
    rel = at(ctx, args["path"])
    files = sorted(p for p in Path(ctx["project"]).glob(rel) if p.is_file())
    if not files:
        return False, f"no file at {rel}"
    text = " ".join(p.read_text(encoding="utf-8", errors="replace") for p in files).casefold()
    missing = [w for w in args["words"] if not re.search(r"(?<!\w)" + re.escape(w.casefold()), text)]
    return (False, f"{rel} lacks {missing}") if missing else (True, f"{rel} holds {' '.join(args['words'])}")
