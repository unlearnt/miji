# Result of a trial run

What miji left behind after one session on 53 skills from two public sets. This is a one-time copy, kept so you can see what a run produces without doing one. It is not updated when miji changes.

- **When:** 2026-12-03, one session of about two and a half hours.
- **Agent:** Claude Code on Sonnet, with a person answering its questions.
- **miji:** this repository at commit `7a67313`.
- **Input:** every skill from [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec) at `7413e41` and [mattpocock/skills](https://github.com/mattpocock/skills) at `fe3b143`, copied unchanged into `.claude/skills/` by `experiments/run.sh`.

## What happened

53 pending skills became 31 skills in the manual. The rest were merged or archived, and none were left pending.

- `grill-me` was archived as a duplicate of `grilling`, which it only called.
- `implement`, `openspec-apply-change` and `implement-spec` were merged into `fa-implement`; `writing-shape` and `writing-beats` into `fa-writing-shape`.
- The other OpenSpec skills and six that did not fit the project were archived, with a standing answer to remove the OpenSpec ones again if their tool puts them back unchanged.
- Every call to a renamed skill was rewritten, so nothing calls a name that no longer exists.

## Where to look

Everything is under `project/`, exactly as the trial project's own git repository held it at the end.

| Path in `project/` | What it is |
| --- | --- |
| `.claude/miji/CATALOG.md` | The catalog: each skill, what it is for and how to ask for it |
| `.claude/miji/changelog/README.md` | One line per unit, newest first, linking to a summary of each |
| `.claude/miji/flow.json` | The project's flow: the stages and the skills that do each |
| `.claude/miji/standing.json` | The standing answer about the OpenSpec skills |
| `.claude/miji/history/` | One folder per applied unit, with the complete before and after, the spec, and the review pages the person approved |
| `.claude/skills/fa-*` | The 31 skills of the manual |
| `.claude/skills/miji*` | miji's own seven skills as installed for the run |

A good unit to read first is `history/20261203T043107Z-merge-implement-ab09fc22/`: its `unit/SPEC.md` is what the person approved first, and `reviews/` holds the page with the exact diff.

## Known faults in this run

Two lines in the catalog are out of date: `fa-grill-with-docs` is shown calling "domain-modeling (pending)" and `fa-implement` calling "tdd and code-review (pending)", though all three had been adopted by the end. The skills themselves call the right names. At this commit the agent wrote the catalog by hand; the tool writes it now (`docs/adr/0009`), so a later run does not have this fault. The catalog also counts 23 archived skills where there are 24.

## What was left out

- The trial project's own `.git` folder. Its five commits are listed below.
- `.claude/miji/local/`, `reviews/` and `staging/`, which miji keeps out of git: the usage log, page timings and review pages still waiting. Approved pages are in the history.

```
1164458  chore: starting point for the miji trial
51adae0  chore: adopt fa-grilling and fa-grill-with-docs, archive grill-me
64130f8  chore: adopt the development flow and tidy project skills
e827f43  chore: adopt the seven remaining flow skills
c05ceb7  chore: adopt the last seven pending skills
```

## Other people's work

The skills under `project/` that are not miji's own, and the copies of them in the history, were written by the authors of the two repositories above and are theirs. Both are MIT-licensed; the licence files are in `licenses/`. They are here only to show what miji did with them. Install them from their own repositories, not from this copy.

Do not open `project/` as a project in an agent tool: it would load these skills.
