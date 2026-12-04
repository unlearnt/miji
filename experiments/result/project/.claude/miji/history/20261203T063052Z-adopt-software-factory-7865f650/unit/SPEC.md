# Spec: adopt software-factory as fa-software-factory

## What this does
Takes the vocabulary and product surveys for designing automated agent pipelines into your manual.

## Skills involved
`software-factory` becomes `fa-software-factory`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).

## What stays, what comes in, what is dropped
- Layout: The five documents (`EXAMPLE-TASKS.md`, `GIT-HOSTS.md`, `OBSERVABILITY-PLATFORMS.md`, `RUNNERS.md`, `TICKET-TRACKERS.md`) move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `software-factory` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-triage` | "Handle incoming tickets automatically" | `A **software factory** is a system of agents that turns tickets, PRs and schedules into merged code` | sorts issues with you | distinct: designing versus doing |
| `fa-implement` | "Automate the build" | `A run never waits for a human` | builds in your session | distinct |
| `fa-research` | "Which runner should we use?" | `research the current options yourself` | researches into a cited file | adjacent: research tasks |

## New description
Unchanged.

## References to update
`/software-factory` mentions are renamed. You type or call `fa-software-factory` instead of `software-factory`.

## Risks
- The product surveys are dated 2026-10 and will go out of date; they link to many outside pages.
- It asks for its own words ("ticket tracker" rather than "issue tracker") while a factory is being discussed.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
