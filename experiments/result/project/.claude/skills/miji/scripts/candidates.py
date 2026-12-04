"""miji candidates: the table of skills found outside, scored against the selection rubric (ADR 0005). Python 3
stdlib only; used by organizer.py (`candidates table`).

The scores file is written by the agent from the facts its search agents returned:
  {"for": <the skill it would improve>, "candidates": [{"name", "link", "facts": {criterion id: fact},
   "scores": {criterion id: 0-5}, "decision": "take" | "skip", "reason": <one sentence>}]}
The script computes each weighted total from the rubric as the project has it and writes CANDIDATES.md, which
goes on a review page; the person changes a Decision line there.
"""
import html, json, re, sys
from pathlib import Path

import organizer as o
import rubrics

CANDIDATES_MD = "CANDIDATES.md"
MAX_SCORE = 5
DECISIONS = ("take", "skip")

def read_scores(path):
    try:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"{path} is not readable JSON ({e}).")
    if not isinstance(data, dict) or not isinstance(data.get("candidates"), list) or not data["candidates"]:
        sys.exit(f'{path} must be {{"for": <skill>, "candidates": [...]}} with at least one candidate.')
    return data

def candidate_problem(c, ids):
    if not isinstance(c, dict):
        return "a candidate is an object"
    name = c.get("name")
    for key in ("name", "link", "reason"):
        if not isinstance(c.get(key), str) or not c[key].strip():
            return f"{name or 'a candidate'}: {key} is missing"
    if c.get("decision") not in DECISIONS:
        return f"{name}: decision must be take or skip"
    facts, scores = c.get("facts"), c.get("scores")
    if not isinstance(facts, dict) or not isinstance(scores, dict):
        return f"{name}: facts and scores map each criterion id to a fact and a score"
    stray = sorted((set(facts) | set(scores)) - set(ids))
    if stray:
        return f"{name}: {', '.join(stray)} is not a criterion of the selection rubric ({', '.join(ids)})"
    missing_fact = [i for i in ids if not isinstance(facts.get(i), str) or not facts[i].strip()]
    if missing_fact:
        return f"{name}: no fact for {', '.join(missing_fact)}"
    bad = [i for i in ids if type(scores.get(i)) is not int or not 0 <= scores[i] <= MAX_SCORE]
    if bad:
        return f"{name}: each score is a whole number from 0 to 5 ({', '.join(bad)} is missing or out of range)"
    return None

def totals(c, criteria):
    total = sum(k["weight"] * c["scores"][k["id"]] for k in criteria)
    most = MAX_SCORE * sum(k["weight"] for k in criteria)
    return {"name": c["name"], "total": total, "most": most, "percent": round(100 * total / most),
            "decision": c["decision"]}

MARKDOWN_SIGNS = re.compile(r"([\\`*_\[\]#|!~])")

def cell(text):
    """One line of plain text: HTML escaped, every Markdown sign escaped, so a fact can add no markup or row."""
    return MARKDOWN_SIGNS.sub(r"\\\1", html.escape(" ".join(str(text).split()), quote=False))

def markdown(target, rubric, rows):
    lines = [f"# Outside candidates for {cell(target)}", "",
             f"Scored against the selection rubric ({Path(rubric['file']).name}, hash {rubric['hash']}): each "
             "criterion from 0 to 5, times its weight; the total is out of the most possible. Change a Decision line "
             "to say what you want; nothing is fetched until this page is approved.", ""]
    for c, t in rows:
        lines += [f"## {cell(c['name'])}: {t['total']} of {t['most']} ({t['percent']}%)", "",
                  f"- Link: {cell(c['link'])}", f"- Decision: {c['decision']}", f"- Why: {cell(c['reason'])}", "",
                  "| Criterion | Weight | Fact | Score | Weighted |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {k['id']} | {k['weight']} | {cell(c['facts'][k['id']])} | {c['scores'][k['id']]} | "
                  f"{k['weight'] * c['scores'][k['id']]} |" for k in rubric["criteria"]]
        lines.append("")
    return "\n".join(lines)

def cmd_candidates_table(a):
    home = Path(a.home).expanduser()
    o.unit_id(a.id)
    if a.id.endswith(o.REVIEW_SUFFIXES):  # its page's id is the folder's, like an archive's
        sys.exit(f"--id {a.id} ends in -spec or -diff, which names another unit's review. Choose another id.")
    folder = home / "staging" / a.id
    if (folder / "UNIT.json").exists():
        sys.exit(f"{folder} is a unit's staging folder; write the candidates into a folder of their own, such as "
                 "staging/cultivate-<date>.")
    rubric = rubrics.load(home, "selection")
    ids = [k["id"] for k in rubric["criteria"]]
    data = read_scores(a.scores)
    names = [c.get("name") for c in data["candidates"] if isinstance(c, dict)]
    twice = sorted({n for n in names if isinstance(n, str) and names.count(n) > 1})
    if twice:
        sys.exit(f"{a.scores}: {', '.join(twice)} is listed twice; each candidate once.")
    for c in data["candidates"]:
        problem = candidate_problem(c, ids)
        if problem:
            sys.exit(f"{a.scores}: {problem}.")
    rows = sorted(((c, totals(c, rubric["criteria"])) for c in data["candidates"]), key=lambda r: -r[1]["total"])
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / CANDIDATES_MD
    out.write_text(markdown(str(data.get("for") or "this project"), rubric, rows), encoding="utf-8")
    json.dump({"file": str(out), "rubric_hash": rubric["hash"], "candidates": [t for _, t in rows]}, sys.stdout,
              indent=1, ensure_ascii=False)
    print()

def add_candidates_parser(sub):
    p = sub.add_parser("candidates", help="outside candidates scored against the selection rubric")
    inner = p.add_subparsers(dest="candidates_cmd", required=True)
    t = inner.add_parser("table", help="weighted totals from the selection rubric, written to CANDIDATES.md")
    t.add_argument("--home", required=True)
    t.add_argument("--id", required=True, help="the staging folder to write into, such as cultivate-<date>")
    t.add_argument("--scores", required=True, help="the scores file (JSON) the agent wrote from the facts found")
    t.set_defaults(fn=cmd_candidates_table)
