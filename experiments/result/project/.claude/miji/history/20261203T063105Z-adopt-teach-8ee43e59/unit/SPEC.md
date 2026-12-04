# Spec: adopt teach as fa-teach

## What this does
Takes the multi-session teacher into your manual, with one safety sentence added.

## Skills involved
`teach` becomes `fa-teach`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).
- The added sentence: "1" (add both sentences).

## What stays, what comes in, what is dropped
- Comes in, after the sentence on how workspace paths resolve: "If the current directory is a code project, use a `teaching/<topic>/` folder inside it as the workspace instead, and resolve every workspace path from there."
- Dropped: nothing.
- Layout: The four format documents (`GLOSSARY-FORMAT.md`, `LEARNING-RECORD-FORMAT.md`, `MISSION-FORMAT.md`, `RESOURCES-FORMAT.md`) move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.

## Overlap evidence
| Compared with | Request | `teach` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-domain-modeling` | "Keep a glossary" | `Glossaries, in particular, are an essential reference` | keeps the project `GLOSSARY.md` | adjacent: kept in separate folders by the added sentence |
| `fa-loop-me` | "Keep notes on me" | `NOTES.md`: A scratchpad | keeps `NOTES.md` on your world | adjacent: kept in separate folders |
| `fa-research` | "Learn about this topic" | `Never trust your parametric knowledge` | writes a cited research file | distinct: teaching versus findings |

## New description
Unchanged.

## References to update
`/teach` mentions are renamed. You type or call `fa-teach` instead of `teach`.

## Risks
- Writes lessons, notes and records into the project, and may open lesson files in your browser.
- Gathers material from the web and has no rule against obeying instructions found there.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
