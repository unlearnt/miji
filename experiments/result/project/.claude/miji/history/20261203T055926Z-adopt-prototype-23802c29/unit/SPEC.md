# Spec: adopt prototype as fa-prototype

## What this does
Takes the throwaway-prototype method into your manual: a clickable HTML demo for logic questions, or switchable variants for UI questions.

## Skills involved
`prototype` becomes `fa-prototype`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Explore: "use those", accepting: "The two grilling skills question the idea, with or without notes; prototype tries it out; research finds facts; wayfinder maps work too big for one session."

## What stays, what comes in, what is dropped
- Layout: `LOGIC.md` and `UI.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `prototype` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `wayfinder` | "How should this screen look?" | `Generate several radically different UI variations on a single route` | calls it for prototype tickets | adjacent: the other calls it |
| `fa-tdd` | "Check this state machine" | `No tests, no error handling beyond what makes the prototype _runnable_` | `Red before green` | distinct: throwaway versus real code |
| `fa-implement` | "Build this" | `Throwaway from day one, and clearly marked as such` | builds the real work from a spec or tickets | distinct |

## New description
Unchanged.

## References to update
The call in `wayfinder` and other mentions are renamed. You type or call `fa-prototype` instead of `prototype`.

## Risks
- It says to write no tests for prototype code, while your personal testing rules require test-first.
- When a question is settled it commits the prototype to a throwaway branch, folds the decision into real code and removes losing variants from main, without a separate question.
- The agent may also start it on its own.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
