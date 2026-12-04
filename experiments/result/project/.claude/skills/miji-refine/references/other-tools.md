# Other tools and custom commands

Read only when the test sessions are not started by Claude Code's default command: another tool, an `.agents` or `.opencode` layout, or a command of your own. The flags are `test`'s (`test-cases.md`, Running).

**Each tool's non-interactive command.** Claude Code: `claude -p`. OpenCode: `opencode run "<prompt>"`; its documentation shows no way to see which tool was called first.

**Custom commands.** The default command is the only one miji vouches for. A custom template (`--session-command`, `--grader-command` or their environment variables) cannot be checked, since a wrapper or another tool's flags may do anything, so it is refused unless `--i-own-this-command` is passed after the person accepts that what it allows is theirs to answer for. The results record whether each command was the default or custom, with its hash, and `RESULTS.md` shows it. A template must contain `{request}` and may use `{model}`, `{allow}` and `{deny}`. A command that skips the tool's permission checks, resumes a conversation (`--continue`, `--resume`) or changes the system prompt is always refused.

**Output contract.** With `--session-output json` (the default; also `--grader-output`) the reply is the `result` of the last stream-json `result` event, or of the single JSON object the command prints; an error flag or subtype there makes the run `errored`. With `--session-output text` the whole standard output is the reply and only a non-zero exit code (or no output) makes it `errored`; a tool that prints an error and exits with 0 then looks like a reply, so check a first run's transcript. For a tool other than Claude Code (an `.agents` or `.opencode` layout), the direct route works only with a custom command that loads the scratch project's skills, `--i-own-this-command` and usually `--session-output text`; otherwise use the sub-agent route.

