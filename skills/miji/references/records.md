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
  unit/             what was staged besides the skill: SPEC.md, UNIT.json, OVERLAP.json, changes.json and anything else beside them (the edits are kept once, in before/files and after/files)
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

`MIJIDIR/CATALOG.md` answers, for a person skimming, "what do I have and what is it for?". `apply` writes it whole after every unit and batch (one that stops part way too), and `observe` after recording a hand change, from the history, the live files, the flow and `MIJIDIR/catalog-notes.json` (committed); `PY TOOL catalog --home MIJIDIR --live LIVE` writes it again. You never edit the page: a hand edit is overwritten by the next render. A skill whose folder was removed by hand and not yet recorded shows a "Missing" line in its entry, in place of what it includes, and is left out of the header's count.

You supply only the words a script cannot know, with `catalog-note`, which renders the page again. Write for the person, in plain language, not by pasting descriptions. Act on what `apply` and `observe` print under `catalog` (and `catalog` or `catalog-note` print):

- `needs_lines` (a new skill) and `reread` (changed since its note): read the skill, then `PY TOOL catalog-note --home MIJIDIR --live LIVE --skill <name> --for "<one sentence on what it does for you>" --say "<two or three requests that bring it in>" --group "<group>"`. Choose groups from what the skills do and keep them stable; `--groups <group> …` sets their order.
- `not_checked`: pending skills not checked since they last changed. Once a run has proposed one, note what you found: `--pending <name> --checked "likely simple"` (or `"overlaps <name>"`, plus any suggestion).
- `possibly_stale`: names a skill uses that no longer exist. Check each, and fix one that is through a unit.
- `error`: the page was not written; fix what it names and run `catalog`.

When they arise: `--overlap <skill> <skill> --reason "<why they stay apart>"`; `--archived <name> --reason "<why>"` when "archived" or "merged into" is not the whole reason; `--not-adopted <name> --reason "<why>"` for a pending skill kept out on purpose (a linked skill following its original, a git submodule, a regenerated set left pending).

## Changelog

The changelog is the readable summary of the history: one file per entry, `MIJIDIR/changelog/<entry name>.md`, the same name `apply` printed for the entry, so the two always match and two branches do not collide. The diff is derivable from the entry (its `before/` and `after/`), so save no `.diff` beside it; show the person a diff when they ask, on a review page (`review --diff` for each file of the two sides). Records keep paths relative to the project (`~/...` for the home folder), never a person's absolute paths. The spec is in the entry's `unit/`; link to it rather than copying it.

```markdown
# <entry name> · <type>: <one-line summary>
Type: adoption | merge | improvement | archive | restore | observed | migration
Skills: <names affected, old and new>
## What changed
## Why (decisions the person made)
## Review
Spec approved in round N, diff approved in round N. (Or: simple adoption, approved in chat; archive, list approved in round N; restore of a version an approved unit left, approved in chat; observed, no approval.) Record: history/<entry name>/ENTRY.json.
## Restoring
The earlier version is in history/<entry name>/before/. To get it back, stage a restore unit from this entry (see below).
```

Also keep `MIJIDIR/changelog/README.md` as an index: one line per entry, newest first. A simple adoption gets only its line in the index (`<entry name> · adoption: <old name> → fa-<name>, approved in chat`), no separate file and no diff; its entry in the history holds the full record. An `observed` entry gets a changelog file like any other. Leave the changes uncommitted for the person unless they ask you to commit.

## Restore

How to stage and apply a restore is in `restore.md`. Each restore is a new entry, and the changelog gets a file of type `restore` for it.
