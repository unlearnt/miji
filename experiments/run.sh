#!/bin/sh
# Build a throwaway project holding every skill from two public skill sets, with the miji from this
# checkout installed, so you can watch what miji does with them.
#   ./experiments/run.sh
# The project is experiments/run/project, its own git repository with one starting commit, so
# `git status` and `git diff` inside it show exactly what miji changed. experiments/run/ is ignored by git.
set -eu
die() { echo "run.sh: $1" >&2; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd -P)"
RUN="$HERE/run"
[ ! -e "$RUN" ] || die "$RUN exists; delete it for a fresh start"
mkdir -p "$RUN/sources" "$RUN/project/.claude/skills"
# A failure part way (no network, a repository that moved) must not leave a half-built project behind.
trap 'status=$?; [ "$status" -eq 0 ] || { rm -rf "$RUN"; echo "run.sh: failed, removed $RUN" >&2; }' EXIT
export GIT_TERMINAL_PROMPT=0   # never stop to ask for credentials

# The skills are fetched, never run: this script only copies files.
git clone -q --depth 1 -- https://github.com/Fission-AI/OpenSpec "$RUN/sources/OpenSpec"
git clone -q --depth 1 -- https://github.com/mattpocock/skills "$RUN/sources/mattpocock-skills"

copy_skills() {  # every folder directly inside $1 that holds a SKILL.md
  for d in "$1"/*; do
    [ -f "$d/SKILL.md" ] || continue
    name="$(basename "$d")"
    if [ -e "$RUN/project/.claude/skills/$name" ]; then echo "skipped (name already taken): $d"; continue; fi
    if [ -L "$d" ]; then echo "skipped (a link, not a folder): $d"; continue; fi
    cp -R "$d" "$RUN/project/.claude/skills/$name"   # no trailing slash, so the folder itself is copied
    COPIED=$((COPIED + 1))
  done
}
COPIED=0
copy_skills "$RUN/sources/OpenSpec/skills"
for group in "$RUN/sources/mattpocock-skills/skills"/*; do copy_skills "$group"; done
[ "$COPIED" -gt 0 ] || die "no skills were found in either repository; their layout may have changed"

{
  echo "# Trial project"
  echo
  echo "Skills copied unchanged from:"
  echo "- Fission-AI/OpenSpec at $(git -C "$RUN/sources/OpenSpec" rev-parse --short HEAD)"
  echo "- mattpocock/skills at $(git -C "$RUN/sources/mattpocock-skills" rev-parse --short HEAD)"
} > "$RUN/project/README.md"

"$HERE/../install.sh" "$RUN/project" >/dev/null
git -C "$RUN/project" init -q
git -C "$RUN/project" add -A
git -C "$RUN/project" -c user.name=trial -c user.email=trial@example.invalid -c commit.gpgsign=false commit -q -m "chore: starting point for the miji trial"
echo "Ready: $RUN/project ($COPIED skills copied, plus miji's own seven)"
echo "Open that folder in your agent tool and call the miji skill."
