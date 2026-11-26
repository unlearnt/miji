# miji 秘籍

A set of five agent skills that keep a project's skills organized.

A miji is the secret martial-arts manual a fighter keeps and adds to for life. Here the manual is your project's `.claude/skills/` folder. Instead of piling up near-duplicate skills, miji checks each new one against what you already have, merges what overlaps, and keeps a catalog you can read.

> **Status:** early. The helper scripts and `install.sh` have an automated test suite (see Tests); the skills themselves have not yet been run end to end by an agent in a real project.

## The five skills

| Skill | Name | What it does |
| --- | --- | --- |
| `miji` | 秘籍 | Checks every skill in the project, adopts new ones as `miji-<name>`, merges overlapping ones, keeps the catalog and changelog |
| `miji-transfer` | 传授 | Copies a skill into the project as `miji-<name>`, from your personal `~/.claude/skills/` or from a git repository URL |
| `miji-forge` | 悟道 | Questions you until a new skill of your own is worked out, then drafts it (using `skill-creator` for drafting and testing when it is installed) |
| `miji-cultivate` | 修炼 | Finds well-regarded skills online that do the same job as your most-used ones, and brings in the ones you choose |
| `miji-cleanse` | 淬炼 | Finds skills that are not being used and archives the ones you agree to drop |

The four companions never change a live skill themselves. They prepare something (a copy, a draft, a download, a list) and hand it to `miji`, which is the only path into the manual.

## Why project skills, and why the prefix

miji only ever writes inside the current project. It reads `~/.claude/` but never changes it, because personal skills are shared by every project on the machine.

In Claude Code a project skill does **not** override a personal skill of the same name: enterprise wins over personal, and personal wins over project. A project copy of `tdd` is silently ignored if `~/.claude/skills/tdd` exists. So every skill that joins the manual is renamed `miji-<name>`. The prefix means two things:

- it cannot be shadowed by a personal skill of the same name;
- it has been through miji: checked against the others, brought up to the manual's standard, and approved by you.

Any skill in `.claude/skills/` without the prefix is **pending**, and so is a `miji-` one that never went through miji's `apply` (dropped in or renamed by hand): the name alone is not the approval.

## How it works

Install or copy a skill into `.claude/skills/`, then run `/miji`. Each run:

1. Scans every skill in the project and reports what is in the manual, what is pending, and what changed.
2. Checks for overlap, both between pending skills and the manual and within the manual itself.
3. Proposes the work as a list of units (a merge, an adoption, or an archive) and agrees it with you.
4. Takes each unit through its path.
5. Updates the catalog and changelog.

### The path for a change

```
grill  →  spec  →  spec review  →  test  →  exact-diff review  →  apply
```

- **Grill.** One question at a time, each with a recommendation, until no question is open and you have no doubt left.
- **Spec.** Your decisions written up, and the result built in a staging folder.
- **Two reviews.** The spec opens as a page in your browser; you select text to comment, replace or delete, then approve or request changes. Once the spec is approved, a second page shows everything that will be written or removed: the changed files, skills merged away (as deleted), and edits to `CLAUDE.md` or other skills that named an old name. Nothing live changes until both are approved.
- **Test.** Between the two reviews, the staged skill is tried on real requests against what it replaces. Its description is also checked against near-miss requests that belong to neighbouring skills. Both checks are required for a merge and optional for other changes. This follows `skill-creator`'s method and uses it when installed.
- **Apply.** `organizer.py apply` checks that the latest review round was approved and that nothing shown on it has changed since, copies the old version(s) to the archive and checks the copy, then swaps the new one in. The spec and test notes are kept in the archive beside the old version. References to old names are then updated as approved.

### Simple adoptions skip the reviews

A new skill needs only a yes in chat when it overlaps nothing, the only change is the rename, and a risk screen finds nothing. The risk screen sends a skill through the full path if it is expensive to use, contains prompt injection, has scripts that reach the network or touch files and credentials outside its task, grants itself broad permissions, or conflicts with your `CLAUDE.md`.

