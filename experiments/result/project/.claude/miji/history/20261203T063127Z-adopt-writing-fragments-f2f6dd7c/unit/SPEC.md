# Spec: adopt writing-fragments as fa-writing-fragments

## What this does
Takes the fragment-gathering interview into your manual: it questions you about a topic and appends raw writing material to one file.

## Skills involved
`writing-fragments` becomes `fa-writing-fragments`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).

## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `writing-fragments` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-writing-shape` | "Help me write an article" | `Imposing phases, outlines, or article structure is out of scope here` | shapes raw material into an article | adjacent: the step before |
| `fa-grilling` | "Interview me about this" | `Run a grilling session that produces fragments` | questions a plan until you both understand it | adjacent: different output |
| `fa-handoff` | "Save what we discussed" | `append them to a single markdown file` | writes a handoff for another session | distinct |

## New description
Unchanged.

## References to update
`/writing-fragments` mentions are renamed. You type or call `fa-writing-fragments` instead of `writing-fragments`.

## Risks
- It appends to your file without asking for each fragment.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
