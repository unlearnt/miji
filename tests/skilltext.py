"""The skill-text guard: no skill text tells the agent to run a shell command other than miji's own. A step that
needs a program is a step a script should own (miji's command runs it, checks it and refuses with a message), not
one the agent improvises in a shell. Python 3 stdlib only; a test support module, read by test_skill_text_commands.

The rule is an allow-list, not a list of banned programs:

- Inside any code block (fenced with ``` or ~~~, or indented), every command line begins with miji's own command form
  (`PY TOOL ...`, `PY LIVE/miji/scripts/log_use.py ...`) or is the interpreter's version check, and holds no shell
  operator in any spelling: `|` (with or without spaces), `&`, `;`, `$(` (inside double quotes too), a backtick, `>`
  or `<`; a continued line is judged with the line it continues. `PY` followed by anything but TOOL or log_use.py
  (another script, `-c`, `$PY`) is refused. Placeholders (`<name>`, `[--option <value>]`) are taken out first; what
  they may hold is plain words, never an operator.
- A block whose type says it is not commands (json, markdown, yaml, toml) is read like inline spans: only a line
  that starts with a program-looking word is judged, so a shell block mistyped is still caught. An untyped or text block that
  is plainly not commands (a folder layout, a page's text) is listed in NOT_COMMANDS by its first line, with why.
- An inline code span or <code> span that starts with a program-looking word (`./x`, a word followed by a flag or a
  path, a variable setting before a word, or a known program followed by anything) must be miji's command too:
  `PY TOOL ...`, or one of miji's command names with its options (`test --plan`), judged as above.
- Anything else must be listed in NOT_COMMANDS by file and text, with the reason.

Prose ("copy the folder into staging") is not read: it is read by hand.
"""
import re
import sys
from pathlib import Path

SKILL_TEXT = Path(__file__).resolve().parent.parent / "skills"  # the text the guard reads
sys.path.insert(0, str(SKILL_TEXT / "miji" / "scripts"))  # organizer, for miji's command names

PROGRAMS = {"cp", "mv", "rm", "rmdir", "mkdir", "ln", "git", "gh", "open", "xdg-open", "curl", "wget", "npm", "npx",
            "yarn", "pnpm", "cargo", "go", "jq", "sed", "awk", "sudo", "chmod", "chown", "tar", "unzip", "zip", "claude",
            "python", "python3", "py", "node", "bash", "sh", "zsh", "fish", "pwsh", "cd", "touch", "cat", "ls", "find",
            "grep", "rg", "echo", "printf", "tee", "env", "export", "eval", "exec", "nohup", "mktemp", "rsync", "scp",
            "ssh", "pip", "pip3", "pipx", "uv", "make", "docker", "kill", "pkill", "diff", "patch", "install", "brew",
            "apt", "apt-get", "dnf", "head", "tail", "xargs", "nc", "perl", "ruby", "deno", "bun", "osascript",
            "launchctl", "crontab", "systemctl", "dd", "truncate", "cmd", "powershell", "del", "copy", "move",
            "mklink", "robocopy"}  # a known program followed by anything, in an inline span
NOT_COMMAND_TYPES = {"json", "jsonc", "markdown", "md", "yaml", "yml", "toml"}
OWN = re.compile(r"^PY (TOOL|LIVE/miji/scripts/log_use\.py)(\s|$)")
VERSION = re.compile(r"^(python3|python|py -3)( --version)?$")  # the check, or the interpreter named
PLACEHOLDER = re.compile(r"<[\w .,/'|…-]*>|\[[^\[\]<>;&$`]*\]|…|\.\.\.")  # <name>, [--opt <v>], an ellipsis
OPERATOR = re.compile(r"\||&|;|\$\(|`|>|<")
COMMENT = re.compile(r"\s+#\s.*$")
NOT_COMMANDS = {  # (file, text): why it is not a command the agent is told to run
    ("miji/references/records.md", "history/20261127T142530Z-merge-b-into-a-3f9a1c2e/"): "a folder layout",
    ("miji/references/review-and-apply.md", "MIJI REVIEW merge-x-into-y-spec round 1 nonce 3f9a1c2e7b4d5a60"):
        "the text a review page shows, quoted",
    ("miji/references/observations.md", "PY LIVE/miji/scripts/log_use.py <its name> --note - <<'NOTE'"):
        "the note's line goes on standard input; the here-document holds text, not a command",
    ("miji-refine/references/skill-creator-trigger-test.md", "cd <scratch> && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<skill-creator "
     "folder> python3 -m scripts.run_loop --eval-set MIJIDIR/staging/<id>/trigger-eval.json --skill-path "
     "MIJIDIR/staging/<id>/<fa-name> --model <the model running this session> --max-iterations 1 --runs-per-query 2 "
     "--holdout 0 --report none --results-dir MIJIDIR/staging/<id>/trigger --verbose"):
        "the optional skill-creator trigger test needs a shell the person allows; no miji command runs it",
    ("miji-refine/references/skill-creator-trigger-test.md", "mktemp -d"): "as above: optional, with a shell the person allows",
    ("miji-refine/references/skill-creator-trigger-test.md", 'claude -p "<query>"'): "describes what skill-creator runs",
    ("miji-refine/references/skill-creator-trigger-test.md", "claude -p"): "describes what skill-creator runs",
    ("miji/references/platforms.md", "git config core.symlinks true"): "for the person, on Windows",
    ("miji/references/family.md", "npm run code-review"): "an example of text the family scan reads",
    ("miji-refine/references/test-cases.md", "claude -p"): "describes the test runner's own command",
    ("miji-refine/references/other-tools.md", "claude -p"): "names Claude Code's non-interactive command",
    ("miji-transfer/SKILL.md", "git pull"): "describes how a source is updated; `source pull` runs it",
    ("miji/references/family.md", "./.agents/skills/…"): "a path the family scan rewrites, named",
    ("miji/references/family.md", "code-review --ci"): "an example of text the family scan leaves as is",
    ("miji/references/platforms.md", "install.sh --tool"): "names the installer's option, for the person",
}

