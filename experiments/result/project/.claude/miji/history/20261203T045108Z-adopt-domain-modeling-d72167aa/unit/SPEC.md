# Spec: adopt domain-modeling as fa-domain-modeling

## What this does
Takes the glossary and decision-record skill into your manual, with one safety sentence added.

## Skills involved
`domain-modeling` becomes `fa-domain-modeling`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).
- Deleting files: "1." (ask before deleting).


## What stays, what comes in, what is dropped
- Layout: `ADR-FORMAT.md` and `GLOSSARY-FORMAT.md` move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Comes in, in the ADR format file after the deletion instruction: "Before deleting any ADR, list the ones you want to delete and wait for the user's yes."
- Dropped: nothing.

## Overlap evidence
| Compared with | Request | `domain-modeling` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-grill-with-docs` | "Record this decision as we talk" | `Offer ADRs sparingly` | `Call the Skill tool twice, for "fa-grilling" and "domain-modeling".` | partial: the other wraps it; both kept, it depends on this one |
| `setup-matt-pocock-skills` | "Where does the glossary go?" | `Create files lazily` | sets up the domain doc layout | neighbour |

## New description
Unchanged.

## References to update
Calls in `fa-grill-with-docs` and pending skills are renamed. You type or call `fa-domain-modeling` instead of `domain-modeling`.

## Risks
- Creates and edits `GLOSSARY.md` and decision records in the project.
- Deletes decision records only after your yes.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
