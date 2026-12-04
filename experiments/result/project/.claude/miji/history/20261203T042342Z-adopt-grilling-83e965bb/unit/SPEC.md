# Spec: adopt grilling as fa-grilling

## What this does
Takes `grilling` into your manual as `fa-grilling`. It behaves as before. Only its name changes, along with the places that call it.

## Skills involved
| Before | After | What happens |
| --- | --- | --- |
| `grilling` | `fa-grilling` | adopted, renamed |
| `grill-with-docs` | same name for now | stays pending; calls `fa-grilling`. Planned next unit: adopt as `fa-grill-with-docs` |
| `ask-matt`, `improve-codebase-architecture`, `loop-me`, `triage`, `wayfinder` | same | stay pending; only their calls are renamed |

## Decisions
- Merge `grill-with-docs` into `grilling`? "no we should have 2 skills, one is fa-grilling, one is fa-grill-with-docs"
- Why keep both: "use that", accepting: "fa-grilling is the interview alone, for when no files should be written and for other skills to call. fa-grill-with-docs is the one I type when I want the decisions written down."

## What stays, what comes in, what is dropped
Everything stays: the instructions, the description, who can start it and `agents/openai.yaml`. Nothing is added or dropped.

Suggestions left as notes, not changed: the display name in `agents/openai.yaml` stays "Grilling".

## Overlap evidence
| Compared with | Request | `grilling` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `grill-with-docs` | "Grill me on this design" | `Interview the user relentlessly until you reach a shared understanding.` | `Call the Skill tool twice, for "grilling" and "domain-modeling".` | it covers grilling and adds documents; both kept, for your reason above |
| `openspec-explore` | "Help me think this idea through" | `Ask the whole frontier in one round` | `Ask one focused question at a time` | conflict |
| `openspec-explore` | "Question my assumptions before we build" | `The session is done when the frontier is empty` | `Stop asking when the user has enough clarity.` | conflict |
| `loop-me` | "Grill me about a workflow I want to automate" | interview only | `a stateful ... session whose only output is **workflow** specs` | neighbour |
| `wayfinder` | "Plan this very large effort" | one interview | `a shared map of decision tickets` on the issue tracker | neighbour |

More requests `grilling` answers: "Stress-test my plan" (`number each question and give your recommended answer`) and "grill me" (`Do not act on it until the user confirms`).

The conflict with `openspec-explore` is not settled by this unit. `openspec-explore` stays pending and unchanged, and your manual takes only the grilling style. It comes up again when you compare the OpenSpec skills with this set.

## New description
Unchanged: "Grill the user relentlessly about a plan, decision, or idea. Use when the user wants to stress-test their thinking, or uses any 'grill' trigger phrases."

## References to update
- Skill calls in `grill-with-docs`, `improve-codebase-architecture`, `triage` and `wayfinder` now say `fa-grilling`.
- `/grilling` in `ask-matt` and `loop-me` now says `/fa-grilling`.
- Left as they are: `grilling` as a wayfinder ticket type (`wayfinder`, the three `setup-matt-pocock-skills/issue-tracker-*.md` files) and the ordinary word "grilling".
- You type `/fa-grilling` instead of `/grilling`.

## Risks
- It starts sub-agents to look up facts, which fits its job. No other outward action in its two files.
- The usage-logging line is updated to the new name after applying.
- The conflict with `openspec-explore` above remains while both exist.
