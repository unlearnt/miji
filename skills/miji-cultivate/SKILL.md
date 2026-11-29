---
name: miji-cultivate
description: Improve a skill in this project's manual, first from its own observations (what went wrong in real use), then from well-regarded skills found outside that do the same job or from updates to where it came from, through a loop with a budget the person agrees and a verifier the loop never sees, and miji's review. Use when the user wants to improve, fix, cultivate or level up a project skill, act on its observations, check it for updates, or find better versions of skills they rely on (修炼). Not for editing a skill by hand (miji-forge) or fetching a link they already have (miji-transfer).
---

# miji-cultivate (修炼)

修炼 is practice that deepens a technique already in use. This skill makes one skill of the manual better without losing what already worked.

## Part of miji

This skill never changes the skills folder: it changes a staged copy and hands the unit to the miji skill, which takes it through the person's approval and `apply`. TOOL is `../miji/scripts/organizer.py` relative to this skill's folder; if it is missing, say miji must be installed beside this skill, and stop. PY, LIVE, MIJIDIR and PROJECT mean what they mean in the miji skill, and its three rules hold here. Never create, change or delete anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/`; the tool refuses, and a refusal is not to be worked around.

## Where improvement comes from

1. **The skill's own observations first.** `PY TOOL observations --home MIJIDIR` lists each skill's open notes. A note stays on this machine: a spec, a brief or a test case written from one is about the instruction and never copies its words.
2. **Skills found outside second**, when the person wants to see what others built for the same job, or the observations point at something the skill cannot do at all.
3. **Updates from where it came from third**, when the person asks to check for updates: `PY TOOL updates check --home MIJIDIR --live LIVE` says which of the skill's origins has something newer, and `updates take` brings one in as an original. It is transformed, shown as what its author changed, and folded in as an improvement through the same loop and verifier; the miji skill's `references/updates.md` has the steps.

Nothing is improved unless the person asks.

## Improving a skill

Read `references/improvement-loop.md` before you start; it has every command. In short:

1. **Cases first**, once `test --can-run` shows tests can run here (with no route, there is no loop; the reference says what then). With no test cases, write the baseline from what the skill does now (three to eight, at least one per job) and have the person review the list. Turn each observation into a case that fails now, naming the observation, and list the ids under `"addresses"` in `UNIT.json`. Then `test --split`.
2. **Agree the budget in one question**: rounds, test model, runs per case, and the sessions `test --plan` gives. Record it with `loop start`, then run the baseline (`test --set visible`) with it: a visible case must fail. Then the spec review; its optimizer's part says what is wrong and what "fixed" means, about the instruction and the visible cases only.
3. **Keep the three roles apart.**
   - **The optimizer** is a fresh sub-agent given only the brief from `loop brief`: a copy of the skill without its cases, outside staging, the optimizer's part of the spec, and why visible cases failed. It never sees a held-out case, the acceptance rubric's verdicts, or VERIFY files.
   - **The judge** is `test --set visible` after each `loop round`.
   - **The verifier** runs with `verify` when the visible cases pass or the budget is spent, once for each state of what it judges (the skill, what it takes in, the rubric, the spec); when only another skill or the like changed, `verify` runs again without a new reading. If it says no, tell the optimizer only the kind (for example "fitted to its tests"); it may try again within the budget. Each consultation is counted and shown.
   If the budget runs out with cases still failing, stop and show the person where it got to; nothing goes live.
4. **The diff review** shows the diff, RESULTS.md, VERIFY.md, LOOP.json, the observations addressed, the new cases, and any accepted failure by name. Then `apply`, with `"addresses"` in `UNIT.json`.

Whoever runs the loop keeps out of `RESULTS.*`, `VERIFY.*`, `local/runs/` and the staged `evals/`: they are for the page. Without sub-agents you play the optimizer yourself: edit only the work folder, start the loop with `--optimizer same-agent` (the page then says the held-out cases were not unseen), and do not open VERIFY files, `evals/` or held-out results before the page.

## Skills found outside

Read `references/outside-candidates.md`. Ask how many search sub-agents to spend; they return facts for each criterion of the selection rubric, `candidates table` turns your scores into weighted totals, and the person decides on a review page. A chosen skill comes in through `miji-transfer` and is folded in as a merge through the same loop and verifier.

## Pending skills and miji's own

Improving a pending skill adopts it in the same unit (kind `adoption`). miji's own six skills are never modified: record what went wrong as an observation (the miji skill's `references/observations.md`); the person improves miji through a pull request in its repository.
