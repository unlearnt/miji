"""Stand-in for the blind grader: never starts a model. Reads the prompt (argv[1]) and passes every item when
the final reply says `ANSWER good`, failing them otherwise. STUB_DIR/config.json may add:
  {"fail_items": ["<item id>", ...]}      items that always fail
  {"malformed": {"<case>": <n>}}          the first n replies for that case are not JSON
  {"duplicate": ["<case>"]}               replies listing each item twice
  {"grader_exit": {"<case>": <code>}}     a valid reply, then this exit code
A prompt with a RUBRIC LINES: section is the verifier reading the acceptance rubric: every line passes, except
  {"rubric_fail": {"<line id>": "<reason>"}}   lines that fail, with that reason
  {"rubric_malformed": <n>}                   the first n replies are not JSON
  {"rubric_error": true}                      a well-formed reply in a result event flagged as an error
Every call, with its prompt and folder, is logged to STUB_DIR/calls.jsonl (who: grader or rubric)."""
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


def rubric(prompt):
    section = prompt.split("RUBRIC LINES:\n", 1)[1].split("\n\n", 1)[0]
    ids = re.findall(r"^- ([a-z0-9-]+): ", section, re.M)
    with open(stub / "calls.jsonl", "a") as log:
        log.write(json.dumps({"who": "rubric", "argv": sys.argv[1:], "prompt": prompt, "cwd": str(Path.cwd())}) + "\n")
    if claim(stub / "counts", "rubric") < config.get("rubric_malformed", 0):
        print("The change looks fine to me.")
        sys.exit(0)
    fails = config.get("rubric_fail", {})
    if config.get("rubric_error"):
        entries = [{"id": i, "pass": True, "reason": "x"} for i in ids]
        print(json.dumps({"type": "result", "subtype": "success", "is_error": True,
                          "result": json.dumps({"items": entries})}))
        sys.exit(0)
    reply([{"id": i, "pass": i not in fails, "reason": fails.get(i, "stub: it holds")} for i in ids])
    sys.exit(0)


stub = Path(os.environ["STUB_DIR"])
config = json.loads((stub / "config.json").read_text())
prompt = sys.argv[1]
if "RUBRIC LINES:\n" in prompt:
    rubric(prompt)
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
