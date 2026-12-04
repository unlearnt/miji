# Spec: adopt triage as fa-triage

## What this does
Takes issue and pull-request triage into your manual, with one safety sentence added.

## Skills involved
`triage` becomes `fa-triage`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Plan: "use those", accepting: "One writes the spec, one splits it into tickets, and triage sorts incoming issues."
- The added sentence: "1" (add all three ask-first sentences).

## What stays, what comes in, what is dropped
- Comes in, after the instruction to check out a pull request and run it: "Before running code from an outside contributor's pull request, tell the user what you will run and wait for their yes."
- Dropped: nothing.
- Layout: `AGENT-BRIEF.md` and `OUT-OF-SCOPE.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.

## Overlap evidence
| Compared with | Request | `triage` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-to-tickets` | "Turn this into agent-ready work" | `post an agent brief comment` | splits a plan into new tickets | distinct: sorts incoming items versus creating them |
| `diagnosing-bugs` | "Look at this bug report" | `For a bug, reproduce it from the reporter's steps` | `Build a feedback loop` | adjacent: verifying a claim versus finding the cause |
| `fa-grilling` | "Flesh out this request" | `Call the Skill tool twice, for "fa-grilling" and "fa-domain-modeling"` | interviews you | adjacent: it builds on the other |

## New description
Unchanged.

## References to update
`/triage` mentions are renamed. You type or call `fa-triage` instead of `triage`.

## Risks
- Comments on, labels and closes issues and pull requests, each marked as written by AI.
- Reads text from outside contributors.
- Writes `.out-of-scope/` records and deletes one if you change your mind.
- Updates the glossary and decision records during grilling.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
