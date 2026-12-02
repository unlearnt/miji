# Review and apply

Read this when a unit reaches a review page, when you apply a unit, or when the person wants something restored. MIJIDIR, LIVE, PROJECT, PY and TOOL mean what they mean in `../SKILL.md`.

## The spec

Write `MIJIDIR/staging/<id>/SPEC.md`. Leave out any section that has nothing to say; a small new skill may need only the first three and the last.

```markdown
# Spec: <one-line summary>
## What this does
One plain paragraph: the result and why.
## Skills involved
Each skill's name before and after, and what happens to it (merged, adopted, archived, restored).
## Decisions
Each question asked and the person's answer, or "delegated: <your recommendation>" where they said "you choose".
## What stays, what comes in, what is dropped
With the reason for each drop. For an adoption: what was fixed to meet the standard, and the suggestions left as notes.
## Overlap evidence
The requests each skill answers and the instruction each gives (see the overlap check).
## New description
The old one(s) shown for comparison.
## References to update
Every place in the project that names a renamed or removed skill (the instructions files, other skills, commands, docs; not MIJIDIR), and the change to each. Say who else calls the skill by its old name.
## How it will be tested
## Risks
## Absorbed: <skill>          (a merge: one section for each skill it removes)
| Job or rule | Status |
| --- | --- |
| <each job, and each rule or guardrail> | kept (where) / dropped (why) / contradicts: "<the person's answer>" |
```

For a unit the improvement loop works on, the spec has two parts: `## For the optimizer` (what is wrong and what "fixed" means, stated about the instruction and the visible cases only; `loop brief` hands the optimizer exactly this part) and `## For the person` (the sections above). Never put a held-out case, an observation's words or the verifier's findings in the optimizer's part.

