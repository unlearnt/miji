# Changelog

miji's releases, newest first. A release is a git tag `vX.Y.Z` on this repository; `VERSION` holds the version the next release will carry. The maintainer decides when to release; nothing here is released until its section has a version and a date.

## The rule for each release's entry

Each release's entry gives, for every skill whose text changed, what changed in plain words and the problem that prompted it. Evidence for miji's own text comes from trials on real skill sets (`experiments/`); how miji tests its own skills is open (see `docs/adr/0005`).

Each release's heading is `## X.Y.Z` followed by anything (a date, say); `## vX.Y.Z` and `## [X.Y.Z]` are read too. `updates check --miji` picks the entries out by these headings, so a release without one cannot be shown. A change to the scripts alone gives what changed and that the unit tests pass. `updates check --miji` prints these entries between the installed version and the newest release, so a person upgrades on evidence.

## Unreleased

Not released. What miji does today:

### Keeping one manual

- Scans a project's skills folder and reports each skill as in the manual, pending, or new, with the skills that overlap with it.
- Adopts a pending skill into the manual as `fa-<name>`, on a yes in chat when nothing but its name changes, otherwise through a spec review and a diff review on a page the person approves.
- Merges overlapping skills into one, accounting for every job and rule of each one absorbed.
- Archives skills, notices a removed skill that came back, and repeats a standing answer for it when the person asked for that.
- Adopts skills that name each other together, renamed in one batch.
- Leaves nothing calling a name a unit takes away: every rename rewrites its callers where the name is certainly the skill, shows each rewritten line on the page, and lists the mentions it cannot be sure of for the agent. Renames in the history are applied to a skill when it is staged. Prompted by a trial, where an adopted skill kept calling names that no longer existed.
- States the first overlap proposal as a guess, and gives a verdict only after following the calls between the skills. Prompted by a trial, where three skills that call each other were judged wrongly from their descriptions.
- Writes the catalog itself, whole, after every unit, from the history and the skills folder, with each skill's origins, what it requires and the flow of stages; the agent supplies only the words for each skill. Prompted by a trial, where a hand-written entry still said a called skill was pending after it had been adopted.
- Keeps no path on anyone's machine in anything committed: an origin outside the project is recorded by the kind of place and the folder's name, and a free-text origin holding such a path is refused.

### Bringing skills in

- Copies a skill from a personal skills folder, or keeps a git repository as a source and takes skills out of it as untouched originals, without ever running anything in it.
- Rewrites an arrived skill into the standard shape without changing what it does, and shows the rewrite beside the original.
- Drafts a new skill with the person.
- Remembers where every skill came from (its origins) and, only when asked, checks each origin for something newer and brings one update into the inbox, showing what the author changed.

### Changing a skill safely

- Keeps an append-only history of every unit with its complete before and after, and restores any recorded version as a new unit.
- Changes a skill with the person, at their request, from its observations, from an update to where it came from, or from a skill found outside, through the spec and the diff the person approves.
- Testing a skill is a separate skill, `miji-refine` (精炼), that runs only when the person asks: it writes test cases with them, runs them before and after a waiting change, and shows the table. It measures and never changes a skill. Its results are shown beside a waiting change's diff; no change waits on them, and none is refused for lack of them.
- One job each: `miji-forge` creates a new skill, `miji-cultivate` makes every change to an existing one (at the person's request, from its observations, from an update or from a skill found outside), and `miji-refine` measures. The automatic improvement loop is removed, with its verifier, held-out cases and acceptance rubric: a person who wants to tune a skill changes it through `miji-cultivate` and measures it with `miji-refine`.
- Records observations and usage locally, only with the person's agreement, and never commits them.

### miji itself

- Installs per project with `install.sh`, which records the installed version and the address it came from; `updates check --miji` says whether a newer release is out.
- miji's own seven skills are never changed inside a project.
- A review page built before this version that shows an executable file must be built again once, because the page record now also holds which shown files are executable.
