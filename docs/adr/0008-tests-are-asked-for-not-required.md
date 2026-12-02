---
status: accepted, implemented
---

# Testing a skill is a separate skill the person asks for; no change waits on it

0005 said no skill in the manual changes without a before-and-after on its test cases, and `apply` refused a merge, an improvement or a partial restore that had no results. That rule is withdrawn. A change goes from spec to the exact diff on the review page to the person's approval, and the history with restore is the safety net. Everything that runs a skill in test sessions moves into a seventh skill, `miji-refine` (精炼), which runs only when the person asks for it. Its results are shown beside a waiting unit's diff when they exist and were made for what is staged; results that have gone out of date are left out with one line saying so. They never block, not even by changing after the page was shown, and their absence is never reported as something missing.

## Why

The second trial made the cost concrete. Merging two skills of about sixteen lines each, the agent asked for some eight test sessions, ten grading sessions, up to eight re-runs and a verifier run, and miji would not let the person decline.

The rule was designed by analogy with code, where a test is cheap, exact, and written apart from the change. None of that holds here:

- **The author of the change writes the test.** The same agent drafts the merged skill and the cases with their checklists, so the cases check what the author already had in mind.
- **The signal is noisy.** The same skill and request can go differently twice. Re-runs, held-out cases and the verifier were all added to steady a weak signal, each at more cost.
- **A skill is prose for a reader.** Whether an instruction is the right one is the person's judgment, and reading the diff is a faster and better way to make it than four simulated requests.
- **Most changes are small.** A rename, a merge of near-duplicates or a sharper description has no behaviour worth thirty sessions.

Where tests do earn their cost is narrow: a skill with exact steps that failed in real use, where the recorded failure makes a case that came from reality. That is something a person decides to spend on, for a skill they care about.

## Considered Options

- **Keep the rule, with a size threshold.** Rejected: any threshold is a guess, and the objections above apply to large changes too.
- **Tests optional inside the everyday skills.** Rejected: the hub and its companions would still carry the text for a path most runs never take, and an agent that reads about tests tends to propose them.
- **Remove the test machinery.** Rejected for now: it is built and reviewed, the narrow case above is real, and a person who wants evidence before a risky change should be able to get it. Whether it stays is decided by whether it is ever reached for.

## Consequences

The six everyday skills say nothing about testing except, at most, that `miji-refine` exists when a change is large or a skill has recorded failures. They never start it. `miji-cultivate` keeps improving a skill with the person from its observations, carrying updates from an origin, and outside candidates; the loop it used to run was first moved to `miji-refine` and then removed (see the amendment below).

What catches a bad change is now the person reading the spec and the diff, and restore afterwards. Observations still record what went wrong in real use; they are the input to an improvement, and to a test case when the person asks for one.

0005 remains as history, and as the account of the test cases, the runner and the before-and-after table that `miji-refine` still has. Its opening rule and the gate in `apply` are superseded by this record. How miji's own skills are tested stays open, as 0005 says.

## Amended the same day: one job each, and no automatic loop

With testing moved out, three skills still claimed "improve this skill": `miji-forge` (a new skill, or a change to one), `miji-cultivate` (improve one from its observations, an update or an outside candidate) and `miji-refine` (test one, and tune it in a loop). By miji's own overlap table that is a partial overlap. Each now has one job:

- **`miji-forge` creates**: a new skill from the person's know-how, and nothing else.
- **`miji-cultivate` changes**: any change to an existing skill's text, whatever prompts it (the person's request, its observations, an update from its origin, a better skill found outside).
- **`miji-refine` measures**: it writes test cases for a skill, runs them, and compares a waiting change before and after. It reports. It never edits a skill.

So the automatic improvement loop is removed, and with it the optimizer and judge as roles, the verifier, held-out cases and the acceptance rubric. They existed for one purpose: letting an agent rewrite a skill round after round until its cases passed, and then policing that agent so it could not fit the skill to its tests. It was the costliest part to run, took the most review to make hard to cheat, and never ran in a real session. A person who wants to tune a skill does it in the open: `miji-cultivate` makes a change, `miji-refine` measures it, the person looks, and they go again if they want. With the person reading every change there is no hidden optimizer to police.

The name stays `miji-refine` (精炼) by the maintainer's choice, although the skill now measures and does not change; its description says so first.

0005 from "Three roles" onward describes machinery that no longer exists. Its account of test cases, the runner and the before-and-after table still holds.
