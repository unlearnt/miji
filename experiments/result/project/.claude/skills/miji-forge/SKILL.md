---
name: miji-forge
description: Work out with the user a new skill for this project from their own know-how, draft it, and land it through miji's review. Use when the user wants to create, write or draft a new skill for this project, turn a workflow or habit into one, or says the agent keeps getting something wrong that no skill of the project covers yet (悟道); never for miji's own seven skills. Not for changing a skill the project already has (miji-cultivate), or copying in someone else's skill (miji-transfer).
---

# miji-forge (悟道)

悟道 is the insight a fighter reaches on their own, as opposed to a technique copied from someone else. The person knows how a job should be done; the questioning turns what they know into a skill.

## Part of miji

This skill never changes the skills folder: it drafts into the inbox and hands the draft to the miji skill, which takes it through the person's approval. The catalog (`MIJIDIR/CATALOG.md`) is where the result is listed. miji's own seven skills are never modified: record what went wrong as an observation (the miji skill's `references/observations.md`); the person improves miji through a pull request in its repository.

TOOL is `../miji/scripts/organizer.py` relative to this skill's folder; if it is missing, say miji must be installed beside this skill, and stop. PY, LIVE, MIJIDIR and PROJECT mean what they mean in the miji skill: LIVE is the skills folder miji is installed in, MIJIDIR the `miji` folder beside it, PROJECT the folder holding both, PY whichever of `python3`, `python` or `py -3` runs Python 3. Never create, change or delete anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/` (the miji skill's rule); the tool refuses, and a refusal is not to be worked around.

## Steps

1. **Check what exists.** Get one sentence on what the skill is for, then compare with the scan:

   ```bash
   PY TOOL scan --home MIJIDIR --live LIVE
   ```

   - A skill in the manual already does this job: then the request is a change to that skill, which is `miji-cultivate`'s; offer it.
   - Nothing does: carry on.

2. **Work it out with the person.** Ask one question at a time, each with your recommendation, and read first whatever the project can tell you (its instructions files, the code and scripts involved, the skills in the manual) so you do not ask what you could have read. Question in proportion: anything that decides what the skill makes the agent do needs their explicit answer; for the rest, recommend, and "you choose" is recorded as delegated. Cover what applies:

   - **The job**: what the agent should be able to do that it does badly or not at all today, with a real recent example.
   - **When it applies**: the requests that should bring it in, in their words, and nearby ones that should not.
   - **What good looks like**, and how they would check it.
   - **How they do it**: the steps, and the reason for each one that is not obvious; the reasons matter more than the steps.
   - **Where it goes wrong**, and what they do instead.
   - **What it needs**: commands, files, services; anything repeated and mechanical may belong in a script.
   - **Limits**: what it must never do, and what needs their say-so each time.
   - **Name**: it will be `fa-<name>`; they choose.

   If the answers show two jobs, say so. Before drafting, play the skill back in a short paragraph and get a yes.

3. **Draft it** in `MIJIDIR/inbox/fa-<name>/`, in the standard shape (the miji skill's `references/standard-shape.md`) and to the must-fix rules of its "The manual's standard", and write `MIJIDIR/inbox/fa-<name>.origin.json` with `{"origin": "forged", "is_local": false}` so miji knows every line is new. The description says what it does and when, in the person's phrases; the body is written for an agent that has never seen this project, with the reason wherever a step is not obvious; long material goes in `references/`, mechanical steps in `scripts/`; nothing goes in that the person did not say or the project does not show, and any assumption is marked.

   A skill-writing skill (such as `skill-creator`), if installed, can do the drafting: give it the played-back summary and the answers, tell it where to write and that it must not write to LIVE, install anything or start sessions that cost tokens. Because the draft is in the standard shape, it needs no transform.

4. **Hand over to miji.** Load the miji skill and run it. The draft is pending there and is never a simple adoption: it takes the full path. Carry the questions and answers into the spec's Decisions as they are. For a small new skill the spec holds only the sections that have something to say; whether spec and exact text may share one page is set by the miji skill's rule 2.

5. **Finish.** Say what the skill is called, how to call it (the way the person's tool calls skills: `/fa-<name>` in Claude Code, `@fa-<name>` in OpenCode), and where the catalog and changelog entries are. Suggest trying it on a real request soon; what the first uses show comes back as a change through `miji-cultivate`.

## Things to tell the person

- A first draft is rarely the final skill; it gets better by being used and corrected.
- If they stop before the handover, the draft stays in the inbox, inactive, listed under Pending.
