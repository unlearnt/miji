# Spec: adopt git-guardrails-claude-code as fa-git-guardrails-claude-code

## What this does
Takes the git safety-hook installer into your manual, with one safety sentence added.

## Skills involved
`git-guardrails-claude-code` becomes `fa-git-guardrails-claude-code`. Skills and files that call it are updated; they are otherwise unchanged.

## Decisions
- How far to go: "2" (adopt all 7 remaining pending skills).
- The added sentence: "1" (add both sentences).

## What stays, what comes in, what is dropped
- Comes in, after the question about install scope: "Before installing, check that `jq` is installed and stop if it is not, and tell the user the hook will block every `git push`, including ones they approve in another skill."
- Dropped: nothing.

## Overlap evidence
| Compared with | Request | `git-guardrails-claude-code` instructs | The other instructs | Verdict |
| --- | --- | --- | --- | --- |
| `fa-wayfinder` | "Stop the agent pushing" | `Sets up a PreToolUse hook that intercepts and blocks dangerous git commands` | `Ask the user before pushing any branch.` | adjacent: once installed, the hook blocks that push |
| `fa-setup-matt-pocock-skills` | "Set up this repository" | `Add hook to settings` | sets up tracker and docs | distinct |
| `fa-prototype` | "Protect my branches" | `git branch -D` | commits prototypes to a throwaway branch | distinct |

## New description
Unchanged.

## References to update
Mentions of it are renamed. You type or call `fa-git-guardrails-claude-code` instead of `git-guardrails-claude-code`.

## Risks
- If you pick "all projects", it writes into `~/.claude/`, which affects every project of yours.
- It edits settings files so that a script runs before every shell command.
- The hook matches text only: a command such as `git -C folder push` gets through, and it lets everything through if `jq` is removed later.
- The agent may also start it on its own. Adopting it installs nothing.
- The same-named `mattpocock-skills:` plugin skills in your own setup, where present, are not touched.
