---
name: miji-cultivate
description: Improve, change or fix a skill this project already has, with the user, and land the change through miji's review - because they asked for it, from the skill's own observations (what went wrong in real use), from an update to where it came from, or from a well-regarded skill found outside that does the same job. Use when the user wants to improve, change, fix, refine the wording of, cultivate or level up a project skill, or a skill the project has keeps getting something wrong, act on its observations, check it for updates, or find better versions of skills they rely on (修炼). Not for writing a new skill (miji-forge), editing a skill by hand without review, or fetching a link they already have (miji-transfer).
---

# miji-cultivate (修炼)

修炼 is practice that deepens a technique already in use. This skill is the one place a skill of the manual changes: whatever prompts the change, it takes one path, and the skill gets better without losing what already worked.

## Part of miji

This skill never changes the skills folder: it changes a staged copy and hands the unit to the miji skill, which takes it through the person's approval and `apply`. TOOL is `../miji/scripts/organizer.py` relative to this skill's folder; if it is missing, say miji must be installed beside this skill, and stop. PY, LIVE, MIJIDIR and PROJECT mean what they mean in the miji skill, and its three rules hold here. Never create, change or delete anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/`; the tool refuses, and a refusal is not to be worked around.

## Where a change starts

- **The person asks** for the skill to do something better or differently.
- **Its observations**: `PY TOOL observations --home MIJIDIR --skill <name>` lists its open notes. A note stays on this machine: a spec written from one is about the instruction and never copies its words.
- **An update at its origin**, when the person asks to check for updates: `PY TOOL updates check --home MIJIDIR --live LIVE` says which origin has something newer, and `updates take` brings one in as an original. It is transformed and shown as what its author changed; the miji skill's `references/updates.md` has the steps. It then takes the path below, with the new original under `"inbox"` in `UNIT.json`.
- **A better skill found outside**: read `references/outside-candidates.md`. A chosen one comes in through `miji-transfer` and `miji-transform`, and is folded in as a merge on the path below.

Nothing is changed unless the person asks.

## The path

1. **Ask**, one question at a time with your recommendation: what it does wrong or misses, with a real example (or, for observations, what they say, in your own words); what it should do instead; what must not change; anything to drop. A choice that changes what the skill makes the agent do is theirs.
2. **Draft the change in staging**: `PY TOOL stage --home MIJIDIR --live LIVE --id improve-<name> --skill <name>` (for a pending skill, add `--as fa-<name>`: the unit is then an adoption; in the copy it may rewrite calls to skills renamed since, listed under `rewritten`, which you tell the person), change only what the answers call for, and write `UNIT.json` as `{"kind": "improvement", "remove": ["<name>"]}`, adding `"addresses": [<observation ids>]` for the observations it fixes (the miji skill's `references/observations.md`). A change to another file (a neighbour's description, `AGENTS.md`) is staged at its project path under `MIJIDIR/staging/<id>/edits/`.
3. **Hand over to the miji skill at the spec**: the spec review, the diff review, then `apply`, which marks the observations addressed.

It keeps its name and replaces its own earlier version: an improvement, not a merge (a merge is for a skill found outside, or two skills of the project that do one job).

## miji's own

miji's own seven skills are never modified: record what went wrong as an observation (the miji skill's `references/observations.md`); the person improves miji through a pull request in its repository.
