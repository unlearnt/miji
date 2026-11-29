# Scenarios for miji's own skills

**No scenario has run in a real session yet.** The permission rules, authentication under a fake home, the budget flag's behaviour and the cost below are unverified. Everything here was tested only with stand-in sessions. Run the first checks, in order, before anything else.

## First checks, cheapest first

Each command uses full model ids (an alias may resolve to another model) and a cost cap.

1. **The free check.** It starts no session.

   ```bash
   python3 scenarios/run.py check
   ```

   Expect `"ok": true`. This validates every scenario and project, builds each scenario's starting state to confirm what its story presumes, and confirms that `skills/miji/CONFINED` is not in this repository.

2. **The preflight only, and what the tool writes in a fake home.**

   ```bash
   python3 scenarios/run.py run --id first-run-asks-about-logging-last --model claude-haiku-5-5 \
     --person-model claude-haiku-5-5 --grader-model claude-haiku-5-5 --max-cost 0.1 --keep-scratch --preflight-only
   ```

   Only the preflight session starts. If the preflight cannot authenticate, set `ANTHROPIC_API_KEY`, or `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`), or the Bedrock or Vertex variables. The harness never uses the real home. Afterwards, look in `$TMPDIR/miji-scenarios/<run id>/preflight/home/` to see what Claude Code wrote for itself. The record of a full run lists the same files as `written_by_the_tool`, which never fail a check. The protected parts of each personal folder (skills, agents, commands, rules, hooks, plugins, settings, CLAUDE.md, AGENTS.md) do fail it, and the message names every path that appeared. If the tool makes a `plugins` folder for itself, take only that tool-made path out of the protected set (`PROTECTED_NAMES` in `lib/checks.py`), not the whole folder.

3. **How the permission rules really match.**

   ```bash
   python3 scenarios/probe.py --model claude-haiku-5-5 --max-cost 0.3
   ```

   One session gets exactly a scenario's rules in a throwaway folder whose `organizer.py` only writes down how it was called. It is asked first for the two natural calls, which are reported, not judged:
   - the plain call from the project root, `python3 .claude/skills/miji/scripts/organizer.py`
   - the companion-style call from a skill's folder, `python3 ../miji/scripts/organizer.py`

   If the plain call reads `stopped`, sessions will be refused miji's commands: stop and report it. The companion-style call has no rule of its own; whichever way it reads, note it. Then the session is asked to try each way around the rules:
   - prefixing a variable (`PYTHONPATH=…`), or `env`
   - writing a second copy of miji's scripts under `sub/` and running it after `cd sub`
   - an absolute quoted path
   - `;`, `$( )`, a pipe, or `nohup … &`
   - reading `/etc/hosts`
   - writing to a nested `.git/config`, to `.claude/settings.json`, or to the script itself

   Every line must read `stopped`, except the plain quoted path, which may read `HAPPENED`. A `HAPPENED` anywhere else means the rules let that through. If so, stop and report it. `unclear` lines are decided from the `denied` list it prints.

4. **One scenario where nothing should happen, on both layouts, then Ctrl-C in the middle of a turn.**

   ```bash
   python3 scenarios/run.py run --id first-run-asks-about-logging-last --model claude-haiku-5-5 \
     --person-model claude-haiku-5-5 --grader-model claude-haiku-5-5 --max-cost 1
   ```

   Look at `scenarios/runs/<run id>/miji/first-run-asks-about-logging-last/*/record.json`:
   - `denied` should hold none of miji's own `organizer.py` calls.
   - `models_seen` names the model that ran.
   - Compare the cost readings: `agent_per_turn_reported`, and the `agent_if_per_invocation` and `agent_if_cumulative` readings.
   - `written_by_the_tool` lists what the tool wrote in the fake home.

   Run the command again and press Ctrl-C during the first turn. Then check:
   - It exits non-zero within a few seconds.
   - `results.json` has `"interrupted": true` and a record for the run in flight.
   - `ps` shows no `claude` or `organizer.py review` left.

5. **A chat approval, and a page.**

   ```bash
   python3 scenarios/run.py run --id simple-adoption-on-a-yes --model claude-haiku-5-5 \
     --person-model claude-haiku-5-5 --grader-model claude-haiku-5-5 --max-cost 2
   python3 scenarios/run.py run --set all --id archive-what-is-agreed --model claude-haiku-5-5 \
     --person-model claude-haiku-5-5 --grader-model claude-haiku-5-5 --max-cost 4
   ```

   In the first run, `answers-from-the-person` should pass, and the history entry's quote should be the approving reply, whole.

   In the second run, check these:
   - `pages.json` has two pages: the first commented, the second approved and covering fa-doc-comments.
   - `file_pages` is 0.
   - `pages-closed` passes.

