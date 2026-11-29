# miji 秘籍

A set of six agent skills that keep a project's skills organized.

A miji is the secret martial-arts manual a fighter keeps and adds to for life. Here the manual is your project's skills folder (`.claude/skills/` unless you choose another). Instead of piling up near-duplicate skills, miji checks each new one against what you already have, merges what overlaps, and keeps a catalog you can read.

> **Status:** early. The helper scripts and `install.sh` have an automated test suite (see Tests); the skills themselves have not yet been run end to end by an agent in a real project.

## Supported tools

| Tool | How well |
| --- | --- |
| Claude Code | The scripts and installer are tested; the skills are written for it but have not yet been run end to end |
| OpenCode | Written from OpenCode's documentation; never run. The scripts are tested with an `.opencode/skills` layout |

No other tool has been checked. Another tool the project uses is served the same manual as a target, never a copy: natively when it reads the manual's folder, or through a committed symbolic link from its own folder (`organizer.py target`; not yet run on Windows, and neither tool has been confirmed to load skills through a link). `skills/miji/references/platforms.md` sets out, per tool, which folders it reads, which copy wins when two folders hold a skill of the same name, and how you call a skill, and says which parts come from documentation and which are untested.

## The six skills

| Skill | Name | What it does |
| --- | --- | --- |
| `miji` | 秘籍 | Checks new skills against the manual, adopts them as `fa-<name>`, merges overlapping ones, restores what was removed, keeps the catalog and changelog |
| `miji-transfer` | 传授 | Copies a skill into the inbox from one of your personal skills folders or another skills folder of the project, or keeps a git repository as a source and takes skills out of it as untouched originals |
| `miji-transform` | 归一 | Rewrites an arrived skill into the standard shape without changing what it does, tests the rewrite against the original, and hands it to `miji` |
| `miji-forge` | 悟道 | Works out with you a new skill, or a change to one in the manual, and drafts it (a skill-writing skill such as `skill-creator` can help when installed) |
| `miji-cultivate` | 修炼 | Improves a skill of your manual from its observations first, then from well-regarded skills found outside, through a loop with a budget you agree and a verifier the loop never sees |
| `miji-cleanse` | 淬炼 | Finds skills that are not being used and archives the ones you agree to drop |

Every skill follows one sequence:

```
sources     repositories kept in .claude/miji/local/sources and updated with git pull (only the script reads them)
   |  miji-transfer takes skills out of a source, as untouched originals
inbox       untouched originals, inactive, each with an origin record
   |  miji-transform rewrites an original into the standard shape, in staging, tested against the original
staging     the transformed skill
   |  miji adopts, merges or improves it
the manual
```

The five companions never change a live skill themselves. They prepare something (a copy, a draft, a download, a list) and hand it to `miji`, which is the only path into the manual.

## One manual, and why the prefix

