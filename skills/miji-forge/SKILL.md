---
name: miji-forge
description: Help the user create a new skill for this project's manual from their own know-how, by questioning them until the skill is fully worked out, drafting it, and landing it in the project through miji's review. Use when the user wants to create, write, make or draft a new skill for this project, turn a workflow or habit of theirs into one, or says the agent keeps getting something wrong and should be taught how (悟道). Not for editing, evaluating or benchmarking an existing skill (skill-creator does that) or bringing in someone else's (miji-transfer).
---

# miji-forge (悟道)

悟道 is the insight a fighter reaches on their own, as opposed to a technique copied from someone else. This skill draws that out: the person knows how a job should be done, and the questioning turns what they know into a skill the manual can hold.

It is a companion to the miji skill. TOOL is `../miji/scripts/organizer.py` relative to this skill's own folder; if it is missing, say miji must be installed beside this skill, and stop. PROJECT, LIVE and HOME mean what they mean in miji, and come from where it is installed: miji's folder is `LIVE/miji`, LIVE is `PROJECT/DOTDIR/skills/` (DOTDIR being `.claude`, `.agents` or `.opencode`), HOME is its sibling `PROJECT/DOTDIR/miji/`. Never create, edit, move or delete anything in a personal folder (`~/.claude/`, `~/.config/opencode/`, `~/.agents/`).

## Part of miji

This skill is one part of miji, which has a single purpose: keeping this project's skills organized and understood by the person who owns them. Three rules hold in every part.

- **The person decides.** For every decision that is theirs to make, ask one question at a time and give your recommendation with it. Settle by reading the files whatever can be settled that way. Keep asking until no question is open and they have no doubt left; an unsure answer is another question, not a yes.
- **Two approvals before anything changes.** Once the decisions are made, the person approves a spec on the review page, then the exact text changes on a second one. Only then is a live skill changed. The miji skill runs both. The exceptions are defined there: a simple adoption, or a restore of a skill exactly as an approved unit left it, needs only a yes in chat, and an archive unit (skills taken out of use, no text rewritten) needs one approved review of its spec.
- **The manual stays readable.** A run is not finished until `HOME/CATALOG.md` and the changelog show what changed, in the formats in the miji skill's `references/records.md`, and you have told the person where to read them. If the catalog does not exist yet, load the miji skill and build it first.

## What this skill does and does not do

It questions the person, writes a draft into `HOME/inbox/`, where nothing is active, and hands the draft to the miji skill. It never puts a skill into LIVE itself. The draft goes live only through miji's full path, with both reviews.

### Working with skill-creator

This skill complements a skill-authoring skill such as `skill-creator`; it does not replace one. Each does the part the other lacks:

| Part | Who does it |
| --- | --- |
| Checking the manual for a skill that already does the job | miji-forge |
| Questioning the person until the skill is worked out | miji-forge |
| Writing the draft and trying it on test requests | skill-creator, when available |
| Overlap check, fit with the manual, tuning the description against its neighbours, the two reviews, catalog and changelog | miji |

The writing standard is the same in all three: the miji skill's "The manual's standard for a skill" is `skill-creator`'s writing guide plus what a shared manual needs.

When `skill-creator` (under any prefix, such as `anthropic-skills:skill-creator`) is in the skill list, use it for the drafting part in step 3. When it is not, draft the skill yourself by the guidance in step 3.

## Steps

1. **Check it is not already in the manual.** Get one sentence from the person on what the skill is for, then run the scan and compare against what exists:

   ```bash
   python3 TOOL scan --home HOME --live LIVE
   ```

   - A live skill already does this job: say so, and ask whether they want that skill improved instead. If yes, what they tell you becomes the new material for a merge into it; carry on, and say in the handover which skill it is meant for.
   - A personal skill in the `personal` list does it: mention `miji-transfer` as the shorter route, and let them choose.
   - Nothing does: carry on.

