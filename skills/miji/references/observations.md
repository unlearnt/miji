# Usage logging and observations

## Asking about usage logging

Asked once per machine, as the last question of the first run (or the first of the next run if that one ended early), never before the units the person chose are done. Say plainly:

- what it does: one line goes into every skill in the skills folder (not miji's own); it logs each use, and when a skill does badly, a one-line note about its instruction;
- that the line is committed in a shared repository, so every teammate's agent runs it too;
- that each person's log and notes stay on their own machine, never committed or sent anywhere, and that nothing is logged on a machine until its person says yes.

When skills already carry the line (`logging.on` in the scan; a teammate turned it on), ask instead whether to keep it on for this machine. Record the answer either way:

```bash
PY TOOL logging --home MIJIDIR --live LIVE --answer <yes|no> --question "<what you asked>" --approved-in-chat "<their words>"
```

A yes stamps every editable skill and checks one logged call; if the check fails, the lines it added come out again and it says why. A no changes no skill (teammates' lines stay) and stops this machine's logging. The person can change their answer later the same way.

## Observations

An observation is one short note that a skill did badly in real use: the person corrected what it produced, or one of its instructions turned out wrong, missing or unclear. It is about the skill's instruction, never about the person's work. MIJIDIR, LIVE, PY and TOOL mean what they mean in `../SKILL.md`.

## How they are recorded

The logging line each stamped skill carries says when: if the person corrects the result, or an instruction proves wrong, missing or unclear, the agent runs the same command again ending `--note - <<'NOTE'`, then the note on the next line, then `NOTE` on a line of its own. The quoted here-document hands the note over on standard input, so the shell changes nothing in it, apostrophes included. The note is one line about the instruction: no code, names or the person's words. The logger keeps the first non-empty line, at most 200 characters (a longer note is cut and marked), and takes out backticks (a name in backticks is kept as the plain name). A note waits two seconds at most for its line, then gives up silently. A stored note goes to `MIJIDIR/local/observations.jsonl` with the time, the skill's name and a short id. That folder ignores itself in git, so observations are never committed and never sent anywhere: each person's stay on their machine.

miji's own six skills carry no line; when one does badly, record it by hand (on a machine whose person said yes):

```bash
PY LIVE/miji/scripts/log_use.py <its name> --note - <<'NOTE'
<one plain line about the instruction>
NOTE
```
 To get miji itself improved, the person opens a pull request in miji's repository.

A pending skill collects observations too, under the name it has now. They follow it when it is adopted or merged under another name.

## Reporting them

`scan` gives each skill's `observations_open` and the total in `counts.observations_open`. After what came back and the reviews waiting, say which skills have open observations and how many each, in one or two lines. That is all: nothing is improved unless the person asks.

When the person asks about one skill, list its notes:

```bash
PY TOOL observations --home MIJIDIR --skill <name>
```

It prints each open observation (`id`, `date`, `note`) with counts, under the skill's current name even when the notes were recorded under one it had before; `--all` adds the ones already addressed and the history entry that addressed each, and `refused` counts notes the logger would not store. Read the notes to the person in your own words if they ask; never paste them into a spec, a test case, the catalog, the changelog or any staged file, because staging moves into the history, which is committed.

## Addressing them in an improvement

An improvement driven by observations names their ids in its `UNIT.json`:

```json
{"kind": "improvement", "remove": ["fa-notes"], "addresses": ["3f9a1c0b2e", "71d0e4aa95"]}
```

`apply` accepts only ids that are open observations recorded on this machine for the skill the unit puts live or one it replaces (or a name that skill had before). It records the ids, never the notes, in the history entry, and marks them addressed in the local file; nothing is deleted. A teammate's machine does not know these ids, and that is fine: they are only informational in the history.

Improving a pending skill adopts it in the same unit: kind `adoption`, the pending skill under `remove` or `inbox`, the changed `fa-<name>` staged, on the full path.

## Each addressed observation becomes a test case

For each observation the improvement addresses, write one test case in the staged skill's `evals/` before changing its text (the case format is in `miji-cultivate`'s `references/improvement-loop.md`), naming it with `"observation": "<id>"`, which keeps it visible to the loop and lets the verifier check it is fixed: a request that reaches the instruction that went wrong, and a checklist a good result must meet there. Write it from what the instruction got wrong, in general terms, not from the note's words or the person's work. The test runner runs it before and after like any case, so the set grows from the skill's real failures.

When the person asks to improve a skill from its observations, `miji-cultivate` does it: the loop (optimizer, judge, verifier) works on a staged copy within a budget the person agrees, and the unit comes back for the diff review.
