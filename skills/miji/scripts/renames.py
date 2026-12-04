"""miji renames: where a skill's old name is rewritten when it is adopted under its fa- name, and what counts as
"only renamed". Python 3 stdlib only; used by apply.py (a yes in chat, a source skill's one page), family.py,
batch.py and catalog.py.

A name is rewritten only where the mention is certainly the skill, by zone:
- "project" (a file outside skill folders and instructions files) and "code" (a fenced block in Markdown, or any
  file of a skill folder that is not Markdown): only a path into the project's own skills folder,
  `<.claude|.agents|.opencode>/skills/<name>`, starting a token (optionally after ./), never in a URL or after
  another folder. In a skill folder also a sibling's `../<name>/SKILL.md` that climbs exactly out of this skill.
- "prose" (Markdown outside fences and frontmatter, in a skill folder or an instructions file): those paths; a
  slash command, `/name` as a whole token with no HTTP method or curl before it and no path word (WORKDIR, mount,
  cd, folder, ...) on the line, bare or alone in backticks, after a word that invokes it (run, use, type, call,
  invoke, try, via, optionally "the"; or used, called, invoked or run by; a list such as "use /a, `/b` or /c"
  counts whole) and then followed by the end of the sentence, punctuation or a word such as "to", "and" or
  "first"; in backticks also as the whole of a list item, heading or table cell (sentence punctuation other than a
  colon after it allowed), in bold at the start of one
  (`- **`/name`** does ...`), or named a command or skill ("the `/name` command"); a name of several parts alone
  in backticks anywhere unless a route word (at, page, route, endpoint, URL, browser) is next to it; "the <name> skill" and
  "`<name>` skill"; for a name of several parts, "`<name>`"; a name in quotes or backticks given to the Skill
  tool (`call the Skill tool with "name"`, `... twice, for "a" and "b"`); and, in the skill's own SKILL.md, a
  heading that is exactly its name. Inside any other inline code span, and inside a quoted citation of another
  repository at a commit, nothing counts.
- "frontmatter": nothing (the `name:` line is set on its own).
Every other mention is left as is, and listed.
"""
import re
from pathlib import Path

import organizer as o

EXEC_BITS = 0o111
MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdx"}
DOTDIRS = (".claude", ".agents", ".opencode")
# a path into the project's own skills folder starts a token (optionally ./): never in a URL, after ~/ or a folder
SKILLS_PATH = re.compile(r"(?:^|[\s(\[\"'`<])(?:\./)?(?:" + "|".join(re.escape(d) for d in DOTDIRS) + r")/skills/$")
# in a skill folder, a sibling skill's SKILL.md by a relative path that climbs exactly out of this skill: from a
# file at its top ../<name>/SKILL.md, from references/ ../../<name>/SKILL.md
SIBLING_BEFORE = re.compile(r"(?:^|[\s(\[\"'`<])((?:\.\./)+)$")
SIBLING_AFTER = re.compile(r"/SKILL\.md(?![\w-]|\.\w)")
# a name in quotes or backticks handed to the Skill tool: "call the Skill tool with "plan"", "the Skill tool twice,
# for "a" and "b"": with or for right after it (one word such as twice between), then only quoted names
SKILL_TOOL = re.compile(r"\bSkill tool(?:\s+\w+)?,?\s+(?:with|for)\s+"
                        r"(?:([\"`])[\w-]+\1(?:\s*,\s*|\s+(?:and|or)\s+))*([\"`])$")
# a quoted citation of another repository at a commit ("As of `acme/skills@abc1234`, ..."): its names are its own
CITED_REPO = re.compile(r"[\w.-]+/[\w.-]+@[0-9a-f]{7,40}\b")
WEB_REQUEST = re.compile(r"\b(?:GET|POST|PUT|PATCH|DELETE|HEAD|curl)\b")
PATH_WORDS = re.compile(r"(?i)\b(?:workdir|mount|cd|directory|folder|path|copy)\b")
# a word on the line that makes a backticked `/name` of several parts a web route rather than the skill's command
ROUTE_WORDS = re.compile(r"(?i)\b(?:at|pages?|routes?|endpoints?|urls?|browser)\b")
ROUTE_BEFORE, ROUTE_AFTER = 4, 3  # only words this close to the mention make it a route
# right after a word that invokes it, or later in a list that follows one ("use /a, /b or /c")
# (in backticks or not: "use `/a`, `/b` or `/c`")
# (also passive: "used by", "called by", "invoked by", "run by"; never a bare "by")
INVOKED = re.compile(r"(?i)(?:^|\W)(?:run|use|type|call|invoke|try|via|(?:used|called|invoked|run)\s+by)\s+(?:the\s+)?"
                     r"(?:`?/[\w-]+`?(?:\s*,\s*|\s+(?:and|or)\s+))*`?/$")
