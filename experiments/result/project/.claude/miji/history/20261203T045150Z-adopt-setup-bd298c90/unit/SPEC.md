# Spec: adopt setup-matt-pocock-skills as fa-setup-matt-pocock-skills

## What this does
Takes the one-time project setup into your manual.

## Skills involved
`setup-matt-pocock-skills` becomes `fa-setup-matt-pocock-skills`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven development-flow skills).


## What stays, what comes in, what is dropped
- Layout: The five template files (`domain.md`, `triage-labels.md`, `issue-tracker-*.md`) move into `references/`, with links updated, to meet the standard shape. Their text is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `setup-matt-pocock-skills` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-domain-modeling` | "Set up our domain docs" | configures the layout | writes glossary terms as they settle | neighbour |
| `to-spec` | "Where do specs get published?" | sets up the tracker | `publish it to the project issue tracker` | distinct: it configures, the other uses |

## New description
Unchanged.

## References to update
Every `/setup-matt-pocock-skills` mention is renamed. You type or call `fa-setup-matt-pocock-skills` instead of `setup-matt-pocock-skills`.

## Risks
- Edits `CLAUDE.md` or `AGENTS.md` after showing you a draft, may run `git init` or `git remote add`, create tracker labels and offer `git mv`.
- Reads `.git/config`, which can contain a credential if a remote address holds one. Please approve with that in mind.
- Some GitHub commands in its templates need a newer `gh` than the installed 2.58.0; the templates give fallbacks.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
