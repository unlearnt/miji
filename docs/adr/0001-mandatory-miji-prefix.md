# Every skill in the manual carries the `fa-` prefix

Whether a skill is in the manual is recorded in the history, not read from its name, so the prefix is not what marks a skill as approved. We keep a prefix mandatory anyway, on every skills folder layout: tools decide which copy of a same-named skill to load in different ways (Claude Code prefers a personal skill over a project one), and a prefixed name cannot clash with a skill in any other folder. One rule everywhere also means a manual can move between tools unchanged.

## Considered Options

- **No prefix, approval tracked in the history only.** Rejected: a project copy of `tdd` is silently ignored in Claude Code when a personal `tdd` exists, and nothing in the project can fix that.
- **Prefix only on layouts where a clash is possible.** Rejected: the rule would differ per tool, and a manual moved from `.opencode/skills` to `.claude/skills` would need every skill renamed.

## Consequences

Adopting a skill renames it, so its mentions elsewhere in the project have to be updated, and the person calls it by a longer name (`/fa-tdd`, not `/tdd`). While adopted skills shared miji's own prefix, a skill named after one of miji's companions (`transfer`, `forge`, `cultivate`, `cleanse`) could not keep its name; the amendment below removed that limit.

The first real trial, on two public skill sets, showed two further costs, and how each is handled:

- **Skills that call each other by name.** Renaming one breaks the others that refer to it. Such a set, a family, is adopted together as a batch: one unit per skill, all approved on one review page. Every skill in it is renamed and the references to it as a skill are rewritten by the script, not by hand; mentions that are not references to the skill (a program of the same name, a URL, a key in a config file) are left alone and listed for the person.

  Two attempts to recognise references by ruling out what they are not both failed review: the first rewrote a `package.json` script and a CSS class, the second rewrote `/build` in a `.gitignore` and a route in an API file. A name such as `build`, `debug` or `plan` is also a folder, a path and an ordinary word, and no list of exceptions is ever complete. So the rule is the other way round: a name is rewritten only in the few places where it is certainly the skill, and everything else is listed. Outside skill folders and the instructions files, that is only a path into the project's own skills folder. In the prose of skills and instructions files it is also a slash command, the phrase "the <name> skill", and a multi-part name in backticks. Inside code (fenced blocks, scripts, config files) it is only the skills path. The agent may undo a rewrite, or add one the rule left alone inside a skill or an instructions file, and an added one is marked as the agent's on the page. The person sees every rewritten line and approves once. Every member is checked before any is applied.
- **Skills an outside tool regenerates.** A rename is undone the next time that tool runs. By default miji folds what is unique in them into the manual's flow and removes them again whenever the tool puts them back (see 0007). A project that wants to keep that tool's own flow can leave them pending on purpose; the catalog records why, and they still take part in overlap checks under their own names.

## Amended: the prefix for adopted skills is `fa-` (法), not `miji-`

The rule above stands; the prefix changed. At first every skill in the manual was renamed `miji-<name>`, the same prefix miji's own skills carry. The first real trial showed two problems with sharing it: in a folder listing nobody could tell miji's own tools from the skills the person had adopted, and a skill called `transfer`, `forge`, `cleanse`, `cultivate` or `transform` could not be adopted under its own name because miji's tool already had it.

So there are two prefixes. miji's own six skills keep `miji` and `miji-<name>`. Every adopted skill is `fa-<name>`: 法, a method, as in 剑法 or 心法, which is what a manual holds. It is one fixed prefix for every project, short because it is typed constantly, and written in letters anyone can type; the Chinese name sits beside it in the documentation, as with the tools.

Rejected: a prefix chosen per project (one more setting for every script to consult, a manual harder to recognise across projects, and a rename of everything if it ever changed); longer English words such as `form-`; and `mj-`, which said nothing about what the skills are.

Wherever this record says `miji-<name>` for an adopted skill, read `fa-<name>`. Nothing was released under the old prefix, so there is no conversion.
