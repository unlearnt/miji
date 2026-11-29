# Checking a description

Read when a unit changes or merges a skill's description. MIJIDIR, LIVE and PY mean what they mean in `../SKILL.md`.

Check a changed or merged description against the skills it will sit beside. Write 8 queries: 4 that should bring the skill in (at least one for each merged skill) and 4 near-misses taken from the neighbours' own jobs. Let the person review the list, and run each query twice.

**With fresh agents.** Give a fresh agent the skill listing the tool would show after the unit:
- the name and description of every skill in the project's skills folders (per `platforms.md`);
- plus personal ones only if the person asks for them;
- without the skills the unit removes, and with the staged one.

Ask which one skill it would load first for the query, or none. A should-trigger query passes when the staged skill is named in at least half of its runs; a near-miss passes when it is named in fewer than half. Do the same with today's listing for the baseline. This measures what an agent *says* it would pick, which is close to, but not the same as, what the tool loads; say so with the scores.

**With `skill-creator`'s trigger test** (Claude Code, manual in `.claude/skills`), real loading is measured; read `skill-creator-trigger-test.md` first.

**Without other agents**, only your own reasoning is left; say it is the weakest form.

The staged description should pass every should-trigger query the baseline passed and every near-miss. If it loses ground, change it with the person and measure once more on 4 new queries they write or pick after seeing the change. Never tune on the same queries you judge on. Put the scores before and after in the changelog, and show them on the diff page.
