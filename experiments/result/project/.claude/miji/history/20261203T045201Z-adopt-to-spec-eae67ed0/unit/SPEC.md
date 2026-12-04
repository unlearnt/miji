# Spec: adopt to-spec as fa-to-spec

## What this does
Takes the spec writer into your manual.

## Skills involved
`to-spec` becomes `fa-to-spec`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).


## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `to-spec` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-grill-with-docs` | "Capture what we decided" | `Do NOT interview the user; just synthesize` | interviews and records decisions | distinct: a later step |
| `to-tickets` | "Turn this into work" | writes one spec | `Break a plan, spec, or conversation into a set of tickets` | neighbour |

## New description
Unchanged.

## References to update
`/to-spec` mentions are renamed. You type or call `fa-to-spec` instead of `to-spec`.

## Risks
- Publishes the spec to your tracker and labels it ready for an agent without showing you the draft first.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
