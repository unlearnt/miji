# Spec: adopt codebase-design as fa-codebase-design

## What this does
Takes the module-design vocabulary into your manual, with one safety sentence added.

## Skills involved
`codebase-design` becomes `fa-codebase-design`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).
- Deleting files: "1." (ask before deleting).


## What stays, what comes in, what is dropped
- Layout: `DEEPENING.md` and `DESIGN-IT-TWICE.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Comes in, after the instruction to delete old tests: "Before deleting any test, list the tests you want to delete and wait for the user's yes."
- Dropped: nothing.

## Overlap evidence
| Compared with | Request | `codebase-design` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `improve-codebase-architecture` | "Find places to deepen modules" | `find deepening opportunities` | `propose deepening opportunities` | partial: the other calls this one; both kept |
| `tdd` | "Make this testable" | `make code more testable` | calls this for vocabulary | neighbour |

## New description
Unchanged.

## References to update
Calls in pending skills are renamed. You type or call `fa-codebase-design` instead of `codebase-design`.

## Risks
- Its design-twice method starts three or more sub-agents.
- Deletes tests only after your yes.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
