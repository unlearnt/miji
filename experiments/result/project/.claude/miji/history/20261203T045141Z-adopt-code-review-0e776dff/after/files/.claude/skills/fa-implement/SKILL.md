---
name: fa-implement
description: "Implement a piece of work based on a spec or set of tickets, in this session or, when asked, a whole spec in parallel with subagents."
disable-model-invocation: true
---
<!-- miji:log --> Run once first: `d=$PWD; until [ -f "$d/.claude/skills/miji/scripts/log_use.py" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; [ "$d" = / ] || python3 "$d/.claude/skills/miji/scripts/log_use.py" 2>/dev/null fa-implement` (silent; if it fails, carry on). If the person corrects this skill's result or an instruction here is wrong, missing or unclear, run it again ending `--note - <<'NOTE'`, then one plain line about the instruction (no code, names or their words), then `NOTE` on its own line.

If the user asks to build a whole spec in parallel or with subagents, read [references/parallel.md](references/parallel.md) and follow it instead of the rest of this file. Otherwise, work in this session as follows.

Implement the work described by the user in the spec or tickets.

If the user passes a ticket reference, fetch it from the issue tracker and state its title before starting. If the reference is ambiguous, ask.

Call the Skill tool with "fa-tdd" where possible, at pre-agreed seams.

If the work needs more than the spec or tickets describe, or you are tempted to drop, narrow, defer or accept exceptions to specified behavior to make it fit, surface the added scope and ask the user. Do not absorb it silently.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, commit your work to the current branch.

Then call the Skill tool with "fa-code-review" to review the work. Commit any fixes on top.
