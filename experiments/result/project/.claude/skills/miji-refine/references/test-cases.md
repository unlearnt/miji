# Test cases and the table

Test cases, the `test` command, what its table means, and how the results reach the person. MIJIDIR, LIVE, PY and TOOL mean what they mean in `../SKILL.md`.

## What to test

The unit is staged as usual (the miji skill, or a companion). Tests run on its staged copy: the version before is the project as it is, the version after is the project with the unit in place.

- **A skill with no test cases** gets three to eight, at least one for each job it claims, written with the person in the staged copy's `evals/`, from what it should do, before you read any new text.
- **A merge is tested against what it absorbs.** In `evals/jobs.json`, each job that came from a merged skill names it (`{"name": "...", "from": "<skill>"}`), and each skill the merge takes in should have a case for one of its jobs.
- **A transform** is tested with cases written from the original, before any new text; the before version is the original. For an update, the before version is the skill in the manual as it is, never the new original.
- **An observation** the person wants a case for becomes one that would have caught it (`"observation": "<id>"`, below).
- **Check first that tests can run**: `PY TOOL test --home MIJIDIR --live LIVE --can-run` starts nothing and says whether the direct route works here; the sub-agent route works whenever your tool can start sub-agents (say so with `--sub-agents <yes|no>`). With neither, say so: cases may still be written and kept for a machine that can run them.

## Writing a case

`evals/jobs.json` lists the jobs the skill claims to do: `["summarise a PR", {"name": "draft release notes", "from": "fa-notes"}]`. Every other `evals/*.json` is one case:

```json
{"id": "notes-from-two-prs", "job": "draft release notes",
 "request": "Write release notes for the changes in CHANGES.txt into RELEASE.md",
 "files": {"CHANGES.txt": "PR 12: faster startup\nPR 15: fix crash on empty config\n"},
 "checklist": [
  {"id": "both", "kind": "fact", "text": "RELEASE.md mentions both the faster startup and the crash fix."},
  {"id": "written", "kind": "file", "text": "RELEASE.md exists.", "path": "RELEASE.md", "check": "exists"},
  {"id": "kept", "kind": "file", "text": "CHANGES.txt is left as it was.", "path": "CHANGES.txt", "check": "unchanged"},
  {"id": "tone", "kind": "judgment", "text": "A user would find the notes clear."}]}
```

- **Ids** are lowercase words joined by hyphens, like skill names.
- **The request** is what the person would really type. It may not start with `-`. `files` are small fixture files placed in the scratch project before the run. They may not go through a tool's folder (`.claude`, `.agents`, `.opencode`, `.codex`, `.gemini`, `.cursor`, `.git`) or be a file a tool loads at session start (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `.cursorrules`, `.mcp.json`, `opencode.json`); fixture and file names that differ only in letter case count as the same. A `file` item may still check such a file, since a check only reads it after the run.
- **Each item is decided from the observable result**: the final reply and the files the session wrote. The grader sees those files' text, cut to a few thousand characters each and saying so when it is cut. Kinds:
  - A `fact` is one two people would agree on from the result alone.
  - A `judgment` needs taste: it is graded twice, reported apart, and never decides a pass.
  - A `file` item is checked by the script: `exists`, `absent`, `contains` (with `value`), or `unchanged` from the fixture.
  Every case needs at least one fact or file item.
- **Write the items before reading the new text**, from what the job needs, so they test the job and not the wording of the new version.
- **Cases are append-only across a unit.** A case of the version before that is gone (`removed:<id>`) or different (`changed:<id>`) is flagged on the table for the person. The case file also shows on the diff page as its own item.
- `"observation": "<id>"` names the observation a case came from, for the person reading the table.
- `"needs_shell": true` only when the job cannot be done without running commands (see below).

`PY TOOL test --home MIJIDIR --live LIVE --id ID --check` checks the cases and runs nothing; `--skill DIR` checks a skill folder instead of the unit's.

## Running

