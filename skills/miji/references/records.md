# The history, the catalog and the changelog

What `apply` records, and what to write after a unit is applied. HOME, LIVE and PROJECT mean what they mean in `../SKILL.md`.

## The history

`HOME/history/` is the record of what is in the manual. Each entry is written once and never edited or deleted, and the history is never pruned. It is worth committing, because a teammate can then restore what someone else's unit took out.

An entry is named `<UTC timestamp>-<slug>-<suffix>`, such as `20261127T142530Z-merge-b-into-a-3f9a1c2e`. The suffix is worked out from the entry's own content, including the entry before it, so two people on separate branches never choose the same name and there is no counter. Each `ENTRY.json` names the entry before it (`previous`), and the history is replayed along that chain; entries that follow the same one (two branches) go in order of their start time.

```
history/20261127T142530Z-merge-b-into-a-3f9a1c2e/
  ENTRY.json        the record: kind, state (started, then complete), previous, steps done, the approval,
                    skills added and removed with their digests, each edited file's hash before and after
  before/skills/    every live skill the unit removed or replaced, as it was
  before/inbox/     the inbox item it used up, with its origin record
  before/files/     the old version of every other file it edited, at its project path (absent if new)
  after/skills/     the skill it put live
  after/files/      the new version of every other file it edited
  unit/             what was staged besides the skill: SPEC.md, TESTS.md, UNIT.json, changes.json, edits/
  reviews/          the unit's review pages and feedback: the spec review and the one it was applied on
```

Most entries are units: `adoption`, `merge`, `improvement`, `archive`, `restore`. Two kinds are not units and carry no approval:

- `observed`: a change made by hand to a skill in the manual, or its disappearance, recorded by `organizer.py observe`. `before/` holds the last recorded version and `after/` what was found. From then on it is the skill's recorded version, but since nobody reviewed it, a restore to it needs both reviews.
- `migration`: written by `organizer.py migrate`, holding the data as it was before the format changed (not the usage log, reviews, staging or the manifest, which are personal or rebuilt).

What is in the manual is worked out by replaying the complete entries in order; an entry left `started` does not count. Digests ignore exactly one line of SKILL.md: a line in the exact form `stamp` writes, for any skill name, when it sits directly after the frontmatter, so stamping (or correcting a stale name after a rename) never shows as a change; any other marked line is content. An edit a unit makes to a skill counts as a reviewed version only when the version it edited was itself reviewed. `HOME/manifest.json` caches the result and is rebuilt whenever it is missing, stale or unreadable, so it is not worth committing. An entry whose `ENTRY.json` cannot be read or has the wrong shape is ignored and reported by the scan (`history_problems`), and so is an entry the `previous` chain never reaches (as in a cycle), which still replays by start time.

To see what the history holds, `organizer.py history --home HOME` lists entries newest first (`--skill NAME` for those that touched one skill), and `--entry NAME` shows one entry's record and files.

## The catalog

`HOME/CATALOG.md` is for a person skimming to answer "what do I have and what is it for?". The agent already gets every skill's description at startup, so the catalog adds nothing for it; write for the human, in plain language, not by pasting descriptions.

```markdown
# Skills catalog
Updated YYYY-MM-DD · N skills in the manual · pending: P · archived: K

How to change this manual: install or copy a skill into `<LIVE, e.g. .claude/skills/>` and call the miji skill (`/miji` in Claude Code, `@miji` in OpenCode); ask to "transfer a skill from my personal skills" (miji-transfer); ask to "create a new skill" (miji-forge); ask to "cleanse unused skills" (miji-cleanse); or ask to "cultivate my most-used skills" (miji-cultivate). Every change is listed in `changelog/README.md`.

## <Group, e.g. Writing>
### miji-skill-name
- **For:** one sentence on what it does for you
- **Use it by saying:** two or three example requests that trigger it
- **Includes:** scripts or reference files worth knowing about, or "instructions only"
- **Origin:** adopted from <old name>, installed from <source> / transferred from your personal `<name>` / merged from A + B / improved with <URL> / written with you through miji-forge (see changelog <entry name>)
- **Last changed:** YYYY-MM-DD

## Overlaps to watch
Pairs that are close but deliberately kept separate, with the reason.

## Pending
Skills in the project that have not been through miji yet, live or in the inbox, and whether each is active. Include a warning for any with a same-name entry that the person's tool loads instead (see `platforms.md`).

## Not adopted
Linked skills the person chose to keep following upstream, and git submodules, with the reason.

## Archived
Each skill taken out of use: when, why (merged away, cleansed as unused, replaced), and the history entry to restore it from.

## Not managed here
Personal skills (from each personal folder the scan lists), skills in the project's other skill folders (`elsewhere_in_project`), plugin skills and account skills, listed by name only.
```

Choose groups from what the skills actually do, and keep them stable between runs so the doc does not reshuffle every time. Update only the entries that changed.

## Changelog

The changelog is the readable summary of the history: one file per entry, `HOME/changelog/<entry name>.md`, the same name `apply` printed for the entry, so the two always match and two branches never collide. Save the diff beside it as `<entry name>.diff` (use `diff -ru` or `git diff --no-index` between the entry's `before/` and `after/`). The spec and test notes are in the entry's `unit/`; link to them rather than copying them.

```markdown
# <entry name> · <type>: <one-line summary>
Type: adopted | merged | improved | replaced | sharpened | archived | restored | observed
Skills: <names affected, old and new>
## What changed
## Why (decisions the person made)
## Review
Spec approved in round N, diff approved in round N. (Or: simple adoption, approved in chat; archive, spec approved in round N; restore of a version an approved unit left, approved in chat.) Record: history/<entry name>/ENTRY.json.
## Testing
What was run and against what, the description before and after tuning with its scores, and the outcome. Or, for anything but a merge: not tested or not tuned, the person's choice.
## Restoring
The earlier version is in history/<entry name>/before/. To get it back, stage a restore unit from this entry (see below).
```

Also keep `HOME/changelog/README.md` as an index: one line per entry, newest first. An `observed` entry gets a changelog file like any other, of type `observed`. If PROJECT is a git repository, leave the changes uncommitted for the person to review and commit themselves, unless they ask you to commit.

## Restore

Nothing is undone. To get something back, find the entries that touched it (`history --skill NAME`), show the person the recorded version beside the current one, and ask which parts they want. `organizer.py restore --home HOME --live LIVE --entry <entry name> --skill <name> --side before|after` stages that version as a unit of kind `restore`; that kind covers every restore, and `improvement` is only for a skill in the manual now.

- A version an approved unit put in the manual, unchanged: one yes in chat.
- Anything else (changed, partial, a version only an `observed` entry recorded, or one never in the manual): kind `restore`, both reviews.
- A version from before the skill joined the manual (unprefixed): `restore` stages it as `miji-<name>`, frontmatter name set, and it needs both reviews; it then joins the manual as an adoption would. `restore` refuses when `miji-<name>` is one of miji's own skills, and warns when it would replace a live skill of that name.

Either way the result is a new entry, and the changelog gets a `restored` file for it.
