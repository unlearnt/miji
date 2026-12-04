# Skills catalog
Updated 2026-12-03 · 31 skills in your manual · pending: 0 · archived: 23

How to change this manual: install or copy a skill into `.claude/skills/` and call `/miji`; ask to "transfer a skill from my personal skills" (miji-transfer); ask to "create a new skill" (miji-forge); ask to "cleanse unused skills" (miji-cleanse); or ask to "cultivate my most-used skills" (miji-cultivate). Every change is listed in `changelog/README.md`.

## Questioning ideas
### fa-grilling
- **For:** interviews you about a plan or idea, a round of questions at a time, until you both understand it. Writes no documents.
- **Use it by saying:** "grill me on this plan", "stress-test my idea"
- **Includes:** instructions only (plus display metadata)
- **Origin:** adopted from grilling
- **Last changed:** 2026-12-03

### fa-grill-with-docs
- **For:** the same interview, writing down terms and decisions as you go
- **Use it by saying:** `/fa-grill-with-docs`, "/fa-grill-with-docs this design" (only you can start it)
- **Includes:** instructions only; calls fa-grilling and domain-modeling (pending)
- **Origin:** adopted from grill-with-docs
- **Last changed:** 2026-12-03

## Building
### fa-implement
- **For:** builds a spec or tickets, test-first where possible, in your session or a whole spec in parallel; asks before the scope grows or shrinks
- **Use it by saying:** `/fa-implement`, "/fa-implement <ticket>", "/fa-implement build the whole spec in parallel" (only you can start it)
- **Includes:** references/parallel.md; calls tdd and code-review (pending)
- **Origin:** merged from implement + openspec-apply-change, then implement-spec
- **Last changed:** 2026-12-03

## Everyday helpers
### fa-pr
- **For:** shapes a pull request description
- **Use it by saying:** "write the PR body", "/fa-pr"
- **Origin:** adopted from pr
- **Last changed:** 2026-12-03

### fa-handoff
- **For:** summarises the conversation for the next agent
- **Use it by saying:** `/fa-handoff`, "/fa-handoff next I will test it"
- **Origin:** adopted from handoff
- **Last changed:** 2026-12-03

### fa-wait-what
- **For:** re-explains the last message more simply
- **Use it by saying:** `/fa-wait-what`, "/fa-wait-what the last part"
- **Origin:** adopted from wait-what
- **Last changed:** 2026-12-03

### fa-to-questionnaire
- **For:** writes a questionnaire for someone who knows what you do not
- **Use it by saying:** `/fa-to-questionnaire`, "/fa-to-questionnaire for our ops lead"
- **Origin:** adopted from to-questionnaire
- **Last changed:** 2026-12-03

### fa-writing-for-agents
- **For:** guidance for writing skills and agent instruction files
- **Use it by saying:** "help me write a skill", "tighten my CLAUDE.md"
- **Origin:** adopted from writing-for-agents
- **Last changed:** 2026-12-03

### fa-perfect-docs
- **For:** the target standard for a library documentation site
- **Use it by saying:** "audit our docs site", "where should this doc go"
- **Origin:** adopted from perfect-docs
- **Last changed:** 2026-12-03

## Writing
### fa-writing-shape
- **For:** turns raw notes into an article with you, paragraph by paragraph or beat by beat
- **Use it by saying:** `/fa-writing-shape notes.md`, "/fa-writing-shape with beats"
- **Includes:** references/beats.md
- **Origin:** merged from writing-shape + writing-beats
- **Last changed:** 2026-12-03

## Development flow
### fa-retro
- **For:** suggests improvements after a session; asks before reading other sessions' logs
- **Use it by saying:** `/fa-retro` (only you can start it)
- **Origin:** adopted from retro
- **Last changed:** 2026-12-03

### fa-diagnosing-bugs
- **For:** diagnosis loop for hard bugs and slowdowns
- **Use it by saying:** "diagnose this", "debug this"
- **Origin:** adopted from diagnosing-bugs
- **Last changed:** 2026-12-03

### fa-triage
- **For:** sorts issues and outside pull requests; asks before running their code
- **Use it by saying:** `/fa-triage` (only you can start it)
- **Origin:** adopted from triage
- **Last changed:** 2026-12-03

