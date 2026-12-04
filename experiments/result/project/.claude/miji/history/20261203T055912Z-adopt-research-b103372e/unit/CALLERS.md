# Callers

## Likely mentions in callers

Lines that probably call a skill this unit renames or removes, which the rule leaves as they are. The agent may rewrite any of them; each rewrite it adds is listed as the agent's.

- `.claude/skills/fa-setup-matt-pocock-skills/references/issue-tracker-github.md` line 46: `- **Child ticket**: an issue linked to the map as a GitHub sub-issue (see **Make an issue a sub-issue of a parent**). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body. Labels: `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.`
- `.claude/skills/fa-setup-matt-pocock-skills/references/issue-tracker-gitlab.md` line 42: `- **Child ticket**: an issue carrying `Part of #<map>` at the top of its description, linked to the map (`glab issue create --linked-issues <map> --link-type relates_to`), and labels `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Once claimed, the ticket is assigned to the driving dev.`
- `.claude/skills/fa-setup-matt-pocock-skills/references/issue-tracker-local.md` line 26: `- **Child ticket**: `.scratch/<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.`
- `.claude/skills/wayfinder/SKILL.md` line 66: `Each ticket carries a `wayfinder:<type>` label, one of `research`, `prototype`, `grilling`, `task` (see [Ticket Types](#ticket-types)). `wayfinder:` labels are the only labels a map and its tickets carry, never a triage label like `ready-for-agent`: they are decisions, not implementation work.`
- `.claude/skills/wayfinder/SKILL.md` line 116: `5. **Fire the research subagents.** For each `research` ticket you just created, spin up a subagent with a fresh context window that calls the Skill tool with "fa-research" to resolve it in parallel, capturing its findings on a throwaway `research/<name>` branch with a context pointer from the ticket. Push the branch but open no PR: it is never merged.`

## Calls a name this unit takes away, not changed by miji: change by hand

None.
