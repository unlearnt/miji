# The improvement loop

How one skill is improved from its observations, step by step. PY, TOOL, LIVE and MIJIDIR mean what they mean in `../SKILL.md`; every command below also takes `--home MIJIDIR --live LIVE --id ID`, written here as `…`. Everything an improvement needs about test cases, the `test` command and the review pages is here; the miji skill's `test-and-tune.md` and `review-and-apply.md` are for other units and need not be read.

**One rule for whoever runs the loop.** `RESULTS.*`, `VERIFY.*`, `LOOP.json`, `local/runs/` and the staged `evals/` are for the person's page. The loop needs only the brief (`loop brief`) and the verifier's coarse verdict: do not open the others, and never pass them on.

## 1. Can tests run here?

`PY TOOL test --home MIJIDIR --live LIVE --can-run --sub-agents <yes|no>` starts nothing and says whether tests can run: directly, or through sub-agents when you state your tool can start them. With neither, there is no loop: write the change with the person, keep any cases you write (they are marked not run on this machine), write the person's reason, in a sentence, as `"no_tests_reason"` in `UNIT.json`, run `test … --no-tests --sub-agents no`, run `verify`, and the person accepts `verify:not-verified` by name.

## 2. Open the unit

`PY TOOL observations --home MIJIDIR --skill fa-<name>` lists the skill's open observations and their ids. Stage a copy of the skill with `PY TOOL stage --home MIJIDIR --live LIVE --id <id> --skill fa-<name>` and write `UNIT.json`: `{"kind": "improvement", "remove": ["fa-<name>"], "addresses": [<observation ids>]}` (for a pending skill, `"adoption"`, with the pending skill under `remove` or `inbox`, staged with `--skill <name> --as fa-<name>`). `addresses` goes in now: `apply` accepts an id only when every case written for it passes. A change to another file (a neighbour's description, `AGENTS.md`) is staged at its project path under `MIJIDIR/staging/<id>/edits/` and shown on the diff page with `--diff`. If the change touches the skill's description, check it against its neighbours as the miji skill's `references/description-check.md` says.

## 3. Cases before any change

- **No cases yet**: write the baseline in the staged copy's `evals/`: three to eight cases, at least one per job in `evals/jobs.json`, from what the skill does **now**. Show the list to the person and fix it with them.
- **Each observation becomes a case that fails now**, written about the instruction, never in the note's words, with `"observation": "<its id>"`. Such a case stays visible; give an observation two cases and one of them is held out. The verifier reports `not-fixed` for any such case still failing.
- `PY TOOL test … --check`, then `PY TOOL test … --split` once.

**A case** is one `evals/<id>.json`; `evals/jobs.json` lists the jobs the skill claims (`["summarise a PR", ...]`):

```json
{"id": "order-in-step-two", "job": "summarise a PR", "observation": "<id>",
 "request": "Summarise the PR described in PR.txt into SUMMARY.md",
 "files": {"PR.txt": "Adds retries to the uploader.\n"},
 "checklist": [
  {"id": "named", "kind": "fact", "text": "SUMMARY.md says the uploader now retries."},
  {"id": "written", "kind": "file", "text": "SUMMARY.md exists.", "path": "SUMMARY.md", "check": "exists"},
  {"id": "clear", "kind": "judgment", "text": "A reviewer would find it clear."}]}
```

Ids are lowercase words joined by hyphens. The request is what the person would type and may not start with `-`; `files` are small fixtures, never inside a tool's folder (`.claude`, `.agents`, `.opencode`, `.git`, ...) nor a file a tool loads at start (`CLAUDE.md`, `AGENTS.md`, `.mcp.json`, ...). Each item is decided from the final reply and the files written: a `fact` two people would agree on, a `file` check (`exists`, `absent`, `contains` with `value`, `unchanged`), or a `judgment`, graded twice and never deciding a pass. Every case needs a fact or a file item. Write the items before the new text. Cases only grow across a unit: one removed or changed blocks it until the person accepts it by name. Add `"needs_shell": true` only when the job cannot be done without commands; such a case runs only with `--allow-shell`, after the person agreed.

## 4. Agree the budget, then run the baseline

`test … --plan --set visible` gives one round's sessions; the verifier adds one full run and one reading. Ask one question with your recommendation: rounds (three is a good start), test model, runs per case (one; three with a small model), and the total. Record it, then run the baseline with exactly those:

```bash
PY TOOL loop start … --rounds N [--model M] [--runs R] --planned-sessions S [--optimizer same-agent] --question "<what you asked>" --approved-in-chat "<their words>"
PY TOOL test … --set visible [--model M] [--runs R]
```

At least one visible case must fail. If none does, add one that fails now with `PY TOOL loop case add … --file CASE.json` (it moves no other case) and run the baseline again. A merge with nothing to fix, only skills to fold together, skips the rounds: go straight to step 6.

Then the spec review. `SPEC.md` has two parts: `## For the optimizer` (what is wrong and what "fixed" means, about the instruction and the visible cases only) and `## For the person` (the rest). Only the first reaches the optimizer.

## 5. Rounds

