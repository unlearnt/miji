# Spec: adopt grill-with-docs as fa-grill-with-docs

## What this does
Takes `grill-with-docs` into your manual as `fa-grill-with-docs`. It behaves as before: you type it, and it calls `fa-grilling` and `domain-modeling`.

## Skills involved
| Before | After | What happens |
| --- | --- | --- |
| `grill-with-docs` | `fa-grill-with-docs` | adopted, renamed |
| `ask-matt`, `setup-matt-pocock-skills` | same | stay pending; mentions renamed |
| `domain-modeling` | same | stays pending, unchanged |

## Decisions
- "no we should have 2 skills, one is fa-grilling, one is fa-grill-with-docs"
- Why two skills on the Explore stage: "use that", accepting: "fa-grilling is the interview alone, for when no files should be written and for other skills to call. fa-grill-with-docs is the one I type when I want the decisions written down."

## What stays, what comes in, what is dropped
Everything stays, including that only you can start it, and `agents/openai.yaml`. Nothing is added or dropped.

Suggestions left as notes: the display name in `agents/openai.yaml` stays "Grill with Docs".

## Overlap evidence
| Compared with | Request | `grill-with-docs` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-grilling` | "Grill me on this design" | `Call the Skill tool twice, for "fa-grilling" and "domain-modeling".` | `Interview the user relentlessly until you reach a shared understanding.` | covers it and adds documents; both kept, for your reason |
| `domain-modeling` | "Record this decision as we talk" | passes to `domain-modeling` | `Offer ADRs sparingly` | partial: it reaches these only through the call |
| `domain-modeling` | "Pin down our terms" | passes to `domain-modeling` | `When a term is resolved, update GLOSSARY.md right there.` | partial |

It also answers "Sharpen this plan and keep a glossary", through the same two calls. `domain-modeling` also answers "edit this ADR" on its own, which the agent can start; `fa-grill-with-docs` runs only when typed.

## New description
Unchanged: "A relentless interview to sharpen a plan or design, which also creates docs (ADR's and glossary) as we go."

## References to update
`/grill-with-docs` in `ask-matt` and `setup-matt-pocock-skills/domain.md` becomes `/fa-grill-with-docs`. You type the new name.

## Risks
- Through `domain-modeling` it creates and edits `GLOSSARY.md` and decision records in the project, as it does today.
- It depends on `domain-modeling`, which is still pending. If that is renamed later, this call is renamed with it.
- The usage-logging line is updated to the new name after applying.
