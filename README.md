# miji 秘籍

A set of five agent skills that keep a project's skills organized.

A miji is the secret martial-arts manual a fighter keeps and adds to for life. Here the manual is your project's skills folder (`.claude/skills/` unless you choose another). Instead of piling up near-duplicate skills, miji checks each new one against what you already have, merges what overlaps, and keeps a catalog you can read.

> **Status:** early. The helper scripts and `install.sh` have an automated test suite (see Tests); the skills themselves have not yet been run end to end by an agent in a real project.

## Supported tools

| Tool | How well |
| --- | --- |
| Claude Code | The scripts and installer are tested; the skills are written for it but have not yet been run end to end |
| OpenCode | Written from OpenCode's documentation; never run. The scripts are tested with an `.opencode/skills` layout |

No other tool has been checked. `skills/miji/references/platforms.md` sets out, per tool, which folders it reads, which copy wins when two folders hold a skill of the same name, and how you call a skill, and says which parts come from documentation and which are untested.

## The five skills

| Skill | Name | What it does |
| --- | --- | --- |
| `miji` | 秘籍 | Checks every skill in the project, adopts new ones as `miji-<name>`, merges overlapping ones, keeps the catalog and changelog |
| `miji-transfer` | 传授 | Copies a skill into the project as `miji-<name>`, from one of your personal skills folders, another skills folder of the project, or a git repository URL |
| `miji-forge` | 悟道 | Questions you until a new skill of your own is worked out, then drafts it (using `skill-creator` for drafting and testing when it is installed) |
| `miji-cultivate` | 修炼 | Finds well-regarded skills online that do the same job as your most-used ones, and transfers the ones you choose |
| `miji-cleanse` | 淬炼 | Finds skills that are not being used and archives the ones you agree to drop |

The four companions never change a live skill themselves. They prepare something (a copy, a draft, a download, a list) and hand it to `miji`, which is the only path into the manual.

## One manual, and why the prefix

