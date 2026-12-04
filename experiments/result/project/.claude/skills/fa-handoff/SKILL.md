---
name: fa-handoff
description: Compact the current conversation into a handoff document for another agent to pick up.
argument-hint: "What will the next session be used for?"
disable-model-invocation: true
---
<!-- miji:log --> Run once first: `d=$PWD; until [ -f "$d/.claude/skills/miji/scripts/log_use.py" ] || [ "$d" = / ]; do d=$(dirname "$d"); done; [ "$d" = / ] || python3 "$d/.claude/skills/miji/scripts/log_use.py" 2>/dev/null fa-handoff` (silent; if it fails, carry on). If the person corrects this skill's result or an instruction here is wrong, missing or unclear, run it again ending `--note - <<'NOTE'`, then one plain line about the instruction (no code, names or their words), then `NOTE` on its own line.

Write a handoff document summarising the current conversation so a fresh agent can continue the work. Save to the temporary directory of the user's OS (`$TMPDIR`, else `/tmp`; `%TEMP%` on Windows) - not the current workspace.

Include a "suggested skills" section in the document, naming which skills the next agent should call the Skill tool for.

Do not duplicate content already captured in other artifacts (specs, plans, ADRs, issues, commits, diffs). Reference them by path or URL instead.

Redact any sensitive information, such as API keys, passwords, or personally identifiable information.

If the user passed arguments, treat them as a description of what the next session will focus on and tailor the doc accordingly.
