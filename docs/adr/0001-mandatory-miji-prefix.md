# Every skill in the manual carries the `miji-` prefix

Whether a skill is in the manual is recorded in the history, not read from its name, so the prefix is no longer what marks a skill as approved. We keep it mandatory anyway, on every skills folder layout: tools decide which copy of a same-named skill to load in different ways (Claude Code prefers a personal skill over a project one), and a prefixed name cannot clash with a skill in any other folder. One rule everywhere also means a manual can move between tools unchanged.

## Considered Options

- **No prefix, approval tracked in the history only.** Rejected: a project copy of `tdd` is silently ignored in Claude Code when a personal `tdd` exists, and nothing in the project can fix that.
- **Prefix only on layouts where a clash is possible.** Rejected: the rule would differ per tool, and a manual moved from `.opencode/skills` to `.claude/skills` would need every skill renamed.

## Consequences

Adopting a skill renames it, so its mentions elsewhere in the project have to be updated, and the person calls it by a longer name (`/miji-tdd`, not `/tdd`). A skill named after one of miji's own companions (`transfer`, `forge`, `cultivate`, `cleanse`) cannot keep its name.