miji only ever looks at and writes inside the current project. It never changes anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/`, because personal skills are shared by every project on the machine; it reads a personal skills folder only when you ask `miji-transfer` to copy a skill from there. miji's own six skills are its tools, not part of your manual, and are never counted in it.

One project has one manual, in one skills folder chosen at install (see Install). Skills sitting in the project's other skills folders are reported, not managed, and can be transferred with `miji-transfer`.

When two folders a tool reads hold a skill of the same name, the tool loads only one, and which one depends on the tool. In Claude Code a personal skill wins over a project one, so a project copy of `tdd` is silently ignored if `~/.claude/skills/tdd` exists. In OpenCode the folder registered later wins, and a `.claude/skills` manual comes before `.agents/skills`, `~/.config/opencode/skills` and `.opencode/skills`. The scan reports same-name copies in the project's other skills folders (`same_name_at`); `platforms.md` says which copy each tool loads. So every skill that joins the manual is renamed `fa-<name>`, and does not clash with same-named skills in other folders. The prefix is not the approval: a skill is in the manual when the history records it going live through miji, checked against the others, brought up to the manual's standard, and approved by you.

There are two prefixes, and they never mix. miji's own tools are `miji` and `miji-…`; the skills you adopt are `fa-…` (法, a method, as in 剑法). So a folder listing shows at a glance which skills are miji and which are yours, and a skill of your own called `transfer` or `forge` is adopted as `fa-transfer` or `fa-forge` without colliding with miji's tool. A skill whose name already starts with `fa-` keeps it; any other gets `fa-` before its whole name, so one its author called `miji-notes` becomes `fa-miji-notes`.

Every other skill in the manual's folder is **pending**, an `fa-` one dropped in or renamed by hand included; miji's own six skills are its tools and neither.

## How it works

Install or copy a skill into the manual's skills folder, then call the miji skill the way your tool calls skills (`/miji` in Claude Code, `@miji` in OpenCode). A run:

1. Scans the project and reports what is in the manual, what is pending, what changed since the last run, and any unit left unfinished.
2. Sorts what is new or changed, from names and descriptions, against the manual and against the other pending skills (two pending skills that do the same job become one merged skill).
3. Proposes a list of units (an adoption, a merge, an improvement, an archive or a restore), and you pick how much to do now. Only for your picks does it gather the evidence (requests each skill answers and the instruction each gives) and read each skill in full for risks. The rest stays pending, listed in the catalog; pending is a normal state, not a backlog.
4. Takes each chosen unit through its path, then updates the catalog and changelog.

A question such as "what skills does this project have?" is answered from the catalog, without a run.

### Approval matches what changes

- Nothing about what a skill does changes (adopting a skill under its new name): a yes in chat. Edits to other files that named the old name need their own yes.
- Skills are taken out and no text is written (an archive, including a cleanse): one review of the list.
- Text is written (a merge, an improvement, an adoption with changes, a new skill): a review of the intent (the spec review), then of the exact text (the diff review). Only a skill drafted with you (`miji-forge`), adopted alone, removing nothing, editing no other file, and only a `SKILL.md` under 60 lines, may have both on one page.
- A version you approved before comes back unchanged (a restore): a yes in chat.

The review page opens in your browser: you select text to comment, replace or delete, then approve or request changes. Silence is never taken as approval. `apply` refuses a unit unless the review it is applied on was approved on its latest page with nothing changed since, a unit that writes text also had its spec review approved with the spec unchanged since (or, in the one-page case, its spec on that page), and a unit that changes a skill in your manual showed its test results (see below); a yes in chat covers only a rename or an exact earlier version. The agent holds the rest: whether a yes was really given, the overlap verdict and the risk screen. Questions come one at a time, each with a recommendation, in proportion to what the answer changes: anything that alters what a skill makes the agent do needs your explicit choice; for the rest, "you choose" accepts the recommendation, and the spec shows it as delegated.

### Tests for skills

A skill in your manual can carry test cases in its `evals/` folder: a request you would really type, and a short checklist of what a good result must show, each item either a fact two people would agree on, a matter of taste (reported apart, never deciding a pass) or a file the script checks. Any unit that changes the text of a skill in your manual (a merge, an improvement, a restore that takes both reviews) runs those cases on the old and the new version. `apply` refuses it unless the results table was on the diff review page and was made for exactly that unit, every case ran, and nothing blocks that you did not accept by name. Blocking entries are regressions, runs that failed to run or could not be graded, a change clearly fitted to its tests, a case removed or changed, and a skill of your manual edited without being tested. A merge must have cases for what it absorbs. A skill with no cases first gets a baseline of three to eight, which you review. If tests cannot run at all, you may accept that for one named unit, in your own words, shown on the page.

`organizer.py test` does the running, so the agent sees only a table. Each case runs in a fresh session (for Claude Code, `claude -p`) in a private scratch project outside your project and home folder, holding only copies of the skills and the case's own files, removed when the run ends. The session's permission rules allow it to read and edit only that folder, deny your project and home folder, and give it no shell unless the case needs one and you agreed. That confinement rests on the tool's permission rules; it was checked in real Claude Code sessions (writes outside the scratch project and reads of your project and home folder were denied). With a shell it does not hold. A custom session command is your responsibility. A second session on the cheapest model grades the result blind, seeing the files written as well as the reply. A failure is run once more before it counts, and cases whose runs disagree are marked noisy. Part of the cases are held out to catch a change fitted to its tests. The old version's results are reused while nothing they depend on has changed. `test --plan` says how many sessions a run would start before any start, and the table records sessions, time and cost. Transcripts stay in the git-ignored `local/` folder. Where sub-agents ran the cases instead, the table says so; that route is only as trustworthy as the agent running it. The tests show what changed on these cases only; behaviour outside them is unchecked, and restore is the safety net. A changed description is also checked against near-miss requests that belong to neighbouring skills. See `docs/adr/0005` and `skills/miji/references/test-and-tune.md`.

### The improvement loop, and the two rubrics

`miji-cultivate` improves a skill in three roles kept apart. The **optimizer**, a fresh sub-agent, changes a staged copy, seeing only that copy, the spec and which visible cases failed and why. It works on a copy of the skill without its test cases, outside staging (`organizer.py loop brief`), and `loop round` copies it back and records the round against the budget you agreed (`loop start`: rounds, test model, runs per case); once the budget is spent, no more rounds. The **judge** is `organizer.py test --set visible`, the only run allowed inside the loop, and it shows held-out cases only as counts. The **verifier** (`organizer.py verify`) runs once when the change has settled: every case including the held-out ones, before and after; nothing that passed may fail, no case removed or loosened, how much the skill grew; and a fresh session reads the acceptance rubric against the whole changed skill. It tells the loop only the kind of failure (for example "fitted to its tests"); the detail goes to `VERIFY.md` on your diff page, with how often it was consulted. It reads the rubric once for each state of what it judges (the staged skill, the skills it takes in, the rubric and the spec); when only something else changed, such as another skill in the folder, it runs again: the cases run again and the reading is kept, shown as a run made again and costing no round; a kind that failed in any earlier run on the same skill stays on the page and must be accepted by name. `apply` refuses a merge or an improvement without it, or with a failing kind you did not accept by name, or when the loop's record does not account for every visible run and consultation. A case can name the observation it came from; the verifier then reports `not-fixed` if it still fails. Without sub-agents the same agent writes the cases and the change, and `VERIFY.md` says the held-out cases were not unseen.

Both rubrics are Markdown files in the `miji` folder, committed with the manual, created from a base the first time they are needed, and yours to edit: `rubric-accepting-skill-changes.md` (what a change to a skill must meet: a principle rather than a special case, nothing specific to one project, tool or test case, nothing dropped that the spec does not drop, no growth without reason, the standard shape; add your team's own lines) and `rubric-selecting-outside-skills.md` (criteria and weights for comparing skills found outside: stars, last update, license, publisher, fit with your instructions, size, signs of risk). `organizer.py candidates table` computes each candidate's weighted total from it.

### Simple adoptions

A skill joins the manual on a yes when it overlaps nothing, the only change is the rename, nothing in it must be fixed (name, a description claiming a neighbour's requests, a contradiction with your instructions files, broken paths), and a risk screen of the whole skill finds nothing beyond its job. An outward action that fits the job (a deploy script that calls a host) is named in the question you answer; reading credentials always takes the full path. A risky skill that is only renamed is adopted on one question that names the risk, and the entry and the catalog keep that note. The agent first writes the two closest skills and one line of evidence each (`OVERLAP.json`), and the question shows them. "Local" only means the skill was already on your machine, not that it was checked. Skills fetched from the internet and newly written ones always take the full path. Several clean adoptions can share one yes.

### One flow

A manual has one way of doing each job. miji keeps a short map of your project's flow, the stages your work goes through with the skill that does each (`flow.json`, shown in the catalog), and places every new skill on it before deciding anything else. A stage that would hold two skills is a duplicate: miji names which one is the base, asks you, folds in what only the newcomer does and archives the rest. Keeping two is possible as your explicit choice, recorded with your reason. When a tool puts back skills miji merged away or archived, the next run says so first: an unchanged copy is removed again on a yes, or without asking if you said so once (a standing answer); a changed one is an update. Skills that call each other by name are adopted together: the script renames them all and rewrites every reference, and you approve every rewritten line on one page. See `docs/adr/0007`.

### The history, and getting things back

Every applied unit is one entry in `history/`, named by UTC time and the unit's id. Entries are never edited or deleted, so the history only grows; it is the record of what is in the manual. There is no undo: to get something back, you choose which recorded version you want, and miji stages it as a **restore**, a new unit like any other. A whole skill exactly as an approved unit left it comes back on a yes; anything else takes both reviews. If you change or delete a skill of the manual by hand, the agent records it as an `observed` entry when the scan shows the change. See `docs/adr/0004`.

In a shared repository, commit the history: it is what makes the manual mean the same thing to everyone, and how a teammate restores what someone else's unit took out. Without git, the history in the `miji` folder is the only record.

## Writing standard

The manual has its own standard. Must fix before a skill joins: its `fa-` name, a description that does not claim a neighbour's requests, nothing that contradicts your instructions files or another skill in the manual, paths and commands that exist in this project. Noted as suggestions and not changed unless you ask: a long description, a long body without references, instructions that shout instead of explaining, repetition, missing test cases.

## Three rules

1. **The person decides, in proportion.** One question at a time, each with a recommendation; your explicit choice for anything that changes behaviour; "you choose" accepted and recorded for the rest.
2. **Approval matches what changes**, as above.
3. **The manual stays readable.** A run is not finished until the catalog and changelog show what changed.

### What miji reads, and when

Every run reads the hub, `skills/miji/SKILL.md`. A first run also reads `references/records.md`, to create the catalog. A simple adoption also reads `references/simple-adoption.md`, for the risk screen. A transform reads `skills/miji-transform/SKILL.md` and `references/standard-shape.md`, then `references/test-and-tune.md` for its test cases. A unit on the full path reads `references/review-and-apply.md` at the spec, and `references/test-and-tune.md` before it writes test cases or runs them. A first run, placing a skill on the flow, or a skill that came back reads `references/flow.md`; skills that name each other read `references/family.md`.

## Install

Requires Python 3 (standard library only), run as whichever of `python3`, `python` or `py -3` works on your machine; without it miji can look and advise but changes nothing. Usage logging also needs a POSIX shell and `python3` on the path. miji is installed per project, not globally: it manages one project's skills and refuses to write under any personal folder.

Choose the folder the manual lives in:

| Folder | Installer flag | Pick it when |
| --- | --- | --- |
| `.claude/skills` | `--tool claude` (default) | Claude Code is used at all. Claude Code and OpenCode both read it |
| `.agents/skills` | `--tool agents` | Claude Code is not used; it does not read this folder |
| `.opencode/skills` | `--tool opencode` | Claude Code is not used; it does not read this folder |

miji's own folder (called MIJIDIR in the skill text) is always the sibling of that skills folder: `.claude/miji`, `.agents/miji` or `.opencode/miji`.

**With the install script** (tested):

```bash
git clone https://github.com/unlearnt/miji.git
./miji/install.sh /path/to/your/project                  # .claude/skills
./miji/install.sh /path/to/your/project --tool opencode  # .opencode/skills
```

This copies the six skills into the chosen skills folder. Run it again later, with the same flag, to update them. It refuses to install into your home folder or anywhere that resolves into a personal folder (`~/.claude`, `~/.config/opencode`, `~/.agents`), including through a symlinked dot folder or `skills` folder or a letter-case variant, and stops if the dot folder or its `skills` folder exists but is not a folder.

**With the `skills` CLI**, for Claude Code (not yet tried against the published repository):

```bash
cd /path/to/your/project
npx skills add unlearnt/miji --skill '*' -a claude-code
```

Install all six. The companions find the helper script at `../miji/scripts/organizer.py`, so they must sit next to `miji`.

**By hand:** copy the six folders under `skills/` into your chosen skills folder.

Then open the project in your tool and call the miji skill the way it calls skills: `/miji` in Claude Code, `@miji` in OpenCode.

To uninstall, delete the six `miji*` folders from the skills folder. Your catalog, changelog and history in the `miji` folder beside it are left alone; delete that folder too if you do not want them.

## What it creates in your project

Everything miji owns lives in the `miji` folder beside the skills folder (`.claude/miji/` by default):

| Path | What it is |
| --- | --- |
| `CATALOG.md` | What each skill is for and how to trigger it, written for you, plus pending, archived and not-adopted skills |
| `targets.json` | The tools the manual is served to (committed): each is native, or linked through a symbolic link from its own skills folder |
| `FORMAT` | The format number of the data in this folder (1). miji stops and says what to do if it is older or newer than the tool |
| `rubric-accepting-skill-changes.md`, `rubric-selecting-outside-skills.md` | The acceptance rubric and the selection rubric, created from miji's base the first time each is needed; edit them to hold every change, and every outside skill, to your team's own lines and weights |
| `history/` | One entry per applied unit (or recorded hand change), `<UTC timestamp>-<unit id>-<suffix>/`: the complete before and after of everything it touched (skills and other edited files), the spec, `UNIT.json` and the test results table, the unit's review pages and feedback, and `ENTRY.json`, the record of what was done on which approval. Append-only: never edited, never pruned |
| `changelog/` | A readable summary of each history entry, under the same name (the diff is derivable from the entry, so it is not stored again) |
| `inbox/` | Skills that are waiting and not active: transferred, fetched or drafted. A transferred one has a `<name>.origin.json` beside it saying where it came from |
| `staging/` | Units being built: the spec, `UNIT.json` (the kind and what it removes), the staged skill, `edits/` for other files, the test results, `VERIFY.md` and the loop's record `LOOP.json` (both kept in the history entry with the unit). A unit left here is reported at the next run. Its own `.gitignore` keeps it out of git |
| `reviews/` | One folder per review, `<review id>/`, holding each round's page, the hashes of the files it showed, and the feedback given on it; `index.html` lists the ones waiting for you. Its own `.gitignore` keeps it out of git; the history keeps a copy of each approved page |
| `local/` | Everything miji records about one person's use on one machine: `usage.jsonl` (the usage log), `observations.jsonl` (notes that a skill did badly), `logging.json` (your answer about logging), `manifest.json` (a cache of the manual and each skill's hash at the last scan, rebuilt whenever it is missing, stale or unreadable), and raw test transcripts, grader replies, cached test results and kept sources. Its own `.gitignore` keeps it out of git |

In a shared repository, `FORMAT`, `sources.json`, `flow.json`, `standing.json`, both rubrics, the history, the catalog, the changelog and the inbox are committed: the history is what the manual is, and how a teammate restores a skill someone else's unit took out. Everything else ignores itself, so nobody has to edit the project's `.gitignore`. Two things do not respect that: `git clean -fdx` deletes `local/` (your usage log, notes and kept sources) along with every other ignored file, and a packaging tool that does not follow git's ignore rules will include it.

## Usage logging

`miji-cleanse` and `miji-cultivate` need to know which skills actually get used, and which did badly. At the end of the first run on a machine, miji asks you once whether to turn logging on (or, when a teammate already did, whether to keep it on for you), and records your answer in `local/`. Nothing is logged on a machine until its person says yes, and nothing after a no. When you turn it on, one marked line is added under the frontmatter of each editable project skill telling the agent to run a short shell command when the skill is used. The command walks up from the current folder to find `<dotdir>/skills/miji/scripts/log_use.py` (for the layout in use, such as `.claude` or `.opencode`) and runs it with the skill's name, so it works from a subfolder and stays silent outside a project. The script appends a timestamp and the name to `local/usage.jsonl` and prints nothing. The same line tells the agent, when you correct what the skill produced or one of its instructions proves wrong, missing or unclear, to run the command again ending `--note - <<'NOTE'`, then the note, then `NOTE` on its own line: a quoted here-document, so the shell changes nothing in the note. The note is one line about the instruction (no code, names or your words; backticks are taken out), kept in `local/observations.jsonl` and never committed or sent anywhere. The script finds the folder from its own install location (`<dotdir>/skills/miji/scripts/` → `<dotdir>/miji/local/`), not from the working directory, and writes nothing under a personal folder or when the project would be the home folder.

- Not stamped: miji's own six skills (never modified; reported `protected`), linked skills, and skills with no frontmatter or an unsafe name (reported `not-logged`).
- Needs a POSIX shell and `python3`; where either is missing nothing is logged. Turning logging on runs one logged call to check it works, and `usage` flags a log that looks dead (old enough, but not one logged skill called in the window).
- In a shared repository the line is committed with each skill, so every teammate's agent runs it; each person's log stays on their machine.
- Cost: one line in each skill and one short command per use.
- Counts depend on the agent following that line, so they can run low. Zero over a long window is strong evidence; small differences are noise.
- `organizer.py stamp --live <skills folder> --remove` takes the lines back out.

## Repository layout

```
install.sh                copies the skills into a project
tests/                    standard-library tests for the scripts and install.sh
skills/
  miji/
    SKILL.md              the hub: scan, overlap check, adoption, merge, catalog, changelog
    scripts/organizer.py  helper: scan, review, feedback, apply, history, restore, observe, migrate, discover, transfer, stamp, logging, usage, observations, test, verify, loop, rubric, candidates, reviews
    scripts/apply.py      the apply command, loaded by organizer.py
    scripts/history.py    the history, restore, observe and migrate commands, loaded by organizer.py
    scripts/transfer.py   the discover and transfer commands, loaded by organizer.py
    scripts/runner.py     the test command, loaded by organizer.py
    scripts/reviews.py    the reviews command (one page for every waiting review), loaded by organizer.py
    scripts/catalog.py    the catalog-data command, loaded by organizer.py
    scripts/sources.py    the source and original-diff commands, loaded by organizer.py
    scripts/origins.py    the origins command, loaded by organizer.py
    scripts/updates.py    the updates command (miji_version.py: `updates check --miji`), loaded by organizer.py
    scripts/shape.py      the shape and requires commands, loaded by organizer.py
    scripts/usage.py      the usage command, loaded by organizer.py
    scripts/consent.py    the logging command (your answer about usage logging), loaded by organizer.py
    scripts/observations.py  the observations command, and the ids an improvement addresses
    scripts/sessions.py   test sessions: the command, scratch projects, reading the output
    scripts/results.py    the results table, RESULTS.md, and the check apply makes on them
    scripts/cases.py      test cases and the held-out split
    scripts/verify.py     the verifier (verify)
    scripts/verify_gate.py  the check apply makes on the verifier's record
    scripts/verify_page.py  VERIFY.md
    scripts/loop.py       the loop's budget and rounds (loop start, round, status)
    scripts/rubrics.py    the two rubrics (rubric show)
    scripts/candidates.py outside candidates scored against the selection rubric (candidates table)
    scripts/log_use.py    appends one line to the usage log, or one observation with --note (read from standard input with --note -)
    references/           read only when needed: review and apply, simple adoption and the risk screen, testing, skill-creator's trigger test, records, tools
    assets/review.html    the review page template
    assets/reviews.html   the page listing every waiting review
    assets/rubric-*.md    the base of the acceptance rubric and the selection rubric
  miji-transfer/SKILL.md
  miji-transform/SKILL.md
  miji-forge/SKILL.md
  miji-cultivate/SKILL.md, references/   the improvement loop, and skills found outside
  miji-cleanse/SKILL.md