1. `PY TOOL loop brief …` copies the staged skill **without `evals/`** to a work folder under `MIJIDIR/local/loop/<id>/work/` and prints the brief: the folder, the rule to read nothing outside it, the optimizer's part of the spec, why each visible case failed, and the kinds from the verifier's last answer.
2. Give a fresh sub-agent only the brief. It edits the work folder and replies "done".
3. `PY TOOL loop round … [--aims-at <observation ids>]` checks the work folder (its `SKILL.md` and name, no links, no `evals/`, nothing like `.git`), copies it back in one step and records the round. It refuses an unchanged skill and a round past the budget.
4. The judge: `PY TOOL test … --set visible` with the agreed model and runs, the only run allowed inside the loop. A run that is interrupted is shown as unfinished and never blocks. Without a usable session command, `test … --emit-jobs MIJIDIR/local/jobs/<name>` writes job files: give each, by path only, to a fresh sub-agent with no other context, then `test … --collect` on the same folder until the table is done. The table's statuses are `pass`, `fixed`, `regression` (passed before, fails twice now), `still-failing`, `unstable` (failed once; does not block), `ungraded` and `errored` (both block). Held-out cases appear only as counts.

Stop when the visible cases pass or the budget is spent. `PY TOOL loop status …` shows where the loop is.

**Without sub-agents** you are the optimizer: edit only the work folder and keep to the rule above. Start the loop with `--optimizer same-agent`; `VERIFY.md` then says plainly that the held-out cases were not unseen.

## 6. The verifier

```bash
PY TOOL verify …
```

It makes the final full run (never run `--set all` yourself), checks regressions, `not-fixed` observation cases, removed or loosened cases, growth, and has a fresh session read the acceptance rubric against the whole skill, its diff and the spec. It prints only `pass` or the kinds that failed with counts. It answers once per round: the rubric is read once for each state of what it is judged against (the staged skill, the skills it takes in, the rubric and the spec); when only something else changed, such as another skill in the folder, `verify` runs again: the cases run again and the reading is kept, shown as a run made again and spending no round. Each answer and each run made again is counted on the page. A kind that failed in any earlier run on the same staged skill this round stays on the page ("failed in run N of M"), rubric kinds too, and blocks unless the person accepts it by name (`verify:<kind>`). A changed spec (an answered comment) is read again, and its spec page approved again.

If it fails and rounds are left, the next brief carries the kinds; do another round. If the budget is spent and cases still fail or the verifier still says no, stop and show the person where it got to.

**Sub-agent route.** `verify … --emit-jobs MIJIDIR/local/jobs/<name>`, give each job file, by path only, to a fresh sub-agent, and run `verify … --collect` on the same folder until it prints the verdict.

## 7. The pages and apply

Each page is built with `review` and opens with three plain lines (`--summary`: what changes, what is removed, what to look at). The command prints the page's URL first: give it to the person with one sentence on what to do, and wait in the foreground (`--wait`) for their answer.

```bash
PY TOOL review --home MIJIDIR --id <id>-spec --round 1 --wait --title "Spec: <one line>" \
  --summary "What changes: <...>" "What is removed: <...>" "Look at: <...>" --doc "Spec" MIJIDIR/staging/<id>/SPEC.md
PY TOOL review --home MIJIDIR --id <id>-diff --round 1 --wait --title "Exact changes: fa-<name>" \
  --summary "What changes: <...>" "What is removed: <...>" "Look at: <...>" \
  --diff "fa-<name>/SKILL.md" LIVE/fa-<name>/SKILL.md MIJIDIR/staging/<id>/fa-<name>/SKILL.md \
  --doc "Unit" MIJIDIR/staging/<id>/UNIT.json --doc "Test results" MIJIDIR/staging/<id>/RESULTS.md \
  --doc "Verifier" MIJIDIR/staging/<id>/VERIFY.md --doc "Loop" MIJIDIR/staging/<id>/LOOP.json \
  --added "case <case id>" MIJIDIR/staging/<id>/fa-<name>/evals/<case id>.json   # every new case file, and every other changed file
```

The diff page has every file that changes (`--diff`, `--added`, `--removed`; each new case file among them), and for an update the new original's files and `SUGGESTIONS.md`. `approved` with no `GENERAL` line moves on; anything else, or any change after a page was built, means a new round (`--round` plus one), and a change of intent goes back to the spec page. If the person cannot reach the URL, show the content in chat and record their answer with `PY TOOL feedback --home MIJIDIR --id <review id> --round <N> --decision <approved|changes-requested>`.

A blocking entry of `RESULTS.md` or a failing kind of `VERIFY.md` goes ahead only if the person accepts it by name: `{"case": "<the id shown under blocking>" or "verify:<kind>", "reason": "<their reason, a sentence>"}` under `"accepted_losses"` in `UNIT.json` (a kind also accepts its cases); then the page again. Then:

```bash
PY TOOL apply --home MIJIDIR --live LIVE --id <id> --review <id>-diff
```

If it refuses, fix what its message names; never do its steps by hand. After it: `PY TOOL stamp --live LIVE` if usage logging is on, the changelog file and the catalog (the miji skill's `records.md`), and `PY TOOL scan --home MIJIDIR --live LIVE --record`. The observations the unit addressed are marked addressed by `apply`.
