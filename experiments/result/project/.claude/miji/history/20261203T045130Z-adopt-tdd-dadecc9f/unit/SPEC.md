# Spec: adopt tdd as fa-tdd

## What this does
Takes the test-first reference into your manual.

## Skills involved
`tdd` becomes `fa-tdd`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).
- Why two skills on Build: "use those", accepting: "One builds the work; the other is the test-first method it calls."


## What stays, what comes in, what is dropped
- Layout: `tests.md` and `mocking.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `tdd` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-implement` | "Build this feature test-first" | `Red before green` | calls it `where possible, at pre-agreed seams` | neighbour |
| `diagnosing-bugs` | "Fix this bug test-first" | `Red before green` | `Write the regression test before the fix` | partial: kept apart, one is a method, the other a diagnosis loop |

## New description
Unchanged.

## References to update
Calls in `fa-implement` and pending skills are renamed. You type or call `fa-tdd` instead of `tdd`.

## Risks
- It says `Refactoring is not part of the loop`, while your personal testing rules include a refactor step.
- It wants seams confirmed with you, which a background builder in a parallel `fa-implement` run may be unable to do.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