miji only ever writes inside the current project. It reads the personal skill folders (`~/.claude/skills/`, `~/.config/opencode/skills/`, `~/.agents/skills/`) but never changes anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/`, because personal skills are shared by every project on the machine.

One project has one manual, in one skills folder chosen at install (see Install). Skills sitting in the project's other skills folders are reported, not managed, and can be brought in with `miji-transfer`.

When two folders a tool reads hold a skill of the same name, the tool loads only one, and which one depends on the tool. In Claude Code a personal skill wins over a project one, so a project copy of `tdd` is silently ignored if `~/.claude/skills/tdd` exists. In OpenCode the folder registered later wins, and a `.claude/skills` manual comes before `.agents/skills`, `~/.config/opencode/skills` and `.opencode/skills`. The scan reports every same-name copy it finds (`same_name_at`) as a fact; `platforms.md` says which copy each tool loads. So every skill that joins the manual is renamed `miji-<name>`. The prefix means two things:

- it does not clash with same-named skills in other folders;
- it has been through miji: checked against the others, brought up to the manual's standard, and approved by you.

Any skill in the manual's folder without the prefix is **pending**, and so is a `miji-` one that never went through miji's `apply` (dropped in or renamed by hand): the name alone is not the approval.

## How it works

Install or copy a skill into the manual's skills folder, then call the miji skill (`/miji` in Claude Code, `@miji` in OpenCode). Each run:

1. Scans every skill in the project and reports what is in the manual, what is pending, and what changed.
2. Checks for overlap, both between pending skills and the manual and within the manual itself.
3. Proposes the work as a list of units (an adoption, a merge, an improvement, an archive or a restore) and agrees it with you.
4. Takes each unit through its path.
5. Updates the catalog and changelog.

### The path for a change

```
grill  →  spec  →  spec review  →  test  →  exact-diff review  →  apply
```

- **Grill.** One question at a time, each with a recommendation, until no question is open and you have no doubt left.
- **Spec.** Your decisions written up, and the result built in a staging folder.
- **Two reviews.** The spec opens as a page in your browser; you select text to comment, replace or delete, then approve or request changes. Once the spec is approved, a second page shows everything that will be written or removed: the changed files, skills merged away (as deleted), and edits to the project's instructions file (`AGENTS.md` or `CLAUDE.md`) or other skills that named an old name. Nothing live changes until both are approved.
- **Test.** Between the two reviews, the staged skill is tried on real requests against what it replaces. Its description is also checked against near-miss requests that belong to neighbouring skills. Both checks are required for a merge and optional for other changes; if they cannot be run or you decline the cost, the merge does not go ahead. The default budget is small (2 test requests; 8 trigger queries run twice, over at most 2 tuning rounds; a one-run baseline for each replaced skill), and `skill-creator`'s larger defaults are used when you ask or when the merged skills are heavily used. In Claude Code with `skill-creator` installed, its trigger test is run from a scratch copy of your project in the system temp folder, so it writes nothing into your project and the old skills do not compete with their own replacement. In any other tool, or without `skill-creator`, fresh agents do the same check; a trigger test with `opencode run` is not specified, because OpenCode's documentation shows no way to see which skill loaded first.
- **Apply.** `organizer.py apply` checks that the latest review round was approved and that nothing shown on it has changed since. It then writes one entry into the history with the complete before and after of everything the unit touches, skills and other edited files alike, checks the copies, and only then swaps the new version in and writes the approved edits to other files (such as `AGENTS.md` naming an old skill).

### The history, and getting things back

Every applied unit is one entry in `history/`, named by UTC time and the unit's id. Entries are never edited or deleted, so the history only grows; it is the record of what is in the manual. There is no undo: to get something back, you choose which recorded version you want, and miji stages it as a **restore**, a new unit appended like any other. It works for a skill that was replaced, archived or merged away. Restoring a whole skill exactly as an approved unit left it needs one yes in chat. Anything else (only some parts, a changed version, a version nobody reviewed, or a skill that was still pending, which comes back as `miji-<name>`) is still a restore but takes both reviews. If you change or delete a skill of the manual by hand, the agent records it as an `observed` entry when the scan shows the change, so such changes still reach the history. See `docs/adr/0004`.

### Simple adoptions skip the reviews

A new skill needs only a yes in chat when it overlaps nothing, the only change is the rename, and a risk screen finds nothing. The risk screen sends a skill through the full path if it is expensive to use, contains prompt injection, has scripts that reach the network or touch files and credentials outside its task, grants itself broad permissions, or conflicts with your instructions file.

Skills fetched from the internet (through `miji-transfer`'s git-URL route or `miji-cultivate`) and newly written ones (`miji-forge`) always take the full path. A transferred skill carries an origin record in the inbox, so this holds even in a later session; a `miji-forge` draft is recorded as `forged`, and an inbox item with no record counts as not local. `apply` enforces the limits of a yes in chat: one local source, and staged files that differ from it only by the rename. Several clean simple adoptions can be approved with one yes. Edits to other files that name the old name need their own yes.

### Archive units

Taking skills out of use (a duplicate, one you do not want, or the unused ones `miji-cleanse` finds) rewrites no text, so it needs a spec and one review, not two.

## Writing standard

A skill in the manual is written to `skill-creator`'s standard (the description does the triggering, three levels of loading, explain why instead of shouting MUST, general and lean, no surprises), plus what a shared manual needs: the `miji-` name, a description that does not claim a neighbour's requests, no repeated instructions, fit with the project's instructions file, and test cases that travel with the skill in `evals/`.

## Three rules

Every skill in the set follows these:

1. **The person decides.** Questions continue until there is no doubt; an unsure answer is another question, not a yes.
2. **Two approvals before anything changes.** Spec, then exact diff, both on the review page. The exceptions: a simple adoption or a restore of a version an approved unit left, unchanged, needs a yes in chat (edits to other files need their own yes), and an archive unit (including a cleanse) needs one approved spec review.
3. **The manual stays readable.** A run is not finished until the catalog and changelog show what changed.

## Install

Requires Python 3 (standard library only). miji is installed per project, not globally: it manages one project's skills and refuses to write under any personal folder.

Choose the folder the manual lives in:

| Folder | Installer flag | Pick it when |
| --- | --- | --- |
| `.claude/skills` | `--tool claude` (default) | Claude Code is used at all. Claude Code and OpenCode both read it |
| `.agents/skills` | `--tool agents` | Claude Code is not used; it does not read this folder |
| `.opencode/skills` | `--tool opencode` | Claude Code is not used; it does not read this folder |

HOME, miji's own folder, is always the sibling of that skills folder: `.claude/miji`, `.agents/miji` or `.opencode/miji`.

**With the install script** (tested):

```bash
git clone https://github.com/unlearnt/miji.git
./miji/install.sh /path/to/your/project                  # .claude/skills
./miji/install.sh /path/to/your/project --tool opencode  # .opencode/skills
```

This copies the five skills into the chosen skills folder. Run it again later, with the same flag, to update them. It refuses to install into your home folder or anywhere that resolves into a personal folder (`~/.claude`, `~/.config/opencode`, `~/.agents`), including through a symlinked dot folder or `skills` folder or a letter-case variant, and stops if the dot folder or its `skills` folder exists but is not a folder.

**With the `skills` CLI**, for Claude Code (not yet tried against the published repository):

```bash
cd /path/to/your/project
npx skills add unlearnt/miji --skill '*' -a claude-code
```

Install all five. The companions find the helper script at `../miji/scripts/organizer.py`, so they must sit next to `miji`.

**By hand:** copy the five folders under `skills/` into your chosen skills folder.

Then open the project in your tool and call the miji skill: `/miji` in Claude Code, `@miji` in OpenCode.

To uninstall, delete the five `miji*` folders from the skills folder. Your catalog, changelog and history in the `miji` folder beside it are left alone; delete that folder too if you do not want them.

## What it creates in your project

Everything miji owns lives in the `miji` folder beside the skills folder (`.claude/miji/` by default):

| Path | What it is |
| --- | --- |
| `CATALOG.md` | What each skill is for and how to trigger it, written for you, plus pending, archived and not-adopted skills |
| `FORMAT` | The format number of the data in this folder (1). miji stops and says what to do if it is older or newer than the tool |
| `history/` | One entry per applied unit (or recorded hand change), `<UTC timestamp>-<unit id>-<suffix>/`: the complete before and after of everything it touched (skills and other edited files), the spec, `UNIT.json` and test notes, the unit's review pages and feedback, and `ENTRY.json`, the record of what was done on which approval. Append-only: never edited, never pruned |
| `changelog/` | A readable summary of each history entry, under the same name, with its diff |
| `inbox/` | Skills that are waiting and not active: transferred, fetched or drafted. A transferred one has a `<name>.origin.json` beside it saying where it came from |
| `staging/` | Units being built: the spec, `UNIT.json` (the kind and what it removes), the staged skill, and `edits/` for other files |
| `reviews/` | Generated review pages, the hashes of the files each showed, and the feedback given on each |
| `manifest.json` | A cache: the manual as worked out from the history, and each skill's hash at the last scan, to spot changes. Rebuilt whenever it is missing, stale or unreadable |
| `usage.jsonl` | Append-only log of skill uses, if logging is on |

`FORMAT`, the catalog, the changelog and the history are worth committing: the history is how a teammate restores a skill someone else's unit took out. `manifest.json`, `reviews/`, `staging/` and probably `usage.jsonl` belong in `.gitignore`; miji suggests this but does not edit `.gitignore` itself.

## Usage logging

`miji-cleanse` and `miji-cultivate` need to know which skills actually get used. When you turn logging on (through `miji-cleanse`, with your consent), one marked line is added under the frontmatter of each editable project skill telling the agent to run a short shell command when the skill is used. The command walks up from the current folder to find `<dotdir>/skills/miji/scripts/log_use.py` (for the layout in use, such as `.claude` or `.opencode`) and runs it with the skill's name, so it works from a subfolder and stays silent outside a project. The script appends a timestamp and the name to `usage.jsonl` and prints nothing. It finds `usage.jsonl` from its own install location (`<dotdir>/skills/miji/scripts/` → `<dotdir>/miji/`), not from the working directory, and writes nothing under a personal folder or when the project would be the home folder.

- Not stamped: miji's own five skills (never modified; reported `protected`), linked skills, and skills with no frontmatter or an unsafe name (reported `not-logged`).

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
    scripts/organizer.py  helper: scan, review, feedback, apply, history, restore, observe, migrate, discover, transfer, stamp, usage
    scripts/apply.py      the apply command, loaded by organizer.py
    scripts/history.py    the history, restore, observe and migrate commands, loaded by organizer.py
    scripts/transfer.py   the discover and transfer commands, loaded by organizer.py
    scripts/log_use.py    appends one line to the usage log
    references/           read only when needed: how to test and tune, catalog and changelog formats, platforms
    assets/review.html    the review page template
  miji-transfer/SKILL.md
  miji-forge/SKILL.md
  miji-cultivate/SKILL.md
  miji-cleanse/SKILL.md
```

