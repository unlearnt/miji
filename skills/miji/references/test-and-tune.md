# Test and tune: how to run it

The method behind step 5 of the full path in `../SKILL.md`, which says when testing is required. HOME, LIVE, PROJECT, DOTDIR and TOOL mean what they mean there.

**Which method.** The `skill-creator` trigger test below drives `claude -p`, so it is for Claude Code only, and only for a manual in `.claude/skills`, the one layout Claude Code reads. For any other tool, or a manual in `.agents/skills` or `.opencode/skills`, the method with other agents (the last section) is the one that satisfies the mandatory check. A trigger test built on `opencode run` is not specified here: OpenCode's documentation shows no way to see which skill was loaded first, which is the thing the test measures.

**Budget.** Before starting, say which budget you propose, how many runs it means, and ask.

| | Default | Full |
| --- | --- | --- |
| Test requests (does it work) | 2, at least one from each merged skill; each run once on the staged skill and once on the baseline | 3 or more, as `skill-creator` suggests |
| Trigger queries | 8: 4 that should bring the skill in (at least one that each merged skill used to answer) and 4 near-misses that belong to its neighbours | 20 (`skill-creator`'s default) |
| Runs per trigger query | 2 | 3 |
| Tuning iterations | 2, no held-out split | 5, with 40% held out |
| Baseline | each replaced skill scored once per query | the same, 3 runs per query |

For a merge of two skills the default comes to 4 agent runs for "does it work", and for "does it trigger" up to 32 short trigger runs (`claude -p` sessions, or agents with the other method) for the staged description (8 queries × 2 runs × 2 iterations), one more to propose an improved description, and 16 for the baseline (8 queries × 2 old skills). The default is small, but it is a real measurement on requests the person chose, and it is what the requirement asks for. Use Full when the person asks for it, or when `usage` shows the merged skills together called 10 or more times in the last 30 days; skills used that much are worth the larger check.

**Does it work?**

Agree the test requests with the person, the kind they would really type. Run each against the staged skill and against what it replaces: for a merge or an improvement, the skills as they are live now; for a new skill, no skill at all. Show the results side by side, let the person judge, improve the staged skill, and run again until they are satisfied or nothing more is being gained. Improve by generalizing from what went wrong, not by patching the skill to pass these few requests. With `skill-creator` installed, follow its "Running and evaluating test cases" section, with the staged folder as the skill under test, a snapshot of the live skills as the old-skill baseline, its workspace inside `HOME/staging/<id>/`, and the test cases saved in the staged skill's `evals/` so they land with it.

**Does it trigger? (Claude Code, with `skill-creator`)**

Write the trigger queries (realistic, specific, with the near-misses taken from the neighbours' own jobs, since that is where a merged skill steals or loses work) and save them as `HOME/staging/<id>/trigger-eval.json` in `skill-creator`'s format, `[{"query": "...", "should_trigger": true}, ...]`. The person reviews the list before anything runs.

How `skill-creator`'s trigger test works, from its `scripts/run_eval.py`: for each query it writes a temporary command file, `<skill>-skill-<random>.md`, holding only the description, into `<project root>/.claude/commands/`; runs `claude -p "<query>"` from that project root; and counts a trigger only when the session's first tool call is the Skill or Read tool on that command. Any other first tool call, loading a different skill included, counts as no trigger. It deletes the command file afterwards. The project root is the nearest folder at or above the working directory that holds a `.claude/` folder. Two things follow:

- Its documented use is `python -m scripts.run_loop` from `skill-creator`'s own folder. When that folder is under `~/.claude`, the root it finds is the home folder, so it would write into `~/.claude/commands/` and test against none of the project's skills. Never run it that way here.
- Run from PROJECT, it would write into `PROJECT/.claude/commands/`, and the skills being replaced would still be live, answering exactly the requests the staged description should win. A loss would not tell a weak description from one losing to its own predecessors. Live skills are never moved or disabled for a test.

So run it from a scratch project that looks like LIVE will after apply, in the same layout: make an empty folder with `mktemp -d`, create `.claude/skills/` in it (this method only applies to a `.claude/skills` manual), copy into that every live skill except the ones `UNIT.json` removes (as files; run nothing in them), and copy the project's instructions file if there is one. Then, from the scratch folder:

```bash
cd <scratch> && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<skill-creator folder> python3 -m scripts.run_loop \
  --eval-set HOME/staging/<id>/trigger-eval.json --skill-path HOME/staging/<id>/<miji-name> \
  --model <the model running this session> --max-iterations 2 --runs-per-query 2 --holdout 0 \
  --report none --results-dir HOME/staging/<id>/trigger --verbose
```

(Full budget: `--max-iterations 5 --runs-per-query 3 --holdout 0.4`.) Give HOME and LIVE as absolute paths, because the command runs from the scratch folder. `PYTHONDONTWRITEBYTECODE=1` stops Python leaving a cache folder inside `skill-creator`, which may live under `~/.claude`. `skill-creator`'s scripts need Python 3.10 or newer; if `python3` is older and no newer one is installed, use the method without `skill-creator` below. The command file then goes into the scratch folder, nothing is written to PROJECT or LIVE, and the staged description competes with the project skills it will have as neighbours; personal skills load as they always do. The project's own settings (such as plugins it enables) are not copied, so skills that come from those are missing from the test; say so if the project has any. Tell the person this before it runs: where the scratch folder is, that each query is a separate `claude -p` session, and that Claude Code records each one in its usual session history under `~/.claude`, as it does any session (miji itself writes nothing there). Delete the scratch folder afterwards.

For the baseline, `run_eval.py` reports only whether its own command was loaded first, so it cannot say which other skill won. Score each replaced skill from the same scratch folder, `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<skill-creator folder> python3 -m scripts.run_eval --eval-set HOME/staging/<id>/trigger-eval.json --skill-path LIVE/<old skill> --model <the same model> --runs-per-query 1`, and count a query as covered before if any of them triggered on it. Each old skill is scored alone, without its partner competing, so this baseline is slightly generous to the old pair; say so. The staged description should trigger on every should-trigger query the baseline covered and stay under the threshold on the near-misses. Show the person the scores, before and after; where it loses ground, improve the description or the spec within the agreed budget, or ask for more.

**With other agents (any tool, and Claude Code without `skill-creator`)**, do the same check by starting fresh agents, if the tool can start them; this meets the requirement. For each trigger query, give a fresh agent the skill listing the tool would show after apply and the query, and ask which one skill it would load first, or none; run each query twice. The listing is the name and description of every skill the tool reads (`platforms.md`: for Claude Code, LIVE and `~/.claude/skills`; for OpenCode, all its folders, which the scan reports in `elsewhere_in_project` and `personal`), without the skills `UNIT.json` removes and with the staged one. For the baseline, do the same with the listing as it is now. Test the requests for "does it work" the same way, one agent with the staged skill and one with the live ones. If the tool cannot start other agents, the only check left is your own reasoning about each query; tell the person it is the weakest form, and for a merge it counts only if they accept it knowing that. Otherwise the merge waits.

Keep the spec in step with what testing changed. Put a short `TESTS.md` in the staging folder: the budget used, what was run and against what, what the person concluded, the description before and after tuning with how each scored against the baseline, and what changed as a result.
