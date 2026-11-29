# Running skill-creator's trigger test safely

This test is optional, and needs a shell the person allows: no miji command runs it.

Read only if you are about to use `skill-creator`'s trigger test (Claude Code, manual in `.claude/skills`). This describes one version of its `scripts/run_eval.py` and `scripts/run_loop.py`. If the scripts in the installed `skill-creator` take different flags or behave differently from what is written here, do not adapt this: use the fresh-agent method in `description-check.md`. MIJIDIR, LIVE and PROJECT mean what they mean in `../SKILL.md`.

## How the test works

For each query it writes a temporary command file holding only the description into `<project root>/.claude/commands/`, runs `claude -p "<query>"` from that project root, and counts a trigger only when the session's first tool call loads that command. Any other first call, a different skill included, counts as no trigger. It deletes the command file afterwards. The project root is the nearest folder at or above the working directory that holds a `.claude/` folder. Two things follow:

- Its documented use runs it from `skill-creator`'s own folder. When that folder is under `~/.claude`, the root it finds is the home folder, so it would write into `~/.claude/commands/` and test against none of the project's skills. Never run it that way here.
- Run from PROJECT, it would write into `PROJECT/.claude/commands/`, and the skills being replaced would still be live, answering the very requests the staged description should win. Live skills are never moved or disabled for a test.

## Running it from a scratch project

Make a new empty folder in the system's temporary folder (on a POSIX system, `mktemp -d` prints one), create `.claude/skills/` in it, copy into that every live skill except the ones `UNIT.json` removes (as files; run nothing in them), and copy the project's instructions files. Then, from the scratch folder, with skill-creator's folder on Python's module path and bytecode writing off (shown here for a POSIX shell; set the two variables the way your shell does):

```bash
cd <scratch> && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<skill-creator folder> python3 -m scripts.run_loop \
  --eval-set MIJIDIR/staging/<id>/trigger-eval.json --skill-path MIJIDIR/staging/<id>/<fa-name> \
  --model <the model running this session> --max-iterations 1 --runs-per-query 2 --holdout 0 \
  --report none --results-dir MIJIDIR/staging/<id>/trigger --verbose
```

The default budget measures once (`--max-iterations 1`); the larger one iterates with a part held out (`--max-iterations 5 --runs-per-query 3 --holdout 0.4`). Save the queries first as `MIJIDIR/staging/<id>/trigger-eval.json`, `[{"query": "...", "should_trigger": true}, ...]`. Give MIJIDIR and LIVE as absolute paths. Bytecode writing is off so Python leaves no cache inside `skill-creator`, which may live under `~/.claude`. Its scripts need Python 3.10 or newer.

The command file goes into the scratch folder, nothing is written to PROJECT or LIVE, and the staged description competes with the project skills it will sit beside; personal skills load as they always do. The project's own settings (plugins it enables) are not copied, so skills from those are missing; say so if the project has any. Tell the person before it runs: where the scratch folder is, that each query is a separate `claude -p` session, and that Claude Code keeps each in its usual session history under `~/.claude` (miji writes nothing there). Delete the scratch folder afterwards.

## The baseline

`run_eval.py` reports only whether its own command was loaded first, so it cannot say which other skill won. Score each replaced skill from the same scratch folder with `-m scripts.run_eval --eval-set ... --skill-path LIVE/<old skill> --model <the same model> --runs-per-query 1`, and count a query as covered before if any of them triggered on it. Each old skill is scored alone, without its partner competing, so this baseline is slightly generous to the old pair; say so.