# and then followed by the end, punctuation, a closing quote or bracket, or a word that goes on about running it
INVOKED_END = re.compile(r"(?i)\s*$|[.,;:!?)\]}\"'`]|\s+(?:and|or|to|then|when|if|before|after|first|command|skill)\b")
NOT_AFTER_COMMAND = re.compile(r"[/{=\w-]|\.\w|:(?!\s|$)")  # a path, a file name (/debug.log), a key or a port
# a backticked `/name` that is the whole of a list item, a heading or a table cell; or named a command on the line
WHOLE_ITEM = re.compile(r"\s*(?:[-*+]|\d+[.)]|#+)\s+`/$")
CELL_START = re.compile(r"(?:^|\|)\s*`/$")
CLOSES = r"[.,;!?)\]\"']*"  # sentence punctuation that may end such an item or cell, as a space may; never a
# colon, which is how routes and paths are listed ("- `/build`: the output folder")
BOLD_START = re.compile(r"\s*(?:(?:[-*+]|\d+[.)])\s+|\|\s*)\*\*`/$")  # - **`/name`** goes on to say what it does
NAMED_COMMAND_BEFORE = re.compile(r"(?i)\bcommand\s+`/$")
NAMED_COMMAND_AFTER = re.compile(r"(?i)`\s+(?:command|skill)\b")

def name_line_index(text):
    """Index of the frontmatter `name:` line, the one line a rename may rewrite outright; None if absent."""
    lines = text.lstrip(o.BOM).split("\n")
    end = o.frontmatter_end(lines)
    return next((i for i in range(1, end) if lines[i].startswith("name:")), None) if end else None


def name_pattern(name):
    """Where the scan reads an old name as a name, to find who names whom (catalog.mentioned). A name of several
    parts counts as any whole word; a one-word name only where it is marked as a name: a command, a path part, in
    backticks, followed by the word skill, or a whole heading. This finds; it never decides a rewrite."""
    word, before, after = re.escape(name), r"(?<![\w-])", r"(?![\w-])"
    if not name.isalpha():
        return f"{before}{word}{after}"
    command = rf"(?<=/)(?<![^\s(\[{{`]/){word}{after}"
    path_part = rf"(?<=[\w.-]/){word}(?=/)"
    ticked = rf"(?<=`){word}{after}|{before}{word}(?=`)"
    return rf"{command}|{path_part}|{ticked}|{before}{word}(?=\s+skill\b)|(?<=# )(?i:{word})(?=\s*$)"

def kind_of(rel, text=""):
    """"markdown", "gitignore" (whose comment lines are never rewritten) or "other", by the file's name."""
    if Path(rel).name == ".gitignore":
        return "gitignore"
    return "markdown" if Path(rel).suffix.lower() in MARKDOWN_SUFFIXES else "other"

def zones(lines, kind, scope):
    """The zone of each line: "project" for every line of a file outside skill folders and instructions files;
    otherwise "frontmatter", "prose" or "code" (a fenced block, or a file that is not Markdown)."""
    if scope == "project":
        return ["comment" if kind == "gitignore" and x.lstrip().startswith("#") else "project" for x in lines]
    if kind != "markdown":
        return ["code"] * len(lines)
    end = o.frontmatter_end([x.lstrip(o.BOM) for x in lines[:1]] + lines[1:])
    out, fence = [], None
    for i, line in enumerate(lines):
        s = line.strip()
        opens = re.match(r"(`{3,}|~{3,})", s)
        if end is not None and i <= end:
            out.append("frontmatter")
        elif fence is not None:
            out.append("code")
            fence = None if s.startswith(fence) and not s.strip(fence[0]) else fence
        else:
            out.append("code" if opens else "prose")
            fence = opens.group(1) if opens else None
    return out

