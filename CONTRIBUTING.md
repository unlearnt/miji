# Working on miji

This is for anyone changing miji, person or agent. Read it first, then `GLOSSARY.md` for the words, then the decision record in `docs/adr/` for the part you are touching. Those three hold what was decided and why; the code and the skill text follow them.

## What is where

```
skills/miji/SKILL.md            the hub: what an agent does on a run
skills/miji/references/         detail the hub sends the agent to, one file per step
skills/miji-*/SKILL.md          the six companions: transfer, transform, forge, cultivate, cleanse, refine
skills/miji/scripts/            the tool the skills call (Python 3, standard library only)
  organizer.py                  command line, stamp, shared helpers
  scan.py review_cmd.py         the scan; building one review page
  apply.py                      puts an approved unit live; every approval check is here or called from here
  renames.py                    what counts as "only renamed" (the name rule)
  callers.py                    nothing left calling a name a unit takes away; every rename rewrites its callers
  caller_edits.py ignored.py    a caller rewrite made again from the live file at apply; no git-ignored text into the history without a page that names it
  added.py                      listing the rewrites the agent added by hand (ADDED.md)
  flow.py returned.py           the flow map; skills that come back, and standing answers
  family.py batch.py            skills that name each other, staged and applied together
  history.py                    the append-only history, restore, observe
  reviews.py                    review pages, the pending-decisions page, feedback
  runner.py sessions.py results.py cases.py   test cases, test sessions, the results table (miji-refine)
  sources.py transfer.py shape.py             sources, originals, the standard shape, requires
  catalog.py catalog_page.py catalog_notes.py catalog facts, the page written whole, the words kept for it
  usage.py log_use.py                         usage summary, the usage logger
  consent.py observations.py                  the answer about logging; observations and what addresses them
  shown_results.py                            which results a diff page shows, and the copy kept of them
  targets.py target_links.py                  the tools the manual is served to; the links a linked target needs
  origins.py updates.py miji_version.py       where each skill came from; checking origins and miji itself for updates
  stage_cmd.py abandon_cmd.py                 the first copy of a skill into staging; removing a unit that was never applied
  rubrics.py candidates.py                    the selection rubric; outside candidates scored against it
skills/miji/assets/             the review page templates, the base of the selection rubric, tools.json (which tools exist)
tests/                          unittest suite; tests/support.py builds a throwaway project; tests/skilltext.py reads skill text for shell steps
docs/adr/                       decisions: what, why, what was rejected
experiments/                    trials of miji by hand
```

## Rules for a change

- **Python 3 standard library only.** No packages.
- **Test first.** Write the failing test, see it fail, then write the code. Run the whole suite before you finish:
  ```bash
  python3 tests/run.py            # every test file in parallel; a minute or two
  python3 tests/run.py runner     # only the files whose name contains "runner", while you work
  ```
  `python3 -m unittest discover -s tests` runs the same tests one after another, in about four minutes.
  Each test builds a throwaway project in a temporary folder with `HOME` pointed at a fake folder.
- **Never write under a real personal folder** (`~/.claude`, `~/.config/opencode`, `~/.agents`), in code, tests or by hand. Tests must not start a model session or reach the network; the runner takes its session command from a setting so tests use a stub, and sources are local git repositories.
- **Keep files small.** A script stays under about 800 lines and a function under about 50; split a file before it passes that.
- **Refuse, do not guess.** A command that cannot do what was asked stops with a message naming what to fix. It never works around a missing approval.
- **The hub states decisions; the scripts enforce them.** Do not explain a script's checks in the skill text. A run should load the hub and only the references for the steps it actually reaches; put detail in a reference and point to it at the step that needs it. Watch the total: report the words a first run loads whenever you change the hub or a reference.
- **Use the glossary's words** in skill text, messages and documentation, and avoid the words it lists under Avoid.
- **Do not commit or push** unless the maintainer asks.

## Changing a skill's text

A skill's text is what an agent will do in someone else's project, so a change to it needs a reason that can be checked. Name the problem the change fixes and where it was seen; so far every real one has come from trying miji on real skill sets (`experiments/`), and the change is tried there again. State a principle, not a special case for the example that showed the problem. A step that needs a shell command other than miji's own belongs in a script; the suite fails if skill text instructs one.

How miji's own skills get evidence beyond trials is an open question. Scenarios with a scripted person were built for it and removed as too costly and fitted to their author's idea of the job; see `docs/adr/0005`, "miji and its own skills", and `docs/adr/0008`.

## Review

Each piece of work is reviewed by someone who did not write it. The reviewer runs the suite and tries to break what is new. Where the change touches the code that puts things live (`apply.py` and what it calls), the reviewer also breaks that code on purpose, a few places at a time in a throwaway copy, to see whether the tests notice.

A review happens when every known finding is resolved, not between fix rounds: build, review, fix everything it found with a test that failed first, then review the result once. Findings at medium or above are fixed before a commit; lower ones are written down and fixed when cheap.

## Status

miji is not released. Several decision records are marked "not yet implemented"; check a record's status line before relying on it.
