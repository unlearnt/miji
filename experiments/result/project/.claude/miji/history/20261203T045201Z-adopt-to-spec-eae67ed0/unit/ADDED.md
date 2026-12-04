# Rewrites added by the agent

The rule left these mentions as they were; the agent replaced the old name with the new one by hand. Check each one is a reference to the skill.

- `.claude/skills/ask-matt/SKILL.md` line 55:
  - before: `When the map clears, **it hands off, it doesn't build**: merge onto the main flow at **`/to-spec`**, which collapses the map's linked decisions into a buildable plan, then `/to-tickets` and `/fa-implement` as usual. Looping the map straight into `/fa-implement` skips that collapse and throws the linked detail away, so go straight to `/fa-implement` only when the effort turned out genuinely small.`
  - after (added by the agent): `When the map clears, **it hands off, it doesn't build**: merge onto the main flow at **`/fa-to-spec`**, which collapses the map's linked decisions into a buildable plan, then `/to-tickets` and `/fa-implement` as usual. Looping the map straight into `/fa-implement` skips that collapse and throws the linked detail away, so go straight to `/fa-implement` only when the effort turned out genuinely small.`
