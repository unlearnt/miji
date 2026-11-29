# Changelog

miji's releases, newest first. A release is a git tag `vX.Y.Z` on this repository; `VERSION` holds the version the next release will carry. The maintainer decides when to release; nothing here is released until its section has a version and a date.

## The rule for each release's entry

miji holds itself to the rule it applies to a project's skills (`docs/adr/0005`). Each release's entry gives, for every skill whose text changed:

- **what changed**, in plain words;
- **the problem that prompted it**: the observation or the failing scenario;
- **the before-and-after results table** of that skill's scenarios, with the model that ran them;
- **any regression accepted by name**, with the reason, so nobody upgrades into a loss they were not told about.

Each release's heading is `## X.Y.Z` followed by anything (a date, say); `## vX.Y.Z` and `## [X.Y.Z]` are read too. `updates check --miji` picks the entries out by these headings, so a release without one cannot be shown. A change to the scripts alone gives what changed and that the unit tests pass. `updates check --miji` prints these entries between the installed version and the newest release, so a person upgrades on evidence.

## Unreleased

Not released. What miji does today:

### Keeping one manual

- Scans a project's skills folder and reports each skill as in the manual, pending, or new, with the skills that overlap with it.
- Adopts a pending skill into the manual as `fa-<name>`, on a yes in chat when nothing but its name changes, otherwise through a spec review and a diff review on a page the person approves.
- Merges overlapping skills into one, accounting for every job and rule of each one absorbed.
- Archives skills, notices a removed skill that came back, and repeats a standing answer for it when the person asked for that.
- Adopts skills that name each other together, renamed in one batch.
- Keeps a catalog the person can read, with each skill's origins, what it requires and the flow of stages.

### Bringing skills in

- Copies a skill from a personal skills folder, or keeps a git repository as a source and takes skills out of it as untouched originals, without ever running anything in it.
- Rewrites an arrived skill into the standard shape without changing what it does, and tests the rewrite against the original.
- Drafts a new skill with the person.
- Remembers where every skill came from (its origins) and, only when asked, checks each origin for something newer and brings one update into the inbox, showing what the author changed.

### Changing a skill safely

- Keeps an append-only history of every unit with its complete before and after, and restores any recorded version as a new unit.
- Runs a skill's test cases before and after a change, with held-out cases, and blocks a regression unless the person accepts it by name.
- Improves a skill from its observations through a loop with a budget the person agrees, judged on visible cases and checked once by a verifier the loop never sees, against an acceptance rubric the team can extend.
- Records observations and usage locally, only with the person's agreement, and never commits them.

### miji itself

- Installs per project with `install.sh`, which records the installed version and the address it came from; `updates check --miji` says whether a newer release is out.
- miji's own six skills are never changed inside a project.
