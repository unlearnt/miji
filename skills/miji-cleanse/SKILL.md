---
name: miji-cleanse
description: Find the skills in the current project that are not really being used, from a log of actual skill calls, and archive the ones the user agrees to drop. Use when the user wants to clean up, prune or declutter their project skills, or asks which skills they actually use or never use (淬炼). Not for merging overlapping skills (miji) or for personal skills, which it never touches.
---

# miji-cleanse (淬炼)

淬炼 is tempering: quenching the blade to drive out its impurities, so that what remains is harder. A manual full of techniques nobody practises is harder to use. This skill finds the project skills that are not earning their place, from evidence instead of guesswork, and archives the ones the person agrees to drop.

## Part of miji

This skill takes skills out only through the miji skill's `apply`, as an archive unit: no text is written, so one approved review of the list is all it needs. Ask one question at a time with your recommendation. Archived skills stay in the history and can come back through a restore in the miji skill; the catalog (`MIJIDIR/CATALOG.md`) lists them.

TOOL is `../miji/scripts/organizer.py` relative to this skill's folder; if it is missing, say miji must be installed beside this skill, and stop. PY, LIVE, MIJIDIR and PROJECT mean what they mean in the miji skill: LIVE is the skills folder miji is installed in, MIJIDIR the `miji` folder beside it, PROJECT the folder holding both, PY whichever of `python3`, `python` or `py -3` runs Python 3. Never create, change or delete anything under `~/.claude/`, `~/.config/opencode/` or `~/.agents/` (the miji skill's rule); the tool refuses, and a refusal is not to be worked around.

## The usage log

Evidence comes from `MIJIDIR/local/usage.jsonl`: one line per skill use, with the time and the skill's name, kept on this machine and never committed. Each logged skill carries one marked line just after its frontmatter telling the agent to run miji's logger with the skill's name; the logger prints nothing. Every editable skill in the project is logged except miji's own seven (never modified, never candidates) and linked skills. Never write the log by hand or read it into context; ask TOOL for a summary.

Logging is on when the scan shows `logs_usage: true` for skills. The miji skill asks the person about it once on each machine and turns it on with its `logging` command; this skill only reads the log. If logging is off, say so, and say how to turn it on: ask miji to turn on usage logging (it explains what that does and asks first). The line runs a POSIX shell command and `python3`; where either is missing, as on a plain Windows setup, nothing is logged.

When the scan shows an editable live skill without the line while others have it, run `PY TOOL stamp --live LIVE` before judging; it lists what it skipped and why (miji's own skills, linked skills, no frontmatter, an unsafe name), and skipped skills come back as `not-logged`.

Logging starts when it is turned on. With no history, say when it is worth coming back (after the window below), and stop.

## Steps

1. **Get the summary.**

   ```bash
   PY TOOL usage --home MIJIDIR --live LIVE --days 30
   ```

   Use a different `--days` if the person names a period. The log is not working when logging is on (skills show `logs_usage: true`) and either `log_looks_dead` is true (the log is old enough, but not one logged skill was called in the window) or the verdicts are `no-log` while skills carry the logging line (the log is empty or missing). Then say so, suggest checking it by turning logging on again through miji, and propose nothing.

   | Verdict | Meaning | What to do |
   | --- | --- | --- |
   | `unused` | Existed for the whole window, never called in it | Candidate to archive |
   | `used` | Called in the window | Keep; mention the count |
   | `too-new` | Added or edited within the window | Too early to judge |
   | `log-too-short` | The log covers less than the window | Report counts so far, propose nothing |
   | `no-log` | Nothing recorded at all | Logging is off or just started |
   | `not-logged` | The skill has no logging line | Its count means nothing; never a candidate on usage alone |
   | `protected` | One of miji's own skills | Never a candidate |

   `not_in_project` lists logged names that match no live skill, usually ones renamed or archived since.

2. **Report.** Show every live skill, most used first, then the candidates. Before proposing anything, weigh what the log cannot see:

   - It counts a use only when the agent ran the logging line, so counts can run low; treat zero over a long window as strong evidence and small differences as noise.
   - Usage by teammates or on other machines is missing unless they share this log.
   - Some skills are rare by nature and still worth keeping: releases, migrations, incident response, yearly chores. Ask about these instead of assuming.
   - A skill that is called and then abandoned every time still counts as used. If the person says a skill is called but unhelpful, treat that as a candidate too.
   - A skill barely used may be losing to a similar one. If two skills cover the same job and one takes all the calls, suggest a merge through miji instead of an archive.

3. **Ask.** Take the candidates one at a time: the evidence, your recommendation, and what they would lose (the requests it answers, whether another skill covers them, and who on the team calls it by name). Archive or keep is theirs; nothing is archived without a clear yes for that skill, and a hesitation means keep.

4. **Spec and review.** Write `MIJIDIR/staging/cleanse-<date>/SPEC.md` (for each skill decided on: its usage numbers, what it was for, the decision and the reason) and beside it `UNIT.json`: `{"kind": "archive", "remove": ["<skill>", "<other skill>"]}`. Show both on one review page, as the miji skill's `references/review-and-apply.md` describes:

   ```bash
   PY TOOL review --home MIJIDIR --id cleanse-<date> --round 1 --wait --title "Spec: cleanse unused skills" \
     --doc "Spec" MIJIDIR/staging/cleanse-<date>/SPEC.md --doc "Unit" MIJIDIR/staging/cleanse-<date>/UNIT.json
   ```

   Archive nothing until it comes back approved with no general note left open. A second cleanse on the same day needs a new id (`cleanse-<date>-2`).

5. **Archive.**

   ```bash
   PY TOOL apply --home MIJIDIR --live LIVE --id cleanse-<date> --review cleanse-<date>
   ```

   It keeps each skill whole in a new history entry, prints the entry's name, and only then takes the skills out. If it refuses, fix what its message names. A linked skill is only unlinked; tell the person where it really lives. Then write a changelog file named after the entry (type `archive`, the usage numbers as the reason), give each skill that reason with `PY TOOL catalog-note --home MIJIDIR --live LIVE --archived <name> --reason "<unused since …>"`, and record:

   ```bash
   PY TOOL scan --home MIJIDIR --live LIVE --record
   ```

6. **Finish.** Say what was archived and which entry holds it, how one comes back (a restore through the miji skill: on a yes if it was in the manual; as `fa-<name>` through both reviews if it was pending), what was kept and why, and where the catalog and changelog are.