Skills fetched from the internet (through `miji-transfer`'s git-URL route or `miji-cultivate`) and newly written ones (`miji-forge`) always take the full path. A transferred skill carries an origin record in the inbox, so this holds even in a later session; a `miji-forge` draft is recorded as `forged`, and an inbox item with no record counts as not local. `apply` enforces the limits of a yes in chat: one local source, and staged files that differ from it only by the rename. Several clean simple adoptions can be approved with one yes. Edits to other files that name the old name need their own yes.

### Archive units

Taking skills out of use (a duplicate, one you do not want, or the unused ones `miji-cleanse` finds) rewrites no text, so it needs a spec and one review, not two.

## Writing standard

A skill in the manual is written to `skill-creator`'s standard (the description does the triggering, three levels of loading, explain why instead of shouting MUST, general and lean, no surprises), plus what a shared manual needs: the `miji-` name, a description that does not claim a neighbour's requests, no repeated instructions, fit with the project's `CLAUDE.md`, and test cases that travel with the skill in `evals/`.

## Three rules

Every skill in the set follows these:

1. **The person decides.** Questions continue until there is no doubt; an unsure answer is another question, not a yes.
2. **Two approvals before anything changes.** Spec, then exact diff, both on the review page. Exactly two exceptions: a simple adoption needs a yes in chat, and an archive unit (including a cleanse) needs one approved spec review.
3. **The manual stays readable.** A run is not finished until the catalog and changelog show what changed.

## Install

Requires Python 3 (standard library only). miji is installed per project, not globally: it manages one project's skills and refuses to write under `~/.claude`.

**With the install script** (tested):

```bash
git clone https://github.com/unlearnt/miji.git
./miji/install.sh /path/to/your/project
```

This copies the five skills into `/path/to/your/project/.claude/skills/`. Run it again later to update them. It refuses to install into your home folder or anywhere that resolves into `~/.claude`, including through a symlinked `.claude` or `skills` folder.

**With the `skills` CLI** (not yet tried against the published repository):

```bash
cd /path/to/your/project
npx skills add unlearnt/miji --skill '*' -a claude-code
```

Install all five. The companions find the helper script at `../miji/scripts/organizer.py`, so they must sit next to `miji`.

**By hand:** copy the five folders under `skills/` into your project's `.claude/skills/`.

Then open the project in Claude Code and run:

```
/miji
```

To uninstall, delete the five `miji*` folders from `.claude/skills/`. Your catalog, changelog and archive in `.claude/miji/` are left alone; delete that folder too if you do not want them.

## What it creates in your project

Everything miji owns lives in `.claude/miji/`:

| Path | What it is |
| --- | --- |
| `CATALOG.md` | What each skill is for and how to trigger it, written for you, plus pending, archived and not-adopted skills |
| `changelog/` | One entry per change, with its diff and how to roll it back |
| `archive/` | One folder per applied change: every skill as it was before, the spec, `UNIT.json` and test notes, the review it was approved on, and `APPLIED.json`, the record of what was done on which approval. Nothing is ever deleted |
| `inbox/` | Skills that are waiting and not active: transferred, fetched or drafted. A transferred one has a `<name>.origin.json` beside it saying where it came from |
| `staging/` | Specs and results being built |
| `reviews/` | Generated review pages, the hashes of the files each showed, and the feedback given on each |
| `manifest.json` | Last recorded state, used to detect changes, and which skills `apply` adopted |
| `usage.jsonl` | Append-only log of skill uses, if logging is on |

The catalog, changelog and archive are worth committing. `reviews/`, `staging/` and probably `usage.jsonl` belong in `.gitignore`; miji suggests this but does not edit `.gitignore` itself.

## Usage logging

`miji-cleanse` and `miji-cultivate` need to know which skills actually get used. When you turn logging on (through `miji-cleanse`, with your consent), one marked line is added under the frontmatter of each editable project skill telling the agent to run a short shell command when the skill is used. The command walks up from the current folder to find `.claude/skills/miji/scripts/log_use.py` and runs it with the skill's name, so it works from a subfolder and stays silent outside a project. The script appends a timestamp and the name to `usage.jsonl` and prints nothing. It finds `usage.jsonl` from its own install location (`.claude/skills/miji/scripts/` → `.claude/miji/`), not from the working directory.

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
    scripts/organizer.py  helper: scan, review, apply, discover, transfer, stamp, usage
    scripts/apply.py      the apply command, loaded by organizer.py
    scripts/log_use.py    appends one line to the usage log
    assets/review.html    the review page template
  miji-transfer/SKILL.md
  miji-forge/SKILL.md
  miji-cultivate/SKILL.md
  miji-cleanse/SKILL.md
```

That is all of it: five instruction files, three scripts, one HTML template and the tests. A skill is only a folder with a `SKILL.md`; repositories with many more files are usually also shipping plugin manifests, test cases, reference docs or copies for several agent tools.

### Helper commands

The skills call these; you rarely need to.

| Command | What it does |
| --- | --- |
| `organizer.py scan --home H --live L [--record]` | Lists every skill with its status and flags (`in_manual`, `link_kind`, `editable`, `origin`, `shadowed_by_personal`, `logs_usage`) as JSON. `--record` saves the state and keeps which skills were adopted |
| `organizer.py review --home H --id ID --title T [--round N] [--doc LABEL PATH] [--diff LABEL OLD NEW] [--added LABEL NEW] [--removed LABEL OLD] [--changes FILE] [--wait] [--timeout S] [--no-open]` | Builds a review page with a fresh nonce and records the hash of every file shown; a missing path is an error, and rebuilding a round deletes its old feedback. With `--wait`, serves it locally, prints its URL, and prints your feedback when you submit |
| `organizer.py apply --home H --live L --id ID (--review RID \| --approved-in-chat QUOTE)` | Puts one approved unit live. What it removes comes from `staging/ID/UNIT.json`, which must be on the approved page. Checks the approval (latest round, that build's nonce, unit's own review id) and hashes, archives and checks the old version(s), swaps in the staged skill, moves the spec and the used review into the archive. A yes in chat is accepted only for one local skill, renamed and otherwise unchanged. The code is in `scripts/apply.py` |
| `organizer.py discover --root DIR` | Lists the skills found under a folder, such as a cloned repository, with any symlinks inside each |
| `organizer.py transfer --home H --source PATH_OR_NAME [--as NAME] [--origin TEXT]` | Copies a skill into the inbox as `miji-<name>` with an origin record. Refuses a source containing symlinks, or one outside `~/.claude/skills` that is itself a symlink; `--origin` is required unless the source is in `~/.claude/skills` |
| `organizer.py stamp --live L [--remove]` | Adds or removes the usage-logging line; stamping and removing give back the same bytes. Needs miji in `L/miji`; lists what it skipped and why |
| `organizer.py usage --home H --live L [--days N]` | Summarises the usage log per skill |

`H` is `PROJECT/.claude/miji`, `L` is `PROJECT/.claude/skills`. Every command that takes `--home` or `--live` refuses to run when either is under `~/.claude`, compared by file identity, so links and letter-case variants on a case-insensitive disk are caught too.

## Tests

```bash
python3 -m unittest discover -s tests
```

Standard library only. Each test builds a throwaway project in a temporary folder and runs the scripts with `HOME` pointed at a fake folder, so nothing touches your real `~/.claude`.


## Limits

- Written for Claude Code. The precedence rule above is Claude Code's; other agent tools may differ.
- The risk screen is the agent reading a skill against a list of risks, not a mechanical scanner.
- The review page with `--wait` serves on `127.0.0.1` with a random token in the URL, which stops other web pages from posting to it. The command prints the URL and the agent relays it to you. On a remote or headless machine where you cannot reach that address, the skills fall back to showing the spec in chat.
- The approval that `apply` checks is a file check, not a security boundary. It stops an agent from applying a stale or different version from the one you approved (each page build has its own nonce, and a used approval moves to the archive), but an agent set on bypassing it could write the feedback file itself, or post to the review URL (which is printed to the agent). What protects you is that the pages you approved, your feedback and `APPLIED.json` are all kept in `.claude/miji/` for you to check.
- `transfer` refuses a skill containing symbolic links rather than copying whatever they point at.
- Git submodules in `.claude/skills/` are left alone. Symlinked skills and skills that are their own git repository can be adopted by giving the project its own copy, which stops following the upstream.
- A copied, fetched or merged skill does not follow its source. Transfer or cultivate again to pick up later changes.
