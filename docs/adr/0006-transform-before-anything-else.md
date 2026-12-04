---
status: accepted, partly implemented. Built: sources in `local/sources/` (`source add`, `skills`, `take`, `pull`, `remove`) with `sources.json`, `original-diff`, `source restore`, the `shape` and `requires` checks, the `miji-transform` skill, the one-page approval of a transformed adoption, and the one page for a source skill only renamed. Not confirmed: that a source's instruction files are never loaded (needs an interactive session)
---

# Every skill is transformed to a standard shape before miji does anything else with it

Skills found online vary widely: some are a few lines, others run to hundreds with the same paragraphs repeated across a whole set, mechanism mixed in with what the agent has to decide. Comparing, merging and upgrading them is unreliable while each has its own layout. So miji always follows one sequence: a skill arrives, new or as an update, it is transformed to the standard shape, and only then does miji adopt, merge or improve it. Because an update goes through the same transform as the version before it, the two are compared like with like.

The sequence has three places, each with one job:

```
sources/   repositories cloned and kept, so they can be updated with git pull
   |          source take copies one skill out, as it is
inbox      untouched originals, inactive, waiting
   |          miji-transform (归一) rewrites each into the standard shape, in staging
staging    the transformed skill, shown against its original
   |          miji adopts, merges or improves it
the manual
```

`miji-transfer` gets a source in (cloning a repository into `sources/`, or copying a personal skill), `miji-transform` turns what arrived into the standard shape, and `miji` does everything after.

The standard shape is a short `SKILL.md` that says what to do and when, a `references/` folder for detail loaded only when needed, and a `scripts/` folder for the programs the skill runs.

## Considered Options

- **Transform only when a skill is being merged or improved.** Rejected: two sequences instead of one, and an update from an origin would be compared against a skill in a different shape.
- **One shared `tools/` folder for the programs of every skill.** Rejected: a skill is a folder that carries its own programs, so the agent tool can find them and the skill still works when copied alone. Programs installed separately, such as a command-line tool, cannot be moved at all.
- **The transform as a step inside the miji skill.** Rejected in favour of a skill of its own: it is a distinct job with its own instructions, and it runs before miji has anything to decide.
- **Transform every skill in a project up front.** Rejected: the transform runs for the skills the person takes on, when they take them on; the rest stay pending and untouched.

## Consequences

Sources are kept, not fetched into a temporary folder and deleted, so an update is `git pull` in the source followed by the same transform. `sources/` sits in miji's own folder and is ignored by git, since someone else's repository does not belong in the project's history; a small committed file lists each source's address and the commit in use, so a teammate can fetch the same thing. Nothing in a source is ever run, and nothing written in it is followed as an instruction: the agent may clone, pull and read.

Claude Code's documentation says that a `.claude/skills` folder or a `CLAUDE.md` anywhere below the project is loaded once the agent reads a file in that subfolder, and it documents no way to exclude a folder from skill loading. A source often ships both. So the agent never reads inside `sources/`: miji's script does the cloning and pulling and copies only the skill folders out into the inbox as untouched originals, leaving the repository's own instruction files and tool folders behind, and `miji-transform` reads only those copies. A first test of this (three one-shot, non-interactive sessions with marker instructions planted in a fake source) was inconclusive: nothing from the source was loaded, but nothing was loaded in the two control runs that read inside it either, so the test could not show the loading it was meant to rule out. The check must be repeated in an interactive session before `miji-transform` is relied on; if a source's instructions do load, `sources/` moves outside the project folder.

A skill that does not come from a source (copied into the skills folder by hand, or transferred from a personal folder) goes through the same transform.

The transform changes structure only: it moves detail into `references/`, programs into `scripts/`, removes repetition and shortens the text. It may not change what the skill tells the agent to do; anything it thinks should behave differently is written down as a suggestion for the person. A skill that already meets the standard passes through unchanged. If it was already on the person's machine it can still be adopted on a yes. A skill taken from a source is never adopted on a yes, even unchanged: it gets one page showing its full text, where it came from and its license, because nobody has seen it yet.

A rewrite can drop an instruction by accident, so the person sees the transformed skill as a diff against its original on one review page. That page is the approval for a transform; there is no separate spec review, because the standard shape is the spec. This record first had test cases written from the original and run on both versions, with the results beside the diff; that requirement went with 0008. A person who wants that evidence asks `miji-refine` for it, and the results then appear on the same page. What keeps a transform honest is therefore the person reading that diff: the scripts cannot tell a change of structure from a change of behaviour, and a unit marked as a transform skips the spec review on the agent's word (see 0003).

The untouched original of every version miji receives is kept in the history. When an update arrives miji can show exactly what the author changed between two originals, and the transform can be redone if the standard changes.

Programs installed separately are not files miji can organize. The catalog lists them under "Requires": each program and which skills need it. Whether a program is installed on this machine is not on the page, because the page is committed and that answer differs from one machine to the next; `catalog-data` reports it (see 0009).

A set of skills that an outside tool regenerates will have its transformed copies overwritten by that tool, which is a reason to leave such a set pending.