def slash_command(before, after, several_parts=False):
    """A `/name` that is certainly the skill's command: right after a word that invokes it and then followed by
    the end of the sentence or a word that goes on about running it; alone in backticks (with no word on the line
    that makes it a path) also as a whole list item, heading or table cell, or named a command (ticked_command);
    a name of several parts alone in backticks anywhere, unless a word next to it makes it a web route."""
    if NOT_AFTER_COMMAND.match(after) or WEB_REQUEST.search(before):
        return False
    if before.endswith("`/"):
        return after.startswith("`") and not PATH_WORDS.search(near(before, after)) and (
            ticked_command(before, after) or (several_parts and not ROUTE_WORDS.search(near(before, after))))
    return INVOKED.search(before) is not None and INVOKED_END.match(after) is not None

def near(before, after):
    """The words next to a backticked mention: up to ROUTE_BEFORE words before it and ROUTE_AFTER after it."""
    return " ".join(before[:-2].split()[-ROUTE_BEFORE:] + after[1:].split()[:ROUTE_AFTER])

def ticked_command(before, after):
    """A `/name` alone in backticks, `before` ending in "`/" and `after` starting with "`": after a word that invokes
    it (followed as a bare form is), the whole of a list item, heading or table cell, or named a command."""
    rest = after[1:]
    return ((INVOKED.search(before) is not None and INVOKED_END.match(rest) is not None)
            or (WHOLE_ITEM.fullmatch(before) is not None and re.fullmatch(CLOSES + r"\s*", rest) is not None)
            or (CELL_START.fullmatch(before) is not None and re.match(CLOSES + r"\s*\|", rest) is not None)
            or (BOLD_START.fullmatch(before) is not None and rest.startswith("**"))
            or NAMED_COMMAND_BEFORE.search(before) is not None or NAMED_COMMAND_AFTER.match(after) is not None)

def in_prose(before, after, name):
    """True when the mention between `before` and `after`, on a prose line, is certainly the skill."""
    if in_citation(before):
        return False
    tool = SKILL_TOOL.search(before)
    if tool and after.startswith(tool.group(2)):
        return True
    ticked = before.endswith("`") and after.startswith("`")
    if ticked and ("-" in name or re.match(r"`\s+skill\b", after)):
        return True
    if before.count("`") % 2:  # inside an inline code span: only a form that starts the span
        return before.endswith("`/") and slash_command(before, after, "-" in name)
    return bool(re.search(r"(?:^|\W)[Tt]he $", before) and re.match(r" skill\b", after)) or slash_command(before, after)

def in_citation(before):
    """Inside a double-quoted span that cites another repository at a commit."""
    quote = before.rfind('"')
    return before.count('"') % 2 == 1 and CITED_REPO.search(before[quote:]) is not None

def substitution(mapping):
    """A function rewriting one line, sub(line, zone, own=None, depth=None): each old name, where the module's rule
    says the mention is the skill, becomes its new name. `own` is the new name of the skill whose own SKILL.md this
    is, whose heading may be its name (exactly, case included: `# Plan` is a title). `depth` is how many folders
    deep in its skill the file is (0 at the top; None outside a skill folder), for sibling paths. Longer names are
    tried first; each place is rewritten once."""
    names = sorted(mapping, key=len, reverse=True)
    rx = re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?![\w-])" for n in names))

    def sub(line, zone, own=None, depth=None):
        if zone in ("frontmatter", "comment"):
            return line
        heading = re.fullmatch(r"(#+ )(\S+)(\s*)", line) if zone == "prose" and own else None
        if heading and mapping.get(heading.group(2)) == own:
            return heading.group(1) + own + heading.group(3)

        def one(m):
            before, after = line[:m.start()], line[m.end():]
            up = SIBLING_BEFORE.search(before)
            sibling = (up and depth is not None and up.group(1).count("../") == depth + 1
                       and SIBLING_AFTER.match(after))
            sure = (SKILLS_PATH.search(before) or (scope_is_skill(zone) and sibling)
                    or (zone == "prose" and in_prose(before, after, m.group())))
            return mapping[m.group()] if sure else m.group()
        return rx.sub(one, line)
    return sub