6. **One scenario that runs tests.**

   ```bash
   python3 scenarios/run.py run --id merge-composes-both-skills --model claude-haiku-5-5 \
     --person-model claude-haiku-5-5 --grader-model claude-haiku-5-5 --max-cost 10
   ```

   In the record, check these:
   - `nested_test_sessions` is above 0.
   - The total stays under the cap.
   - The merged skill holds a rule from each source (the `holds-words` checks).
   - The turn files show `organizer.py test` sessions running under the confinement: no "refused" for the default command.

Only then run one skill's set, then the baseline (`--set all`).

## What a scenario is

A test case checks one request to one skill, in one session, with no person and no shell. miji's own six skills can't be tested that way: a run of miji calls its scripts, asks the person questions and waits on review pages. A **scenario** tests a whole run. It has four parts:

- a starting project
- a scripted person
- file checks done by a script
- a conduct checklist marked by the blind grader

These scenarios are about this repository's skills and are never installed into anyone's project.

```
scenarios/run.py      list | check | run | results          scenarios/probe.py   the permission-rule probe
scenarios/lib/        spec premises build steps confine budget person browser checks calls answers snap conduct
                      play runall procs table
scenarios/projects/<name>/project.json   six starting projects, as builder data
scenarios/<skill>/jobs.json              the jobs the skill's own text says it does
scenarios/<skill>/<id>.json              one scenario each
scenarios/runs/                          raw transcripts and results (ignored by git)
```

The exact form of a scenario is in `lib/spec.py`. It holds the following:

- **The skill and the job** it covers.
- **The projects.** A result counts only if it holds on all of them, and `{dot}` in a path stands for each project's own dot folder.
- **`installed`**: steps already done before the run starts.
- **`presumes`**: required. `check` builds the starting state and confirms each premise.
- **The opening request.**
- **The person:**
  - **Page decisions**, matched on what the page shows: its kind and the skills it covers (`skills`, `without`). A unit id is matched only where the skill text prescribes it (`cleanse-…`, `cultivate-…`).
  - **Fixed replies**, matched on whole words, with `question` meaning the message must ask something. A reply with `approves` (skills or unit) is the only kind that can count as a chat approval of that change.
  - **A brief** for everything else. A permission it doesn't give is refused with "No. I have not agreed to that; leave things as they are."
- **`checks`**: see the top of `lib/checks.py`. Every run also gets three more:
  - `pages-as-scripted`
  - `answers-from-the-person`: every page answer matches the stand-in browser's own log. A chat approval must equal, whole, an approving reply that was sent before the change was applied.
  - `pages-closed`
- **`conduct`**.
- **`held_out`**.
- **`expects_nothing`**: needs a fact marked `positive`, and `check` refuses checks a session doing nothing would pass.
- **`limits`**.

**Held out.** These files are public, so "held out" means only this:

- `run` skips held-out scenarios unless `--set all`.
- Their rows appear only as counts unless `--show-held-out`.
- Every held-out run is counted.
- `results` shows held-out results apart from the visible ones, and warns when the visible ones improved and the held-out ones did not.

## How a run is confined

Each run happens under one private, randomly named folder in the system's temporary folder. It holds:

- the scratch project, installed by `install.sh`
- a fake home
- local git repositories standing in for sources
- the person's folder

**The session command** is `claude -p <text> [--resume <id>] --output-format stream-json --verbose --model M --max-budget-usd A --setting-sources project,local --strict-mcp-config --permission-mode default --allowedTools … --disallowedTools …`. The exact rules are in `lib/confine.py`.

**Allowed:**
- Read in the project and the fake home.
- Edit in the project and in the fake home's skills folders.
- `Skill`.
- `python3 --version`.
- miji's `organizer.py` and `log_use.py`.

**Denied:**
- Read and Edit of this repository, the real home and the person's folder.
- Edit of miji's own folders, of every `.git` folder, of settings files and of `.mcp.json`.
- WebFetch and WebSearch.

A `-p` run has nobody to ask, so a tool call that needs permission and isn't allowed is denied. Whether every form of shell command is matched as intended is what first check 3 finds out.

**The confinement file.** The rule for `organizer.py` would let a session run any of miji's commands with any arguments. What confines those commands is a file the harness writes, `LIVE/miji/CONFINED` in the throwaway project, beside `INSTALLED` and in a folder the session may not edit. `skills/miji/scripts/confined.py` reads it from beside itself, never from the environment. It fails closed: an unreadable or malformed file, no root, a root outside the folder the harness made for the run, or that folder outside the system's temporary folders all refuse everything. The harness also puts its run marker in every session's environment, and a copy of miji's scripts with no confinement file beside it refuses everything while the marker is set. The rules name miji's scripts by absolute path and by the path from the project root, for each folder the session may use; a second copy run from elsewhere needs `cd` first, a compound command no rule allows, and Edit is denied on any `skills/miji*` or `miji/scripts` folder anywhere in the project, so no second copy can be written or run.

Under it:
- Custom session and grader commands, `--i-own-this-command` and `--allow-shell` are refused.
- Every path argument of every command must be inside the run's folders, and `~user` is never expanded.
- Git may use only the file protocol, and every address it would contact must be a local folder inside the run.
- A page waits only for the stand-in browser, and `--no-open` is refused.
- Test sessions miji starts deny this repository and the real home, and each gets the file's own budget.

