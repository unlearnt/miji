# The history, the catalog and the changelog

What `apply` records, and what to write after a unit is applied. MIJIDIR, LIVE, PROJECT and PY mean what they mean in `../SKILL.md`.

## The history

`MIJIDIR/history/` is the record of what is in the manual. Each entry is written once and never edited or deleted, and the history is never pruned. In a shared repository it has to be committed for the manual to mean the same thing to everyone, and so a teammate can restore what someone else's unit took out.

An entry is named `<UTC timestamp>-<slug>-<suffix>`, such as `20261127T142530Z-merge-b-into-a-3f9a1c2e`. The suffix is worked out from the entry's own content, including the entry before it, so two people on separate branches do not choose the same name and there is no counter. Each `ENTRY.json` names the entry before it (`previous`), and the history is replayed along that chain; entries that follow the same one (two branches) go in order of their start time.

```
history/20261127T142530Z-merge-b-into-a-3f9a1c2e/
  ENTRY.json        the record: kind, state (started, then complete), previous, steps done, the approval,
                    skills added and removed with their digests, each edited file's hash before and after
  before/skills/    every live skill the unit removed or replaced, as it was
  before/inbox/     the inbox item it used up, with its origin record
  before/files/     the old version of every other file it edited, at its project path (absent if new)
  after/skills/     the skill it put live
  after/files/      the new version of every other file it edited
  unit/             what was staged besides the skill: SPEC.md, UNIT.json, OVERLAP.json, RESULTS.json, RESULTS.md, changes.json (the edits are kept once, in before/files and after/files)
  reviews/<id>-spec/ the unit's review folders (r<N>.html, r<N>.json, r<N>.feedback.txt per round):
  reviews/<id>-diff/ the spec review and the one it was applied on
  batch/            in each entry of a family adopted together: a copy of its BATCH.json and OVERLAP.json; the
                    family's page and feedback are copied under reviews/<batch>-diff/ there, and the entry names the batch
```

Most entries are units: `adoption`, `merge`, `improvement`, `archive`, `restore`. Two kinds are not units and carry no approval:

- `observed`: a change made by hand to a skill in the manual, or its disappearance, recorded by `observe`. `before/` holds the last recorded version and `after/` what was found. From then on it is the skill's recorded version, but since nobody reviewed it, a restore to it needs both reviews.
- `migration`: written by `migrate`, holding the data as it was before the format changed (not the usage log, reviews, staging or the manifest, which are personal or rebuilt).

What is in the manual is worked out by replaying the complete entries in order; an entry left `started` does not count. Stamping the usage-logging line never shows as a change. `MIJIDIR/local/manifest.json` caches the result and is rebuilt whenever it is missing, stale or unreadable; like everything in `local/`, it is never committed. An entry may list the observation ids its unit addressed (`addresses`); they are known only on the machine that recorded them, and replaying ignores them. An entry whose `ENTRY.json` cannot be read or has the wrong shape is ignored and reported by the scan (`history_problems`), and so is an entry the `previous` chain never reaches (as in a cycle), which still replays by start time.

To see what the history holds, `PY TOOL history --home MIJIDIR` lists entries newest first (`--skill NAME` for those that touched one skill), and `--entry NAME` shows one entry's record and files.

## The catalog

`MIJIDIR/CATALOG.md` is for a person skimming to answer "what do I have and what is it for?". The agent already gets every skill's description at startup, so the catalog adds nothing for it; write for the human, in plain language, not by pasting descriptions.

A simple adoption gets one line in the changelog index (`changelog/README.md`) and a catalog entry with the skill's name, one sentence on what it is for, two requests that bring it in, and where it came from. Update only the catalog entries that changed, and keep its groups stable.

Its facts come from the tool, never from memory: run `PY TOOL catalog-data --home MIJIDIR --live LIVE`, which prints for each skill in the manual what it was adopted or merged from, its recorded origin, its history entry, when it last changed, which other skills it names, and any name it uses as a name (marked as one, as a rename reads it) that no longer exists, listed as possibly stale. Take **Origin**, **Last changed** and the cross-references from it, check each possibly stale name, and fix those that are (in the skill through a unit, or in the catalog). Write only the **For** and **Use it by saying** lines yourself.

