# The catalog and the changelog: formats

What to write after a change is applied. HOME, LIVE and PROJECT mean what they mean in `../SKILL.md`.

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
- **Origin:** adopted from <old name>, installed from <source> / transferred from your personal `<name>` / merged from A + B / improved with <URL> / written with you through miji-forge (see changelog NNNN)
- **Last changed:** YYYY-MM-DD

## Overlaps to watch
Pairs that are close but deliberately kept separate, with the reason.

## Pending
Skills in the project that have not been through miji yet, live or in the inbox, and whether each is active. Include a warning for any with a same-name entry that the person's tool loads instead (see `platforms.md`).

## Not adopted
Linked skills the person chose to keep following upstream, and git submodules, with the reason.

## Archived
Each skill taken out of use: when, why (merged away, cleansed as unused, replaced), and the archive folder to restore it from.

## Not managed here
Personal skills (from each personal folder the scan lists), skills in the project's other skill folders (`elsewhere_in_project`), plugin skills and account skills, listed by name only.
```

Choose groups from what the skills actually do, and keep them stable between runs so the doc does not reshuffle every time. Update only the entries that changed.

## Changelog

One file per change: `HOME/changelog/NNNN-YYYY-MM-DD-<slug>.md`, numbered in order, with the diff saved beside it as `NNNN-<slug>.diff` (use `diff -ru` or `git diff --no-index` between the archive snapshot, `archive/<date>-<id>/live/<old name>`, and the new live folder). The unit's spec and test notes are kept in `archive/<date>-<id>/staging/`; link to them rather than copying them.

```markdown
# NNNN · YYYY-MM-DD · <type>: <one-line summary>
Type: adopted | merged | replaced | sharpened | archived | observed | rolled-back
Skills: <names affected, old and new>
## What changed
## Why (decisions the person made)
## Review
Spec approved in round N, diff approved in round N. (Or: simple adoption, approved in chat; or: archive, spec approved in round N.) Record: archive/<date>-<id>/APPLIED.json.
## Testing
What was run and against what, the description before and after tuning with its scores, and the outcome. Or, for anything but a merge: not tested or not tuned, the person's choice.
## Roll back
Snapshot: archive/<date>-<id>/live/<old name> (for a symlink, the target in APPLIED.json). To undo, remove LIVE/<new name> and copy the snapshot back to LIVE/<old name>.
```

Also keep `HOME/changelog/README.md` as an index: one line per entry, newest first. If PROJECT is a git repository, leave the changes uncommitted for the person to review and commit themselves, unless they ask you to commit.

To roll back, restore the snapshot named in the entry, then log that as a new `rolled-back` entry rather than deleting history.