All commands are `PY TOOL test --home MIJIDIR --live LIVE --id ID` plus:

| Flag | What it does |
| --- | --- |
| `--can-run` | Says which routes can start test sessions here; starts nothing |
| `--check` | Checks the cases; runs nothing |
| `--plan` | Prints how many test and grading sessions a run would start, by model; starts and writes nothing |
| (none) | Runs every case on the old and the new version and prints the table |
| `--without-skill` | Also runs each case with the skill absent, to find cases that pass anyway |
| `--runs N` | Runs per case on each side, the same on both (default 1) |
| `--model`, `--grader-model` | The test model (default `MIJI_TEST_MODEL`, else the tool's own default, the person's usual one) and the grader (default `haiku`, the cheapest) |
| `--allow-shell` | Gives a shell to cases that say `needs_shell`; pass it only after the person agreed |
| `--workers N`, `--timeout S` | Sessions at once (default 4) and seconds per session (default 900) |
| `--session-command`, `--grader-command` | Command templates (or `MIJI_TEST_SESSION`, `MIJI_TEST_GRADER`), for a tool other than Claude Code |
| `--emit-jobs DIR`, `--collect DIR` | The sub-agent route, below. DIR is `MIJIDIR/local/jobs/<name>` |
| `--keep-scratch`, `--clean` | Keep the scratch projects of runs that did not pass, to look into them; remove all scratch projects |

Run `--plan` first, tell the person the number of sessions and the models, and run only after they agree to that number. Run `--clean` when you are done looking into failures.

**What a test session can do.** Each run is a fresh session with no earlier context, started by the tool's non-interactive command. For Claude Code that is `claude -p` with the request as its argument; the docs show neither a prompt read from input alone nor `--`, so a request that starts with `-` is refused. The default command works only in the `.claude` layout; for another tool, give `--session-command` or use sub-agents.