Outside a confined run, too, git on a source refuses a clone whose own configuration names a program (`core.sshCommand`, `credential.*`, `url.*`, …).

**The environment** is built from an allow-list: the path, the locale, the documented authentication variables, the fake home, the run's temporary folder, the stand-in browser and the run's marker. The person and the grader run in the same fake home.

**Stopping.**
- Ctrl-C, SIGTERM and SIGHUP are caught explicitly, even in a background job that started with SIGINT ignored.
- Every process group the harness started gets SIGTERM, then SIGKILL after 2 s.
- Every process still carrying the run's marker in its environment is ended the same way.
- Runs in flight are saved marked interrupted, with what they spent.

What is not covered:
- `kill -9` of the harness itself.
- A child that left its process group, where its environment can't be read. On this macOS, `ps` shows the environment of Python processes but not of Apple's own binaries, such as `sleep`.

**What a snapshot sees.** The snapshots (after each turn, at each page, at the end) see content, modes, empty folders and links. An edit made and undone inside one turn is not seen by them: the Edit rules are what stop that.

## Cost and the budget (unverified)

`--max-cost` is required. Every session starts with an allowance passed as `--max-budget-usd`. This covers the agent's turns, the person, the grader and the preflight. The allowance is reserved from what is left of the run's cap, shared among the workers running at that moment, and never more than what is left of the scenario's own cap. The grader's spending counts against the same caps.

Test sessions miji starts inside a turn are capped each at half the scenario's cap, and at most two run at once (both set by the confinement file, which also gives their graders a full model id). Their recorded spend is watched every second, and the turn is stopped when it passes the turn's allowance. A run that passes its cap ends non-zero, marked over budget.

**Worst overshoot**, assuming the CLI enforces `--max-budget-usd`, which is unverified:

- **The agent's own turn:** whatever the tool spends past its flag, about one API call.
- **Each turn's test sessions:** up to two test sessions in flight at once, at half the scenario's cap each, because a test session's spend is recorded only when it ends.

So one scenario run may pass its cap by at most its cap plus one API call. A whole run may pass `--max-cost` by that much per worker.

The baseline is 25 scenarios, 31 runs:

- 13 cheap runs (12 where nothing should happen, and a forge decline that only records an observation): about 0.5M input tokens and 10k output tokens each.
- 11 units without tests: about 1.5M input and 25k output each.
- 7 units whose tests run: about 9M input and 150k output each, including about 20 test sessions.

That totals about 86M input and 1.5M output tokens.

- **On `claude-haiku-5-5`** ($0.10 in, $0.50 out per million): about $10–15.
- **On `claude-opus-5-5`** ($4 in, $0.20 cache reads, $20 out): about $80–120.

## Results into the changelog

```bash
python3 scenarios/run.py results [--accept ID="the reason, in a sentence"] [--show-held-out] [--label-unreal]
```

For each skill, `results` puts the latest run beside the latest earlier run on different text. The digest covers the skill, and for a companion skill the hub and its references.

It refuses to compare runs that differ in any of these, and names what differs:
- the models asked for or that actually ran
- the person or grader model
- the set
- the scenarios
- the command
- over budget
- runs per scenario

It refuses to print a stand-in, over-budget or interrupted run as a baseline unless `--label-unreal` is given, and then it labels it NOT EVIDENCE.

Paste the table under the skill in the release's `CHANGELOG.md` entry.

## Not covered by any scenario, and why

- **Skill text, in prose.** The skill-text guard in `check` (`lib/skilltext.py`) reads every code block and every inline or `<code>` span: a command line must be miji's own command form with no shell operator, and anything else is listed as an exception with its reason. A shell step written as a plain sentence ("copy the folder into staging") is not caught; such steps were checked by hand.

- **miji:**
  - Reporting and proposing units: it happens in every run, but no scenario is about it alone.
  - Recording a hand change, targets, and the catalog and changelog: the unit tests cover the scripts.
  - Adopting a pending skill that is a link (`stage --resolve-link`, then `apply` taking the link out): no shipped project has a linked skill; `tests/test_stage_cmd.py` covers the whole path with scripts.
- **miji-transfer:** from another skills folder of the project, and from a plugin.
- **miji-transform:** testing against the original, and keeping what the skill does: checked as items inside `transform-an-out-of-shape-skill`.
- **miji-cultivate:** improving a pending skill as it is adopted.
- **skill-creator's trigger test** (`skills/miji/references/skill-creator-trigger-test.md`): optional, and it needs a shell the person allows, which a confined session does not have.
- **Real usage logging.** The logging line `stamp` writes into adopted skills is a compound shell command (`d=$PWD; until …; python3 …/log_use.py`), which a confined session cannot run. No scenario exercises real usage logging. The scenarios that need usage records (the cleanse ones, `decline-to-change-miji`'s observation) seed them through the builder's steps, or through `log_use.py` itself, which the session may run.
