---
name: miji-refine
description: Measure a skill of this project in test sessions, only when the user asks - it never changes the skill (changing a skill is miji-cultivate's). Writes test cases for a skill with the user, runs them, compares a waiting change before and after on them (or the skill with an earlier version), and shows the results table; also checks a changed description against its neighbours (精炼). Use when the user asks to test a skill, run its cases, or compare a change before and after in test sessions. Not for improving, changing or fixing a skill (miji-cultivate) or writing one (miji-forge), and nothing miji does waits on it.
---

# miji-refine (精炼)

精炼 is refining metal in the furnace until only the pure part is left; here it is the furnace's test, not the hammer. This skill measures one skill of the manual in test sessions, when the person asks, so they can judge a change on evidence as well as on the diff. It never edits a skill: a change, before or after measuring, is `miji-cultivate`'s.

## Part of miji

This skill never changes the skills folder or a skill's text. It writes test cases into a unit's staged copy and runs them; the unit is staged, reviewed and applied through the miji skill or a companion, as usual. TOOL is `../miji/scripts/organizer.py` relative to this skill's folder; if it is missing, say miji must be installed beside this skill, and stop. PY, LIVE, MIJIDIR and PROJECT mean what they mean in the miji skill, and its three rules hold here. Never create, change or delete anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/`; the tool refuses, and a refusal is not to be worked around.

## Before anything runs

- **Say what it costs and get a go-ahead with that number.** Every case is a fresh session, plus a grading session, on each side. `PY TOOL test --home MIJIDIR --live LIVE --id <id> --plan` gives the sessions by model: the test model is the person's usual one unless they pick another, the grader the cheapest. Run nothing until the person agrees to the number.
- **Results are evidence for the person, not a gate.** The diff page shows them beside the change while they match what is staged; a regression or no results at all never stop the person from approving.
- **Behaviour outside the cases is unchecked.** Say so with the results; restore is the safety net.
- `PY TOOL test --home MIJIDIR --live LIVE --can-run` says first whether sessions can start here.

## What it does

- **Test cases** for a staged unit, written with the person into its staged copy's `evals/`, from what the skill should do, before the new text is read; then the run and the before-and-after table: `references/test-cases.md`. To give a skill cases with no other change, stage it (`PY TOOL stage --home MIJIDIR --live LIVE --id refine-<name> --skill <name>`) as an improvement; applying that unit keeps the cases with the skill.
- **A skill already applied**: compare it with an earlier version by staging that version as a restore (`PY TOOL restore --home MIJIDIR --live LIVE --entry <entry> --skill <name> --side before --id compare-<name>`; the entry, and the name the skill had then, from `PY TOOL history --home MIJIDIR --skill <name>`), writing the cases into its staged copy and running them. Before is the skill as it is now, after is the earlier version, so `fixed` means the earlier version passed where the current one fails. This unit is only for measuring and is never applied: once the table has been shown, remove it with `PY TOOL abandon --home MIJIDIR --live LIVE --id compare-<name> --approved-in-chat "<their words>"`.
- **A description against its neighbours**: `references/description-check.md`.
- **Another tool, or a command of your own**: `references/other-tools.md`.

If the results show something to change, say so and stop: the change goes through `miji-cultivate`, and this skill can measure it again afterwards. A note from an observation stays on this machine: a case written from one is about the instruction and never copies its words.
