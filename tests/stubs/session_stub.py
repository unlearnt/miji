"""Stand-in for a real test session: never starts a model. The request (argv[1]) starts with `case:<id>`; the
version under test is read from a `VERSION: <name>` line in a SKILL.md of the scratch project (`none` if no
skill has one). STUB_DIR/config.json says what to do:
  {"answers": {"<case>": {"<version>": ["good", "bad", ...]}}}  one per call, the last one repeating
  {"writes": {"<case>": {"<version>": {"path": "text"}}}}           files to write into the project
  {"exit": {"<case>": <code>}}, {"no_result": [cases]}, {"error_event": [cases]}, {"sleep": {"<case>": seconds}}
  {"plain": [cases]} plain text, {"json_object": [cases]} one pretty JSON object, {"is_error_only": [cases]},
  {"subtype_only": [cases]}, {"denials": {"<case>": [paths, INSIDE = the project]}}, {"links": {"<case>": {name: target}}}
Every call is logged to STUB_DIR/calls.jsonl with its arguments, folder, folder mode and files."""
import json
import os
import stat
import sys
import time
from pathlib import Path


def claim(counter, key):
    """How many calls before this one had `key`, counted race-free: each call creates the next numbered file with
    O_EXCL, so calls running side by side (the runner's workers) never read a counter another is rewriting."""
    counter.mkdir(exist_ok=True)
    n = 0
    while True:
        try:
            os.close(os.open(counter / f"{key}.{n}", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return n
        except FileExistsError:
            n += 1

stub = Path(os.environ["STUB_DIR"])
config = json.loads((stub / "config.json").read_text())
request = sys.argv[1]
case = request.split()[0].removeprefix("case:")
version = "none"
for md in Path.cwd().glob("*/skills/*/SKILL.md"):
    for line in md.read_text().splitlines():
        if line.startswith("VERSION: "):
            version = line.removeprefix("VERSION: ").strip()

files = sorted(p.relative_to(Path.cwd()).as_posix() for p in Path.cwd().rglob("*") if p.is_file())
with open(stub / "calls.jsonl", "a") as log:
    log.write(json.dumps({"who": "session", "case": case, "version": version, "argv": sys.argv[1:],
                          "cwd": str(Path.cwd()), "mode": stat.S_IMODE(os.stat(Path.cwd()).st_mode),
                          "files": files, "pid": os.getpid()}) + "\n")
time.sleep(config.get("sleep", {}).get(case, 0))
n = claim(stub / "counts", f"{case}-{version}")
answers = config.get("answers", {}).get(case, {}).get(version, ["bad"])
answer = answers[min(n, len(answers) - 1)]
for rel, text in config.get("writes", {}).get(case, {}).get(version, {}).items():
    (Path.cwd() / rel).parent.mkdir(parents=True, exist_ok=True)
    (Path.cwd() / rel).write_text(text)
for name, target in config.get("links", {}).get(case, {}).items():
    (Path.cwd() / name).symlink_to(target)
reply = f"ANSWER {answer} for {case}"
inside = lambda v: v.replace("INSIDE", str(Path.cwd()))
denials = [d if isinstance(d, dict) else {"tool_name": "Read", "tool_use_id": "t", "tool_input": {"file_path": inside(d)}}
           for d in config.get("denials", {}).get(case, [])]
done = {"type": "result", "subtype": "success", "is_error": False, "result": reply, "permission_denials": denials,
        "usage": {"input_tokens": 10, "output_tokens": 5}, "total_cost_usd": 0.01}
if case in config.get("plain", []):
    print(reply)
elif case in config.get("json_object", []):
    print(json.dumps(done, indent=2))
else:
    print(json.dumps({"type": "system", "subtype": "init"}))
    if case in config.get("error_event", []):
        print(json.dumps({"type": "result", "subtype": "error_during_execution", "is_error": True}))
    elif case in config.get("is_error_only", []):
        print(json.dumps({**done, "is_error": True}))
    elif case in config.get("subtype_only", []):
        print(json.dumps({**done, "subtype": "error_max_turns"}))
    elif case not in config.get("no_result", []):
        print(json.dumps(done))
sys.exit(config.get("exit", {}).get(case, 0))
