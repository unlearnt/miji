# Rewrites added by the agent

The rule left these mentions as they were; the agent replaced the old name with the new one by hand. Check each one is a reference to the skill.

- `.claude/skills/ask-matt/SKILL.md` line 47:
  - before: `- **Bugs and requests piling up** → **`/triage`**. It moves issues through triage roles and produces agent-ready issues, which **`/fa-implement`** later picks up.`
  - after (added by the agent): `- **Bugs and requests piling up** → **`/fa-triage`**. It moves issues through triage roles and produces agent-ready issues, which **`/fa-implement`** later picks up.`
- `.claude/skills/ask-matt/SKILL.md` line 86:
  - before: `- **`/fa-grilling`**: the same relentless interview as `/fa-grill-with-docs`, but **stateless**: it saves nothing locally and builds no `GLOSSARY.md`. Reach for it when you are **not working in a working directory** (sharpening a plan, a design, a piece of writing, anything with no repo under it). If you are in a working directory, use `/fa-grill-with-docs` instead: it runs the same interview and leaves a paper trail, so it is strictly the better one. It is also the interview primitive itself: rounds, the frontier, facts are the agent's job and decisions are yours. `/fa-grill-with-docs` is the named way in that leaves a paper trail, and `/triage`, `/fa-wayfinder` and `/improve-codebase-architecture` all run `/fa-grilling` internally.`
  - after (added by the agent): `- **`/fa-grilling`**: the same relentless interview as `/fa-grill-with-docs`, but **stateless**: it saves nothing locally and builds no `GLOSSARY.md`. Reach for it when you are **not working in a working directory** (sharpening a plan, a design, a piece of writing, anything with no repo under it). If you are in a working directory, use `/fa-grill-with-docs` instead: it runs the same interview and leaves a paper trail, so it is strictly the better one. It is also the interview primitive itself: rounds, the frontier, facts are the agent's job and decisions are yours. `/fa-grill-with-docs` is the named way in that leaves a paper trail, and `/fa-triage`, `/fa-wayfinder` and `/improve-codebase-architecture` all run `/fa-grilling` internally.`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 30:
  - before: `- Is the `triage` skill installed? (a `triage` skill folder alongside this one, or `triage` in your available skills.) This decides whether Section B runs at all.`
  - after (added by the agent): `- Is the `fa-triage` skill installed? (a `fa-triage` skill folder alongside this one, or `fa-triage` in your available skills.) This decides whether Section B runs at all.`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 37:
  - before: `Lead each section with the recommended answer so the user can accept it in a word. Give a one-line explainer only when the choice genuinely branches; skip the section entirely when exploration already settled it (Section B when `triage` isn't installed, Section C when there's no monorepo).`
  - after (added by the agent): `Lead each section with the recommended answer so the user can accept it in a word. Give a one-line explainer only when the choice genuinely branches; skip the section entirely when exploration already settled it (Section B when `fa-triage` isn't installed, Section C when there's no monorepo).`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 41:
  - before: `> Explainer: The "issue tracker" is where issues live for this repo. Skills like `fa-to-tickets`, `triage`, and `fa-to-spec` read from and write to it. They need to know whether to call `gh issue create`, write a markdown file under `.scratch/`, or follow some other workflow you describe. Pick the place you actually track work for this repo.`
  - after (added by the agent): `> Explainer: The "issue tracker" is where issues live for this repo. Skills like `fa-to-tickets`, `fa-triage`, and `fa-to-spec` read from and write to it. They need to know whether to call `gh issue create`, write a markdown file under `.scratch/`, or follow some other workflow you describe. Pick the place you actually track work for this repo.`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 60:
  - before: `The defaults are the five canonical roles, each label string equal to its name: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. On **yes**, write them as-is. Only if the user says no, usually because their tracker already uses other names (e.g. `bug:triage` for `needs-triage`), collect the overrides so `triage` applies existing labels instead of creating duplicates.`
  - after (added by the agent): `The defaults are the five canonical roles, each label string equal to its name: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. On **yes**, write them as-is. Only if the user says no, usually because their tracker already uses other names (e.g. `bug:triage` for `needs-triage`), collect the overrides so `fa-triage` applies existing labels instead of creating duplicates.`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 71:
  - before: `- The contents of `docs/agents/issue-tracker.md`, `docs/agents/domain.md`, and `docs/agents/triage-labels.md` (the last only when `triage` is installed)`
  - after (added by the agent): `- The contents of `docs/agents/issue-tracker.md`, `docs/agents/domain.md`, and `docs/agents/triage-labels.md` (the last only when `fa-triage` is installed)`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 105:
  - before: `Include the `### Triage labels` sub-block, and write `docs/agents/triage-labels.md`, only when `triage` is installed and Section B ran. When it isn't, both are omitted.`
  - after (added by the agent): `Include the `### Triage labels` sub-block, and write `docs/agents/triage-labels.md`, only when `fa-triage` is installed and Section B ran. When it isn't, both are omitted.`
- `.claude/skills/fa-setup-matt-pocock-skills/SKILL.md` line 114:
  - before: `- [triage-labels.md](references/triage-labels.md): label mapping (only if `triage` is installed)`
  - after (added by the agent): `- [triage-labels.md](references/triage-labels.md): label mapping (only if `fa-triage` is installed)`
- `.claude/skills/fa-setup-matt-pocock-skills/references/issue-tracker-github.md` line 23:
  - before: `**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/triage` reads this flag.)_`
  - after (added by the agent): `**PRs as a request surface: no.** _(Set to `yes` if this repo treats external PRs as feature requests; `/fa-triage` reads this flag.)_`
- `.claude/skills/fa-setup-matt-pocock-skills/references/issue-tracker-gitlab.md` line 19:
  - before: `**MRs as a request surface: no.** _(Set to `yes` if this repo treats external merge requests as feature requests; `/triage` reads this flag.)_`
  - after (added by the agent): `**MRs as a request surface: no.** _(Set to `yes` if this repo treats external merge requests as feature requests; `/fa-triage` reads this flag.)_`
