"""miji shape and requires: the standard shape's layout facts, and the outside programs skills appear to need.
Python 3 stdlib only; imported by organizer.py, which provides the `shape` and `requires` commands.

The standard shape (references/standard-shape.md): a short SKILL.md saying what to do and when, `references/`
for detail loaded only when needed, `scripts/` for the programs it runs, `evals/` for its test cases. A script
can check the layout; whether the prose says what to do and when is the writer's judgment.
"""
import json, re, shutil, sys
from pathlib import Path

import organizer as o

# ---------- the standard shape, in one place ----------

BODY_MAX_LINES = 200        # SKILL.md after its frontmatter
BODY_MAX_WORDS = 5000       # and its words, so a few very long lines are not short
LONG_DOC_LINES = 100        # a document this long belongs in references/
# assets/: templates and files the skill hands out, programs among them; agents/: a tool's metadata for the skill
PLACES = ("references", "scripts", "evals", "assets", "agents")
PROGRAM_PLACES = ("scripts", "assets")
LONG_DOC_PLACES = ("references", "assets", "evals")
ALLOWED_TOP_FILES = re.compile(r"^(SKILL\.md|LICEN[CS]E(\.\w+)?|COPYING(\.\w+)?)$", re.I)
PROGRAM_SUFFIXES = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".ps1",
                    ".bat", ".cmd", ".go", ".rs", ".lua"}
REPEAT_MIN_WORDS = 25       # a paragraph shorter than this repeated across skills is not reported

def body_lines(text):
    lines = text.lstrip(o.BOM).split("\n")
    end = o.frontmatter_end(lines)
    body = lines[end + 1:] if end else lines
    return body[:-1] if body and body[-1] == "" else body  # the final newline ends a line, it starts none

def layout(skill):
    """The layout facts of one skill folder and whether it meets the standard shape's checkable rules."""
    md = skill / "SKILL.md"
    if not md.is_file():
        sys.exit(f"{skill} has no SKILL.md.")
    if md.is_symlink():
        sys.exit(f"{md} is a link, which may lead anywhere on this machine; it is not read.")
    text = md.read_text(encoding="utf-8", errors="replace")
    body = body_lines(text)
    files = [p.relative_to(skill) for p in o.unlinked_files_of(skill)]
    words = len(" ".join(body).split())
    reasons = []
    if len(body) > BODY_MAX_LINES:
        reasons.append(f"SKILL.md has {len(body)} lines after its frontmatter; the limit is {BODY_MAX_LINES}")
    if words > BODY_MAX_WORDS:
        reasons.append(f"SKILL.md has {words} words after its frontmatter; the limit is {BODY_MAX_WORDS}")
    outside = [f.as_posix() for f in files if f.parts[0] not in PLACES and not ALLOWED_TOP_FILES.match(f.as_posix())]
    programs = [f.as_posix() for f in files if f.suffix.lower() in PROGRAM_SUFFIXES and f.parts[0] not in PROGRAM_PLACES]
    long_docs = [f.as_posix() for f in files if f.suffix.lower() in (".md", ".txt") and f.parts[0] not in LONG_DOC_PLACES
                 and f.as_posix() != "SKILL.md" and lines_of(skill / f) >= LONG_DOC_LINES]
    reasons += [f"{p} is a program outside scripts/ (or assets/)" for p in programs]
    reasons += [f"{d} is a long document outside references/" for d in long_docs]
    reasons += [f"{f} sits outside SKILL.md, {', '.join(p + '/' for p in PLACES)}" for f in outside
                if f not in programs and f not in long_docs]
    return {"skill": skill.name, "skill_md": {"lines": len(body), "words": words},
            "places": {p: sorted(f.as_posix() for f in files if f.parts[0] == p) for p in PLACES},
            "outside": outside, "meets_layout": not reasons, "reasons": reasons,
            "requires": requires_of(skill)}

def lines_of(path):
    try:
        return len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        return 0

