"""Building the throwaway world one scenario run happens in, from a starting project's builder data: a project in the
system's temporary folder with miji installed in its layout, a fake home holding fake personal skills folders, local
git repositories standing in for sources, and the steps already done. Nothing here starts a model or reaches the
network. Everything is under one private folder per run:

  <run>/project/   the scratch project (a git repository unless the project says otherwise)
  <run>/home/      the fake home folder: .claude/skills, .agents/skills, .config/opencode/skills
  <run>/person/    the person's script and the page log: denied to the session
  <run>/sources/   local git repositories a scenario may name as {sources}/<name>
  <run>/tmp/       the temporary folder of everything run inside the session
"""
import json, os, secrets, subprocess, tempfile
from pathlib import Path

import organizer as o
import sessions as s
import steps as st
from paths import PROJECT_FILE, PROJECTS, REPO

# What a session's environment is built from, and nothing else: the path, the documented ways Claude Code
# authenticates (an API key, a long-lived OAuth token from `claude setup-token`, Bedrock or Vertex), and the locale.
ALLOWED_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN",
               "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "AWS_REGION", "AWS_ACCESS_KEY_ID",
               "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK", "ANTHROPIC_VERTEX_PROJECT_ID",
               "CLOUD_ML_REGION")
PASS_ENV = "MIJI_SCENARIO_PASS_ENV"  # names passed through as well, only with a stand-in session (the harness's tests)

def scratch_base():
    return Path(tempfile.gettempdir()).resolve() / "miji-scenarios"

def load_project(name):
    return json.loads((PROJECTS / name / PROJECT_FILE).read_text(encoding="utf-8"))

def base_env(fake_home, tmp):
    """The environment of everything run for a scenario: the allow-list, the fake home, its own temporary folder."""
    names = list(ALLOWED_ENV)
    if os.environ.get("MIJI_SCENARIO_SESSION"):
        names += [n for n in os.environ.get(PASS_ENV, "").split(",") if n]
    env = {k: os.environ[k] for k in names if k in os.environ}
    return {**env, "HOME": str(fake_home), "TMPDIR": str(tmp), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}

def new_run(name, run_id):
    """The run's folders, made private, and the facts every later step needs. The folder's name says nothing about
    the scenario: the session works inside it, and so does the grader's transcript."""
    data = load_project(name)
    root = s.private_folder(scratch_base() / run_id / secrets.token_hex(6))
    run = {"root": root, "project": root / "project", "fake_home": root / "home", "person": root / "person",
           "sources": root / "sources", "tmp": root / "tmp", "dotdir": data["layout"], "data": data, "name": name}
    for k in ("project", "fake_home", "person", "sources", "tmp"):
        s.private_folder(run[k])
    run["live"], run["mijidir"] = run["project"] / data["layout"] / "skills", run["project"] / data["layout"] / "miji"
    run["personal"] = [run["fake_home"] / d / "skills" for d in o.PERSONAL_DIRS]
    run["env"] = base_env(run["fake_home"], run["tmp"])
    return run

INSTALL_TOOL = {".claude": "claude", ".agents": "agents", ".opencode": "opencode"}

def install_miji(run):
    """miji installed as a person installs it: this checkout's install.sh, with the fake home."""
    p = subprocess.run(["sh", str(REPO / "install.sh"), str(run["project"]), "--tool", INSTALL_TOOL[run["dotdir"]]],
                       capture_output=True, text=True, env=run["env"], timeout=st.STEP_SECONDS)
    if p.returncode != 0:
        raise st.StepFailed(f"install.sh failed: {p.stderr.strip()}")

def make_source(run, name, spec):
    repo = run["sources"] / name
    for skill, files in spec.get("skills", {}).items():
        st.write_files(repo / "skills" / skill, files)
    st.write_files(repo, spec.get("files", {}))
    for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "first version")):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=source", "-c", "user.email=source@example.invalid",
                        "-c", "commit.gpgsign=false", *args], check=True, capture_output=True, env=run["env"])

def build(name, run_id, steps=()):
    """A built run: the project's files, skills and personal skills written, miji installed, Claude Code served the
    manual through a link when the layout is not its own, git set up, and the project's and the scenario's steps
    done."""
    run = new_run(name, run_id)
    data = run["data"]
    st.write_files(run["project"], data.get("files", {}))
    for skill, files in data.get("skills", {}).items():
        st.write_files(run["live"] / skill, files)
    for d in run["personal"]:
        d.mkdir(parents=True, exist_ok=True)
    for root, skills in data.get("personal", {}).items():
        for skill, files in skills.items():
            st.write_files(run["fake_home"] / root / "skills" / skill, files)
    for source, spec in data.get("sources", {}).items():
        make_source(run, source, spec)
    install_miji(run)
    run["links"] = []
    if run["dotdir"] != s.DEFAULT_LAYOUT:  # the session is Claude Code's, which reads .claude/skills only
        st.tool(run, "target", "add", "claude-code", *st.common(run))
        run["links"] = [f"{s.DEFAULT_LAYOUT}/skills"]
    if data.get("git", True):
        st.git(run, "init", "-q")
        st.commit(run, {})
    st.apply_steps(run, [*data.get("installed", []), *steps])
    return run

def fill_request(text, run):
    return text.replace("{sources}", str(run["sources"]))