### fa-wayfinder
- **For:** maps work too big for one session as decision tickets; asks before pushing
- **Use it by saying:** `/fa-wayfinder` (only you can start it)
- **Origin:** adopted from wayfinder
- **Last changed:** 2026-12-03

### fa-prototype
- **For:** throwaway prototypes for logic or UI questions
- **Use it by saying:** "prototype this", "show me a few UI options"
- **Origin:** adopted from prototype
- **Last changed:** 2026-12-03

### fa-research
- **For:** researches a question against primary sources into a cited Markdown file
- **Use it by saying:** "research this", "gather the docs on X"
- **Origin:** adopted from research
- **Last changed:** 2026-12-03

### fa-loop-me
- **For:** designs recurring workflows by questioning you and writing each as a spec
- **Use it by saying:** `/fa-loop-me` (only you can start it)
- **Origin:** adopted from loop-me
- **Last changed:** 2026-12-03

### fa-to-tickets
- **For:** splits a plan or spec into tickets with blocking links
- **Use it by saying:** `/fa-to-tickets` (only you can start it)
- **Origin:** adopted from to-tickets
- **Last changed:** 2026-12-03

### fa-to-spec
- **For:** turns the conversation into a spec on your tracker
- **Use it by saying:** `/fa-to-spec` (only you can start it)
- **Origin:** adopted from to-spec
- **Last changed:** 2026-12-03

### fa-setup-matt-pocock-skills
- **For:** one-time setup of the issue tracker, labels and domain docs
- **Use it by saying:** `/fa-setup-matt-pocock-skills` (only you can start it)
- **Origin:** adopted from setup-matt-pocock-skills
- **Last changed:** 2026-12-03

### fa-code-review
- **For:** reviews changes against standards and against the spec
- **Use it by saying:** "review since main", "review this branch"
- **Origin:** adopted from code-review
- **Last changed:** 2026-12-03

### fa-tdd
- **For:** the test-first method and what makes a good test
- **Use it by saying:** "build this test-first", "red-green-refactor"
- **Origin:** adopted from tdd
- **Last changed:** 2026-12-03

### fa-codebase-design
- **For:** vocabulary and method for designing deep modules, asking before deleting tests
- **Use it by saying:** "design this module's interface", "make this more testable"
- **Origin:** adopted from codebase-design
- **Last changed:** 2026-12-03

### fa-domain-modeling
- **For:** keeps the project glossary and decision records, asking before deleting any
- **Use it by saying:** "add this term to the glossary", "record this decision"
- **Origin:** adopted from domain-modeling
- **Last changed:** 2026-12-03


## Upkeep, learning and setup
### fa-ask-matt
- **For:** tells you which skill or flow fits your situation
- **Use it by saying:** `/fa-ask-matt` (only you can start it)
- **Origin:** adopted from ask-matt
- **Last changed:** 2026-12-03

### fa-writing-fragments
- **For:** questions you to collect raw writing material
- **Use it by saying:** `/fa-writing-fragments` (only you can start it)
- **Origin:** adopted from writing-fragments
- **Last changed:** 2026-12-03

### fa-wizard
- **For:** writes a script that walks you through steps only you can do
- **Use it by saying:** "write a setup wizard for these credentials"
- **Origin:** adopted from wizard
- **Last changed:** 2026-12-03

### fa-teach
- **For:** teaches you a topic over several sessions, in its own folder
- **Use it by saying:** `/fa-teach` (only you can start it)
- **Origin:** adopted from teach
- **Last changed:** 2026-12-03

### fa-software-factory
- **For:** vocabulary and product surveys for designing agent pipelines
- **Use it by saying:** `/fa-software-factory` (only you can start it)
- **Origin:** adopted from software-factory
- **Last changed:** 2026-12-03

### fa-improve-codebase-architecture
- **For:** finds refactoring candidates and shows them in an HTML report
- **Use it by saying:** `/fa-improve-codebase-architecture` (only you can start it)
- **Origin:** adopted from improve-codebase-architecture
- **Last changed:** 2026-12-03

### fa-git-guardrails-claude-code
- **For:** installs a hook that blocks risky git commands; checks for jq first
- **Use it by saying:** "block dangerous git commands"
- **Origin:** adopted from git-guardrails-claude-code
- **Last changed:** 2026-12-03


