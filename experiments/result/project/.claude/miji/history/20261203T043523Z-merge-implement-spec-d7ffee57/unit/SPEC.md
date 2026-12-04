# Spec: merge implement-spec into fa-implement

## What this does
`fa-implement` gains a second way of working. By default it builds in your session, as now. When you ask it to build a whole spec in parallel or with subagents, it follows the `implement-spec` steps, kept in `references/parallel.md`, with your scope pause added.

## Skills involved
| Before | After | What happens |
| --- | --- | --- |
| `fa-implement` | `fa-implement` | keeps its behaviour, gains the parallel way |
| `implement-spec` | (gone) | moved into `references/parallel.md` |
| `ask-matt`, `chief-of-staff` | same | stay pending; now name `fa-implement` and say "in parallel" |

## Decisions
- What should happen to `implement-spec`: "1." (merge it into `fa-implement`, which keeps working as now and follows the `implement-spec` steps, scope pause included, when asked to build a whole spec in parallel).

## What stays, what comes in, what is dropped
- Comes into `SKILL.md`: "If the user asks to build a whole spec in parallel or with subagents, read references/parallel.md and follow it instead of the rest of this file. Otherwise, work in this session as follows."
- Comes into `references/parallel.md`: the `implement-spec` text, plus a "Scope" section: your pause rule, and "Implementer subagents report this back instead of deciding."
- Dropped: the name `implement-spec` and its display metadata (`agents/openai.yaml`).

## Overlap evidence
| Request | `fa-implement` instructs | `implement-spec` instructs |
| --- | --- | --- |
| "Build this ticket" | `fetch it from the issue tracker and state its title` | none for one ticket; the goal is `the entire spec` |
| "Build this whole spec" | `commit your work to the current branch` | `a fresh implementer subagent for each ticket` on one `integration branch` |
| "The work is growing beyond the spec" | `surface the added scope and ask` | none |
| "Run the tickets in parallel" | none | `run in the background where possible for maximum concurrency` |

Verdict: partial.

## New description
Old: "Implement a piece of work based on a spec or set of tickets."
New: "Implement a piece of work based on a spec or set of tickets, in this session or, when asked, a whole spec in parallel with subagents."

## References to update
`/implement-spec` in `ask-matt` and `chief-of-staff` becomes `fa-implement`, worded to ask for the parallel way so they behave as before. You type `/fa-implement` and ask for a parallel build.

## Risks
- The parallel way starts one subagent per ticket plus others, creates branches and worktrees, saves exploration notes outside the repository, may open a draft pull request, resolves tickets on your tracker, and removes its own worktrees afterwards.
- Naming a spec without saying "in parallel" gives a single-session build.
- Still depends on pending `tdd`, `code-review` and `setup-matt-pocock-skills`, and the parallel text still names `/to-spec` and `/to-tickets`.

## Absorbed: fa-implement
| Job or rule | Status |
| --- | --- |
| Implement the spec or tickets | kept (SKILL.md) |
| Fetch a passed ticket, state its title, ask if ambiguous | kept (SKILL.md) |
| Use `tdd` at agreed seams | kept (SKILL.md) |
| Pause on added or narrowed scope | kept (SKILL.md, and parallel.md "Scope") |
| Typecheck and test regularly, full suite at end | kept for the single-session way |
| Commit to the current branch | kept for the single-session way |
| Run `code-review`, commit fixes | kept for the single-session way |
| User-invoked only | kept |

## Absorbed: implement-spec
| Job or rule | Status |
| --- | --- |
| Needs a spec with tickets; send to `/setup-matt-pocock-skills` without a tracker | kept (parallel.md) |
| Whole spec on one integration branch, every ticket resolved the tracker's way | kept (parallel.md) |
| Treat tickets as a task graph with a frontier | kept (parallel.md) |
| Fresh context for every subagent; sparse, pointer-based communication; background implementers | kept (parallel.md) |
| Read spec and tickets; optional exploration subagent saving notes outside the repo | kept (steps 1-2) |
| Integration branch; draft PR when the tracker or you want it | kept (step 3) |
| One implementer per ticket in its own worktree; check base; use `tdd`; merge integration tip | kept (step 4) |
| Merger subagent; start newly unblocked tickets | kept (steps 5-6) |
| `code-review` on the integration branch; one implementer fixes all | kept (step 7) |
| Mark PR ready or resolve tickets and report; clean up worktrees | kept (steps 8-9) |
| User-invoked only | kept |
| Display metadata "agents/openai.yaml" | dropped: the survivor keeps its own |
