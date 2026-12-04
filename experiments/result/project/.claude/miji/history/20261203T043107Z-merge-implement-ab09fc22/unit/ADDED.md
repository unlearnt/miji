# Rewrites added by the agent

The rule left these mentions as they were; the agent replaced the old name with the new one by hand. Check each one is a reference to the skill.

- `.claude/skills/ask-matt/SKILL.md` line 29:
  - before: `- **No** → **`/implement`** right here, in the same context window.`
  - after (added by the agent): `- **No** → **`/fa-implement`** right here, in the same context window.`
- `.claude/skills/ask-matt/SKILL.md` line 31:
  - before: `Either way, the code gets built by driving **`/tdd`** (one red-green slice at a time) and closes out with **`/code-review`**, a two-axis review (Standards + Spec) of the diff. `/implement` runs both per ticket; `/implement-spec`'s implementers each drive `/tdd`, and it runs one `/code-review` over the integration branch. Reach for **`/tdd`** on its own when you just want to build a concrete behaviour test-first without a full spec, and **`/code-review`** on its own whenever you want to review a branch or PR against a fixed point.`
  - after (added by the agent): `Either way, the code gets built by driving **`/tdd`** (one red-green slice at a time) and closes out with **`/code-review`**, a two-axis review (Standards + Spec) of the diff. `/fa-implement` runs both per ticket; `/implement-spec`'s implementers each drive `/tdd`, and it runs one `/code-review` over the integration branch. Reach for **`/tdd`** on its own when you just want to build a concrete behaviour test-first without a full spec, and **`/code-review`** on its own whenever you want to review a branch or PR against a fixed point.`
- `.claude/skills/ask-matt/SKILL.md` line 39:
  - before: `Keep steps 1–3 in **one unbroken context window** (don't compact or clear until after `/to-tickets`) so the grilling, spec, and tickets all build on the same thinking. Each `/implement` then starts fresh, working from the ticket. Run `/retro` in the session it's looking back on, before you clear; after clearing, point it at that session's log instead.`
  - after (added by the agent): `Keep steps 1–3 in **one unbroken context window** (don't compact or clear until after `/to-tickets`) so the grilling, spec, and tickets all build on the same thinking. Each `/fa-implement` then starts fresh, working from the ticket. Run `/retro` in the session it's looking back on, before you clear; after clearing, point it at that session's log instead.`
- `.claude/skills/ask-matt/SKILL.md` line 47:
  - before: `- **Bugs and requests piling up** → **`/triage`**. It moves issues through triage roles and produces agent-ready issues, which **`/implement`** later picks up.`
  - after (added by the agent): `- **Bugs and requests piling up** → **`/triage`**. It moves issues through triage roles and produces agent-ready issues, which **`/fa-implement`** later picks up.`
- `.claude/skills/ask-matt/SKILL.md` line 55:
  - before: `When the map clears, **it hands off, it doesn't build**: merge onto the main flow at **`/to-spec`**, which collapses the map's linked decisions into a buildable plan, then `/to-tickets` and `/implement` as usual. Looping the map straight into `/implement` skips that collapse and throws the linked detail away, so go straight to `/implement` only when the effort turned out genuinely small.`
  - after (added by the agent): `When the map clears, **it hands off, it doesn't build**: merge onto the main flow at **`/to-spec`**, which collapses the map's linked decisions into a buildable plan, then `/to-tickets` and `/fa-implement` as usual. Looping the map straight into `/fa-implement` skips that collapse and throws the linked detail away, so go straight to `/fa-implement` only when the effort turned out genuinely small.`
