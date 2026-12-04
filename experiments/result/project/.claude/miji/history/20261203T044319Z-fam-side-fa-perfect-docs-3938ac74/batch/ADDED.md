# Rewrites added by the agent

The rule left these mentions as they were; the agent replaced the old name with the new one by hand. Check each one is a reference to the skill.

- `.claude/skills/ask-matt/PHASE-BOUNDARIES.md` line 27:
  - before: `**3. Do you need to hand off?** `/handoff` is narrow. You need it only when you are:`
  - after (added by the agent): `**3. Do you need to hand off?** `/fa-handoff` is narrow. You need it only when you are:`
- `.claude/skills/ask-matt/PHASE-BOUNDARIES.md` line 34:
  - before: `That list is the whole clause. What `/handoff` buys is **portability**: a file that travels. If nothing is travelling, you don't need it.`
  - after (added by the agent): `That list is the whole clause. What `/fa-handoff` buys is **portability**: a file that travels. If nothing is travelling, you don't need it.`
- `.claude/skills/ask-matt/PHASE-BOUNDARIES.md` line 49:
  - before: `| Secondary (`/compact`, `/handoff`) | Lossy       | Less  | Lots         |`
  - after (added by the agent): `| Secondary (`/compact`, `/fa-handoff`) | Lossy       | Less  | Lots         |`
- `.claude/skills/ask-matt/SKILL.md` line 21:
  - before: `2. **Branch: can you settle every question in conversation?** If a question needs a runnable answer (state, business logic, a UI you have to see), detour through a prototype, bridged by **`/handoff`** in both directions (a prototype lives in its own directory, which is exactly what `/handoff` is for; see Phase boundaries):`
  - after (added by the agent): `2. **Branch: can you settle every question in conversation?** If a question needs a runnable answer (state, business logic, a UI you have to see), detour through a prototype, bridged by **`/fa-handoff`** in both directions (a prototype lives in its own directory, which is exactly what `/fa-handoff` is for; see Phase boundaries):`
- `.claude/skills/ask-matt/SKILL.md` line 33:
  - before: `When the work goes up as a pull request, **`/pr`** shapes the body: the smallest visual that shows the change, before/after evidence that it works, and a one-way or two-way door call. It's model-invoked, so the agent reaches for it whenever it writes a PR.`
  - after (added by the agent): `When the work goes up as a pull request, **`/fa-pr`** shapes the body: the smallest visual that shows the change, before/after evidence that it works, and a one-way or two-way door call. It's model-invoked, so the agent reaches for it whenever it writes a PR.`
