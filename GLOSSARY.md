# miji

A set of agent skills that keeps one project's skills organized: each new skill is checked against the others, overlapping ones are merged, and the person approves every change.

## Language

**Manual**:
The set of skills in one project that were applied through miji. A project has one manual, shared by everyone who works in the repository. miji's own six skills are its tools, not part of the manual.
_Avoid_: skills folder, library, collection

**Skills folder**:
The folder a tool loads project skills from, where the manual lives alongside any pending skills.
_Avoid_: manual, LIVE (a placeholder in the skill text, not a term)

**Transfer**:
Copying a skill from outside the skills folder into the inbox, where it is pending and inactive.
_Avoid_: import, install, bring in

**Standard shape**:
The layout every skill in the manual has: a short `SKILL.md` saying what to do and when, `references/` for detail loaded only when needed, `scripts/` for the programs it runs, `evals/` for its test cases, and, when needed, `assets/` for files it hands out.
_Avoid_: format, template, structure

**Transform**:
Rewriting a skill into the standard shape without changing what it tells the agent to do. It is always the first thing done to a skill miji takes on, new or as an update.
_Avoid_: normalize, clean up, refactor, convert

**Adopt**:
A pending skill joining the manual, under the `fa-` prefix (法, a method), after the person's approval. miji's own six skills keep `miji` and `miji-<name>`.
_Avoid_: apply, accept, add

**Unit**:
One change taken through approval as a whole: an adoption, a merge, an improvement, an archive or a restore.
_Avoid_: change, task, job

**Catalog**:
The readable page that lists what is in the manual, what is pending, what was archived, and what each skill is for, written for the person rather than the agent. It is kept up to date after every unit.
_Avoid_: index, inventory, registry

**History**:
The append-only sequence of applied units (and of hand changes miji found and recorded), each holding the complete before and after of everything it touched. It is the record of what is in the manual, and it only ever grows.
_Avoid_: log (that is the usage log), manifest, changelog (the readable summary of the history)

**Restore**:
A unit that brings back chosen parts of an earlier state as a new entry in the history.
_Avoid_: revert, rollback, undo

**Origin**:
Where a skill in the manual came from: a personal skill on this machine, a git repository at a given commit, or a draft written with the person. A merged skill has one origin per skill that went into it.
_Avoid_: upstream, provenance, source (a source is the kept clone; the origin is the record of where a skill came from)

**Source**:
A repository of skills cloned into miji's `sources/` folder and kept there, so it can be updated with `git pull`. It is read, never run, and never committed to the project.
_Avoid_: upstream, vendor, dependency

**Update**:
A newer version of an origin, transferred as a pending change to the skill that came from it.
_Avoid_: sync, upgrade, refresh

**Usage log**:
The record of which skills were called on this machine. It is personal and never committed.
_Avoid_: changelog, history, stats

**Observation**:
A short note that a skill did badly in real use: the person corrected the result, or an instruction was wrong, missing or unclear. Like the usage log, it is personal and never committed.
_Avoid_: feedback (that is the person's answer on a review page), issue, bug

**Improvement**:
A unit that changes one skill in the manual, driven by its observations or by an update from its origin.
_Avoid_: fix, refinement, tuning

**Test case**:
A request plus a short checklist of what a good result must show, saved with a skill. A skill's test cases grow from its baseline and from each observation that led to an improvement, and one is removed or loosened only with the person's approval.
_Avoid_: eval, check, assertion

**Scenario**:
A test case that also scripts the person: their answers to the questions a skill asks and what they do on each review page. Skills that hold a conversation, miji's own included, are tested with scenarios.
_Avoid_: end-to-end test, simulation, eval

**Held-out case**:
A test case the improvement loop never sees while it works, run once at the end to show whether a change was fitted to its tests. miji's own held-out scenarios are public files; they are held out only in that the loop is not shown them or their results.
_Avoid_: validation set, hidden test

**Baseline**:
The test cases written before a skill's first change, capturing what it does at that moment.
_Avoid_: snapshot, golden set

**Judge**:
The part of the improvement loop that runs the visible test cases and grades the results blind. Its findings go back to the optimizer.
_Avoid_: eval, evaluator, grader (the grader is the session that marks one result)

**Optimizer**:
The part of the improvement loop that changes a skill in staging, round after round, within the budget the person agreed.
_Avoid_: tuner, improver, agent

**Verifier**:
The check made once, after the loop has settled, with things the optimizer never saw: held-out cases, the acceptance rubric, and that nothing was lost. Its detail never goes back into the loop.
_Avoid_: second judge, reviewer (the person is the reviewer)

**Rubric**:
An editable list of criteria that something is scored or read against. miji has two, each named for the decision it is used in, shipped with a base version and committed with the manual; always say which one is meant.
_Avoid_: house rules, policy, lint, rating

**Selection rubric**:
The rubric for choosing which skills found outside the project to transfer. Its file is `rubric-selecting-outside-skills.md`.
_Avoid_: candidate rubric, ranking rules, rating

**Acceptance rubric**:
The rubric a change to a skill in the manual must meet before it is accepted, which the verifier reads each changed skill against. A team adds its own lines to it. Its file is `rubric-accepting-skill-changes.md`.
_Avoid_: manual rubric, house rules, standards, checklist (a checklist belongs to one test case)

**Target**:
A tool the manual is made available to. A target is native (the tool reads the skills folder), linked (the tool's own folder is a link to the skills folder), or rendered (files in the tool's own format, generated from the manual and never edited by hand).
_Avoid_: platform, framework, mirror, export

**Flow**:
The one way a project's work gets done, as a sequence of stages with the skill that does each. A manual has one flow; the catalog shows it as a map.
_Avoid_: workflow, pipeline, process

**Family**:
Pending skills that name each other, so that renaming one breaks the others. A family is adopted together.
_Avoid_: set, group, bundle, suite

**Batch**:
Several units approved on one page and applied together. Every member is checked before any is applied; if one then fails part way, the batch can be continued from where it stopped. A family is adopted as a batch.
_Avoid_: bulk change, group, transaction

**Returned**:
Said of a skill that a unit removed and that has reappeared in the skills folder, usually because the tool it came from put it back.
_Avoid_: regenerated, restored (a restore is the person bringing something back on purpose), duplicate

**Standing answer**:
A decision the person has said to repeat without being asked again, such as removing a regenerated skill each time it comes back unchanged.
_Avoid_: rule, auto-approve, policy

**Pending**:
A skill in the skills folder or the inbox that is not in the manual. It is a normal state that can last indefinitely, not a backlog to clear.
_Avoid_: unmanaged, unadopted, new