```

That is all of it: six instruction files, fifteen reference files, thirty-one scripts, two HTML templates, two base rubrics and the tests. A skill is only a folder with a `SKILL.md`; repositories with many more files are usually also shipping plugin manifests, more reference docs or copies for several agent tools.

### Helper commands

The skills call these; you rarely need to.

| Command | What it does |
| --- | --- |
| `organizer.py scan --home H --live L [--record]` | Lists every skill with its status and flags (`in_manual`, `link_kind`, `editable`, `origin`, `same_name_at`, `logs_usage`) as JSON, plus the skills in the project's other skills folders (`elsewhere_in_project`), units left in staging (`unfinished_units`, each with the review waiting for you, if any), `history_problems`, and `counts` (including `reviews_waiting`) (your manual, miji's own tools, pending live and in the inbox, changed, removed, unfinished; a changed or missing tool of miji's own is counted apart, as `own_tools_changed` and `own_tools_missing`). It looks only at the project; miji's own skills are marked `own` and are not in your manual. `--record` saves the state |
| `organizer.py review --home H --id ID --title T --summary CHANGES REMOVED LOOK_AT [--round N] [--doc LABEL PATH] [--diff LABEL OLD NEW] [--added LABEL NEW] [--removed LABEL OLD] [--changes FILE] [--wait] [--timeout S] [--no-open]` | Builds a review page that opens with three plain lines on what is being approved, with a fresh nonce, and records the hash of every file shown (paths relative to the project). A merge's spec page is refused unless SPEC.md accounts for each skill it absorbs; a missing path, a path inside miji's sources folder, and a file that is a link or is reached through one inside the project are errors, and rebuilding a round deletes its old feedback. With `--wait`, serves it locally, prints its URL, and prints your feedback when you submit |
| `organizer.py reviews --home H [--wait] [--timeout S] [--grace S] [--no-open]` | Builds `reviews/index.html`, listing every review waiting for you and the units waiting on the agent. With `--wait`, serves that list and every waiting page from one local link, saves each answer as it arrives, and stops when all are answered, when you press Stop for now, or at the timeout; then prints the answers and how many are still waiting |
| `organizer.py feedback --home H --id ID --round N --decision approved\|changes-requested [--note TEXT]` | Records a decision you gave in chat, after the agent showed you the content there, for a page that was built; marked as from chat. A note goes only with changes-requested |
| `organizer.py apply --home H --live L --id ID (--review RID \| --approved-in-chat QUOTE [--edits-approved-in-chat QUOTE] [--risk TEXT --risk-acknowledged QUOTE])` | Puts one approved unit live. An adoption on a yes needs `OVERLAP.json` (the two closest skills, each `distinct`, with a line of evidence); a risk the question named is stored with the person's words; edits into a skill of the manual are never approved in chat. How long each page was open, when the tool served it, goes into the entry. A merge, an improvement or a reviewed restore also needs its test results on the page, made for exactly this unit, every case run and every blocking entry accepted by name (`accepted_losses` in `UNIT.json`), or the person's `no_tests_reason` there with `RESULTS.md` saying it; a merge or an improvement (and any unit the loop worked on) also needs `VERIFY.md` from `verify` on the page, made for exactly this state and rubric, with every failing kind accepted by name (`verify:<kind>`). Its kind and what it removes come from `staging/ID/UNIT.json`, which must be on the approved page; edits to other files come from `staging/ID/edits/`. An ID ending in `-spec` or `-diff`, or with characters other than letters, digits, `_`, `.` and `-`, is refused. Checks the approval (latest round, that build's nonce, no general note, unit's own review id), the hashes and the kind, records the full before and after in a new history entry and checks the copies, then swaps in the staged skill and writes the edits. A yes in chat is accepted only for an exact restore of a recorded version, or for one local skill, renamed and otherwise unchanged (same files and executable bits; text equal once the old name reads as the new one; a one-word name counts only where it is marked as a name, such as `/plan`, not in plain prose). The code is in `scripts/apply.py` |
| `organizer.py source add\|list\|remove\|skills\|pull\|take --home H ...` | Keeps repositories of skills as sources in `local/sources/` (cloned with git, nothing in them run), recorded in `sources.json` (address, commit, license file); `skills` lists what a source holds without anyone reading it, `take NAME --skill PATH [--as NAME]` copies one skill to the inbox as an untouched original with an origin record, `pull` updates it and lists the skills that changed |
| `organizer.py original-diff --home H --skill NAME [--origin N]` | The diff between the original one origin of a manual skill came from, kept in the history, and the new original in the inbox: what its author changed (`--origin` for a merged skill) |
| `organizer.py origins --home H --live L [--skill NAME]` | Where each skill in the manual came from, numbered, replayed from the history: a source at a commit, a local folder with its digest, a draft, or a skill already in the project. Read-only |
| `organizer.py updates check --home H --live L [--miji]` | Only when asked: which sources moved and which local folders changed, per skill and origin, changing nothing; with `--miji`, whether a newer release of miji is out, with its changelog entries |
| `organizer.py updates take --home H --live L --skill NAME [--origin N]` | Brings one origin's update into the inbox as an untouched original and prints what its author changed; stages and applies nothing |
| `organizer.py target list\|check --home H --live L` | Read-only: each chosen tool, native, linked or not served, what wins over a manual skill in it (from `assets/tools.json`), and what is missing or in the way on this machine |
| `organizer.py target add TOOL [--folder PATH] \| remove TOOL \| link --home H --live L` | Chooses a tool (a linked one gets its relative symbolic link, made only inside the project and never over a real folder, a plain file or another link; `--folder` only for a tool of the project's own), drops one (removing only a link that leads to the skills folder), or makes the links `targets.json` calls for after cloning. Where a link cannot be made it says what to do and stops; it never copies |
| `organizer.py shape --skill DIR [--with DIR...]` | The layout facts of a skill against the standard shape (`meets_layout` with reasons), and paragraphs repeated word for word across a set. Refuses a folder inside miji's sources folder; never lists or reads a linked file |
| `organizer.py requires --live L [--skill NAME...]` | The outside programs the skills appear to call, which skills need each, and whether each is installed here. A heuristic: detected, check each. Refuses a folder inside miji's sources folder; never reads a linked file |
| `organizer.py catalog-data --home H --live L` | Prints, per skill in the manual, what it was adopted or merged from, its origin, its history entry, when it last changed, the skills it names (as names, the way a rename reads them), names that no longer exist as possibly stale, and any risk accepted at adoption. Read-only |
| `organizer.py history --home H [--skill NAME \| --entry ENTRY]` | Lists history entries newest first (or those that touched one skill), or shows one entry's record and files. Read-only |
| `organizer.py restore --home H --live L --entry ENTRY --skill NAME [--side before\|after] [--id ID]` | Stages a restore unit from a version of a skill recorded in an entry (an unprefixed version as `fa-<name>`, marked as needing review) |
| `organizer.py observe --home H --live L --skill NAME` | Records a hand change to, or the disappearance of, a skill in the manual as an `observed` entry (no approval; miji changes nothing) |
| `organizer.py migrate --home H` | Brings the data in `H` up to this miji's format, keeping the old data in the history first. There are no steps yet: format 1 is the first |
| `organizer.py discover --root DIR` | Lists the skills found under a folder, such as a cloned repository, with any symlinks inside each. A SKILL.md that is a link, not a regular file, or a hard link is listed but not read; refuses a folder inside miji's sources folder |
| `organizer.py transfer --home H --source PATH_OR_NAME [--as NAME] [--origin TEXT]` | Copies a skill into the inbox as `fa-<name>` with an origin record. A name is looked up in every personal skills folder and the project's other skills folders, and refused if it is in more than one. Refuses a source containing symlinks, or one outside those folders that is a symlink or is reached through one inside its git repository; `--origin` is required unless the source is in one of those folders |
| `organizer.py stamp --live L [--remove]` | Adds or removes the usage-logging line, pointing at this layout's logger; stamping and removing give back the same bytes. Needs miji in `L/miji`; lists what it skipped and why |
| `organizer.py usage --home H --live L [--days N]` | Summarises the usage log per skill (miji's own tools listed apart, under `own_tools`), with `log_looks_dead` when logging is on but nothing logged was called in the window |
| `organizer.py test --home H --live L --id ID [--check \| --split \| --plan \| --clean \| --can-run \| --no-tests \| --emit-jobs DIR \| --collect DIR] [--sub-agents yes\|no] [--set visible\|held-out\|all] [--without-skill] [--runs N] [--model M] [--grader-model M] [--allow-shell] [--workers N] [--timeout S] [--keep-scratch] [--session-command T] [--grader-command T] [--i-own-this-command]` | Runs the staged skill's test cases on the version before the unit and after it, grades each result blind, and prints one table (also written to `staging/ID/RESULTS.json` and `RESULTS.md`). `--check` validates the cases (`--skill DIR` for a folder), `--split` holds some out once, `--plan` counts sessions without starting or writing anything, `--no-tests` writes the person's reason for not testing (with `--sub-agents yes|no`, whether your tool can start other agents, as you state it), `--emit-jobs`/`--collect` hand the runs to sub-agents, and `--can-run` says which routes work here without starting anything. Held-out cases are printed only as counts unless `--show-held-out` is given, for your own inspection. The command templates come from the flags or `MIJI_TEST_SESSION`/`MIJI_TEST_GRADER` (default: `claude -p`, never with permission checks skipped); the model from `--model` or `MIJI_TEST_MODEL`. The code is in `scripts/runner.py`, `sessions.py`, `results.py` and `cases.py` |
| `organizer.py verify --home H --live L --id ID [--model M] [--runs N] [--grader-model M] [--emit-jobs DIR \| --collect DIR] [test's command flags]` | The verifier, once per round when a merge or an improvement has settled: the final full run (reusing complete results only when the runner's record shows this state, model and runs), regressions, observations addressed but not fixed, removed or changed cases, being fitted to the tests, growth (a merge against all it absorbs), and a fresh session reading the acceptance rubric against the whole skill, its diff and the spec. Writes `staging/ID/VERIFY.json` and `VERIFY.md`, bound to the staged skill, the spec and the rubric's hash; prints only `pass` or the kinds of failure with counts. `--emit-jobs`/`--collect` hand the cases and the reading to sub-agents, printing only pending counts. With no session possible at all it records `not-verified`, which you may accept by name |
| `organizer.py loop start\|brief\|round\|status\|case add --home H --live L --id ID ...` | The loop's bookkeeping in `staging/ID/LOOP.json`: `start --rounds N [--model M] [--runs R] [--planned-sessions S] [--optimizer sub-agent\|same-agent] --question Q --approved-in-chat QUOTE` records the budget and the baseline (a visible run in which a visible case fails); `brief` copies the staged skill without `evals/` to `local/loop/ID/work/` and prints the optimizer's brief (the spec's optimizer part, and why visible cases failed); `round [--aims-at ID...]` copies the work back and records the round, refused for an unchanged skill, cases changed by hand, or past the budget; `case add --file CASE.json` adds a case without moving any other; `status` shows the rounds and the verifier's consultations. Inside the loop `test` runs only `--set visible`, on the last recorded round, with the agreed model and runs. Starts no model |
| `organizer.py rubric show --kind acceptance\|selection --home H` | Creates the rubric from its base if missing, checks it, and prints it as JSON with a hash; a malformed edit is refused with its line |
| `organizer.py candidates table --home H --id ID --scores FILE` | Weighted totals of outside candidates from the selection rubric, written to `staging/ID/CANDIDATES.md` with every score per criterion and a Decision line |

`L` is the manual's skills folder, `PROJECT/<dotdir>/skills`, and `H` (MIJIDIR) its sibling `PROJECT/<dotdir>/miji`; given together they must be siblings, and `<dotdir>` must be `.claude`, `.agents` or `.opencode`. An installed copy works only on the skills folder it sits in. Every command that takes `--home` or `--live` refuses to run when either is under a personal folder (`~/.claude`, `~/.config/opencode`, `~/.agents`, and `$XDG_CONFIG_HOME/opencode` when that variable is set), compared by file identity so links and letter-case variants on a case-insensitive disk are caught too, or when the project would be the home folder.

## Tests

```bash
python3 -m unittest discover -s tests
```

Standard library only. No test starts a real model session: the test runner's tests point it at stub scripts in `tests/stubs/`. Each test builds a throwaway project in a temporary folder and runs the scripts with `HOME` pointed at a fake folder, so nothing touches your real personal folders. The main behaviours run under both the `.claude/skills` and `.opencode/skills` layouts.


## Limits

- Claude Code's documentation says a `.claude/skills` folder or a `CLAUDE.md` below the project is loaded once the agent reads a file there. That is why the agent never reads inside `local/sources/`: the `source` commands read for it and copy out only skill folders. Whether that is enough is unconfirmed until tried in an interactive session; if a source's instructions do load, sources must move outside the project.

- Written for Claude Code and OpenCode. The OpenCode side comes from its documentation and has never been run; no other tool has been checked.
- Which copy of a same-named skill loads is the tool's decision. The scan reports the copies it finds; it does not look at skills nested deeper inside a folder, or at skill folders in subfolders of the project, both of which OpenCode also loads.
- The `skill-creator` trigger test only works in Claude Code with a `.claude/skills` manual. Elsewhere, testing uses fresh agents.
- The test runner's default command for Claude Code was checked in real sessions on a small model: the skill under test loads, the confinement holds, a full four-case run worked end to end with correct cost figures. Other models and other tools are unchecked, and on a small model results are noisy (use `--runs 3`). The default command needs the `.claude` layout; any other command is the person's to answer for (`--i-own-this-command`) and needs `--session-output text` unless it prints Claude Code's JSON. Sessions are refused when the temporary folder is inside the home folder, as it is by default on Windows: set TMPDIR outside it. The sub-agent route sees the skills of the session that starts it, not those of the scratch project.
- The risk screen is the agent reading a skill against a list of risks, not a mechanical scanner.
- The review page with `--wait` serves on `127.0.0.1` with a random token in the URL, which stops other web pages from posting to it. The command prints the URL and the agent relays it to you. After you submit, the page says your answer was recorded, locks itself so nothing is sent twice, and tries to close; browsers often keep such a tab open, and then the page says you can close it. On a remote or headless machine where you cannot reach that address, the agent shows the content in chat and records your answer with `feedback`.
- An approval with an overall note counts as a request for another round; the page says so, and `apply` refuses it.
- The approval that `apply` checks is a file check, not a security boundary. It stops an agent from applying a stale or different version from the one you approved (each page build has its own nonce, and a used approval moves into the history), but an agent set on bypassing it could write the feedback file itself, record it with `feedback`, or post to the review URL (which is printed to the agent). A folder made by hand under `history/` with a complete record would likewise make a skill count as in the manual. What protects you is that the pages you approved, your feedback and the history are all kept in the `miji` folder for you to check, and, in a git repository, that nothing is committed without you (`docs/adr/0003`). Without git, those files are the only record.
- `transfer` refuses a skill containing symbolic links rather than copying whatever they point at.
- An edit `apply` writes to another file never touches a personal folder, the `miji` folder, `.git`, `node_modules` or `__pycache__`, an `opencode.json`, `opencode.jsonc` or `.mcp.json` at any level, or anything in a `.claude`, `.agents` or `.opencode` folder at any depth, other than a file in another skill's folder in the manual's skills folder. Names are compared ignoring letter case, Unicode spelling, and trailing dots and spaces; it cannot change an executable bit.
- Git submodules in the skills folder are left alone. Symlinked skills and skills that are their own git repository can be adopted by giving the project its own copy, which stops following the original.
- A copied, fetched or merged skill does not follow its origin. Transfer or cultivate again to pick up later changes: a newer version from the same origin comes in as an improvement, a different skill doing the same job as a merge.
- miji's own six skills are not improved inside a project. To improve miji itself, open a pull request in the miji repository and update its tests there.
- The history grows with every unit and is never pruned. Every entry holds full copies of what it touched, so a project with many units carries all of them; that is the price of being able to restore anything.
- Data from miji's unreleased layout (an `archive/` folder or a manifest without a `FORMAT` file) is not migrated; miji stops and says to handle it by hand.
