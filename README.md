# miji 秘籍

A set of five agent skills that keep a project's skills organized.

A miji is the secret martial-arts manual a fighter keeps and adds to for life. Here the manual is your project's `.claude/skills/` folder. Instead of piling up near-duplicate skills, miji checks each new one against what you already have, merges what overlaps, and keeps a catalog you can read.

> **Status:** early. The helper scripts have been smoke-tested by hand; the skills have not yet been run end to end by an agent in a real project, and there is no automated test suite.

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

Any skill in `.claude/skills/` without the prefix is **pending**.

## How it works

Install or copy a skill into `.claude/skills/`, then run `/miji`. Each run:

1. Scans every skill in the project and reports what is in the manual, what is pending, and what changed.
2. Checks for overlap, both between pending skills and the manual and within the manual itself.
3. Proposes the work as a list of units (a merge, or an adoption) and agrees it with you.
4. Takes each unit through its path.
5. Updates the catalog and changelog.

### The path for a change

```
grill  →  spec  →  spec review  →  test  →  exact-diff review  →  apply
```

- **Grill.** One question at a time, each with a recommendation, until no question is open and you have no doubt left.
- **Spec.** Your decisions written up, and the result built in a staging folder.
- **Two reviews.** The spec opens as a page in your browser; you select text to comment, replace or delete, then approve or request changes. Once the spec is approved, a second page shows the exact text that will be written. Nothing live changes until both are approved.
- **Test.** Between the two reviews, the staged skill is tried on real requests against what it replaces. Its description is also checked against near-miss requests that belong to neighbouring skills. Both checks are required for a merge and optional for other changes. This follows `skill-creator`'s method and uses it when installed.
- **Apply.** The old version is archived, the new one goes live, references to old names are updated.

### Simple adoptions skip the reviews

A new skill needs only a yes in chat when it overlaps nothing, the only change is the rename, and a risk screen finds nothing. The risk screen sends a skill through the full path if it is expensive to use, contains prompt injection, has scripts that reach the network or touch files and credentials outside its task, grants itself broad permissions, or conflicts with your `CLAUDE.md`.

Skills fetched from the internet (`miji-cultivate`) and newly written ones (`miji-forge`) always take the full path.

## Writing standard

A skill in the manual is written to `skill-creator`'s standard (the description does the triggering, three levels of loading, explain why instead of shouting MUST, general and lean, no surprises), plus what a shared manual needs: the `miji-` name, a description that does not claim a neighbour's requests, no repeated instructions, fit with the project's `CLAUDE.md`, and test cases that travel with the skill in `evals/`.

## Three rules

Every skill in the set follows these:

1. **The person decides.** Questions continue until there is no doubt; an unsure answer is another question, not a yes.
2. **Two approvals before anything changes.** Spec, then exact diff, both on the review page.
3. **The manual stays readable.** A run is not finished until the catalog and changelog show what changed.

## Install

Requires Python 3 (standard library only). miji is installed per project, not globally: it manages one project's skills and refuses to write under `~/.claude`.

**With the install script** (tested):

```bash
git clone https://github.com/unlearnt/miji.git
./miji/install.sh /path/to/your/project
```

This copies the five skills into `/path/to/your/project/.claude/skills/`. Run it again later to update them. It refuses to install into your home folder.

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
| `archive/` | Every skill as it was before a change. Nothing is ever deleted |
| `inbox/` | Skills that are waiting and not active: transferred, fetched or drafted |
| `staging/` | Specs and results being built |
| `reviews/` | Generated review pages and the feedback given on each |
| `manifest.json` | Last recorded state, used to detect changes |
| `usage.jsonl` | Append-only log of skill uses, if logging is on |

The catalog, changelog and archive are worth committing. `reviews/`, `staging/` and probably `usage.jsonl` belong in `.gitignore`; miji suggests this but does not edit `.gitignore` itself.

## Usage logging

`miji-cleanse` and `miji-cultivate` need to know which skills actually get used. When you turn logging on (through `miji-cleanse`, with your consent), one marked line is added under the frontmatter of each project skill telling the agent to run `miji/scripts/log_use.py <skill-name>` when the skill is used. The script appends a timestamp and the name to `usage.jsonl` and prints nothing.

- Cost: one line in each skill and one short command per use.
- Counts depend on the agent following that line, so they can run low. Zero over a long window is strong evidence; small differences are noise.
- `organizer.py stamp --live <skills folder> --remove` takes the lines back out.

## Repository layout

```
install.sh                copies the skills into a project
skills/
  miji/
    SKILL.md              the hub: scan, overlap check, adoption, merge, catalog, changelog
    scripts/organizer.py  helper: scan, review, transfer, stamp, usage
    scripts/log_use.py    appends one line to the usage log
    assets/review.html    the review page template
  miji-transfer/SKILL.md
  miji-forge/SKILL.md
  miji-cultivate/SKILL.md
  miji-cleanse/SKILL.md
```

That is all of it: five instruction files, two scripts and one HTML template. A skill is only a folder with a `SKILL.md`; repositories with many more files are usually also shipping plugin manifests, test cases, reference docs or copies for several agent tools.

### Helper commands

The skills call these; you rarely need to.

| Command | What it does |
| --- | --- |
| `organizer.py scan --home H --live L [--record]` | Lists every skill with its status and flags as JSON |
| `organizer.py review --home H --id ID --title T [--doc LABEL PATH] [--diff LABEL OLD NEW] [--wait]` | Builds a review page; with `--wait`, serves it locally and prints your feedback when you submit |
| `organizer.py discover --root DIR` | Lists the skills found under a folder, such as a cloned repository |
| `organizer.py transfer --home H --source NAME_OR_PATH [--as NAME]` | Copies a skill into the inbox as `miji-<name>` |
| `organizer.py stamp --live L [--remove]` | Adds or removes the usage-logging line |
| `organizer.py usage --home H --live L [--days N]` | Summarises the usage log per skill |

`H` is `PROJECT/.claude/miji`, `L` is `PROJECT/.claude/skills`. The helper refuses to write anywhere under `~/.claude`.

## Limits

- Written for Claude Code. The precedence rule above is Claude Code's; other agent tools may differ.
- The risk screen is the agent reading a skill against a list of risks, not a mechanical scanner.
- The review page with `--wait` serves on `127.0.0.1` with a random token in the URL. On a remote or headless machine the skills fall back to showing the spec in chat.
- Git submodules in `.claude/skills/` are left alone. Symlinked skills and skills that are their own git repository can be adopted by giving the project its own copy, which stops following the upstream.
- A copied, fetched or merged skill does not follow its source. Transfer or cultivate again to pick up later changes.
