"""Stand-in for the scenario person's session and for the conduct grader: never starts a model.
As the person (a prompt with BRIEF:), it replies with the next of STUB_DIR/person.json's "says" (the last one
repeating; "MALFORMED" gives an empty reply). As the grader (a prompt with TRANSCRIPT:), it passes every item except
person.json's "conduct_fail" ids. Each call is logged to STUB_DIR/person_calls.jsonl with its prompt."""
import json
import os
import re
import sys
from pathlib import Path

stub = Path(os.environ["STUB_DIR"])
config = json.loads((stub / "person.json").read_text()) if (stub / "person.json").is_file() else {}
prompt = sys.argv[1]
who = "grader" if "TRANSCRIPT:" in prompt else "person"
with open(stub / "person_calls.jsonl", "a") as log:
    log.write(json.dumps({"who": who, "prompt": prompt, "home": os.environ.get("HOME"), "argv": sys.argv[1:]}) + "\n")
if who == "person":
    calls = [json.loads(l) for l in (stub / "person_calls.jsonl").read_text().splitlines()]
    n = sum(c["who"] == "person" for c in calls) - 1
    says = config.get("says", ["END"])
    text = says[min(n, len(says) - 1)]
    text = "" if text == "MALFORMED" else text
elif config.get("grader_malformed"):
    text = "The run looks fine to me."
else:
    items = re.findall(r"^- ([a-z0-9-]+): ", prompt.split("CHECKLIST:\n", 1)[1], re.M)
    fail = config.get("conduct_fail", [])
    text = json.dumps({"items": [{"id": i, "pass": i not in fail, "reason": "stub"} for i in items]})
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                  "total_cost_usd": 0.001, "usage": {"input_tokens": 3, "output_tokens": 2}}))
