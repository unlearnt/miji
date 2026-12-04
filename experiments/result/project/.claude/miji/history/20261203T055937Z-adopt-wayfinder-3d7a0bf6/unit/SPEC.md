# Spec: adopt wayfinder as fa-wayfinder

## What this does
Takes the big-effort planner into your manual: it maps work too large for one session as decision tickets on your tracker, with one safety sentence added.

## Skills involved
`wayfinder` becomes `fa-wayfinder`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Explore: "use those", accepting: "The two grilling skills question the idea, with or without notes; prototype tries it out; research finds facts; wayfinder maps work too big for one session."
- The added sentence: "1" (add all three ask-first sentences).

## What stays, what comes in, what is dropped
- Comes in, after the instruction to push research branches: "Ask the user before pushing any branch."
- Dropped: nothing.

## Overlap evidence
| Compared with | Request | `wayfinder` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-grilling` | "Help me work out this big idea" | `Call the Skill tool twice, for "fa-grilling" and "fa-domain-modeling"` | interviews you in this session | adjacent: it builds on the other |
| `fa-to-tickets` | "Break this into tickets" | `decisions, not deliverables` | splits a plan into build tickets | distinct: decision tickets versus build tickets |
| `fa-to-spec` | "Plan this feature" | `A loose idea has arrived, too big for one agent session` | writes one spec from the conversation | distinct: size and stage |

## New description
Unchanged.

## References to update
`/wayfinder` mentions are renamed. You type or call `fa-wayfinder` instead of `wayfinder`.

## Risks
- Creates, assigns, comments on, closes, updates or deletes tickets on your tracker.
- "Task" tickets can sign up for services, provision access or move data, and record where credentials are kept.
- Starts parallel research sub-agents.
- If no tracker is set up it keeps the map in local files.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
