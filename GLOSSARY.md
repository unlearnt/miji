# miji

A set of agent skills that keeps one project's skills organized: each new skill is checked against the others, overlapping ones are merged, and the person approves every change.

## Language

**Manual**:
The set of skills in one project that were applied through miji. A project has one manual, shared by everyone who works in the repository.
_Avoid_: skills folder, library, collection

**Skills folder**:
The folder a tool loads project skills from, where the manual lives alongside any pending skills.
_Avoid_: manual, LIVE (a placeholder in the skill text, not a term)

**Transfer**:
Copying a skill from outside the skills folder into the inbox, where it is pending and inactive.
_Avoid_: import, install, bring in

**Adopt**:
A pending skill joining the manual, under the `miji-` prefix, after the person's approval.
_Avoid_: apply, accept, add

**Unit**:
One change taken through approval as a whole: an adoption, a merge, an improvement, an archive or a restore.
_Avoid_: change, task, job

**History**:
The append-only sequence of applied units (and of hand changes miji found and recorded), each holding the complete before and after of everything it touched. It is the record of what is in the manual, and it only ever grows.
_Avoid_: log (that is the usage log), manifest, changelog (the readable summary of the history)

**Restore**:
A unit that brings back chosen parts of an earlier state as a new entry in the history.
_Avoid_: revert, rollback, undo

**Origin**:
Where a skill in the manual came from: a personal skill on this machine, a git repository at a given commit, or a draft written with the person. A merged skill has one origin per skill that went into it.
_Avoid_: source, upstream, provenance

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
A test case the improvement loop never sees while it works, run once at the end to show whether a change was fitted to its tests.
_Avoid_: validation set, hidden test

**Baseline**:
The test cases written before a skill's first change, capturing what it does at that moment.
_Avoid_: snapshot, golden set

**Rubric**:
The project's editable list of criteria and weights for scoring skills found outside the project.
_Avoid_: rating, ranking rules

**Target**:
A tool the manual is made available to. A target is native (the tool reads the skills folder), linked (the tool's own folder is a link to the skills folder), or rendered (files in the tool's own format, generated from the manual and never edited by hand).
_Avoid_: platform, framework, mirror, export

**Pending**:
A skill in the skills folder or the inbox that is not in the manual. It is a normal state that can last indefinitely, not a backlog to clear.
_Avoid_: unmanaged, unadopted, new