def fenced(lines):
    """[(type, [(line number, text)])] of every code block: fenced (``` or ~~~) with its type, or indented ("")."""
    found, fence, kind, body, prev_blank = [], None, "", [], True
    for n, line in enumerate(lines, 1):
        s = line.strip()
        if fence and s.startswith(fence) and not s[len(fence):].strip():
            found.append((kind, body))
            fence, body, prev_blank = None, [], True
            continue
        if fence:
            body.append((n, line.rstrip()))
            continue
        marker = re.match(r"^(```+|~~~+)\s*([\w+-]*)", s)
        if marker:
            fence, kind, body = marker.group(1), marker.group(2).lower(), []
            continue
        if prev_blank and line.startswith(("    ", "\t")) and s and not s.startswith(("-", "*", "|")):
            found.append(("", [(n, s)]))
            continue
        prev_blank = not s
    return found

def block_commands(body):
    """(line number, command) of each command in a block: continued lines joined, comment lines and a here-document's
    body left out."""
    found, current, heredoc = [], None, None
    for n, raw in body:
        s = raw.strip()
        if heredoc is not None:
            heredoc = None if s == heredoc else heredoc
            continue
        if current is not None:
            current = (current[0], current[1][:-1].rstrip() + " " + s)
        elif s and not s.startswith("#"):
            current = (n, s)
        if current is not None and not current[1].endswith("\\"):
            found.append(current)
            m = re.search(r"<<-?'?(\w+)'?\s*$", current[1])
            heredoc = m.group(1) if m else None
            current = None
    return found + ([current] if current else [])

def subcommands():
    """miji's command names, so an inline span such as `test --plan` reads as miji's command."""
    import organizer
    action = next(a for a in organizer.parser()._actions if a.dest == "cmd")
    return set(action.choices)

def verdict(command, shorthand=False):
    """None when the command is miji's own, as written; else why not. With shorthand (an inline span),
    a span that starts with one of miji's command names is miji's command too."""
    if VERSION.match(command):
        return None
    if command.startswith("PY") and not OWN.match(command):
        return "PY runs only TOOL or log_use.py"
    if not (OWN.match(command) or shorthand and command.split()[0] in subcommands()):
        return "not miji's own command"
    rest = PLACEHOLDER.sub(" ", COMMENT.sub("", command))
    return "a shell operator in miji's command" if OPERATOR.search(rest) else None

def looks_like_program(span):
    """An inline span that reads as a command: `./x`, a variable setting, a known program with arguments, or a word
    followed by a flag or a path."""
    words = PLACEHOLDER.sub("X", span).split()
    if not words or not re.match(r"[\w.$/~]", words[0]):  # a table rule, a list mark or a quote starts no command
        return False
    first, more = words[0], len(words) > 1
    return (first.startswith("./") or first == "PY" or first.startswith("$") and more
            or more and (bool(re.match(r"^[A-Z_][A-Z0-9_]*=", first)) or first in PROGRAMS
                         or words[1].startswith("-") or "/" in words[1]))

def inline_spans(lines, in_block):
    """(line number, span) of every inline code span and <code> span outside code blocks."""
    found = []
    for n, line in enumerate(lines, 1):
        if n not in in_block:
            found += [(n, span) for span in re.findall(r"`([^`\n]+)`", line)]
            found += [(n, span) for span in re.findall(r"<code>(.*?)</code>", line)]
    return found

def findings(text, rel=None):
    """[(line number, command, why)] for every command in the text that is not miji's own, less those
    listed for the file `rel` in NOT_COMMANDS."""
    lines, out = text.splitlines(), []
    excepted = lambda t: (rel, t) in NOT_COMMANDS  # noqa: E731
    blocks = fenced(lines)
    for kind, body in blocks:
        if not body or excepted(body[0][1].strip()):
            continue
        if kind in NOT_COMMAND_TYPES:  # judged like inline spans: a shell block mistyped is still caught
            out += [(n, s, why) for n, line in body if (s := line.strip()) and looks_like_program(s)
                    and (why := verdict(s, shorthand=True)) and not excepted(s)]
            continue
        out += [(n, c, why) for n, c in block_commands(body) if (why := verdict(c)) and not excepted(c)]
    in_block = {n for _, body in blocks for n, _ in body}
    out += [(n, s, why) for n, s in inline_spans(lines, in_block)
            if looks_like_program(s) and (why := verdict(s, shorthand=True)) and not excepted(s)]
    return sorted(out)

def read_folders(root=SKILL_TEXT):
    """The skill folders whose text the guard reads: every folder under `root` holding a Markdown file."""
    return sorted({p.relative_to(root).parts[0] for p in Path(root).rglob("*.md")})

def problems(root=SKILL_TEXT):
    """[file:line: command: why] across the skill text."""
    out = []
    for path in sorted(Path(root).rglob("*.md")):
        rel = path.relative_to(root).as_posix()
        out += [f"skills/{rel}:{n}: `{c}`: {why}; a script should own this step"
                for n, c, why in findings(path.read_text(encoding="utf-8"), rel)]
    return out
