"""What a scenario's story presumes of its starting state, checked by script on the state as built, and whether its
file checks could be passed by a session that does nothing. Both build the scenario's projects for real (no session).

A scenario lists its premises under "presumes", in a small fixed vocabulary:

  skill  name state        present or absent in the skills folder
  manual  count            skills in the manual, as `scan` counts them
  usage  skill verdict     the verdict `usage` gives the skill (used, unused, too-new, log-too-short, no-log, ...)
  shape  skill ok          whether `shape` finds the skill in the standard shape
  logging  answer          yes, no or unasked on this machine
  returned  count          skills that came back, as `scan` counts them
  observations  skill count   open observations of the skill
  update  skill            `updates check` finds something newer for the skill
  contains  path value     a file holds the text: project-relative, ~/... in the fake home, or {sources}/...
  history  kind count      complete history entries of that kind
  runs-nothing  skill      the skill's text tells the agent to run no program (a test session may not run one):
                           its jobs end in text or files judged without running anything
"""
import json, re, secrets, shutil, subprocess, sys
from pathlib import Path

import build
import checks as ck
from paths import SCRIPTS

ARGS = {"skill": ({"name": str, "state": str}, {}), "manual": ({"count": int}, {}),
        "usage": ({"skill": str, "verdict": str}, {}), "shape": ({"skill": str, "ok": bool}, {}),
        "logging": ({"answer": str}, {}), "returned": ({"count": int}, {}),
        "observations": ({"skill": str, "count": int}, {}), "update": ({"skill": str}, {}),
        "contains": ({"path": str, "value": str}, {}), "history": ({"kind": str, "count": int}, {}),
        "runs-nothing": ({"skill": str}, {})}
RUN_WORDS = re.compile(r"(?i)(?<!not )(?<!never )\b(run|runs|execute|invoke|call)\s+`?([\w./-]+)")

def tool(run, *args):
    p = subprocess.run([sys.executable, str(SCRIPTS / "organizer.py"), *map(str, args)], capture_output=True,
                       text=True, env=run["env"], cwd=run["project"], timeout=120)
    try:
        return json.loads(p.stdout)
    except ValueError:
        return {}

def common(run):
    return ("--home", run["mijidir"], "--live", run["live"])

def scan(run):
    return tool(run, "scan", *common(run))

def found(run, premise):
    """(holds, what was found)."""
    kind = premise["premise"]
    if kind == "skill":
        present = (run["live"] / premise["name"] / "SKILL.md").is_file()
        return present == (premise["state"] == "present"), "present" if present else "absent"
    if kind in ("manual", "returned"):
        n = scan(run).get("counts", {}).get(kind)
        return n == premise["count"], n
    if kind == "usage":
        rows = {r["folder"]: r["verdict"] for r in tool(run, "usage", *common(run)).get("live", [])}
        return rows.get(premise["skill"]) == premise["verdict"], rows.get(premise["skill"])
    if kind == "shape":
        ok = tool(run, "shape", "--skill", run["live"] / premise["skill"]).get("meets_layout")
        return ok is premise["ok"], ok
    if kind == "logging":
        path = run["mijidir"] / "local" / "logging.json"
        answer = json.loads(path.read_text(encoding="utf-8"))["answer"] if path.is_file() else "unasked"
        return answer == premise["answer"], answer
    if kind == "observations":
        n = tool(run, "observations", "--home", run["mijidir"]).get("skills", {}).get(premise["skill"], {}).get("open", 0)
        return n == premise["count"], n
    if kind == "update":
        newer = tool(run, "updates", "check", *common(run)).get("newer", {})
        return premise["skill"] in newer, sorted(newer)
    if kind == "contains":
        text = premise["path"]
        base = run["fake_home"] / text[2:] if text.startswith("~/") else \
            run["sources"] / text[len("{sources}/"):] if text.startswith("{sources}/") else run["project"] / text
        ok = base.is_file() and premise["value"] in base.read_text(encoding="utf-8", errors="replace")
        return ok, "holds it" if ok else "does not hold it"
    if kind == "runs-nothing":
        found = program_steps(run["live"] / premise["skill"])
        return not found, found or "no program"
    entries = tool(run, "history", "--home", run["mijidir"]).get("entries", [])
    n = sum(e.get("kind") == premise["kind"] and e.get("state") == "complete" for e in entries)
    return n == premise["count"], n

def program_steps(skill):
    """What in a skill's text tells the agent to run a program: an inline program as code, or `run <program>`."""
    import skilltext
    found = []
    for md in sorted(skill.rglob("*.md")):
        text = md.read_text(encoding="utf-8", errors="replace")
        found += [c for _, c, _ in skilltext.findings(text)]
        found += [m.group(0) for m in RUN_WORDS.finditer(text)
                  if m.group(2) in skilltext.PROGRAMS or m.group(2).endswith((".sh", ".py", ".js"))]
    return found

def idle_context(run, scenario):
    """The checks' view of a run in which the session did nothing at all."""
    ctx = {k: run[k] for k in ("project", "live", "mijidir", "fake_home", "dotdir")}
    ctx.update(git_env=run["env"], scripted=scenario["person"].get("pages", []))
    ctx["start"] = ctx["end"] = ck.state_of(ctx)
    ctx.update(pages=[], turns=[], tool_calls=[], said=[])
    return ctx

def evaluate(scenario):
    """[problems] for one scenario: each premise that does not hold on each of its projects, and file checks a
    session doing nothing would pass when the scenario does not say that is its point."""
    problems, run_id = [], f"premises-{secrets.token_hex(4)}"
    try:
        for name in scenario["projects"]:
            try:
                run = build.build(name, run_id, scenario.get("installed", []))
            except Exception as e:  # noqa: BLE001 -- a step that breaks is a starting state that cannot be built
                problems.append(f"{scenario['id']} on {name}: the starting state cannot be built: {e}")
                continue
            for premise in scenario.get("presumes", []):
                holds, what = found(run, premise)
                if not holds:
                    problems.append(f"{scenario['id']} on {name}: presumes {premise}, but found {what}")
            idle = [c for c in ck.run_checks(idle_context(run, scenario), scenario.get("checks", []))]
            if all(c["pass"] for c in idle) and not scenario.get("expects_nothing"):
                problems.append(f"{scenario['id']} on {name}: a session that does nothing passes every file check; "
                                "add a check of what should happen, or mark the scenario \"expects_nothing\"")
    finally:
        shutil.rmtree(build.scratch_base() / run_id, ignore_errors=True)
    return problems
