# Spec: adopt loop-me as fa-loop-me

## What this does
Takes the workflow-designing interview into your manual: it questions you about recurring routines and writes each as a spec in `workflows/`.

## Skills involved
`loop-me` becomes `fa-loop-me`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "1." (adopt the seven remaining pending skills that sit on the flow).
- Where it sits on the flow: "use those", accepting the move to support, because it designs recurring life workflows rather than exploring a software idea.

## What stays, what comes in, what is dropped
Only the name changes.

## Overlap evidence
| Compared with | Request | `loop-me` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-grilling` | "Grill me about my morning routine" | `Run a stateful `/fa-grilling` session whose only output is **workflow** specs` | `Do not act on it until the user confirms` | adjacent: it builds on the other, with its own output |
| `fa-grill-with-docs` | "Write down what we decide" | `Create, edit, and delete specs as the grilling resolves things` | records glossary terms and decisions for a codebase | adjacent: different documents |
| `fa-to-spec` | "Write a spec for this" | `Workflows live in `workflows/*.md`` | publishes a feature spec to the issue tracker | distinct: routines, not features |

## New description
Unchanged.

## References to update
`/loop-me` mentions are renamed. You type or call `fa-loop-me` instead of `loop-me`.

## Risks
- It writes specs while the interview is still running, which pulls against `fa-grilling`'s wait-for-confirmation rule.
- It may delete its own workflow specs without a separate question.
- It keeps notes about your life and tools in `NOTES.md` in the project; the pending `teach` skill uses a file of the same name.
- Only you can start it.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
