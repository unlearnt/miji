# Spec: archive six skills before adopting the rest

## What this does
Takes six pending skills out of use: four that need a project this is not, one that mostly repeats another, and one that contradicts itself.

## Decisions
- Which to archive: "1." (the six below).

## Why each goes, what is lost
| Skill | Why it goes | What is lost |
| --- | --- | --- |
| `claude-handoff` | mostly repeats `handoff` | launching a background agent with the handoff |
| `chief-of-staff` | says both `decide yourself which candidates are worth pursuing, then pursue them` and that changes to its own setup start `as an offer` | delegating all work to subagents, with a dated wiki |
| `scaffold-exercises` | needs an exercise folder and the `ai-hero-cli` linter, absent here | creating course exercise folders; it commits without asking |
| `migrate-to-shoehorn` | needs a TypeScript project; there is no `package.json` | moving test `as` assertions to shoehorn |
| `setup-ts-deep-modules` | as above | enforcing module boundaries with dependency-cruiser |
| `setup-pre-commit` | needs `package.json` | setting up Husky, lint-staged and Prettier; it commits without asking |

## Overlap evidence (claude-handoff and handoff)
| Request | `claude-handoff` | `handoff` |
| --- | --- | --- |
| "Hand this off" | `Write a handoff summary` | `Write a handoff document` |
| "Suggest what the next agent uses" | `Include a "suggested skills" section` | `Include a "suggested skills" section` |
| "Keep it going in the background" | `launch a background agent` | no instruction |

Verdict: partial. `handoff` is kept.

## References
No other skill names any of the six.

## How to get it back
The history keeps each complete skill. Ask miji to restore it; an exact restore needs only your yes.

## Risks
If you later add TypeScript or JavaScript code here, restore the last three.
