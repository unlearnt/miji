# Spec: adopt retro as fa-retro

## What this does
Takes the session retrospective into your manual, with one safety sentence added.

## Skills involved
`retro` becomes `fa-retro`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Wrap up: "use those", accepting: "One passes work on; the other reviews how the session went."
- The added sentence: "1" (add all three ask-first sentences).

## What stays, what comes in, what is dropped
- Comes in, after the instruction to search session logs: "Before reading logs of any session other than the current one, ask the user, and never quote secrets found in them."
- Dropped: nothing.

## Overlap evidence
| Compared with | Request | `retro` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-handoff` | "Wrap up this session" | `suggesting improvements to the coding agent's **environment**` | writes a handoff for the next session | distinct |
| `fa-writing-for-agents` | "Improve our CLAUDE.md" | `Call the Skill tool with `fa-writing-for-agents`` | style guide for agent documents | adjacent: it uses the other |
| `fa-code-review` | "What went wrong with these changes?" | `Present these candidates to the user, in order of severity` | reviews a diff against standards and spec | distinct: the environment versus the code |

## New description
Unchanged.

## References to update
`/retro` mentions are renamed. You type or call `fa-retro` instead of `retro`.

## Risks
- May read session logs on this machine and your personal `AGENTS.md`.
- Can suggest giving the agent read access to outside services; it only suggests.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
