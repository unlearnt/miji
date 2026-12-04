# Adopting a family

Read this when the scan shows pending skills that name each other (`names`). MIJIDIR, LIVE, PY and TOOL mean what they mean in `../SKILL.md`.

Renaming one skill of a set that calls itself by name breaks the others. Such a family is adopted together: the script renames every member and rewrites every reference between them, and the person sees every rewritten line on one page and approves once.

## When it fits

- Every member is pending, in LIVE or in the inbox, and is only renamed: nothing else in it changes. A member that needs other changes goes through its own unit first, or after. A family out of the standard shape is adopted by rename first, as a family; then each member is transformed (`miji-transform`) as an improvement.
- Gather the overlap evidence between the members and against each one's closest skills outside the family; the verdicts decide (`simple-adoption.md`, Overlap verdicts). A member that overlaps the manual is a merge, not a member.
- Local members need only the one page. A member taken from a source also shows its original and its origin record on that page; the page is built that way for you.
- Place every member on the flow first, if the project has one.

## Stage it

```bash
PY TOOL family stage --home MIJIDIR --live LIVE --batch <id> --skill <a> --skill <b> [...]
```

The members are applied in the order given. Each becomes an ordinary adoption under `MIJIDIR/staging/<id>-fa-<name>/`, renamed `fa-<name>` (its frontmatter `name:` is set). A member's old name is rewritten only where the mention is certainly the skill, in three zones:

| Zone | Where | Rewritten | Left as is, for example |
| --- | --- | --- | --- |
| project | every file outside skill folders and instructions files | only a path into the project's own skills folder that starts a word: `.claude/skills/code-review`, `./.agents/skills/…`, `.opencode/skills/…` (never in a URL, after `~/` or inside another folder) | `/build` in `.gitignore` or a Dockerfile; "the code-review skill" in a README |
| prose | Markdown in the members, the manual's skills and the instructions files, outside code blocks and frontmatter | that path; a slash command, bare or alone in backticks, after a word that invokes it (run, use, type, call, invoke, try, via; used, called, invoked or run by; "use /a, `/b` or /c" counts whole) and then followed by the end of the sentence, punctuation, or a word such as to, and, then, first, command ("Run /plan.", "use `/debug` to trace"); in backticks also as the whole of a list item, heading or table cell (sentence punctuation other than a colon after it allowed: "- `/plan`.", never "- `/plan`:"), in bold at the start of one ("- **`/plan`** plans the work"), or named a command or skill ("the `/plan` command"); never with a path word such as WORKDIR, mount or cd on the line, or after `GET`, `POST` or `curl`; "the code-review skill" and "the `plan` skill"; a name with a hyphen in backticks (`` `code-review` ``); a name given to the Skill tool (`call the Skill tool with "plan"`); a sibling's `../plan/SKILL.md` that climbs exactly out of the skill (also in code); the skill's own heading when it is exactly the name (`# plan`, not the title `# Plan`) | "then code-review runs" (a bare name); "Output goes to /build", "Results land in `/build`", "lives at `/code-review`" and "use /debug for traces" (listed as likely); `` `npm run code-review` `` (inside a code span); names inside a quoted citation of another repository at a commit |
| code | fenced code blocks, and every other file of a skill folder (scripts, YAML, JSON) | only that path, and a sibling's `../plan/SKILL.md` that climbs exactly out of the skill | `code-review --ci`; `shutil.which('code-review')` |

Frontmatter (`description`, `allowed-tools`, anything but `name:`) is never rewritten, and names differing only in letter case are left. Edits to files outside the members are staged under the last member, so they land once every new name exists. Git-ignored and build folders are not searched. The command checks every member before it writes anything, and checks what it wrote as `apply` will; it refuses when two members would get the same name, a new name is taken, or a member holds a link.

Read what it prints:

