# Restore

Read when the person wants an earlier version back. MIJIDIR, LIVE, PY and TOOL mean what they mean in `../SKILL.md`; the review pages are in `review-and-apply.md`.

There is no undo. Find the entries that touched the skill, show the recorded version beside the current one, and ask which parts the person wants back. What comes back is a new unit, appended to the history.

```bash
PY TOOL history --home MIJIDIR --skill <name>      # entries that touched it, newest first
PY TOOL history --home MIJIDIR --entry <entry>     # one entry's record and files
PY TOOL restore --home MIJIDIR --live LIVE --entry <entry> --skill <name> --side <before|after>
```

`restore` stages the version as a unit of kind `restore` and says whether it needs review. The kind covers every restore; `improvement` is only for a skill in the manual now.

- A version an approved unit put in the manual, unchanged: one yes in chat.
- Anything else (some parts only, changed after staging, a version recorded only by an observed hand edit, or one never in the manual): both reviews.
- A version from before the skill joined the manual is staged as `fa-<name>` and joins the manual as an adoption would, after both reviews.
- A restore taken through both reviews needs a `SPEC.md` you write in its staging folder (what comes back, from which entry, and why); `restore` does not write one. `restore` refuses a name that is one of miji's own and warns when it would replace a live skill.
