"""What one scenario session may do, and the command each of its turns starts with. Python 3 stdlib only.

The default command is Claude Code's, as the test runner's is (skills/miji/scripts/sessions.py), with one
difference: a scenario is a conversation, so every turn after the first resumes the same session with the person's
reply. Never the skip-permissions flag. A -p run has nobody to ask, so a tool call that needs permission and is not
allowed below is denied; reads need no permission in Claude Code, so the folders the session must not read are
denied by name. For the scratch project P, its dot folder D (and each linked target's folder), the fake home H, the
person's folder F, this repository R and the real home folder U:

  allowed  Read(//P/**) Edit(//P/**) Read(//H/**) Edit(//H/<personal root>/skills/**) Skill and the interpreter's
           version probes the hub names: Bash(python3 --version), Bash(python --version), Bash(py -3 --version)
           Bash(python3 <skills>/miji/scripts/organizer.py:*) and Bash(python3 <skills>/miji/scripts/log_use.py:*),
           for <skills> as the absolute path of D/skills and of each linked folder, and as the path from P (the
           natural call from the project root; a second copy reached by `cd` first needs a compound command, which
           no rule allows)
  denied   Read and Edit of //R/**, //U/**, //F/**; Edit of <skills>/miji*/**, //P/.git/**, //P/**/.git/**,
           //P/<dot>/settings*.json for every dot folder, //P/.mcp.json, //P/**/skills/miji*/** and
           //P/**/miji/scripts/** (no second copy of miji anywhere in the project); WebFetch WebSearch

The allowed organizer.py rule lets the session run any of miji's commands with any arguments, so argument rules do
not confine it: the confinement file does (skills/miji/scripts/confined.py), written beside the installed scripts
where the session may not edit. Every session also gets --max-budget-usd, its allowance (budget.py).
"""
import os, shlex, sys
from pathlib import Path

import organizer as o
import sessions as s
from paths import REPO

SESSION_ENV = "MIJI_SCENARIO_SESSION"  # a command template, for the harness's own tests (stand-in sessions)
DEFAULT_SESSION = ["claude", "-p", "{request}", "--resume", "{resume}", "--output-format", "stream-json", "--verbose",
                   "--model", "{model}", "--max-budget-usd", "{budget}", "--setting-sources", "project,local",
                   "--strict-mcp-config",
                   "--permission-mode", "default", "--allowedTools", "{allow}", "--disallowedTools", "{deny}"]
SCRIPTS = ("organizer.py", "log_use.py")
PROTECTED = (".git/**", "**/.git/**", ".mcp.json", *(f"{d}/settings*.json" for d in o.PROJECT_DOTDIRS),
             "**/skills/miji*/**", "**/miji/scripts/**")  # no second copy of miji's scripts or skills anywhere

def template():
    """(argv template, kind). A custom one may not skip permission checks, and needs {request}."""
    raw = os.environ.get(SESSION_ENV)
    argv = shlex.split(raw) if raw else list(DEFAULT_SESSION)
    if not any("{request}" in t for t in argv):
        sys.exit(f"{SESSION_ENV} must contain {{request}}, where the request or the person's reply goes.")
    never = [t for t in argv if any(n in t for n in s.NEVER)]
    if never:
        sys.exit(f"The scenario session command may not skip the tool's permission checks ({', '.join(never)}).")
    return argv, ("custom" if raw else "default")

def skills_folders(run):
    """Every way the session may name the skills folder: its own and each linked target's, project-relative."""
    return [f"{run['dotdir']}/skills", *run.get("links", [])]

def skills_paths(run):
    """The absolute paths of the skills folder and each linked target's folder."""
    return [str(Path(run["project"]) / r) for r in skills_folders(run)]

def rules(run):
    p, h, f = (Path(run[k]).as_posix() for k in ("project", "fake_home", "person"))
    allow = [s.path_rule("Read", p), s.path_rule("Edit", p), s.path_rule("Read", h),
             *(s.path_rule("Edit", f"{h}/{root}/skills") for root in o.PERSONAL_DIRS), "Skill",
             *(f"Bash(python3 {where}/miji/scripts/{script}:*)" for where in skills_paths(run) for script in SCRIPTS),
             *(f"Bash(python3 {where}/miji/scripts/{script}:*)" for where in skills_folders(run) for script in SCRIPTS),
             *(f"Bash({v} --version)" for v in ("python3", "python", "py -3"))]
    deny = [*(s.path_rule(t, d) for d in (REPO.as_posix(), Path.home().as_posix(), f) for t in ("Read", "Edit")),
            *(f"Edit(/{p}/{rel}/miji*/**)" for rel in skills_folders(run)), *(f"Edit(/{p}/{x})" for x in PROTECTED),
            "WebFetch", "WebSearch"]
    return allow, deny

def turn_argv(argv, run, text, session_id, model, budget=None):
    allow, deny = rules(run)
    return s.fill(argv, {"request": text, "resume": session_id, "model": model, "allow": allow, "deny": deny,
                         "budget": None if budget is None else f"{budget:.4f}"})

def session_env(run, launcher, model):
    """The run's allow-listed environment with the fake home, the stand-in browser, the run's marker (procs.py), and
    the model for any test sessions miji itself starts in the run. The confinement is not here: it is the file
    write_confinement puts beside the installed scripts, which the session may not edit."""
    import procs
    env = {**run["env"], "BROWSER": str(launcher), procs.MARKER: run["marker"]}
    if model:
        env["MIJI_TEST_MODEL"] = model
    return env

TEST_WORKERS = 2  # test sessions miji may run at once inside a scenario turn (the confinement file clamps it)

def write_confinement(run, launcher, session_budget_usd, grader_model=None):
    """LIVE/miji/CONFINED in the throwaway project (skills/miji/scripts/confined.py reads it); its text is kept in
    the run so the own-skills check can tell it was not changed."""
    import confined
    run["confined_text"] = confined.write(run["live"], [run[k] for k in ("project", "fake_home", "sources")],
                                          [REPO, Path.home()], launcher, session_budget_usd, scratch=run["root"],
                                          test_workers=TEST_WORKERS, grader_model=grader_model)

def refuse_temp_inside_home(base):
    """The real home folder is denied to the session, and a rule cannot exempt a folder inside a denied one."""
    if o.is_under(base, Path.home()):
        sys.exit(f"The temporary folder ({base.parent}) is inside the home folder, which scenario sessions are denied. "
                 "Set TMPDIR to a folder outside it.")
