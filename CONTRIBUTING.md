# Working on miji

This is for anyone changing miji, person or agent. Read it first, then `GLOSSARY.md` for the words, then the decision record in `docs/adr/` for the part you are touching. Those three hold what was decided and why; the code and the skill text follow them.

## What is where

```
skills/miji/SKILL.md            the hub: what an agent does on a run
skills/miji/references/         detail the hub sends the agent to, one file per step
skills/miji-*/SKILL.md          the five companions: transfer, transform, forge, cultivate, cleanse
skills/miji/scripts/            the tool the skills call (Python 3, standard library only)
  organizer.py                  command line, stamp, shared helpers
  scan.py review_cmd.py         the scan; building one review page
  apply.py                      puts an approved unit live; every gate is here or called from here
  renames.py                    what counts as "only renamed" (the name rule)
  flow.py returned.py           the flow map; skills that come back, and standing answers
  family.py batch.py            skills that name each other, staged and applied together
  history.py                    the append-only history, restore, observe
  reviews.py                    review pages, the pending-decisions page, feedback
  runner.py sessions.py results.py cases.py   test cases, test sessions, the results gate
  sources.py transfer.py shape.py             sources, originals, the standard shape, requires
  catalog.py usage.py log_use.py              catalog facts, usage summary, the usage logger
  consent.py observations.py                  the answer about logging; observations and what addresses them
  verify.py verify_gate.py verify_page.py     the verifier, the check apply makes on it, VERIFY.md
  verify_runs.py verify_kept.py               every run of the verifier, kept where removing VERIFY.json or abandoning the unit cannot reset it
  targets.py target_links.py                  the tools the manual is served to; the links a linked target needs
  loop.py                                     the improvement loop's budget, brief, rounds and cases
  origins.py updates.py miji_version.py       where each skill came from; checking origins and miji itself for updates
  confined.py                                 the refusals a scenario run switches on
  stage_cmd.py abandon_cmd.py                 the first copy of a skill into staging; removing a unit that was never applied
  rubrics.py candidates.py                    the two rubrics; outside candidates scored against one
skills/miji/assets/             the review page templates, the base of both rubrics, tools.json (which tools exist)
tests/                          unittest suite; tests/support.py builds a throwaway project
docs/adr/                       decisions: what, why, what was rejected
scenarios/                      whole-run tests of miji's own skills (harness in lib/, projects/, <skill>/; runs/ is ignored)
experiments/                    trials of miji by hand
```

## Rules for a change

- **Python 3 standard library only.** No packages.
- **Test first.** Write the failing test, see it fail, then write the code. Run the whole suite before you finish:
  ```bash
  python3 tests/run.py            # every test file in parallel; about a minute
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

A skill's text is what an agent will do in someone else's project, so a change to it needs evidence. Name the problem the change fixes, and add a test case for it (see `skills/miji/references/test-and-tune.md`). A maintainer runs the before-and-after before merging, because the runs cost tokens and cannot run in free automated checks. The results go in the changelog entry for the release. See `docs/adr/0005`.

miji's own six skills have scenarios (`scenarios/README.md`): whole runs with a scripted person, confined to throwaway projects. `python3 scenarios/run.py check` is free and runs with the unit tests. A change to a miji skill's text names the problem and adds or updates a scenario; a maintainer runs that skill's scenarios before and after with the same models and puts the output of `run.py results` in the release's changelog entry. No scenario has been run in a real session yet: do the first checks at the top of that README before relying on one.

## Review

Each piece of work is reviewed by someone who did not write it. The reviewer runs the suite, tries to break what is new, and breaks the code on purpose to see whether the tests notice. Findings are fixed, and the fixes are reviewed.

## Status

miji is not released. Several decision records are marked "not yet implemented"; check a record's status line before relying on it.