2. **Grill until the skill is worked out.** This is the main work, and rule 1 governs it: one question at a time, your recommendation with each, and no stopping while a question is open or the person is unsure. Before asking anything, read what the project can tell you (its instructions file, `AGENTS.md` or `CLAUDE.md`, the code and scripts involved, the other skills in the manual) and do not ask what you could have read. Cover:

   - **The job.** What should the agent be able to do with this skill that it does badly or not at all today? Ask for a real recent example.
   - **When it applies.** The requests that should trigger it, in the person's own words, and the nearby requests that should not.
   - **What good looks like.** What a correct result is, and how they would check it.
   - **How they do it.** The steps they follow themselves, in order, and the reason for each one that is not obvious. The reasons matter more than the steps: a skill that explains why holds up in cases nobody listed.
   - **Where it goes wrong.** The mistakes the agent or a newcomer makes, and what the person does instead.
   - **What it needs.** Commands, scripts, files, services, credentials. Anything repeated and mechanical is a candidate for a script in the skill instead of instructions.
   - **Limits.** What it must never do, and what needs the person's say-so each time.
   - **Name.** It will be `miji-<name>`; they choose the name.

   If the answers show two separate jobs, say so and propose two skills, or one now and one later. Before drafting, play the whole skill back in a short paragraph and get a yes that it is right and nothing is missing.

3. **Draft it** in `HOME/inbox/miji-<name>/`, to the standard the miji skill sets under "The manual's standard for a skill". Beside the folder, write `HOME/inbox/miji-<name>.origin.json` containing `{"origin": "forged", "is_local": false}`. It tells miji, in this session or a later one, that every line is new text, so the draft can never pass as a simple adoption.

   **With skill-creator.** Load it and hand it what step 2 produced, so it builds on the questioning instead of repeating it:

   - Give it the played-back summary and the answers, and tell it the interview is done. Answer its remaining questions from what the person already said; take a question back to the person only when it is truly new.
   - Tell it where to write: `HOME/inbox/miji-<name>/`, with that folder name and `name`. It must not write to LIVE or to any personal folder, and must not install or package the skill.
   - Its test runs start other agents and cost tokens. Ask the person first whether they want the draft tested and how much, the same way any other decision is asked. If they say yes, the real example from step 2 is the first test request.
   - What testing shows is a finding, not a decision. Bring changes that alter what the skill does back to the person before they go into the draft.
   - Save the test cases in the draft's `evals/` folder, and keep a short note of what was tested and what changed as a result, for the spec. miji does not repeat tests already run here.
   - Leave its description optimization for the miji path. A description can only be tuned properly against the other skills in the manual, and that check happens there.

   **Without it**, write the draft yourself. Either way the draft has to meet these:

   - The description says what the skill does and when to use it, using the trigger phrases the person gave.
   - The body is written for an agent that has never seen this project: what to do, in order, with the reason wherever the step is not obvious. Leave out what any capable agent would do anyway.
   - Put a mechanical, repeatable step in `scripts/`, and long reference material in `references/` with a pointer to it, so neither sits in context on every use.
   - Include nothing the person did not say or the project does not show. Where you had to assume, mark it and ask.

4. **Hand over to miji.** Load the miji skill and run it. The draft is pending there. These are fixed for a forged skill:

   - It is never a simple adoption. All of its text is new, so it takes the full path: the spec review, then the exact-text review, then apply.
   - The grilling is already done. Carry the questions and answers into the spec's Decisions section as they are, and ask again only where the overlap check raises something new.
   - If the draft was tested, the spec says what was tried and what changed because of it.

   If step 1 found an existing skill to improve, the unit is a merge into that skill. Otherwise it is an adoption of the new one.

5. **Finish.** Say what the skill is called, how to call it, and where the catalog and changelog entries are. Suggest trying it on a real request soon: the first uses show what the questioning missed, and those fixes come back in by calling the miji skill (`/miji` in Claude Code, `@miji` in OpenCode).

## Things to tell the person

- A first draft is rarely the final skill. It gets better by being used and corrected, which is what the manual is for.
- If they stop before the handover, the draft stays in the inbox, inactive, and is listed in the catalog under "Pending".
