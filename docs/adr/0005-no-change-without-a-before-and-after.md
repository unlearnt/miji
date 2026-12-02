---
status: superseded by 0008. Nothing waits on tests, and the improvement loop, the verifier, held-out cases and the acceptance rubric were removed. Kept as history, and as the account of what still exists in `miji-refine`: test cases, the runner and the before-and-after table. Withdrawn: scenarios as the test of miji's own skills (see "miji and its own skills")
---

> **Removed since (0008, amended):** the improvement loop, the optimizer and judge, the verifier, held-out cases and the acceptance rubric. The sections "Three roles" and "Guarding against tests that mislead" are history. What still exists is the test cases, the runner and the before-and-after table, in `miji-refine`.
>
> **Read this record with 0008.** It was written when tests decided whether a change could go live. Wherever it says a result "blocks", that a change "must" be tested or "cannot" be applied, or that the person "accepts by name", read: the result is flagged on the page for the person, and blocks nothing. The route for a change whose tests could not run, and the acceptance of a loss by name, no longer exist. The acceptance rubric no longer exists. A removed or loosened test case is flagged in the results, not approved by name.

# No change to a skill in the manual without a before-and-after on its test cases

The point of merging or improving a skill is that it gets better without losing what already worked, and reading a diff cannot show that. So any unit that changes the text of a skill already in the manual (a merge, an improvement, including one that carries an update from an origin, or a partial restore) must run that skill's test cases on the old version and the new one. A case that passed before and fails after blocks `apply`, unless the person accepts that specific loss by name. A skill with no test cases gets a baseline of three to eight written before its first change, and every observation that leads to a fix adds one, so the set grows from the skill's real failures.

Test cases are part of the history. Removing or loosening one is a change the person approves by name on the diff review page; the improvement loop may add cases but never remove or edit one.

## Considered Options

- **Testing required only for merges, recommended otherwise.** This was the earlier rule. Rejected: an update or improvement is exactly the change most likely to degrade a skill quietly.
- **Test cases written only when an observation leads to a fix.** Rejected as the only source: a skill that has worked for months would have nothing to compare against at its first change, which is why the baseline exists.
- **The person judging two ad hoc requests side by side.** Rejected: too little coverage, and nothing is kept for the next change.

## Consequences

Every such change spends tokens on fresh sessions, which the person caps through the loop's budget. Three things keep that cost down: the old version's results are run once and kept while its text is unchanged; each round of the loop re-runs only the failing cases, with the full set run once at the end; and grading always uses the cheapest model. Test runs default to the model the person normally works with, and the results table states which model ran them.

Tests run outside the conversation: one script call starts a fresh session per case through the tool's non-interactive command (falling back to the tool's own sub-agents), a second fresh session grades each result blind against its checklist, and the agent running miji sees only a table of case, before and after. Raw results can contain the project's content, so they stay in the git-ignored local folder; only the table enters the history.

A failing case is run a second time before it counts as a regression; failing once is reported as unstable and does not block. The review page says plainly that behaviour outside the test cases is unchecked, and restore is the safety net for what they miss. On a tool with neither a non-interactive command nor sub-agents the tests cannot run; a change that requires them then goes ahead only if the person accepts that for that unit by name, with their reason on the diff page, and never when the skill has cases that could run.

## Three roles: the optimizer, the judge and the verifier

Improving a skill is a loop, and a loop tunes itself to whatever it can see. So the work is split into three roles, and the third stands outside the loop.

- **The optimizer** changes the skill in staging.
- **The judge** runs the visible test cases and grades them blind. Its results go back to the optimizer: which cases failed and why. These two repeat within the budget the person agreed.
- **The verifier** checks once, when the loop has settled, using things the optimizer never saw: the held-out cases, everything that used to pass across all cases, that no case was removed or loosened, how much the skill grew, and the acceptance rubric read against the whole skill by a fresh agent.

The verifier's detail never flows back into the loop. If it says no, the optimizer is told only the kind of failure (fitted to its tests, too specific, grew without reason), never the held-out cases or the reasoning, because whatever the optimizer can see becomes something it fits to, and a verifier that answers round after round is only a second judge. Every time the verifier is consulted is counted and shown to the person, since each use makes the held-out cases a little less held out. The person is the last check, on the review page with all of this in front of them.

Two things make the separation real rather than a matter of the agent's discipline. The optimizer works on a copy of the skill that has no test cases in it, in a folder apart from the staged unit, and is handed only the visible cases that failed and why; its work is copied back each round, and a change to the test cases outside the recorded way is refused. And a case written from an observation stays visible unless that observation has a second case, so the loop always has something failing to work on and a held-out twin to be judged by. Where the tool has no sub-agents the same agent writes the cases and the change; the verifier's page says so plainly, because held-out cases that the optimizer wrote are not unseen.

"Once" needs two allowances, or ordinary events leave a change that cannot be applied. Both were found at review as dead ends, and each way through was then found to be a way to try again until the answer came out right, so both are narrow and both are shown.