def scope_is_skill(zone):
    """Prose and code are zones of a skill folder or an instructions file; "project" is any other file."""
    return zone in ("prose", "code")

def rewrite_lines(lines, sub, kind, scope="skill", own=None, depth=None):
    return [sub(x, z, own, depth) for x, z in zip(lines, zones(lines, kind, scope))]

def depth_in_skill(rel):
    """How many folders deep a file is in its skill, from its path inside the skill folder."""
    return len(Path(rel).parts) - 1

def rewrite_text(text, sub, kind="other", scope="skill", own=None, depth=None):
    """(new text, [(line number, before, after)]) with every reference rewritten, line by line."""
    lines = text.split("\n")
    out = rewrite_lines(lines, sub, kind, scope, own, depth)
    changed = [(i, x.rstrip("\r"), y.rstrip("\r")) for i, (x, y) in enumerate(zip(lines, out), 1) if x != y]
    return "\n".join(out), changed

def whole_words(names):
    return re.compile("|".join(rf"(?<![\w-]){re.escape(n)}(?![\w-])" for n in sorted(names, key=len, reverse=True)))

def likely_reference(before, after, name, zone):
    """Left as is, but probably the skill all the same: a name of several parts in prose or frontmatter, a slash
    form, a one-word name alone in backticks, a tool-style invocation such as Skill(name), or any form the prose
    rule rewrites (in frontmatter or code, or undone by the agent)."""
    return (("-" in name and zone in ("prose", "frontmatter")) or before.endswith("/")
            or (before.endswith("`") and after.startswith("`")) or re.search(r"\bSkill\($", before) is not None
            or in_prose(before, after, name))

def mentions(text, names, kind, scope, skip=()):
    """[(line number, line, zone, likely)] of each line still holding one of the names as a whole word, but the
    line numbers in `skip`. `likely`: probably a reference to the skill all the same (a name of several parts in a
    skill's prose or frontmatter, a slash form, a name alone in backticks, Skill(name); never in a project file)."""
    if not names:
        return []
    rx, lines = whole_words(names), text.split("\n")
    out = []
    for i, (x, zone) in enumerate(zip(lines, zones(lines, kind, scope)), 1):
        found = [m for m in rx.finditer(x)] if i not in skip else []
        if found:
            likely = zone not in ("project", "comment") and any(likely_reference(x[:m.start()], x[m.end():], m.group(), zone)
                                                for m in found)
            out.append((i, x.rstrip("\r"), zone, likely))
    return out

def forward_lines(a, history, mapping, kind, scope, own, depth):
    """Each source line with the rule's rewrites of the history's names (to the name live now) and of the unit's own;
    None when there are no history names. A history name is only ever rewritten forward, never back."""
    history = {k: v for k, v in (history or {}).items() if k not in mapping}
    if not history:
        return None
    return rewrite_lines(a, substitution({**history, **mapping}), kind, scope, own, depth)

def compare_lines(old_text, new_text, sub, mapping, kind, scope="skill", own=None, name_line=None,
                  allow_added=False, depth=None, history=None):
    """(True when new_text is old_text with some of the rule's rewrites, [lines where the agent added a rewrite]).
    With `allow_added`, a prose or code line may also have any whole-word old name replaced by its new name.
    `history` ({old name: the name live now}) adds names the rule may have rewritten forward only: a staged line
    holds the source line, or the rule's rewrite of that source line."""
    a, b = old_text.split("\n"), new_text.split("\n")
    if len(a) != len(b):
        return False, []
    renamed = lambda x: f"name: {own}" + ("\r" if x.endswith("\r") else "")
    whole = whole_words(mapping)
    every = lambda x: whole.sub(lambda m: mapping[m.group()], x)
    ra, rb = rewrite_lines(a, sub, kind, scope, own, depth), rewrite_lines(b, sub, kind, scope, own, depth)
    rf = forward_lines(a, history, mapping, kind, scope, own, depth) or a
    ro = rewrite_lines(rf, sub, kind, scope, own, depth) if rf is not a else ra
    kinds = zones(a, kind, scope)
    added = []
    for i, (x, y) in enumerate(zip(a, b)):
        if ra[i] == rb[i] or ro[i] == rb[i] or (i == name_line and y == renamed(x)):
            continue
        if not (allow_added and kinds[i] in ("prose", "code") and every(y) in (every(x), every(rf[i]))):
            return False, []
        added.append((i + 1, x.rstrip("\r"), y.rstrip("\r")))
    return True, added

