# Spec: adopt ask-matt as fa-ask-matt

## What this does
Takes the skill router into your manual: you ask which skill or flow fits your situation.

## Skills involved
`ask-matt` becomes `fa-ask-matt`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).

## What stays, what comes in, what is dropped
- Layout: `PHASE-BOUNDARIES.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `ask-matt` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| The catalog | "Which skill should I use?" | `Ask which skill or flow fits your situation` | lists each skill and what to say | adjacent: advice versus a list |
| `fa-handoff` | "Should I hand off now?" | `Read [PHASE-BOUNDARIES.md](PHASE-BOUNDARIES.md) for the ordered tree` | writes the handoff file | distinct: it advises, the other writes |
| `fa-wayfinder` | "This effort is huge, where do I start?" | `it charts a **shared map** of **decision tickets**` | does the mapping | adjacent: it routes to the other |

## New description
Unchanged.

## References to update
`/ask-matt` mentions are renamed. You type or call `fa-ask-matt` instead of `ask-matt`.

## Risks
- It does not mention every skill in your manual.
- It links to an outside dictionary page (aihero.dev).
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
