---
name: miji-cleanse
description: Find the skills in the current project that are not really being used, from a log of actual skill calls, and archive the ones the user agrees to drop. Also turns that usage log on or off. Use when the user wants to cleanse, detox, prune or declutter their project skills, asks which skills they actually use or never use, or wants to start or stop tracking skill usage (淬炼). Not for merging overlapping skills (miji) or for personal skills, which it never touches.
---

# miji-cleanse (淬炼)

淬炼 is tempering: quenching the blade to drive out its impurities, so that what remains is harder. A manual full of techniques nobody practises is harder to use. This skill finds the project skills that are not earning their place, from evidence instead of guesswork, and clears out the ones the person agrees to drop.

It is a companion to the miji skill. TOOL is `../miji/scripts/organizer.py` relative to this skill's own folder; if it is missing, say miji must be installed beside this skill, and stop. PROJECT, LIVE and HOME mean what they mean in miji, and come from where it is installed: miji's folder is `LIVE/miji`, LIVE is `PROJECT/DOTDIR/skills/` (DOTDIR being `.claude`, `.agents` or `.opencode`), HOME is its sibling `PROJECT/DOTDIR/miji/`. Never create, edit, move or delete anything in a personal folder (`~/.claude/`, `~/.config/opencode/`, `~/.agents/`).

## Part of miji

This skill is one part of miji, which has a single purpose: keeping this project's skills organized and understood by the person who owns them. Three rules hold in every part.

