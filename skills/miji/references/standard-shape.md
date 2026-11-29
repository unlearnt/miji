# The standard shape

The layout every skill in the manual has, and that `miji-transform` rewrites an arrived skill into. PY and TOOL mean what they mean in `../SKILL.md`.

## The shape

- **`SKILL.md`** says what to do and when, kept short: the frontmatter (`name`, a `description` that says when to use it), then the steps and rules the agent follows.
- **`references/`** holds detail loaded only when needed: long explanations, tables, formats, examples. `SKILL.md` says when to read each one.
- **`scripts/`** holds the programs the skill runs, so they travel with it.
- **`evals/`** holds its test cases (`test-and-tune.md`).
- **`assets/`** may hold templates or files the skill hands out, programs among them.
- **`agents/`** may hold a tool's metadata for the skill (such as `agents/openai.yaml`).

A skill must still work when copied alone, so nothing is shared between skills. Programs installed separately (a command-line tool) are not files a skill can carry; `requires` lists them.

## What a script checks

`PY TOOL shape --skill <folder> [--with <folder>...]` reports the layout facts and `meets_layout` with its reasons. The limits are constants in `scripts/shape.py`:

| Rule | Limit |
| --- | --- |
| SKILL.md after its frontmatter | at most 200 lines and 5,000 words |
| Programs (`.py`, `.sh`, `.js` and the like) | only inside `scripts/` (or `assets/`, as files handed out) |
| Documents of 100 lines or more | only inside `references/` (or `assets/` and `evals/`) |
| Anything else beside `SKILL.md` | none, apart from a license file and the folders above |

With `--with`, it also lists paragraphs repeated word for word across the skills of a set (25 words or more), and for each skill the outside programs it appears to call.

## What is the writer's judgment

- Whether `SKILL.md` says plainly what to do and when, and leaves out what belongs in a reference.
- Whether the description claims the right requests and no neighbour's.
- Whether a rewrite kept every instruction. The test cases, written from the original before the rewrite, are the check on that; the person sees their results beside the diff.

A skill that meets the layout and reads well passes through unchanged.
