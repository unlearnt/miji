---
status: accepted, implemented
---

# The catalog is written by a script; the agent supplies only the words

The catalog used to be written by the agent. A script printed the facts and the skill text said to update only the entries that changed. It is now written whole by a script after every applied unit and batch, from the history, the skills folder, the flow and the scan. The agent supplies what a script cannot know: for each skill one line on what it is for, one on how to ask for it, and its group, plus the few reasons the history does not hold. Those words are kept in `catalog-notes.json`, committed with the manual, and set through a command. `CATALOG.md` is never edited by hand; an edit is gone after the next unit.

## Why

The third trial adopted `fa-implement` while the two skills it calls were still pending, so its entry read "calls tdd and code-review (pending)". Both were adopted later in the same run and the call in the skill file was rewritten correctly. The catalog entry stayed as it was, because the unit that adopted `tdd` did not change `fa-implement`'s entry in the agent's eyes.

Any rule of the form "also update the entries of what calls it" is one more thing to remember, and a weaker model forgets sooner. A fact that is derived every time cannot disagree with what it is derived from.

## Considered Options

- **Tell the agent to re-check the entries of rewritten callers.** Rejected: it fixes this case and leaves every other derived fact (origin, last changed, the counts, the flow table, pending and archived lists) open to the same drift.
- **Treat the catalog as the record and have other steps read it.** Rejected: the history is the record (see 0004). Reading a hand-written page as a source turns a stale line into a wrong decision.
- **Generate the words too.** Rejected: what a skill is for, said plainly for a person, is a judgment about its text.

## Consequences

Nothing reads `CATALOG.md` as a source of facts. Whether a pending skill has been checked, which used to be read from a note on the page, comes from the notes file and the render's output.

The page is the same on every machine: same history, files and notes, same bytes. Every piece of text it takes from a file or from what someone typed is flattened to one line and cannot open a heading, a table column or an HTML comment. It holds nothing that differs by machine, neither a path nor whether a required program is installed here.

A failure to write the catalog never fails or undoes an apply. It is reported, and the next apply or a run of the command writes the page again.

The words can still go out of date in meaning, for example after a merge changes what a skill does. The script cannot judge that. It lists a skill whose own history has moved on since its words were written, and a skill with no words yet, and the agent writes them. A rewrite of a skill's calls does not count as such a change.

The page is also written when a batch stops part way, with the members already applied, and when a change made by hand outside miji is recorded. Until it is recorded a manual skill whose folder was removed by hand is shown as missing and left out of the header's count, so the count agrees with the scan.
