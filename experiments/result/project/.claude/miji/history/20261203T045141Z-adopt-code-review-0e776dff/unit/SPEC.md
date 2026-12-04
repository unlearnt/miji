# Spec: adopt code-review as fa-code-review

## What this does
Takes the two-way code review into your manual.

## Skills involved
`code-review` becomes `fa-code-review`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).
- Why two skills on Review and ship: "use those", accepting: "One reviews the changes; the other writes the pull request description."


## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `code-review` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-pr` | "Get this ready to merge" | `Review the changes since a fixed point` | writes the PR body | distinct jobs |
| `fa-implement` | "Check what I built" | `Spawn both sub-agents` | calls it after committing | distinct: called by it |

## New description
Unchanged.

## References to update
Calls in `fa-implement` and pending skills are renamed. You type or call `fa-code-review` instead of `code-review`.

## Risks
- Starts two sub-agents per review.
- Asks for a starting point if none is given; `fa-implement` does not name one.
- Needs the tracker set up; it has no separate security pass.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
