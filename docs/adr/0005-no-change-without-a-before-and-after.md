---
status: accepted, not yet implemented
---

# No change to a skill in the manual without a before-and-after on its test cases

Until the test runner is built, the skill text still describes the earlier rule: testing required for merges and the person's decision otherwise.

The point of merging or improving a skill is that it gets better without losing what already worked, and reading a diff cannot show that. So any unit that changes the text of a skill already in the manual (a merge, an improvement, including one that carries an update from an origin, or a partial restore) must run that skill's test cases on the old version and the new one. A case that passed before and fails after blocks the diff review, unless the person accepts that specific loss by name. A skill with no test cases gets a baseline of three to eight written before its first change, and every observation that leads to a fix adds one, so the set grows from the skill's real failures.

Test cases are part of the history. Removing or loosening one is a change the person approves by name on the diff review page; the improvement loop may add cases but never remove or edit one.

## Considered Options

- **Testing required only for merges, recommended otherwise.** This was the earlier rule. Rejected: an update or improvement is exactly the change most likely to degrade a skill quietly.
- **Test cases written only when an observation leads to a fix.** Rejected as the only source: a skill that has worked for months would have nothing to compare against at its first change, which is why the baseline exists.
- **The person judging two ad hoc requests side by side.** Rejected: too little coverage, and nothing is kept for the next change.

## Consequences

Every such change spends tokens on fresh sessions, which the person caps through the loop's budget. Three things keep that cost down: the old version's results are run once and kept while its text is unchanged; each round of the loop re-runs only the failing cases, with the full set run once at the end; and grading always uses the cheapest model. Test runs default to the model the person normally works with, and the results table states which model ran them.

Tests run outside the conversation: one script call starts a fresh session per case through the tool's non-interactive command (falling back to the tool's own sub-agents), a second fresh session grades each result blind against its checklist, and the agent running miji sees only a table of case, before and after. Raw results can contain the project's content, so they stay in the git-ignored local folder; only the table enters the history.

A failing case is run a second time before it counts as a regression; failing once is reported as unstable and does not block. The review page says plainly that behaviour outside the test cases is unchecked, and restore is the safety net for what they miss. On a tool with neither a non-interactive command nor sub-agents the tests cannot run, which blocks any change that requires them.

## miji holds itself to the same rule

The five miji skills are developed under this rule in this repository. They have a baseline of scenarios; a change to a skill's text runs that skill's scenarios before and after, a change to the scripts alone runs the unit tests, and every scenario runs before a release. A scenario's file-state checks (nothing live changed before the second approval, the personal folder untouched, the history entry complete) are done by a script; checks on conduct go to the blind grader. Each run happens in a throwaway project with a fake home folder.

Because miji is open source, the evidence is public: each release's entry in `CHANGELOG.md` gives, per skill changed, what changed, the problem that prompted it, and the scenario results before and after with the model that ran them, including any regression accepted by name. The report of a newer version shows those entries, so a person upgrades on evidence. A contribution that changes a skill's text names the problem and adds a scenario for it, and a maintainer runs the before-and-after before merging, since the runs cost tokens and cannot run in free automated checks. For this repository git is the history; miji's unit history is not used on itself. In a person's project miji's own skills stay protected, because the installer overwrites them on update; observations about them are recorded locally and can be reported by hand.

## Guarding against tests that mislead

Passing tests can hide a skill that was tuned to its tests, fitted to one codebase, or judged by taste. Five guards address that:

- **Held-out cases.** The improvement loop sees only part of a skill's test set. The rest runs once at the end; if the visible cases improve and the held-out ones do not, the change is reported as fitted to its tests and blocked like a regression.
- **Varied projects.** Scenarios for miji's own skills run in several deliberately different throwaway projects (different languages, an empty project and a crowded one, each folder layout, with and without an instructions file), none of them this repository. A result counts only if it holds across them.
- **A generality check.** Before the diff review a fresh agent reads only the diff and reports any new instruction that names or assumes something specific to one project, tool or test case, and any skill that grew by adding special cases instead of stating a principle. For miji's own skills this blocks; for skills in a person's manual it is reported and does not block, because fitting a project skill to its project can be intended.
- **Checklist items two people would agree on.** An item is decided from the result alone. Items that need taste are allowed but marked as judgment, graded twice, reported separately, and never decide a pass on their own. The person reviews each checklist once when it is written.
- **Coverage stated, not assumed.** Each test set lists the jobs the skill claims to do, and the results table shows which have a case and which have none.