That is all of it: five instruction files, three reference files, five scripts, one HTML template and the tests. A skill is only a folder with a `SKILL.md`; repositories with many more files are usually also shipping plugin manifests, more reference docs or copies for several agent tools.

### Helper commands

The skills call these; you rarely need to.

| Command | What it does |
| --- | --- |
| `organizer.py scan --home H --live L [--record]` | Lists every skill with its status and flags (`in_manual`, `link_kind`, `editable`, `origin`, `same_name_at`, `logs_usage`) as JSON, plus the skills in the project's other skills folders (`elsewhere_in_project`) and in every personal skills folder (`personal`). `--record` saves the state and keeps which skills were adopted |
| `organizer.py review --home H --id ID --title T [--round N] [--doc LABEL PATH] [--diff LABEL OLD NEW] [--added LABEL NEW] [--removed LABEL OLD] [--changes FILE] [--wait] [--timeout S] [--no-open]` | Builds a review page with a fresh nonce and records the hash of every file shown; a missing path is an error, and rebuilding a round deletes its old feedback. With `--wait`, serves it locally, prints its URL, and prints your feedback when you submit |
| `organizer.py feedback --home H --id ID --round N --decision approved\|changes-requested [--note TEXT]` | Records a decision you gave in chat, after the agent showed you the content there, for a page that was built; marked as from chat. A note goes only with changes-requested |
| `organizer.py apply --home H --live L --id ID (--review RID \| --approved-in-chat QUOTE [--edits-approved-in-chat QUOTE])` | Puts one approved unit live. Its kind and what it removes come from `staging/ID/UNIT.json`, which must be on the approved page; edits to other files come from `staging/ID/edits/`. Checks the approval (latest round, that build's nonce, no general note, unit's own review id), the hashes and the kind, records the full before and after in a new history entry and checks the copies, then swaps in the staged skill and writes the edits. A yes in chat is accepted only for an exact restore of a recorded version, or for one local skill, renamed and otherwise unchanged (same files and executable bits; text equal once the old name reads as the new one; a one-word name counts only where it is marked as a name, such as `/plan`, not in plain prose). The code is in `scripts/apply.py` |
| `organizer.py history --home H [--skill NAME \| --entry ENTRY]` | Lists history entries newest first (or those that touched one skill), or shows one entry's record and files. Read-only |
| `organizer.py restore --home H --live L --entry ENTRY --skill NAME [--side before\|after] [--id ID]` | Stages a restore unit from a version of a skill recorded in an entry (an unprefixed version as `miji-<name>`, marked as needing review) |
| `organizer.py observe --home H --live L --skill NAME` | Records a hand change to, or the disappearance of, a skill in the manual as an `observed` entry (no approval; miji changes nothing) |
| `organizer.py migrate --home H` | Brings the data in `H` up to this miji's format, keeping the old data in the history first. There are no steps yet: format 1 is the first |
| `organizer.py discover --root DIR` | Lists the skills found under a folder, such as a cloned repository, with any symlinks inside each |
| `organizer.py transfer --home H --source PATH_OR_NAME [--as NAME] [--origin TEXT]` | Copies a skill into the inbox as `miji-<name>` with an origin record. A name is looked up in every personal skills folder and the project's other skills folders, and refused if it is in more than one. Refuses a source containing symlinks, or one outside those folders that is a symlink or is reached through one inside its git repository; `--origin` is required unless the source is in one of those folders |
| `organizer.py stamp --live L [--remove]` | Adds or removes the usage-logging line, pointing at this layout's logger; stamping and removing give back the same bytes. Needs miji in `L/miji`; lists what it skipped and why |
| `organizer.py usage --home H --live L [--days N]` | Summarises the usage log per skill |