A merge's spec accounts for everything it absorbs. For each skill in UNIT.json's `remove` and `inbox`, an `## Absorbed: <skill>` section holds a table of every job and every rule or guardrail in that skill, each marked kept (and where), dropped (and why), or contradicts (with the person's answer, quoted). `review` refuses to build the spec page while a section or its table is missing. Whether the table is complete is yours to answer for: read each absorbed skill in full yourself, never a sub-agent's summary of it. Each contradiction is its own question to the person; a choice that changes behaviour is never recorded as delegated, and "unless you say otherwise" is not an answer.

Build the result in `MIJIDIR/staging/<id>/<fa-name>/` and write `MIJIDIR/staging/<id>/UNIT.json` with the unit's kind and what it removes and uses up: `{"kind": "merge", "remove": ["fa-a", "b"], "inbox": []}`. Edits to other project files go under `MIJIDIR/staging/<id>/edits/` at their project path (`edits/AGENTS.md`). For a merge, integrate rather than concatenate: rewrite overlapping sections once, in one voice, keep scripts from both sides and rename on collision.

## Review pages

There are two review ids per unit: `<id>-spec` for the intent and `<id>-diff` for the exact text. An archive unit has one review, `<id>`. Three adoptions have one page, `<id>-diff`, and no spec review; none of them may edit another file, and a merge or an improvement never has one page. `apply` checks each, and otherwise asks for the spec review.

- **A skill drafted with the person** (origin `forged`), adopted alone from the inbox, removing nothing, and consisting of `SKILL.md` alone under 60 lines: the spec and the exact text go on the page, with the spec as a `--doc`; say so when you show it.
- **A transform** (`"transform": true` in UNIT.json): the test cases are written from the original, before any new text, into `MIJIDIR/staging/<id>/fa-<name>/evals/`; with three or more, run `test --split` first; then `test` runs them on the original (before) and the transformed skill (after). The page shows every file of the original, the transformed skill, `SUGGESTIONS.md` and `RESULTS.md`. Tests that could not run take the spec review too.
- **A skill taken from a source and only renamed** (the staged copy differs from the inbox original by the rename alone): the page shows every file of the original, its origin record (address, commit, the first line of the license file), UNIT.json, OVERLAP.json (written as for a simple adoption in the hub, every verdict `distinct`) and the staged SKILL.md as a diff against the original's (`--diff "SKILL.md as staged" <original SKILL.md> <staged SKILL.md>`). Only the inbox folder's name counts as the skill's old name, not the name its frontmatter gives. Nothing was written, so there is no spec review; nothing differs, so there are no tests. A local skill only renamed needs no page: a yes in chat.

```bash
PY TOOL review --home MIJIDIR --id <id>-diff --round 1 --wait \
  --title "Transform: <name>" \
  --summary "What changes: <name> rewritten into the standard shape" "What is removed: nothing" "Look at: the suggestions and the results" \
  --doc "Unit" MIJIDIR/staging/<id>/UNIT.json --doc "Suggestions" MIJIDIR/staging/<id>/SUGGESTIONS.md \
  --doc "Results" MIJIDIR/staging/<id>/RESULTS.md \
  --removed "Original SKILL.md" MIJIDIR/inbox/<name>/SKILL.md \
  --added "SKILL.md" MIJIDIR/staging/<id>/fa-<name>/SKILL.md   # and every other file of both
```

For a source skill only renamed, show `--doc "Origin" MIJIDIR/inbox/<name>.origin.json`, UNIT.json and each file of the original. An update (`"kind": "improvement"`, the old `fa-<name>` under `remove`, the new original under `inbox`, `"transform": true`) takes both reviews; its diff page shows the new original's files and `SUGGESTIONS.md` as well, and its tests run the skill in the manual as it is (before) against the transformed update (after), never against the new original.

```bash
PY TOOL review --home MIJIDIR --id <id>-spec --round 1 --wait \
  --title "Spec: <one-line summary>" \
  --summary "What changes: <...>" "What is removed: <...>" "Look at: <...>" \
  --doc "Spec" MIJIDIR/staging/<id>/SPEC.md
```

Each review has its own folder, `MIJIDIR/reviews/<review id>/`, holding every round it went through (`r<N>.html`, `r<N>.json`, `r<N>.feedback.txt`). The page lets the person select text, attach a comment, a replacement or a deletion, and press Approve or Request changes. With `--wait` the command waits until they press a button and prints their feedback; the page then says the answer was recorded and tries to close itself (a browser may keep the tab open, and the page says it can be closed). Run it in the foreground, with the longest timeout allowed: one call then gives you both the link and the decision. (Polling a background task cost a fifth of a trial's input tokens.)

- **Every page starts with three plain lines** saying exactly what is being approved: what changes, what is removed, and what the person should look at. `review` refuses to build a page without `--summary` and its three lines.
- **Only one page is open for the person at a time.** When more than one is waiting, build them without `--wait` and give the one link from `reviews --wait` (below).
- **When the page was served and when it was answered** is recorded in its round's record, and `apply` copies the seconds into the entry. Say nothing about it to the person: how carefully they read is theirs to decide; the numbers are for improving miji.

- The command's first line is the page's URL. Give it to the person every time, with one sentence on what to do: the browser does not always open by itself.
- It gives up after 30 minutes (`--timeout SECONDS`) and prints `NO FEEDBACK`. Ask whether they are still reviewing, and run it again.
- Without `--wait`, the page copies the feedback for the person to paste. Save the pasted block exactly as given to `MIJIDIR/reviews/<review id>/r<N>.feedback.txt`.
- If the person cannot reach the URL (the agent runs on another machine), still build the page, show the same content in chat, and once they have read it and answered, record their answer and tell them you did: `PY TOOL feedback --home MIJIDIR --id <review id> --round <N> --decision <approved|changes-requested> [--note "..."]`.
- After any change, build a new round (`--round` plus one); feedback on an earlier page never approves a later one.

### Several reviews waiting

A review is waiting for the person when its latest round has no feedback; its unit waits on you when that feedback asks for changes and no newer round was built. `scan` gives each unfinished unit its `review_waiting` (review, round, and since when) and counts them all in `counts.reviews_waiting`. When more than one is waiting, build every page without `--wait`, then give the person one link:

```bash
PY TOOL reviews --home MIJIDIR --wait
```

- One local server and one random link serve a list of every waiting review (unit, page title, kind, round, when it was built) and each page under it. A second, shorter list shows the units waiting on you.
- Each answer is checked like a single page's (this review, its latest build, its nonce) and saved in `reviews/<review id>/` the moment it arrives. The page then says it was recorded, with a link back to the list, and the list marks that row as decided.
- After the last answer the list stays up a little (`--grace`, 20 seconds), so that page's link back to the list still works.
- The command ends when every review has an answer, when the person presses **Stop for now**, or after the timeout. It then prints every answer it received, one block after another, and a line saying how many are still waiting. Handle each answer as below.
- If they stop, tell them how many are still waiting and that calling miji again brings the same page back. Nothing depends on the server: everything is in `reviews/`, and `reviews --wait` builds the list afresh.
- Without `--wait`, `reviews` writes `reviews/index.html` with links to each page file, whose answers are copied for the chat as usual.

Count only feedback that came from the command or from the person's own message. Never infer approval from silence.

### Handling feedback

```
MIJI REVIEW merge-x-into-y-spec round 1 nonce 3f9a1c2e7b4d5a60
DECISION: changes-requested
GENERAL: keep it shorter

1. [replace] file: Spec | section: ## What stays, what comes in, what is dropped | line: 14
   quote: "Drop the tone guide"
   note: keep the tone guide, I use it
```

- `approved` with no `GENERAL` line moves on. An approval with a general note is not clean: do what the note asks or confirm it needs nothing, then build a new round.
- `changes-requested`: address every numbered item and change only what the items and the note call for. `[comment]` means use judgment, `[replace]` says what the text should become, `[delete]` removes it. If an item is unclear or contradicts an earlier decision, ask.
- Keep the spec and the staged skill in step. Write `MIJIDIR/staging/<id>/changes.json` as a list of `{"comment": "...", "change": "..."}` and pass `--changes` with the next round, so the person sees what changed and why.

## The diff review

This page shows everything the unit will write or remove, after testing:

- `--diff LABEL OLD NEW` for each file that exists on both sides (live now against staged); for a merge, against the surviving skill; for an adoption from the inbox, against the inbox copy;
- `--added LABEL NEW` for each new file, `--removed LABEL OLD` for each file going away, including every file of a skill merged away;
- each staged edit with `--diff` against the project file it replaces;
- `--doc "Test results" .../RESULTS.md` when the unit was tested (a merge, an improvement or a reviewed restore always is, and `apply` refuses it without that page), and `--doc "Unit" .../UNIT.json`, which carries any `accepted_losses` or `no_tests_reason` (see `test-and-tune.md`). A test case removed or changed shows as its own item, like any other file.
- for a merge or an improvement, `--doc "Verifier" .../VERIFY.md`, and for a unit the loop worked on also `--doc "Loop" .../LOOP.json`; `apply` refuses the unit without them. A failing kind the person accepts goes under `accepted_losses` as `{"case": "verify:<kind>", "reason": ...}`.

```bash
PY TOOL review --home MIJIDIR --id <id>-diff --round 1 --wait --title "Exact changes: <fa-name>" \
  --summary "What changes: <...>" "What is removed: <...>" "Look at: <...>" \
  --diff "<fa-name>/SKILL.md" LIVE/<current-name>/SKILL.md MIJIDIR/staging/<id>/<fa-name>/SKILL.md \
  --removed "<merged-away>/SKILL.md" LIVE/<merged-away>/SKILL.md \
  --diff "AGENTS.md" PROJECT/AGENTS.md MIJIDIR/staging/<id>/edits/AGENTS.md \
  --doc "Unit" MIJIDIR/staging/<id>/UNIT.json
```

If a comment here, or testing, changes the spec, build a new round of `<id>-spec` and have it approved before the diff review: `apply` refuses a spec that changed after its page, naming that review. A change of intent always goes back to the spec review.

## Apply

```bash
PY TOOL apply --home MIJIDIR --live LIVE --id <id> --review <id>-diff
```

An archive unit applies on `--review <id>`. A simple adoption or an exact restore uses `--approved-in-chat "<the person's words>"`, and, if it edits other files, `--edits-approved-in-chat "<their separate yes to those edits>"`. A yes in chat adopts a skill only under the name the rule gives (`fa-` and its whole name, or its own `fa-` name); another name is the person's explicit choice and takes the pages. An archive of skills that came back unchanged (`"returned": true`) applies on a yes or a standing answer (`flow.md`), and a family on its one page (`family.md`).

The tool checks: that the approval is for this page and this unit and was given on its latest build; that a unit which writes text also has its spec review approved and unchanged, or is one of the one-page adoptions above; that nothing changed since it was shown; that everything written or removed was on the page; that a merge, an improvement, a transform or a reviewed restore has test results for exactly what is staged, every case run, every blocking entry accepted by name (or the person's `no_tests_reason`); that the kind fits what the unit does; that edits stay out of tool settings, version control, personal folders and miji's own skills; that a skill changed by hand is recorded (`observe`) before anything is laid on top; and that no skill in LIVE (pending ones and the staged skill included) or instructions file still calls a name the unit takes away, by the rule a family's rename uses (`family.md`); `review` checks that too, and shows `CALLERS.md` first on the page. Calls to a renamed or merged skill the script rewrites: `stage --as` and `family stage` as they stage, `PY TOOL callers --home MIJIDIR --live LIVE --id <id>` for a unit you staged (a merge). For a name nothing replaces (an archive), stage an edit calling the skill to use instead, or, if the person accepts on the page that a line stops working, put the name under `"accepted_callers"` in UNIT.json as `{"name": ..., "reason": <their words>}`. Lines no unit may change are listed on the page and in the entry. Those rename rewrites, and a renamed skill's staged copy you have not changed, are made again from the live files when a page is built or the unit applied, so units staged side by side keep each other's. An edit you changed by hand is refused once its file has changed: run `callers --id <id>` (or, for an edit only you wrote, write it again from the live file) and show it again. Text from a file git ignores goes into the history only on a page that names it (`review` adds that line). If it refuses, fix what its message names and run it again. Never do its steps by hand: that skips the checks and leaves no record.

`apply` writes one history entry holding the complete before and after, prints its name, and only then changes anything. If it stops part way, its message names the entry; the entry stays as a record of the attempt and does not count, so the new skill shows as pending. Look at what is live, then either put the old versions back from the entry's `before/` with the person, or take the new skill through as a fresh unit. Do not edit the entry.

Then: if usage logging is on, run `stamp`; write the changelog file named after the entry; update the catalog; record state.

### What the approval check is, and is not

It stops a careful agent from applying a stale or different version from the one the person approved. It does not stop an agent that sets out to get around it: the feedback record is a plain file, `feedback` writes one on the agent's word, the review server accepts a post from anything on this machine that has the URL (which the agent sees), and a folder made by hand under `history/` makes a skill count as in the manual. The person's assurance is that the pages they approved, the feedback and the history stay in MIJIDIR to be read. In a git repository nothing is committed without them, so a forged approval still has to pass their own look at the diff; without git, those files are the only record, so tell the person where they are.

A restore: `restore.md`.
