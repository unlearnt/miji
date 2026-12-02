---
status: accepted; built, not yet tried in a real session
---

# A manual has one flow

The first real trial put two public skill sets into one project. They offered two ways of doing the same work: plan, implement, review. miji compared skills pair by pair, saw that they conflicted, and recommended keeping them apart or archiving one set; the person had to insist, twice, that a manual should not hold two flows. Nothing in miji said that a cohesive manual is the goal. So: a manual has one way of doing each job. When incoming skills bring a second way of doing work the manual already covers, miji names which flow is the base, asks the person to confirm, folds in what only the newcomer does, and archives the rest.

To protect one flow miji has to know what the flow is. The catalog carries a short map of the project's workflow as stages, with the skill that does each one. A stage with two skills is a duplicate to resolve; a stage with none is a gap. A new skill is placed on this map before anything else is decided about it.

## Considered Options

- **Compare skills pair by pair only.** This was the behaviour. Rejected: it finds two skills that conflict but never asks whether the project now has two ways of working.
- **Keep parallel flows by default and let the person choose per task.** Rejected as the default: every request then has two skills competing to answer it. It stays possible as the person's explicit choice, recorded with the reason.

## Consequences

Some skill sets are put back by their own tool: a command-line tool that regenerates its skills on every update will restore what miji folded in or archived. miji remembers what was decided and applies it again:

- **A skill comes back unchanged.** miji recognises it from the history, says what was decided last time, and removes it again with no review pages, since nothing new is being decided.
- **A skill comes back changed.** That is an update. It goes through the transform, miji shows what the author changed since the version last dealt with, anything worth having is folded into the skill it was merged into as an improvement with its review and tests, and then the copy is removed.
- **A standing answer.** When a regenerated set is first folded in or archived, miji asks once whether unchanged copies that come back should be removed without asking. If so, that answer is recorded, and from then on miji removes them and says so afterwards. It never covers a changed version.

miji acts only when it runs. Between the outside tool putting skills back and the next run, those skills are live; the first thing the next run reports is that they came back and what was done.

Leaving a regenerated set pending on purpose remains available, for a project that does want to keep that tool's flow. It is the fallback, not the default.

A copy that comes back matching a version that a unit's own edit replaced (in practice a caller rewrite, see 0001) counts as unchanged: it is the tool's text, and miji's edit to it is not a change its author made.