`L` is the manual's skills folder, `PROJECT/<dotdir>/skills`, and `H` its sibling `PROJECT/<dotdir>/miji`; given together they must be siblings, and `<dotdir>` must be `.claude`, `.agents` or `.opencode`. An installed copy works only on the skills folder it sits in. Every command that takes `--home` or `--live` refuses to run when either is under a personal folder (`~/.claude`, `~/.config/opencode`, `~/.agents`, and `$XDG_CONFIG_HOME/opencode` when that variable is set), compared by file identity so links and letter-case variants on a case-insensitive disk are caught too, or when the project would be the home folder.

## Tests

```bash
python3 -m unittest discover -s tests
```

Standard library only. Each test builds a throwaway project in a temporary folder and runs the scripts with `HOME` pointed at a fake folder, so nothing touches your real personal folders. The main behaviours run under both the `.claude/skills` and `.opencode/skills` layouts.


## Limits

- Written for Claude Code and OpenCode. The OpenCode side comes from its documentation and has never been run; no other tool has been checked.
- Which copy of a same-named skill loads is the tool's decision. The scan reports the copies it finds; it does not look at skills nested deeper inside a folder, or at skill folders in subfolders of the project, both of which OpenCode also loads.
- The `skill-creator` trigger test only works in Claude Code with a `.claude/skills` manual. Elsewhere, testing uses fresh agents.
- The risk screen is the agent reading a skill against a list of risks, not a mechanical scanner.
- The review page with `--wait` serves on `127.0.0.1` with a random token in the URL, which stops other web pages from posting to it. The command prints the URL and the agent relays it to you. On a remote or headless machine where you cannot reach that address, the agent shows the content in chat and records your answer with `feedback`.
- An approval with an overall note counts as a request for another round; the page says so, and `apply` refuses it.
- The approval that `apply` checks is a file check, not a security boundary. It stops an agent from applying a stale or different version from the one you approved (each page build has its own nonce, and a used approval moves into the history), but an agent set on bypassing it could write the feedback file itself, record it with `feedback`, or post to the review URL (which is printed to the agent). A folder made by hand under `history/` with a complete record would likewise make a skill count as in the manual. What protects you is that the pages you approved, your feedback and the history are all kept in the `miji` folder for you to check, and that nothing is committed without you (`docs/adr/0003`).
- `transfer` refuses a skill containing symbolic links rather than copying whatever they point at.
- An edit `apply` writes to another file never touches a personal folder, the `miji` folder, `.git`, `node_modules` or `__pycache__`, an `opencode.json`, `opencode.jsonc` or `.mcp.json` at any level, or anything in a `.claude`, `.agents` or `.opencode` folder at any depth, other than a file in another skill's folder in the manual's skills folder. Names are compared ignoring letter case, Unicode spelling, and trailing dots and spaces; it cannot change an executable bit.
- Git submodules in the skills folder are left alone. Symlinked skills and skills that are their own git repository can be adopted by giving the project its own copy, which stops following the upstream.
- A copied, fetched or merged skill does not follow its source. Transfer or cultivate again to pick up later changes.
- The history grows with every unit and is never pruned. Every entry holds full copies of what it touched, so a project with many units carries all of them; that is the price of being able to restore anything.
- Data from miji's unreleased layout (an `archive/` folder or a manifest without a `FORMAT` file) is not migrated; miji stops and says to handle it by hand.
