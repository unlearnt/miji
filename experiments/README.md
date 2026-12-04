# Experiment

Put two public sets of skills into one project and see what miji does with them.

```bash
./experiments/run.sh
cd experiments/run/project
claude            # or your agent tool
```

Then call the miji skill (`/miji` in Claude Code, `@miji` in OpenCode).

`run.sh` clones [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec) and [mattpocock/skills](https://github.com/mattpocock/skills), copies every skill from both into a throwaway project, and installs the miji from this checkout into it. Nothing from those repositories is run. `experiments/run/` is ignored by git; the one copy of their skills kept in this repository is one finished run in `result/`, with their licences.

The project is its own git repository with one starting commit, so `git status` and `git diff` inside it show exactly what miji changed. To start over, delete `experiments/run/` and run the script again.

## A limit of this setup

The trial project sits inside this repository, so an agent working in it could walk up and read miji's own README, design notes and tests, which no outside project has. A run that goes well may owe something to that. When writing up a result, check that the agent read nothing above the project folder.

## Results

What one finished run left behind is kept in `result/`, as a one-time copy to look through: 53 skills became 31 in the manual, with the catalog, the changelog and the full history. Its README says when it was run, on what, and what was wrong with it.

That run did not check the limit above; the agent's reads were not audited.
