"""Stand-in for the blind grader: never starts a model. Reads the prompt (argv[1]) and passes every item when
the final reply says `ANSWER good`, failing them otherwise. STUB_DIR/config.json may add:
  {"fail_items": ["<item id>", ...]}      items that always fail
  {"malformed": {"<case>": <n>}}          the first n replies for that case are not JSON
  {"duplicate": ["<case>"]}               replies listing each item twice
  {"grader_exit": {"<case>": <code>}}     a valid reply, then this exit code
Every call, with its prompt and folder, is logged to STUB_DIR/calls.jsonl (who: grader)."""
import json
import os
import re
import sys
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

def reply(entries):
    print(json.dumps({"type": "result", "subtype": "success", "result": "Here you go: " + json.dumps({"items": entries}),
                      "usage": {"input_tokens": 3, "output_tokens": 2}, "total_cost_usd": 0.001}))


stub = Path(os.environ["STUB_DIR"])
config = json.loads((stub / "config.json").read_text())
prompt = sys.argv[1]
case = re.search(r"case:(\S+)", prompt).group(1)
items = re.findall(r"^- ([a-z0-9-]+): ", prompt, re.M)
good = "ANSWER good" in prompt

with open(stub / "calls.jsonl", "a") as log:
    log.write(json.dumps({"who": "grader", "case": case, "argv": sys.argv[1:], "prompt": prompt,
                          "cwd": str(Path.cwd())}) + "\n")
n = claim(stub / "counts", f"grader-{case}")
if n < config.get("malformed", {}).get(case, 0):
    print("I think it mostly passes.")
    sys.exit(0)
entries = [{"id": i, "pass": good and i not in config.get("fail_items", []), "reason": "stub"} for i in items]
if case in config.get("duplicate", []):
    entries += entries
reply(entries)
sys.exit(config.get("grader_exit", {}).get(case, 0))
