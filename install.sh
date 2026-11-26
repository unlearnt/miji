#!/bin/sh
# Install the miji skills into one project's .claude/skills folder.
# Usage: ./install.sh [project-dir]     (default: the current directory)
set -eu

SKILLS="miji miji-transfer miji-forge miji-cultivate miji-cleanse"

die() { echo "install.sh: $1" >&2; exit 1; }

SRC="$(cd "$(dirname "$0")" && pwd -P)/skills"
[ -f "$SRC/miji/SKILL.md" ] || die "run this from a checkout of the miji repository (no skills/ folder beside the script)"

TARGET="${1:-$PWD}"
[ -d "$TARGET" ] || die "not a directory: $TARGET"
PROJECT="$(cd "$TARGET" && pwd -P)"
USER_HOME="$(cd "$HOME" && pwd -P)"
PERSONAL="$USER_HOME/.claude"

# miji is installed per project on purpose: skills under ~/.claude are shared by every project.
# Each folder on the way up is compared with ~/.claude by identity (test -ef: same device and inode),
# so neither a link nor a different letter case on a case-insensitive volume gets past.
under_personal() {
  [ -d "$PERSONAL" ] || return 1
  p="$1"
  while :; do
    [ "$p" -ef "$PERSONAL" ] && return 0
    [ "$p" = / ] && return 1
    p="$(dirname "$p")"
  done
}
refuse_personal() {
  ! under_personal "$1" || die "refusing to install under ~/.claude ($1); pass a project directory"
}
[ "$PROJECT" != "$USER_HOME" ] || die "refusing to install into your home folder; pass a project directory"
refuse_personal "$PROJECT"
[ ! -e "$PROJECT/.claude" ] || refuse_personal "$(cd "$PROJECT/.claude" && pwd -P)"

DEST="$PROJECT/.claude/skills"
mkdir -p "$DEST"
DEST="$(cd "$DEST" && pwd -P)"
refuse_personal "$DEST"

for skill in $SKILLS; do
  [ ! -L "$DEST/$skill" ] || die "$DEST/$skill is a symlink; remove it and run again"
done

for skill in $SKILLS; do
  if [ -d "$DEST/$skill" ]; then
    rm -rf "$DEST/$skill"
    action="updated"
  else
    action="installed"
  fi
  cp -R "$SRC/$skill" "$DEST/$skill"
  echo "$action $skill"
done
find "$DEST" -path "$DEST/miji*" -name "__pycache__" -type d -prune -exec rm -rf {} +

command -v python3 >/dev/null 2>&1 || echo "warning: python3 was not found; miji's helper script needs Python 3" >&2

echo
echo "miji is in $DEST"
echo "Open the project in Claude Code and run /miji"
