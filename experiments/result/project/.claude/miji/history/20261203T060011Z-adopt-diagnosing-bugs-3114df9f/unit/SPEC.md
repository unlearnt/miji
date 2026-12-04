# Spec: adopt diagnosing-bugs as fa-diagnosing-bugs

## What this does
Takes the hard-bug diagnosis loop into your manual, with its human-in-the-loop script template.

## Skills involved
`diagnosing-bugs` becomes `fa-diagnosing-bugs`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Build: "use those", accepting: "One builds, one is the test-first method, and one tracks down hard bugs."

## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `diagnosing-bugs` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-tdd` | "Fix this bug test-first" | `Write the regression test **before the fix**` | `Red before green` | partial: kept apart, one is a method, the other a diagnosis loop |
| `fa-implement` | "This feature is broken" | `No red-capable command, no Phase 2` | builds from a spec or tickets | distinct |
| `triage` | "Look at this bug report" | `Reproduce + minimise` | verifies the claim, then sets labels | adjacent |

## New description
Unchanged.

## References to update
Mentions of it are renamed. You type or call `fa-diagnosing-bugs` instead of `diagnosing-bugs`.

## Risks
- High effort by design: it will not guess a cause before it can reproduce the bug.
- Adds tagged debug logs and removes them afterwards; asks before instrumenting production.
- Includes a shell script template that asks you to do steps by hand.
- The agent may also start it on its own.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
