# Spec: merge openspec-apply-change's scope pause into implement, as fa-implement

## What this does
`fa-implement` is `implement` plus one rule taken from `openspec-apply-change`: stop and ask when the work needs more than the spec or tickets describe, or would mean dropping or narrowing something. The rest of `openspec-apply-change` is dropped, because your flow now follows the plan-and-build set.

## Skills involved
| Before | After | What happens |
| --- | --- | --- |
| `implement` | `fa-implement` | renamed, one rule added |
| `openspec-apply-change` | (gone) | scope pause carried over, the rest dropped |
| `ask-matt`, `openspec`, `openspec-onboard` | same | stay pending; mentions now say `fa-implement` |

## Decisions
- Which set the flow follows: "1" (the plan-and-build set as the base).
- What to carry over from OpenSpec: "1" (only the scope pause).

## What stays, what comes in, what is dropped
- Stays: everything in `implement`, its description, that only you can start it, and `agents/openai.yaml`.
- Comes in, exact text: "If the work needs more than the spec or tickets describe, or you are tempted to drop, narrow, defer or accept exceptions to specified behavior to make it fit, surface the added scope and ask the user. Do not absorb it silently."
- Dropped: everything that works through the OpenSpec tool (tables below).

Suggestion left as a note: the display name in `agents/openai.yaml` still reads as `implement`'s.

## Overlap evidence
| Request | `implement` instructs | `openspec-apply-change` instructs |
| --- | --- | --- |
| "Build this from the plan" | `Implement the work described by the user in the spec or tickets.` | `Implement tasks from an OpenSpec change.` |
| "Do ticket or task 3" | `fetch it from the issue tracker and state its title before starting` | `Mark the task complete at its returned sourcePath and line` |
| "Finish the work" | `Once done, commit your work to the current branch.` | `suggest review or verification as appropriate before archiving` |
| "This needs more than planned" | no instruction | `surface the added scope and ask; do not absorb it silently` |

Verdict: partial. `implement-spec` also implements specs, using subagents; it stays pending and does not get the new rule.

## New description
Unchanged: "Implement a piece of work based on a spec or set of tickets."

## References to update
`/implement` in `ask-matt` becomes `/fa-implement`. `openspec-apply-change` in `openspec` and `openspec-onboard` becomes `fa-implement`. Those two OpenSpec skills are due to be archived next; until then they would send OpenSpec tasks to `fa-implement`, which does not read OpenSpec changes.

## Risks
- `fa-implement` runs only when you type it. "openspec apply", "opsx apply", "openspec implement" and "work through tasks" no longer start any skill by themselves.
- `fa-implement` commits to the current branch, as `implement` does.
- It calls `tdd` and `code-review`, both still pending.
- OpenSpec's own update command can put `openspec-apply-change` back.

## Absorbed: implement
| Job or rule | Status |
| --- | --- |
| Implement the work in the spec or tickets | kept (opening line) |
| Fetch a passed ticket, state its title, ask if ambiguous | kept |
| Use `tdd` at pre-agreed seams | kept |
| Typecheck and test regularly, full suite at the end | kept |
| Commit to the current branch | kept |
| Run `code-review` and commit fixes | kept |
| User-invoked only | kept |

## Absorbed: openspec-apply-change
| Job or rule | Status |
| --- | --- |
| Surface added scope or narrowing and ask; never absorb it silently | kept (new paragraph) |
| Can be started by the agent on "openspec apply" and similar | dropped: the result is user-invoked, as the base is |
| OpenSpec store selection (`--store`) | dropped: OpenSpec is not the base |
| Check the project has an OpenSpec root; never create one as a side effect | dropped: OpenSpec only |
| Select a change, asking when ambiguous, and announce it | dropped: `implement` asks about an ambiguous ticket reference |
| Read schema status and apply instructions; handle blocked and all-done states | dropped: OpenSpec only |
| Project context, operation guidance and their conflict rules; never copy them into files | dropped: OpenSpec only |
| Run lifecycle actions before and after | dropped: OpenSpec only |
| Read all context files before editing | dropped: not chosen to carry over |
| Show progress, and completion or pause summaries | dropped: not chosen |
| Work through tasks until done or blocked | dropped: not chosen; `implement` covers the described work |
| Keep changes minimal and scoped to each task | dropped: not chosen |
| Tick each task only when fully implemented, then recheck | dropped: depends on OpenSpec task files |
| Pause on unclear tasks, design issues, errors or blockers; suggest updating plan documents | dropped: not chosen; only the scope pause was |
| Suggest verification or review before archiving | dropped: `implement` runs `code-review` |
| Allow running at any stage and updating artifacts | dropped: OpenSpec only |
| Tool permission `Bash(openspec:*)` | dropped |
