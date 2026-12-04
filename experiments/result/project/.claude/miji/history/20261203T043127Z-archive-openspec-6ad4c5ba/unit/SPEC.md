# Spec: archive the remaining OpenSpec skills

## What this does
Takes the rest of the OpenSpec set out of use, because your flow follows the plan-and-build set.

## Decisions
- Which set the flow follows: "1" (the plan-and-build set as the base).
- What to carry over: "1" (only the scope pause, already merged into `fa-implement`).

## Why each goes, what is lost
| Skill | Why it goes | What is lost |
| --- | --- | --- |
| `openspec` | routes OpenSpec requests to the others | the single starting point and its answers about OpenSpec |
| `openspec-archive-change` | needs OpenSpec as the base | finishing and filing a change |
| `openspec-bulk-archive-change` | needs OpenSpec as the base | filing several changes and resolving spec clashes |
| `openspec-continue-change` | as above | writing one planning document at a time |
| `openspec-explore` | your questioning is fa-grilling; it asks one question at a time, against fa-grilling's rounds | one-question-at-a-time exploring, ASCII diagrams, capturing into OpenSpec files |
| `openspec-ff-change` | as above; near copy of openspec-propose | writing all remaining planning documents |
| `openspec-new-change` | as above | starting a change step by step |
| `openspec-onboard` | tutorial for OpenSpec | the guided first run |
| `openspec-propose` | planning follows to-spec and to-tickets | one-step proposal, specs, design and tasks as files |
| `openspec-sync-specs` | needs OpenSpec as the base | keeping main specs up to date from a change |
| `openspec-update-change` | as above; you chose not to carry plan revision over | revising planning documents together, confirming each edit |
| `openspec-verify-change` | checking follows code-review | task completion and "not verified" reporting against a change |

None of the OpenSpec typed names or "opsx ..." phrases will start a skill afterwards.

## How to get it back
The history keeps every complete skill. Ask miji to restore any of them; an exact restore needs only your yes. Several call each other, so restore the ones they name too.

## What is not touched
The `openspec` command-line tool and any project files. This project has no `openspec/` folder.

## Risks
- Running `openspec init` or `openspec update` can put these skills back.
- Until `to-spec`, `to-tickets` and `code-review` are adopted, those stages rest on pending skills.