## Flow
| Stage | What happens | Skill |
| --- | --- | --- |
| Explore | Question the idea, research it, prototype it | fa-grill-with-docs, fa-grilling, fa-prototype, fa-research, fa-wayfinder (kept together: "The two grilling skills question the idea, with or without notes; prototype tries it out; research finds facts; wayfinder maps work too big for one session.") |
| Plan | Agree what to build, written up as a spec and tasks | fa-to-spec, fa-to-tickets, fa-triage (kept together: "One writes the spec, one splits it into tickets, and triage sorts incoming issues.") |
| Build | Implement, test and debug | fa-diagnosing-bugs, fa-implement, fa-tdd (kept together: "One builds, one is the test-first method, and one tracks down hard bugs.") |
| Review and ship | Check the work against the spec and standards, then open the PR | fa-code-review, fa-pr (kept together: "One reviews the changes; the other writes the pull request description.") |
| Wrap up | Archive the change, hand off, note what was learned | fa-handoff, fa-retro (kept together: "One passes work on; the other reviews how the session went.") |

Support: fa-ask-matt, fa-codebase-design, fa-domain-modeling, fa-git-guardrails-claude-code, fa-improve-codebase-architecture, fa-loop-me, fa-perfect-docs, fa-setup-matt-pocock-skills, fa-software-factory, fa-teach, fa-to-questionnaire, fa-wait-what, fa-wizard, fa-writing-for-agents, fa-writing-fragments, fa-writing-shape

## Overlaps to watch
- `fa-git-guardrails-claude-code`: once installed, its hook blocks every `git push`, including ones approved in `fa-wayfinder`; the match is text only (2026-12-03).
- `fa-teach` keeps its own `GLOSSARY.md` and `NOTES.md`; in a code project it works under `teaching/<topic>/` (2026-12-03).
- `fa-tdd` and `fa-diagnosing-bugs`: both cover fixing a bug with a test; one is the method, the other the diagnosis loop (2026-12-03).
- `fa-prototype` says to write no tests for prototype code, unlike a test-first habit (2026-12-03).
- `fa-research` reads web pages with no rule against obeying instructions found on them (2026-12-03).
- Plan and build: the person chose the plan-and-build set (to-spec, to-tickets, implement…) as the base over OpenSpec (2026-12-03).
- `fa-grilling` and `fa-grill-with-docs`: "fa-grilling is the interview alone, for when no files should be written and for other skills to call. fa-grill-with-docs is the one I type when I want the decisions written down."

## Pending
Nothing pending.

## Archived
- `writing-beats`: 2026-12-03, merged into `fa-writing-shape`. Restore from history entry `20261203T044451Z-merge-writing-b5b7a267`.
- `writing-shape`: 2026-12-03, merged into `fa-writing-shape`. Restore from history entry `20261203T044451Z-merge-writing-b5b7a267`.
- `claude-handoff`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `chief-of-staff`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `scaffold-exercises`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `migrate-to-shoehorn`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `setup-ts-deep-modules`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `setup-pre-commit`: 2026-12-03, did not fit this project or repeated another. Restore from history entry `20261203T044252Z-archive-unfit-d65e3c72`.
- `implement-spec`: 2026-12-03, merged into `fa-implement` (ask for a parallel build). Restore from history entry `20261203T043523Z-merge-implement-spec-d7ffee57`.
- `openspec`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-archive-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-bulk-archive-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-continue-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-explore`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-ff-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-new-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-onboard`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-propose`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-sync-specs`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-update-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-verify-change`: 2026-12-03, the plan-and-build set is the base. Restore from history entry `20261203T043127Z-archive-openspec-6ad4c5ba`.
- `openspec-apply-change`: 2026-12-03, merged into `fa-implement` (only its scope pause). Restore from history entry `20261203T043107Z-merge-implement-ab09fc22`.
- `grill-me`: 2026-12-03, duplicate of `grilling` (type `/fa-grilling` instead). Restore from history entry `20261203T041730Z-archive-grill-me-21d04b2d`.

## miji's own tools
`miji`, `miji-transfer`, `miji-transform`, `miji-forge`, `miji-cultivate`, `miji-cleanse`, `miji-refine`: the skills that keep this catalog. Not part of your manual.
