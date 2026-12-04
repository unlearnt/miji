# Spec: archive grill-me, a duplicate of grilling

## What this does
Takes `grill-me` out of use. All it does is call `grilling`, so nothing it can do is lost. `ask-matt`, which names it, is edited to point at `/grilling`.

## Skills involved
| Skill | What happens |
| --- | --- |
| `grill-me` | archived |
| `grilling` | unchanged, stays pending |
| `ask-matt` | lines naming `/grill-me` rewritten, stays pending |

## Decisions
- Which unit to start with: "1" (archive `grill-me`).

## Why it goes, what is lost
- Why: a duplicate. Its whole body is `Call the Skill tool with "grilling".`
- Lost: the typed name `/grill-me`. Type `/grilling` instead. Also its Codex-style metadata (`agents/openai.yaml`, display name "Grill Me").
- `grill-me` could only be started by you typing it. `grilling` can be typed, and the agent can also start it on its own, as it already can today.

## How to get it back
The history keeps the complete skill. Ask miji to restore `grill-me`; an exact restore needs only your yes.

## Overlap evidence
| Request | `grill-me` instructs | `grilling` instructs |
| --- | --- | --- |
| "Interview me about this plan" | `Call the Skill tool with "grilling".` | `Interview the user relentlessly until you reach a shared understanding.` |
| "Sharpen this design" | `Call the Skill tool with "grilling".` | `Map this as a **design tree**: every decision branches into the decisions that hang off it.` |
| "Stress-test my idea" | `Call the Skill tool with "grilling".` | `Ask the whole frontier in one round: number each question and give your recommended answer.` |

Verdict: duplicate. `grilling` holds the instructions, so it is kept.

## References to update
Only `ask-matt/SKILL.md` names `grill-me`. Its two separate bullets for `/grill-me` and `/grilling` become one `/grilling` bullet, and two other mentions now say `/grilling`.

## Risks
Anyone used to typing `/grill-me` has to type `/grilling`.
