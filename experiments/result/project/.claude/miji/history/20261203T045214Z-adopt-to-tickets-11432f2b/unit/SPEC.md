# Spec: adopt to-tickets as fa-to-tickets

## What this does
Takes the ticket splitter into your manual.

## Skills involved
`to-tickets` becomes `fa-to-tickets`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).
- Why two skills on Plan: "use those", accepting: "One writes the spec; the other splits it into tickets."


## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `to-tickets` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-to-spec` | "Plan this feature" | `tracer-bullet vertical slices` | writes a spec | neighbour |
| `wayfinder` | "Break down this big effort" | tickets with blocking edges | `a shared map of decision tickets` | neighbour |

## New description
Unchanged.

## References to update
`/to-tickets` mentions are renamed. You type or call `fa-to-tickets` instead of `to-tickets`.

## Risks
- Creates tickets on your tracker after you approve the breakdown.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
