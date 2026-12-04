# The flow, and skills that come back

Read this on the first run, before placing a skill, when the person states a goal for the whole manual, or when the scan reports skills that came back. MIJIDIR, LIVE, PY and TOOL mean what they mean in `../SKILL.md`.

## The flow map

A manual has one flow: the stages the project's work goes through, in order, with the skill that does each. It lives in `MIJIDIR/flow.json`, which is committed like the history. A skill that is not a stage of its own (a utility used from several stages) is placed on `support`.

- **First run.** Propose the stages from what the project's skills do: a short id, a name, and one line on what happens there, in order. They are the first report's one question: a few lines of what was found, the stages as a short list, and "do these fit?". Show the groups (`../SKILL.md`, What a run does) only after the person confirms; the stages are their choice. Add each with the question you asked and their answer, as they said it (a plain "yes" is an answer):

  ```bash
  PY TOOL flow stage add --home MIJIDIR --live LIVE --id plan --name "Plan" --does "Agree what to build" --question "Do these stages fit?" --approved-in-chat "<their answer>"
  PY TOOL flow stage <rename|remove|move> ...   # --after ID or --first places a stage; every change takes --question and --approved-in-chat
  ```

- **Place each skill** before anything else is decided about it, the pending ones included (not a copy that came back: it is removed again, below): `PY TOOL flow place --home MIJIDIR --live LIVE --skill <name> --stage <id|support>`. A skill staged in an unfinished unit (a merge's new name) may be placed too. A renamed skill keeps its place; a skill a unit takes out drops off the map.
- **Read the map** with `PY TOOL flow show --home MIJIDIR --live LIVE`: the stages in order with the skills on each, `duplicates` (a stage holding two skills with no reason covering them), `gaps` (a stage with none), and `unplaced` (copies that came back are counted there until they are removed). The scan gives `counts.flow` and each skill's `stage`; take the numbers from there.

`apply` refuses an adoption, merge, improvement or restore whose skill is not placed once `flow.json` exists, and one that would leave a stage with two skills of the manual unless the person's reason covers exactly those skills; `flow place` refuses to put a skill of the manual beside another the same way. An archive needs no place.

## A stage with two skills

That is a duplicate to resolve, not a pair to keep apart:

1. Name which flow is the base, the one the manual already follows unless the person says otherwise, and say why in one sentence.
2. Ask the person to confirm.
3. Once the overlap evidence (`../SKILL.md`, Overlap check) shows what only the newcomer does, fold it in: a merge into the base skill, with the full path.
4. Archive the rest.

Keeping two is possible only as the person's explicit choice. Record their reason in their words: `PY TOOL flow keep-two --home MIJIDIR --live LIVE --stage <id> --reason "<their words>" [--skill <one about to be placed there>]`, which covers exactly the skills on that stage (and those named); or, for the unit that adds the second skill, `"keeps_two": {"<stage id>": "<their words>"}` in its UNIT.json, shown on its page (never on a yes in chat). A third skill, or a new pair after one of the two has gone, needs the person's reason again.

## The whole-manual check

When the person states a goal for the whole manual ("one flow", "no duplicates"), check the manual against itself without being asked again: run `flow show`, take each duplicate stage in turn (above), each gap (ask whether a skill should cover it or the stage should go), and each unplaced skill. Gather the evidence for each, then propose the units, in the order of the stages, not by how few references a skill has.

## Skills that come back

A tool that regenerates its own skills puts back what miji merged away, archived or renamed. The scan marks such a pending skill `returned: {entry, decision, unchanged}` and counts them in `counts.returned`. The first thing a run reports is what came back and what was done about it.

- **Unchanged.** Nothing new is decided, so it is removed again with no page. Stage an archive with `"returned": true` in its UNIT.json (`{"kind": "archive", "remove": [...], "returned": true}`), say what was decided last time ("`tdd` was merged into `fa-tdd` on <date>; it came back unchanged; remove it again?"), and on a yes apply with `--approved-in-chat "<their words>"`. The tool checks each skill against the version the history removed; the entry records what was decided before and that this repeats it.
- **Changed.** That is an update. Transform it (`miji-transform`), show what its author changed since the version that was removed (`PY TOOL original-diff --home MIJIDIR --live LIVE --returned <name>`), fold what is worth having into the skill it was merged into (or adopted as) as an improvement, with its reviews, then archive the copy on its page. If it was archived, or that skill is no longer in the manual (the scan's `decision` says so), ask the person which skill, if any, should take what is new; if none, archive the copy again on its page.

## Standing answers

When a regenerated set is first folded in or archived, ask once whether unchanged copies that come back should be removed without asking. If so, record the answer with their words:

```bash
PY TOOL standing add --home MIJIDIR --live LIVE --skill <name> [--skill <name> ...] --question "<the question you asked>" --approved-in-chat "<their answer>"
PY TOOL standing <list|remove> --home MIJIDIR --live LIVE [--skill <name>]
```

From then on, stage the archive as above and apply it with `--standing` instead of a question; afterwards tell the person the `report` line it prints, which names what was removed and `standing remove`, so they can undo the answer if they had put a skill back on purpose. The entry records the answer it relied on. A standing answer never covers a changed skill: `apply` refuses it, and the changed copy is an update. `MIJIDIR/standing.json` is committed.

Leaving a regenerated set pending on purpose stays possible, for a project that wants that tool's own flow; it is the fallback, not the default. Record why with `catalog-note --not-adopted` (`records.md`, The catalog).