- **The person decides.** For every decision that is theirs to make, ask one question at a time and give your recommendation with it. Settle by reading the files whatever can be settled that way. Keep asking until no question is open and they have no doubt left; an unsure answer is another question, not a yes.
- **Approved on the review page before anything changes.** Once the decisions are made, write them up as a spec, show it on the review page, and take comments until the person approves it there. Only then change a live skill. Where text is rewritten, the miji skill adds a second review of the exact diff. A cleanse is what miji calls an archive unit: it only moves folders, so one approved spec review is the whole gate. (miji's other exceptions, a simple adoption and a restore of a version an approved unit left, unchanged, need a yes in chat; nothing here is either. A skill archived here can come back later through a restore in the miji skill: one that was in the manual on a yes in chat, a pending one as `miji-<name>` through both reviews.)
- **The manual stays readable.** A run is not finished until `HOME/CATALOG.md` and the changelog show what changed, in the formats in the miji skill's `references/records.md`, and you have told the person where to read them. If the catalog does not exist yet, load the miji skill and build it first.

## The usage log

Evidence comes from `HOME/usage.jsonl`: one appended line per skill use, holding the time and the skill name. Lines are only ever added.

The log is written by a script, `log_use.py` in miji's `scripts/` folder. Every editable skill in the project is logged, whatever its name and however it got there; the exceptions are miji's own five, which are never modified and never candidates, and linked skills, which cannot be edited in place. Each logged skill carries one marked line just under its frontmatter telling the agent to run that script with the skill's name when the skill is used. The script prints nothing, so a use costs one short command and no output. Never write to the log by hand and never read it into context; ask TOOL for a summary.

Logging is on for a skill when the scan shows `logs_usage: true` for it:

```bash
python3 TOOL scan --home HOME --live LIVE
```

If no skill has it, logging is off. Explain the paragraph above in two sentences, say that turning it on adds one line to each project skill's `SKILL.md`, and ask first. Then:

```bash
python3 TOOL stamp --live LIVE
python3 TOOL scan --home HOME --live LIVE --record
```

`stamp` is safe to repeat: it adds the line where it is missing, corrects it where the skill was renamed, and leaves the rest of each file alone, keeping its line endings. It lists what it skipped and why under `skipped`: miji's own skills, linked skills, a skill with no frontmatter, and one whose name is not a valid skill name (the name goes into a shell command, so it is not trusted). Tell the person the skipped ones are not counted; `usage` reports them as `not-logged` rather than `unused`.

People also drop skills straight into LIVE without going through miji. Those have no logging line until `stamp` runs again, so when the scan shows an editable live skill (not one of miji's own) with `logs_usage: false` while others have it, run `stamp` before judging anything, and expect that skill to come back `too-new`. `stamp --remove` takes the line out of every skill and leaves the log in place.

Tell the person that the log is one person's usage on one machine, so they may prefer to add `HOME/usage.jsonl` to `.gitignore`. Do not edit `.gitignore` unasked.

Logging starts from the moment it is turned on. With no history there is nothing to cleanse yet: say when it is worth coming back (after the window below), and stop.

## Steps

1. **Get the summary.**

   ```bash
   python3 TOOL usage --home HOME --live LIVE --days 30
   ```

   Use a different `--days` if the person names a period. Each live skill comes back with `calls`, `calls_in_window`, `days_since_last_call`, `days_since_changed` and a `verdict`:

   | Verdict | Meaning | What to do |
   | --- | --- | --- |
   | `unused` | Existed for the whole window, never called in it | Candidate to archive |
   | `used` | Called in the window | Keep; mention the count |
   | `too-new` | Added or edited within the window | Too early to judge; leave |
   | `log-too-short` | The log covers less than the window | Report counts so far, propose nothing |
   | `no-log` | No usage recorded at all | Logging is off or just started |
   | `not-logged` | The skill has no logging line (linked, skipped by `stamp`, or not stamped yet) | Its count means nothing; never a candidate on usage alone |
   | `protected` | The miji skills themselves (miji, miji-transfer, miji-cleanse, miji-cultivate, miji-forge) | Never a candidate; their counts are for information |

   `not_in_project` lists logged names that match no live skill, usually ones since renamed or archived.

2. **Report.** Show a short table of every live skill, most used first, then the candidates. Before proposing anything, weigh what the log cannot see:

   - It counts a use only when the agent ran the logging line, so counts can run low; treat zero over a long window as strong evidence and small differences between skills as noise.
   - Usage by teammates or on other machines is missing unless they share this log.
   - Some skills are rare by nature and still worth keeping: releases, migrations, incident response, yearly chores. Ask about these instead of assuming.
   - A skill that is called and then abandoned every time still counts as used. If the person says a skill is called but unhelpful, treat that as a candidate too.
   - A skill barely used may be losing to a similar one. If two skills cover the same job and one takes all the calls, suggest a merge through miji instead of an archive.

3. **Ask.** Take the candidates one at a time: give the evidence, your recommendation, and what they would lose (the requests that skill answers, and whether another skill covers them). The decisions are theirs: archive or keep, and for a keep, whether anything should change so it gets used (a sharper description, a merge through miji). Nothing is archived without a clear yes for that skill; if they hesitate, keep it and say it can be looked at again next time.

4. **Spec and review.** Write `HOME/staging/cleanse-<date>/SPEC.md`: for each skill decided on, its name, the usage numbers, what it was for, the decision (archive or keep) and the person's reason, and for each archive how to restore it. Beside it write `HOME/staging/cleanse-<date>/UNIT.json` with the kind and the skills to archive, `{"kind": "archive", "remove": ["<skill>", "<other skill>"]}`; `apply` takes the list from this file, so it has to be on the page the person approves. Show both on the review page and handle the feedback as the miji skill describes under "3. Review gate one: the spec" and "4. Handling feedback":

   ```bash
   python3 TOOL review --home HOME --id cleanse-<date> --round 1 --wait \
     --title "Spec: cleanse unused skills" \
     --doc "Spec" HOME/staging/cleanse-<date>/SPEC.md \
     --doc "Unit" HOME/staging/cleanse-<date>/UNIT.json
   ```

   Archive nothing until the page comes back `DECISION: approved` with no general note left open. If a second cleanse is needed on the same day, give it a new id (`cleanse-<date>-2`); an applied review cannot be used again.

5. **Archive.** Archive every skill the approved spec archives in one `apply`:

   ```bash
   python3 TOOL apply --home HOME --live LIVE --id cleanse-<date> --review cleanse-<date>
   ```

   It checks the approval and that the spec and `UNIT.json` are unchanged since the page was built, then writes one history entry, whose name (`<UTC timestamp>-cleanse-<date>-<suffix>`) it prints, under `HOME/history/`, holding a checked copy of each skill under `before/skills/` before taking it out of LIVE, and moves the spec, `UNIT.json` and the review into that entry too. It refuses miji's own skills and git submodules. A symlinked skill is copied into the entry and only unlinked, its target left where it is and recorded in the entry; tell the person where it really lives. Then:

   - Write a changelog file named after the entry `apply` printed, of type `archived`, in the format in the miji skill's `references/records.md`, with the usage numbers as the reason, the round the spec was approved in, and how to bring a skill back (a restore from this entry).
   - Update `HOME/CATALOG.md`: move the entry to the "Archived" section with the date, the reason and the history entry, and adjust the counts.

   Then record the new state:

   ```bash
   python3 TOOL scan --home HOME --live LIVE --record
   ```

6. **Finish.** Say what was archived, which history entry holds it, how one comes back (a restore through the miji skill: on a yes if it was in the manual, through both reviews as `miji-<name>` if it was pending), what was kept and why, and where the updated catalog and the new changelog entries are. If nothing was archived, the catalog needs no change; say so.