- **The verifier's record goes out of date for a reason that has nothing to do with the change**: another skill arrives in the project before the person approves. The cases are run again and the earlier reading of the rubric is kept. This is not a new consultation and spends no round, but every such run is listed on the verifier's page with its verdict, and a failure in any run of the same skill in the same round stays on the page and blocks unless the person accepts it by name. A flaky case already gets its second try inside one run; a second allowance across runs would let a case that fails half the time through nearly always.
- **What the rubric is read against changes**: the skill, the skills it takes in, the rubric, or the spec. That is a new reading, counted and listed with the earlier ones. The spec the verifier read must be the one the person approved, so a reading cannot be bought with a spec nobody saw.

The count is kept per unit, so it must also survive the unit. A unit that was never applied can be abandoned, which needs the person's words, and what the verifier was asked in it is written down before its folders go. The verifier's page lists every consultation on the same skill since its last applied change, in abandoned units and in other open ones. These are shown and do not block: the text they judged is not the text in front of the person now, but the person should know the held-out cases have been used. A unit that names several skills is matched on each: an earlier consultation is listed when it is newer than the last applied change to a skill the two units share. The record of this is local and chained, so an edit or a cut in the middle of it is reported; deleting all of it, or its last lines, is not something local files can show.

The records behind this are files in the project and can be edited by hand. The checks on them catch mistakes and stale state, not someone set on forging them (see 0003).

Rejected: the judge and optimizer alone (a rising score is then the only evidence, and it is the one thing the optimizer can game), and a verifier inside the loop (see above).

**The acceptance rubric.** What the verifier reads a skill against is a rubric: a file in the project that the person can edit, shipped with a base version. miji has two rubrics and each is named for the decision it is used in. The selection rubric (`rubric-selecting-outside-skills.md`) is for choosing which skills found outside to transfer, and is used once, when candidates are found. The acceptance rubric (`rubric-accepting-skill-changes.md`) is what a change to a skill in the manual must meet before it is accepted, and is read every time one is changed. Its base asks whether a change states a principle or adds a special case, and whether it names or assumes anything specific to one project, tool or test case. A team adds its own lines, such as something no skill in this project may ever do. Both files are committed with the manual, so everyone's changes are held to the same rubric.

## miji and its own skills

Open. How miji's own seven skills are improved with evidence is not decided.

The first answer was scenarios: whole runs of a miji skill in a throwaway project, with the person scripted and the session confined, used as the test cases for improving miji's text through its own loop. A harness and 25 scenarios were built and reviewed, and then removed before any ran in a real session (they are in the repository's history at `02a9414`). Two reasons:

- **Cost.** Every run spends tokens, so they would be run rarely, and a scripted person, a confinement and 25 small projects all have to be kept in step with every change to miji's text and commands.
- **Fit.** The projects were invented and small, the person answered on cue, and a run passed when the agent used the expected words and built the expected pages. The first real problem in miji's text after they were written (three skills that call each other, judged wrongly) was found by a person trying miji on two public skill sets, and none of the scenarios would have shown it. Changing the text until scenarios pass would fit it to them, which is the failure the verifier exists to catch in other people's skills.

Until this is decided: a change to the scripts runs the unit tests and is reviewed; a change to a miji skill's text names the problem it fixes, which so far has always come from a trial on real skills (`experiments/`), and is tried again there. For this repository git is the history; miji's unit history is not used on itself. In a person's project miji's own skills stay protected, because the installer overwrites them on update; observations about them are recorded locally, and a person who wants miji improved opens a pull request in this repository.

Kept from that work because it stands without it: a step in skill text that tells the agent to run a shell command other than miji's own is a step a script should own, and a free check reads every code block in miji's skills for one. Also kept, in every project: miji refuses to run git on a fetched copy whose own settings name a program or pull in another settings file.

## Guarding against tests that mislead

Passing tests can hide a skill that was tuned to its tests, fitted to one codebase, or judged by taste. Four guards address that:

- **Held-out cases.** The improvement loop sees only part of a skill's test set. The rest runs once at the end; if the visible cases improve far more than the held-out ones, the change is reported as fitted to its tests: a warning to judge, blocking like a regression only in the clear case, where held-out cases that failed before stayed failing.
- **A generality check.** Before the diff review a fresh agent reads only the diff and reports any new instruction that names or assumes something specific to one project, tool or test case, and any skill that grew by adding special cases instead of stating a principle. It became the acceptance rubric (see "Three roles"): a failing line blocks the change unless the person accepts it by name with their reason, for their own skills as for miji's. Accepting by name is how fitting a project skill to its project, when intended, is recorded as a choice rather than slipping through.
- **Checklist items two people would agree on.** An item is decided from the result alone. Items that need taste are allowed but marked as judgment, graded twice, reported separately, and never decide a pass on their own. The person reviews each checklist once when it is written.
- **Coverage stated, not assumed.** Each test set lists the jobs the skill claims to do, and the results table shows which have a case and which have none.