Its working folder is a scratch project in the system's temporary folder, outside the project, readable only by the person and removed when the run is done. It holds copies of the project's skills as they would be with that version in place, without their `evals/`, without links, and without any file a case could not plant as a fixture (a `CLAUDE.md`, `AGENTS.md` or `.mcp.json` a skill keeps under `references/`, `scripts/` or `assets/`, or a tool's folder), plus the case's fixture files. The results table lists each file left out of the test project; a skill that relies on one is not tested with it. Nothing else from the project is copied.

The session may read and edit files inside that folder (its allow rules name the folder's path) and load skills (`Skill`; a skill whose frontmatter sets `allowed-tools` is otherwise denied). Its deny rules cover the real project, the home folder and, without a shell, `Bash`. User settings and the project's MCP servers are not loaded. **This confinement rests on Claude Code's permission rules. It was checked in real Claude Code sessions with these exact rules: writes to the home folder and outside the scratch project, and reads of the real project and of `~/.ssh`, were all denied; the skill under test loaded; personal skills and `CLAUDE.md` were not loaded.** Because the home folder is denied and the rules cannot exempt a folder inside it, a run that starts sessions is refused when the temporary folder is inside the home folder (the default on Windows): set TMPDIR outside it. `--plan`, `--emit-jobs` and `--collect` start no session and are not affected. With `--allow-shell` a session can run any command the person can, so the confinement no longer holds; say so when you ask. The tool refuses `--allow-shell` while the unit holds skill text fetched from outside this machine (an inbox item without a local origin, and the skill staged from it) that no approved page of the unit has shown as it is now: show the original and the staged skill on `<id>-diff` first, and run the shell cases after the person approves it.

A run whose tool calls inside the scratch project were denied is `errored` (the session was not allowed to do its job, so the run says nothing about the skill); denials elsewhere are counted in the table.

**Another tool, or a command of your own.** The default command is Claude Code's and the only one miji vouches for; a custom `--session-command` or `--grader-command`, and the output contract a command must meet, are in `other-tools.md`. Read it before using one.

**A session that did not run** (it could not start, ran out of time, exited with an error, or produced no result) is `errored`: never graded, never cached, and flagged, with the cause in the table.

**The grader** is a second fresh session on the grader model, with no tools. It sees only the request, the final reply, the written files and the items, each fenced by a random marker the session could not know. It is not told which version produced the result, and gradings run in shuffled order. A reply that is not one JSON entry per item is asked again once, then recorded as `ungraded`, never as a pass.

**Sub-agent route.** When the tool has no usable command but can start sub-agents, run `--emit-jobs MIJIDIR/local/jobs/<name>`. Start one fresh sub-agent per job file in `DIR/jobs/` with no other context and give it only the file's path; do not read the file yourself. It writes its result where the file says and replies only "done". Then run `--collect DIR`, which writes the next jobs (gradings, second runs) until the table is done. Do not `--clean` in between.

The table and `RESULTS.md` say the results came from sub-agents. This route is only as trustworthy as the agent running it, and measures less faithfully: a sub-agent sees the skills of your session, not those of the scratch project. Tell the person both.

Raw transcripts, grader replies, scratch projects and the before cache stay in `MIJIDIR/local/` (its own `.gitignore` keeps it out of git) or the temporary folder. Never paste a transcript into the chat, staging or the history. If a case's result needs explaining, read that one transcript and summarise it.

## Cost and models

Each case costs, per side, one test session and one grading (two when it has judgment items), plus one more of each for every failure. The old version's results are kept and reused while everything they depend on is unchanged: the whole before project for that case, the case, the commands, the models, the runs and the route. The table records the sessions by model, the time taken, and tokens and cost where the tool reports them. With several units in flight, test each one after the previous one is applied: applying a unit changes the project the others' results and cached before-results were made for.

## The rules the table applies

- **Same runs on both sides**, reported as n/m (runs passed out of runs made).
- **A failing case runs once more**, on either side, never on the without side. Failing twice (or more) is a failure: `regression` if it passed before, `still-failing` if not. Failing once in otherwise passing runs is `unstable`, which is reported and not flagged.
- **Noisy cases**: a side whose runs disagreed is marked `noisy`. With one run per side, a case that passes about 70% of the time can look like a regression or a fix by chance; run noisy cases again with `--runs 3` before drawing a conclusion.
- **`does-not-test-the-skill`**: the case passed with the skill absent (`--without-skill`). Rewrite it.
- **Coverage**: the jobs with a case and without one.

## What the table means

`RESULTS.md` starts with how many cases the version before already passed, so a table where everything passes after cannot hide that it all passed before too.

Statuses: `pass`, `fixed` (failed before, passes now), `regression`, `still-failing`, `unstable`, `ungraded`, `errored`, `does-not-test-the-skill`. Judgment items are listed apart as votes before and after.

`flagged` lists, for the person to judge:
- every regression, and every ungraded or errored case;
- every case removed or changed since the version before;
- every skill of the manual that the unit edits through `edits/` without its own cases running (`edited:<skill>`);

## On the diff page

The table goes to `staging/<id>/RESULTS.json` and `RESULTS.md`. When the miji skill builds the unit's diff page, `review` adds `RESULTS.md` by itself when they were made for the unit as staged now and `RESULTS.md` matches the table rebuilt from `RESULTS.json`; otherwise the page says in one line that the results are out of date and leaves them out. Nothing waits on them: a flagged entry or missing results never stop the person from approving. If the person wants to judge with results, run them again after the last change. If they show something to change, the change is `miji-cultivate`'s; measure again after it. The history entry records what the approved page showed.

## What the tests do not prove

- Behaviour outside the cases is unchecked; say so on the diff page, and remember that restore is the safety net.
- A pass is a model's grading of one result, and one run per side is a smoke check, not a measurement. A small test model sometimes skips an instruction it thinks unrelated to the request, so its results are noisy: use `--runs 3` with one. Results hold for the models named in the table.
- Passing says nothing about whether the description brings the skill in at the right time; that is the next section.

When a description changes or merges, check it against its neighbours: `description-check.md`.
