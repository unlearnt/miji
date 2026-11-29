"""Where things are, for the scenario harness: this repository, miji's scripts, the scenarios and the git-ignored
folder raw runs go to. Importing it puts miji's scripts on the path, so the harness reuses the runner's code."""
import os, sys
from pathlib import Path

LIB = Path(__file__).resolve().parent
SCENARIOS = LIB.parent
REPO = SCENARIOS.parent
SKILLS = REPO / "skills"
SKILL_TEXT = Path(os.environ.get("MIJI_SCENARIO_SKILL_TEXT") or SKILLS)  # the text the guard reads (tests point it)
SCRIPTS = SKILLS / "miji" / "scripts"
# the scenarios and starting projects: this folder, or (for the harness's own tests) the one MIJI_SCENARIO_DATA names
DATA = Path(os.environ.get("MIJI_SCENARIO_DATA") or SCENARIOS)
PROJECTS = DATA / "projects"
# raw transcripts and results; holds a .gitignore of `*`, so it is never committed (the tests point it elsewhere)
RUNS = Path(os.environ.get("MIJI_SCENARIO_RUNS") or SCENARIOS / "runs")
PROJECT_FILE = "project.json"
JOBS_FILE = "jobs.json"

for folder in (str(SCRIPTS), str(LIB)):
    if folder not in sys.path:
        sys.path.insert(0, folder)
sys.dont_write_bytecode = True  # nothing written beside the scripts or the scenarios
