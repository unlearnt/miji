# Spec: adopt wizard as fa-wizard

## What this does
Takes the setup-wizard writer into your manual: it writes a bash script that walks you through steps only you can do.

## Skills involved
`wizard` becomes `fa-wizard`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).

## What stays, what comes in, what is dropped
- Layout: `template.sh` moves into `scripts/`, with the link and the copy instruction updated. The program is otherwise unchanged.
- Nothing else comes in or is dropped.

## Overlap evidence
| Compared with | Request | `wizard` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-setup-matt-pocock-skills` | "Set up the project" | `walks a human, step by step, through a manual procedure` | configures tracker and docs itself | distinct |
| `fa-to-questionnaire` | "I need information from someone" | `captures the values, writes them where they belong` | writes questions for another person | distinct |
| `fa-implement` | "Run this migration" | `run a one-off migration` | builds from a spec or tickets | distinct |

## New description
Unchanged.

## References to update
`/wizard` mentions are renamed. You type or call `fa-wizard` instead of `wizard`.

## Risks
- It reads `.env` files and workflow files to find the values needed.
- The scripts it writes save secrets into `.env` and into GitHub secrets, and can open web pages.
- The agent may also start it on its own.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