```markdown
# Skills catalog
Updated YYYY-MM-DD · N skills in your manual · pending: P · archived: K   (numbers from the scan's `counts`; miji's own tools are not counted)

How to change this manual: install or copy a skill into `<LIVE, e.g. .claude/skills/>` and call the miji skill the way your tool calls skills (`/miji` in Claude Code, `@miji` in OpenCode); ask to "transfer a skill from my personal skills" (miji-transfer); ask to "create a new skill" (miji-forge); ask to "cleanse unused skills" (miji-cleanse); or ask to "cultivate my most-used skills" (miji-cultivate). Every change is listed in `changelog/README.md`.

## <Group, e.g. Writing>
### fa-skill-name
- **For:** one sentence on what it does for you
- **Use it by saying:** two or three example requests that trigger it
- **Includes:** scripts or reference files worth knowing about, or "instructions only"
- **Origin:** adopted from <old name>, installed from <where> / transferred from your personal `<name>` / taken from <address> at <commit>, first line of the license file: <license_line, or "no license file"> / merged from A + B / improved with <URL> / written with you through miji-forge (see changelog <entry name>)
- **Last changed:** YYYY-MM-DD
- **Note:** only for a skill adopted with a risk the person accepted: the risk, as named in the question

## Flow
The stages in order, from catalog-data's `flow` (never by hand): for each stage its name, the line on what happens there, and the skill that does it; a stage kept with two skills, with the person's reason; a stage with none, marked as a gap. Then the skills on `support`. Leave the section out while the project has no flow.

| Stage | What happens | Skill |
| --- | --- | --- |
| Plan | Agree what to build | fa-plan |
| Build | Write the code test-first | fa-tdd |
| Review | — (gap) | |

Support: fa-git-guard

## Overlaps to watch
Pairs that are close but deliberately kept separate, with the reason.

## Pending
Skills in the project that have not been through miji, live or in the inbox, whether each is active, and the suggestions noted for any of them. Each carries the note `checked <date>: likely simple | overlaps <name>` once a run has proposed it; one without a note has not been checked yet. Pending is a normal state; list them, do not chase them. Include a warning for any with a same-name entry that the person's tool loads instead (see `platforms.md`).

## Not adopted
Linked skills the person chose to keep following their original, and git submodules, with the reason. Also a regenerated set left pending on purpose, with the reason.

## Archived
Each skill taken out of use: when, why (merged away, cleansed as unused, replaced), and the history entry to restore it from.

## Not managed here
Skills in the project's other skills folders (`elsewhere_in_project`), listed by name only.

## Requires
<each outside program in catalog-data's top-level `requires` (detected, check each)>: needed by <its `skills`>; installed here: <its `installed`, yes / no>
## miji's own tools
`miji`, `miji-transfer`, `miji-transform`, `miji-forge`, `miji-cultivate`, `miji-cleanse`: the skills that keep this catalog. Not part of your manual.
```

Choose groups from what the skills actually do, and keep them stable between runs so the doc does not reshuffle every time. Update only the entries that changed.

## Changelog

The changelog is the readable summary of the history: one file per entry, `MIJIDIR/changelog/<entry name>.md`, the same name `apply` printed for the entry, so the two always match and two branches do not collide. The diff is derivable from the entry (its `before/` and `after/`), so save no `.diff` beside it; show the person a diff when they ask, on a review page (`review --diff` for each file of the two sides). Records keep paths relative to the project (`~/...` for the home folder), never a person's absolute paths. The spec and test notes are in the entry's `unit/`; link to them rather than copying them.

```markdown
# <entry name> · <type>: <one-line summary>
Type: adoption | merge | improvement | archive | restore | observed | migration
Skills: <names affected, old and new>
## What changed
## Why (decisions the person made)
## Review
Spec approved in round N, diff approved in round N. (Or: simple adoption, approved in chat; archive, list approved in round N; restore of a version an approved unit left, approved in chat; observed, no approval.) Record: history/<entry name>/ENTRY.json.
## Testing
The results table from RESULTS.md (cases, before, after, status), the models named in it, and any loss the person accepted, with their reason; the description before and after with its scores. If tests could not run, the person's no_tests_reason. For other units: not tested, the person's choice.
## Restoring
The earlier version is in history/<entry name>/before/. To get it back, stage a restore unit from this entry (see below).
```

Also keep `MIJIDIR/changelog/README.md` as an index: one line per entry, newest first. A simple adoption gets only its line in the index (`<entry name> · adoption: <old name> → fa-<name>, approved in chat`), no separate file and no diff; its entry in the history holds the full record. An `observed` entry gets a changelog file like any other. Leave the changes uncommitted for the person unless they ask you to commit.

## Restore

How to stage and apply a restore is in `restore.md`. Each restore is a new entry, and the changelog gets a file of type `restore` for it.
