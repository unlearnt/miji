# Spec: adopt improve-codebase-architecture as fa-improve-codebase-architecture

## What this does
Takes the architecture review into your manual: it finds refactoring candidates, shows them in an HTML report, then questions you through the one you pick.

## Skills involved
`improve-codebase-architecture` becomes `fa-improve-codebase-architecture`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).

## What stays, what comes in, what is dropped
- Layout: `HTML-REPORT.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `improve-codebase-architecture` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-codebase-design` | "Improve this architecture" | `Surface architectural friction and propose **deepening opportunities**` | designs the chosen module | adjacent: it calls the other |
| `fa-code-review` | "What is wrong with this code?" | `walk back a good stretch of the commit history` | reviews one diff | distinct |
| `fa-grilling` | "Talk me through a refactor" | `call the Skill tool with "fa-grilling"` | interviews you | adjacent: it builds on the other |

## New description
Unchanged.

## References to update
Mentions of it are renamed. You type or call `fa-improve-codebase-architecture` instead of `improve-codebase-architecture`.

## Risks
- The report is written to the temp folder, opened in your browser, and loads Tailwind and Mermaid scripts from the web; the Mermaid setting is the permissive one.
- Starts a sub-agent to walk the codebase.
- May edit the glossary and offers decision records.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