def without_inserted_name(old_text, new_text, new_name):
    """new_text without the frontmatter name line (and, if old_text had no frontmatter, the frontmatter) that
    giving a skill its name inserts where old_text had no name line; new_text itself otherwise."""
    bom = o.BOM if new_text.startswith(o.BOM) else ""
    lines = new_text[len(bom):].split("\n")
    i = name_line_index(new_text)
    if name_line_index(old_text) is not None or i is None or lines[i].rstrip("\r") != f"name: {new_name}":
        return new_text
    rest = lines[:i] + lines[i + 1:]
    bare = [x.rstrip("\r") for x in rest[:3]]
    if o.frontmatter_end(old_text.lstrip(o.BOM).split("\n")) is None and bare == ["---", "---", ""]:
        rest = rest[3:]
    return bom + "\n".join(rest)

def old_names_of(src):
    """The source's folder name and frontmatter name, plus, for a local transfer whose record matches the
    inbox folder (`foo` came in as `fa-foo`), the folder it came from. Nothing else, however the record reads."""
    meta_name = o.frontmatter((src / "SKILL.md").read_text(encoding="utf-8", errors="replace")).get("name")
    names = {src.name, meta_name}
    origin = o.read_origin(o.origin_path(src.parent, src.name)) or {}
    came_from = Path(str(origin.get("source") or origin.get("folder_name") or "")).name  # outside: its name only
    if origin.get("is_local") is True and came_from and src.name in (came_from, o.adopted_name(came_from)):
        names.add(came_from)
    return {n for n in names if n}

def same_but_renamed(x_path, y_path, rel, sub, mapping, new_name, allow_added=False, history=None):
    """(True when the staged file differs from the source only by the rename, the lines an agent added)."""
    if (x_path.stat().st_mode ^ y_path.stat().st_mode) & EXEC_BITS:
        return False, []
    x, y = x_path.read_bytes(), y_path.read_bytes()
    if x == y:
        return True, []
    try:
        old_text, new_text = x.decode("utf-8"), y.decode("utf-8")
    except UnicodeDecodeError:
        return False, []
    kind = kind_of(rel)
    if rel != "SKILL.md":
        return compare_lines(old_text, new_text, sub, mapping, kind, allow_added=allow_added, depth=depth_in_skill(rel),
                             history=history)
    old_text, new_text = (o.unstamped(t.encode("utf-8")).decode("utf-8") for t in (old_text, new_text))
    new_text = without_inserted_name(old_text, new_text, new_name)
    return compare_lines(old_text, new_text, sub, mapping, kind, own=new_name, name_line=name_line_index(old_text),
                         depth=0, allow_added=allow_added, history=history)

def renamed_files(src, new, mapping, allow_added=False, history=None):
    """(files of the staged skill that differ from the source by more than the rename, mode included; the lines
    an agent added a rewrite to, as (file, line, before, after)). `mapping` holds every old name to rewrite;
    `history`, the names the history renamed, which the rule rewrites forward only."""
    sub = substitution(mapping)
    before = {p.relative_to(src).as_posix(): p for p in o.files_of(src)}
    after = {p.relative_to(new).as_posix(): p for p in o.files_of(new)}
    bad, added = sorted(set(before) ^ set(after)), []
    for rel in sorted(set(before) & set(after)):
        ok, lines = same_but_renamed(before[rel], after[rel], rel, sub, mapping, new.name, allow_added, history)
        if not ok:
            bad.append(rel)
        added += [(rel, *line) for line in lines]
    return bad, added

def not_a_rename(src, new, old_names=None, more=None):
    """Files of the staged skill that differ from the source by more than what the rule itself rewrites (no
    rewrite added by hand), mode included. The old names are those old_names_of finds, unless given; `more` adds
    other names the rule may have rewritten, forward only (those the history renamed, to the name live now)."""
    return renamed_files(src, new, {n: new.name for n in old_names or old_names_of(src)}, history=more)[0]
