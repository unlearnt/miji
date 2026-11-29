"""miji rubrics: the two editable rubrics, each named for the decision it serves (ADR 0005). Python 3 stdlib only;
used by verify.py, candidates.py and organizer.py (`rubric show`).

Both are Markdown files in MIJIDIR, committed with the manual, created from the base in this skill's assets/ the
first time they are needed. Each holds exactly one table; text around it is for people and is not read.
  rubric-accepting-skill-changes.md   | id | kind | line |                      what a change must meet
  rubric-selecting-outside-skills.md  | id | criterion | weight | how to score 0-5 |   how outside skills are compared
The hash covers only what is read (the rows), so editing the prose around the table changes nothing.
"""
import hashlib, json, re, shutil, sys
from pathlib import Path

import organizer as o

ASSETS = Path(__file__).resolve().parent.parent / "assets"
KINDS = {
    "acceptance": {"file": "rubric-accepting-skill-changes.md", "columns": ["id", "kind", "line"]},
    "selection": {"file": "rubric-selecting-outside-skills.md",
                  "columns": ["id", "criterion", "weight", "how to score 0-5"]},
}
# What a failing line of the acceptance rubric reports, as a kind of failure the verifier names.
LINE_KINDS = ("special-case", "too-specific", "dropped-behaviour", "grew-without-reason", "shape", "team-rule")
MAX_WEIGHT = 10
SEPARATOR = re.compile(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?")

def split_row(line):
    """The cells of a table row: split on bars that are not escaped, `\\|` kept as a bar, outer bars dropped."""
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [" ".join(c.replace("\\|", "|").split()) for c in re.split(r"(?<!\\)\|", body)]

def tables(text):
    """[(line number of the header, [(line number, row text)])] for each block of consecutive lines starting with |."""
    found, current = [], None
    for n, line in enumerate(text.split("\n"), 1):  # only \n ends a line: a form feed or U+2028 stays in its row
        if line.strip().startswith("|"):
            if current is None:
                current = (n, [])
                found.append(current)
            current[1].append((n, line))
        else:
            current = None
    return found

def fail(path, message):
    sys.exit(f"{path}: {message}. Put it right in the file (the base is in {ASSETS / path.name}), then run "
             "`organizer.py rubric show` again.")

def read_text(path):
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as e:
        fail(path, f"byte {e.start} is not UTF-8; save the file as UTF-8")
    return text.removeprefix(o.BOM).replace("\r\n", "\n")

def parse(path, kind):
    """The rows of a rubric file as dicts, checked; a malformed edit stops with the line that is wrong."""
    columns = KINDS[kind]["columns"]
    found = tables(read_text(path))
    if not found:
        fail(path, f"no table found; it needs one table with the columns {' | '.join(columns)}")
    if len(found) > 1:
        fail(path, f"holds {len(found)} tables (lines {', '.join(str(t[0]) for t in found)}); a rubric has one table")
    rows = found[0][1]
    header = [c.lower() for c in split_row(rows[0][1])]
    if header != columns or len(rows) < 2 or not SEPARATOR.fullmatch(rows[1][1].strip()):
        fail(path, f"line {rows[0][0]}: the table's columns must be exactly {' | '.join(columns)}, then a separator line")
    out, seen = [], set()
    for n, line in rows[2:]:
        cells = split_row(line)
        if len(cells) != len(columns):
            fail(path, f"line {n} has {len(cells)} cells; each row has {len(columns)} ({' | '.join(columns)})")
        row = dict(zip(columns, cells))
        problem = row_problem(row, kind, seen)
        if problem:
            fail(path, f"line {n}: {problem}")
        seen.add(row["id"])
        out.append(typed(row, kind))
    if not out:
        fail(path, "the table has no rows")
    if kind == "selection" and not any(r["weight"] for r in out):
        fail(path, "every weight is 0, so no total can be computed; give at least one criterion a weight")
    return out

def row_problem(row, kind, seen):
    if not o.SKILL_NAME.match(row["id"]):
        return f"the id {row['id']!r} must be lowercase words joined by hyphens"
    if row["id"] in seen:
        return f"the id {row['id']} is used twice"
    empty = [k for k, v in row.items() if not v]
    if empty:
        return f"{', '.join(empty)} is empty"
    if kind == "acceptance" and row["kind"] not in LINE_KINDS:
        return f"the kind {row['kind']!r} is not one of {', '.join(LINE_KINDS)}"
    if kind == "selection" and not (re.fullmatch(r"[0-9]{1,2}", row["weight"]) and int(row["weight"]) <= MAX_WEIGHT):
        return f"the weight {row['weight']!r} must be a whole number from 0 to {MAX_WEIGHT}"
    return None

def typed(row, kind):
    if kind == "acceptance":
        return row
    return {"id": row["id"], "criterion": row["criterion"], "weight": int(row["weight"]),
            "how_to_score": row["how to score 0-5"]}

def rubric_hash(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode("utf-8")).hexdigest()[:16]

def ensure(home, kind):
    """(path, created): the project's rubric file, copied from the base the first time it is needed."""
    path = Path(home) / KINDS[kind]["file"]
    if path.is_symlink() or (path.exists() and not path.is_file()):
        sys.exit(f"{path} is not a plain file; a rubric is a Markdown file committed with the manual.")
    if path.is_file():
        return path, False
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ASSETS / path.name, path)
    return path, True

def load(home, kind):
    """{kind, file, created, hash, lines|criteria} for one rubric, created from the base if missing."""
    path, created = ensure(home, kind)
    rows = parse(path, kind)
    return {"kind": kind, "file": str(path), "created": created, "hash": rubric_hash(rows),
            ("lines" if kind == "acceptance" else "criteria"): rows}

def cmd_rubric_show(a):
    json.dump(load(Path(a.home).expanduser(), a.kind), sys.stdout, indent=1, ensure_ascii=False)
    print()

def add_rubric_parser(sub):
    p = sub.add_parser("rubric", help="the acceptance and selection rubrics")
    inner = p.add_subparsers(dest="rubric_cmd", required=True)
    show = inner.add_parser("show", help="create the rubric from its base if missing, check it, print it as JSON")
    show.add_argument("--kind", required=True, choices=sorted(KINDS))
    show.add_argument("--home", required=True)
    show.set_defaults(fn=cmd_rubric_show)