- `members[].rewritten` and `edits[].rewritten`: every rewritten line. `members[].calls_to_gone`: calls left to names that are gone (nothing live answers to them); tell the person which.
- `left_as_is`: every other mention, by file, each line with its zone and `likely`: probably the skill all the same (a name with a hyphen in prose or frontmatter, a slash form, a one-word name alone in backticks, `Skill(plan)`). Mentions in ordinary project files are never marked likely. The likely lines are shown first, across all files, a few per file; `count` says how many in all, and `more` above 0 means read the file for the rest. A one-word name (`plan`, `debug`) is mostly an ordinary word: expect many mentions, nearly all to be left.
- `not_read`: files that name a member but are too large or not UTF-8 text. `not_searched`: the folders skipped, with how many files each holds.
- `not_editable` and `not_changed`: calls no unit may change (a tool's own folder such as `.claude/CLAUDE.md`, another tool's skills folder, a pending skill that is a link, git-ignored or came back): tell the person which lines still use the old names.

Before you build the page you may change the staged copies and edits in two ways only: put back the old text of a rewrite that is wrong, or, in a member, any skill in LIVE or an instructions file (not frontmatter, not any other file), replace a whole-word old name with that member's new name where the rule left a real reference (an edit to a file not yet edited goes under the last member). The page lists every rewrite you added as "added by the agent", so the person sees which ones were your judgement; that includes a program name or URL you rewrite inside a member's script, which the rule never touches. Nothing else may change.

The page also shows "Mentions left as they are" (the likely references, by file) and "Left for a follow-up" (references this batch cannot change: a frontmatter description naming a member, a mention in a project file such as a README). For each likely reference: add the rewrite where you may (above) and it is the skill; otherwise tell the person, who changes it by hand.

A pending skill outside the family that calls a member gets the same rewrites as an edit (`pending_callers`), shown in its own group on the page: it stays pending and keeps working, its frontmatter untouched. `may_belong` lists pending skills that name a member or are named by one: tell the person they may belong in the family; one that needs only the rename joins with one more `--skill`.

Then write `MIJIDIR/staging/<id>/OVERLAP.json`: one entry per member under its new name, its two (or three) closest skills outside the family, each `distinct`; and under `pairs`, the members you compared with each other. A pair that is not `distinct` but stays side by side because a merge would change what one does for callers outside the unit carries the person's `reason`. The page shows the pairs, and each member's entry keeps its own:

```json
{"members": {"fa-plan": {"closest": [{"skill": "fa-ship", "verdict": "distinct", "evidence": "<one line>"},
                                     {"skill": "other", "verdict": "distinct", "evidence": "<one line>"}]},
             "fa-code-review": {"closest": [...]}},
 "pairs": [{"skills": ["fa-plan", "fa-code-review"], "verdict": "partial", "evidence": "<one line>",
            "reason": "<why both are kept>"}]}
```

## One page, one approval

```bash
PY TOOL review --home MIJIDIR --id <id>-diff --batch <id> --round 1 --wait --title "Adopt together: <names>" \
  --summary "What changes: <names> renamed fa-<name>, and every place that calls them" "What is removed: nothing" "Look at: every rewritten line"
PY TOOL apply --home MIJIDIR --live LIVE --batch <id> --review <id>-diff
```

`--batch` puts everything on the page: CALLERS.md first (the likely mentions in callers, then the calls miji does not change), the batch, the overlap evidence, each member's UNIT.json and every file as a diff against its original, and each edit as a diff against the file it replaces. Tell the person which names they type change (`/plan` becomes `/fa-plan`), and for a member git ignores (`ignored_by_git`), that its text goes into the committed history.

`apply --batch` checks every member before it applies any; if a check fails, nothing is applied. Then each member is applied in order as its own history entry naming the batch, holding a copy of the page, its feedback and the batch's files. If applying stops part way (a disk error, a file that cannot be removed), the message says which members are applied and live, and what to do about the member it stopped at. If nothing of that member moved, fix what it names and run the same `apply --batch` again: the members applied already are skipped. If something of it moved, the batch cannot finish it: either finish that member by hand from its entry (`references/review-and-apply.md`, Apply), or stage the members not yet applied as a new family. Afterwards write the catalog lines it asks for (`records.md`, The catalog) and add one line per member to the changelog index.
