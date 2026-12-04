# Spec: adopt research as fa-research

## What this does
Takes the research task into your manual: a background agent reads primary sources and writes one cited Markdown file.

## Skills involved
`research` becomes `fa-research`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Why several skills on Explore: "use those", accepting: "The two grilling skills question the idea, with or without notes; prototype tries it out; research finds facts; wayfinder maps work too big for one session."

## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `research` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-wayfinder` (now `wayfinder`) | "Find out how this API pages results" | `Investigate the question against **primary sources**` | `Resolved by a subagent that calls the Skill tool with "research"` | adjacent: the other calls it |
| `fa-grilling` | "Which library should we use?" | `Write the findings to a single Markdown file, citing each claim's source` | asks you the decisions one round at a time | distinct: facts versus decisions |
| `fa-perfect-docs` | "Write up what you found" | `Save it where the repo already keeps such notes` | sets the target for a documentation site | distinct |

## New description
Unchanged.

## References to update
The call in `wayfinder` and other mentions are renamed. You type or call `fa-research` instead of `research`.

## Risks
- It reads web pages in a background agent and has no rule saying page content is not to be obeyed.
- Starts one sub-agent per request.
- The agent may also start it on its own when you ask for research.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