def paragraphs(skill):
    text = "\n".join(body_lines((skill / "SKILL.md").read_text(encoding="utf-8", errors="replace")))
    return {" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if len(p.split()) >= REPEAT_MIN_WORDS}

def repeated(skills):
    """Paragraphs that appear word for word in the SKILL.md of two or more of the skills."""
    seen = {}
    for s in skills:
        for p in paragraphs(s):
            seen.setdefault(p, []).append(s.name)
    return [{"paragraph": p[:200] + ("..." if len(p) > 200 else ""), "words": len(p.split()), "skills": sorted(n)}
            for p, n in sorted(seen.items()) if len(n) > 1]

def cmd_shape(a):
    skills = [Path(p).expanduser() for p in [a.skill, *(a.with_ or [])]]
    o.refuse_sources_anywhere(skills)
    out = layout(skills[0])
    if len(skills) > 1:
        out = {**out, "others": [layout(s) for s in skills[1:]], "repeated": repeated(skills)}
    else:
        out["repeated"] = []
    out["note"] = "Layout only: whether the text says what to do and when is yours to judge."
    print_json(out)

# ---------- requires: outside programs, detected ----------

PROSE_WORDS = {"yes", "no", "ok", "more", "less", "say"}  # programs by name, words in a sentence
COMMAND_SHAPED = re.compile(r"\s-{1,2}\w|[|/<>=]|&&|\s\.")  # an option, a path, a pipe, a placeholder
SEGMENTS = re.compile(r"\|\||&&|\||;")
BUILTINS = {"cd", "echo", "export", "set", "unset", "source", ".", "if", "then", "else", "elif", "fi", "for", "do",
            "done", "while", "until", "case", "esac", "exit", "return", "true", "false", "test", "[", "[[", "read",
            "printf", "eval", "exec", "alias", "local", "pwd", "wait", "trap", "shift", "type", "command", "pushd",
            "popd", "sudo", "env", "time", "nohup", "xargs", "function", "declare", "let", "PY", "TOOL"}
PROGRAM = re.compile(r"^[A-Za-z][A-Za-z0-9._+-]*$")
SHELL_FENCES = {"", "bash", "sh", "shell", "zsh", "console", "terminal"}
FILE_LIKE = re.compile(r"\.(md|json|ya?ml|txt|toml|csv|html?|py|sh|js|ts)$", re.I)

def first_word(line):
    words = line.strip().lstrip("$").strip().split()
    while words and ("=" in words[0] or words[0] in ("sudo", "env", "time", "nohup")):
        words = words[1:]
    if not words:
        return None
    w = words[0]
    if w in BUILTINS or w.startswith(("#", "-", "<", "{", "scripts/", "./", "../", "/", "mcp__")) or "/" in w:
        return None
    if w[0].isupper():  # a tool's name (Read, Task), a key (Ctrl) or a placeholder (MIJI, PY)
        return None
    return w if PROGRAM.match(w) and not FILE_LIKE.search(w) else None

def commands_in(line, trusted, look_on_path=True):
    """The program each command of a line starts with. A line from a shell code fence is a command line; one
    from a code span or an unlabelled fence counts only where it looks like a command or, with LOOK_ON_PATH, names
    an installed program that is not also an ordinary word."""
    found = set()
    for segment in SEGMENTS.split(line):
        w = first_word(segment)
        if w and (trusted or COMMAND_SHAPED.search(segment.strip()) or
                  (look_on_path and shutil.which(w) and w not in PROSE_WORDS)):
            found.add(w)
    return found

def requires_of(skill, look_on_path=True):
    """Outside programs a skill appears to call: `allowed-tools: Bash(x...)` and `compatibility:` in its
    frontmatter, and the first word of command lines in code spans and shell code fences, without shell built-ins
    and the skill's own scripts. A heuristic: detected, check each. Without LOOK_ON_PATH, nothing depends on what
    is installed on this machine."""
    found = set()
    for p in (q for q in o.unlinked_files_of(skill) if q.suffix.lower() == ".md"):
        text = p.read_text(encoding="utf-8", errors="replace")
        meta = o.frontmatter(text) if p.name == "SKILL.md" else {}
        found |= set(re.findall(r"Bash\(\s*([A-Za-z][\w.+-]*)", str(meta.get("allowed-tools", ""))))
        found |= {w for w in re.findall(r"`([A-Za-z][\w.+-]*)`", str(meta.get("compatibility", ""))) if PROGRAM.match(w)}
        for lang, block in re.findall(r"```([\w-]*)\n(.*?)```", text, re.S):
            if lang.lower() in SHELL_FENCES:
                found |= {w for line in block.splitlines() for w in commands_in(line, bool(lang), look_on_path)}
        for span in re.findall(r"(?<!`)`([^`\n]+)`(?!`)", re.sub(r"```.*?```", "", text, flags=re.S)):
            if " " in span.strip():
                found |= commands_in(span, False, look_on_path)
    return sorted(found)

def cmd_requires(a):
    live = Path(a.live).expanduser()
    o.refuse_sources_anywhere([live, *(live / n for n in a.skill or [])])
    names = a.skill or sorted(d.name for d in live.iterdir() if (d / "SKILL.md").is_file() and d.name not in o.OWN_SKILLS)
    per_skill = {n: requires_of(live / n) for n in names if (live / n / "SKILL.md").is_file()}
    programs = {}
    for skill, progs in per_skill.items():
        for prog in progs:
            programs.setdefault(prog, {"skills": [], "installed": shutil.which(prog) is not None})["skills"].append(skill)
    print_json({"label": "detected, check each", "skills": per_skill, "programs": programs})

def print_json(data):
    json.dump(data, sys.stdout, indent=1)
    print()

def add_shape_parsers(sub):
    s = sub.add_parser("shape", help="the layout facts of a skill against the standard shape")
    s.add_argument("--skill", required=True, help="a skill folder")
    s.add_argument("--with", dest="with_", action="append", help="another skill folder of the same set")
    s.set_defaults(fn=cmd_shape)
    r = sub.add_parser("requires", help="outside programs the skills appear to need (detected, check each)")
    r.add_argument("--live", required=True)
    r.add_argument("--skill", action="append", help="only these skills (default: all in LIVE)")
    r.set_defaults(fn=cmd_requires)
