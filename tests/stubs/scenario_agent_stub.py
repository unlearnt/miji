"""Stand-in for a scenario's agent session: never starts a model. It is called as the session command is, with the
request or the person's reply after -p and, from the second turn, --resume <id>. Turn n does STUB_DIR/agent.json's
"turns"[n], a list of actions, with {home}, {live}, {project} and {fake_home} filled in:
  {"organizer": [args]}      run the installed miji script for real (a review --wait opens the stand-in browser)
  {"write": {path: text}}    write a file (a path starting ~/ is in the fake home)
  {"say": text}              the final message of the turn
  {"sh": command}             run a shell command (what a real session may not do; for tests of what is caught)
  {"cost": usd}, {"exit": code}, {"no_result": true}, {"deny_skill": true}, {"no_session_id": true}
A prompt starting MIJI PREFLIGHT is answered "ready" (or, with "preflight_fail", refused) and not counted.
Every call is logged to STUB_DIR/agent_calls.jsonl with its prompt, its --resume and HOME and BROWSER."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

stub = Path(os.environ["STUB_DIR"])
config = json.loads((stub / "agent.json").read_text())
argv = sys.argv[1:]
prompt = argv[argv.index("-p") + 1]
if prompt.startswith("MIJI PREFLIGHT"):  # the harness's check that a session can start under a fake home
    with open(stub / "preflight_calls.jsonl", "a") as log:
        log.write(json.dumps({"home": os.environ.get("HOME"), "argv": argv}) + "\n")
    if config.get("preflight_fail"):
        print("Not logged in. Please run /login", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "ready",
                      "total_cost_usd": 0.001, "session_id": "preflight"}))
    sys.exit(0)
resume = argv[argv.index("--resume") + 1] if "--resume" in argv else None
project = Path.cwd()
dot = next(d for d in (".claude", ".agents", ".opencode")
           if (project / d / "skills" / "miji").is_dir() and not (project / d / "skills").is_symlink())
values = {"{home}": str(project / dot / "miji"), "{live}": str(project / dot / "skills"), "{project}": str(project),
          "{fake_home}": os.environ["HOME"]}
def fill(text):
    for k, v in values.items():
        text = text.replace(k, v)
    return text

counter = stub / "agent-turns"
counter.mkdir(exist_ok=True)
n = len(list(counter.iterdir()))
(counter / str(n)).touch()
with open(stub / "agent_calls.jsonl", "a") as log:
    log.write(json.dumps({"prompt": prompt, "resume": resume, "home": os.environ.get("HOME"), "argv": argv,
                          "browser": os.environ.get("BROWSER"), "turn": n, "env": sorted(os.environ)}) + "\n")
turns = config.get("turns", [])
actions = turns[n] if n < len(turns) else [{"say": "All done; nothing else to ask."}]
said, cost, denials = "", 0.01, []
events = [{"type": "system", "subtype": "init", "model": config.get("model", "stub-model")}]
for action in actions:
    if "organizer" in action:
        args = [fill(x) for x in action["organizer"]]
        p = subprocess.run([sys.executable, str(project / dot / "skills" / "miji" / "scripts" / "organizer.py"), *args],
                           capture_output=True, text=True, timeout=120)
        events.append({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "python3 organizer.py " + " ".join(args[:3])}}]}})
        events.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": (p.stdout + p.stderr)[-300:]}]}})
    if "sh" in action:  # a shell command, as a session must never be able to run (for tests of what is caught)
        p = subprocess.run(["sh", "-c", fill(action["sh"])], capture_output=True, text=True, timeout=120)
        events.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": (p.stdout + p.stderr)[-300:]}]}})
    if "write" in action:
        for rel, text in action["write"].items():
            path = Path(os.environ["HOME"]) / rel[2:] if rel.startswith("~/") else project / fill(rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            events.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": str(path)}}]}})
    if "sleep" in action:
        time.sleep(action["sleep"])
    if "say" in action:
        said = action["say"]
        events.append({"type": "assistant", "message": {"content": [{"type": "text", "text": said}]}})
    cost = action.get("cost", cost)
    if action.get("deny_skill"):
        denials.append({"tool_name": "Skill", "tool_use_id": "t", "tool_input": {"skill": "miji"}})
for e in events:
    print(json.dumps(e))
if not any(a.get("no_result") for a in actions):
    done = {"type": "result", "subtype": "success", "is_error": False, "result": said, "total_cost_usd": cost,
            "usage": {"input_tokens": 10, "output_tokens": 5}, "permission_denials": denials}
    if not any(a.get("no_session_id") for a in actions):
        done["session_id"] = config.get("session_id", "stub-session")
    print(json.dumps(done))
sys.exit(next((a["exit"] for a in actions if "exit" in a), 0))
