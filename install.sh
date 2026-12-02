#!/bin/sh
# Install the miji skills into one project's skills folder.
# Usage: ./install.sh [project-dir] [--tool claude|agents|opencode]
#   project-dir defaults to the current directory. --tool picks the folder the manual lives in:
#   claude -> .claude/skills (default; read by Claude Code and OpenCode), agents -> .agents/skills,
#   opencode -> .opencode/skills. Claude Code reads neither of the last two.
set -eu

SKILLS="miji miji-transfer miji-transform miji-forge miji-cultivate miji-cleanse miji-refine"

die() { echo "install.sh: $1" >&2; exit 1; }

TOOL=claude
TARGET=""
while [ $# -gt 0 ]; do
  case "$1" in
    --tool) [ $# -ge 2 ] || die "--tool needs a value: claude, agents or opencode"; TOOL="$2"; shift 2 ;;
    --tool=*) TOOL="${1#--tool=}"; shift ;;
    -*) die "unknown option: $1" ;;
    *) [ -z "$TARGET" ] || die "give one project directory"; TARGET="$1"; shift ;;
  esac
done
case "$TOOL" in
  claude) DOTDIR=.claude ;;
  agents) DOTDIR=.agents ;;
  opencode) DOTDIR=.opencode ;;
  *) die "--tool must be claude, agents or opencode (got: $TOOL)" ;;
esac

CHECKOUT="$(cd "$(dirname "$0")" && pwd -P)"
SRC="$CHECKOUT/skills"
[ -f "$SRC/miji/SKILL.md" ] || die "run this from a checkout of the miji repository (no skills/ folder beside the script)"

TARGET="${TARGET:-$PWD}"
[ -d "$TARGET" ] || die "not a directory: $TARGET"
PROJECT="$(cd "$TARGET" && pwd -P)"
USER_HOME="$(cd "$HOME" && pwd -P)"
# OpenCode's personal folder, in case XDG_CONFIG_HOME moves it (its docs do not say). Absolute paths only.
case "${XDG_CONFIG_HOME:-}" in /*) XDG_OPENCODE="$XDG_CONFIG_HOME/opencode" ;; *) XDG_OPENCODE="" ;; esac

# miji is installed per project on purpose: personal skill folders are shared by every project.
# Each folder on the way up is compared with each personal folder by identity (test -ef: same device
# and inode), so neither a link nor a different letter case on a case-insensitive volume gets past.
under_personal() {
  for r in "$USER_HOME/.claude" "$USER_HOME/.config/opencode" "$USER_HOME/.agents" "$XDG_OPENCODE"; do
    [ -n "$r" ] && [ -d "$r" ] || continue
    p="$1"
    while :; do
      [ "$p" -ef "$r" ] && return 0
      case "$p" in /|.|"") break ;; esac
      p="$(dirname "$p")"
    done
  done
  return 1
}
refuse_personal() {
  ! under_personal "$1" || die "refusing to install under a personal folder ($1); pass a project directory"
}
[ ! "$PROJECT" -ef "$USER_HOME" ] || die "refusing to install into your home folder; pass a project directory"
refuse_personal "$PROJECT"
for d in "$PROJECT/$DOTDIR" "$PROJECT/$DOTDIR/skills"; do
  [ ! -e "$d" ] || [ -d "$d" ] || die "$d exists and is not a folder; move it aside and run again"
done
[ ! -e "$PROJECT/$DOTDIR" ] || refuse_personal "$(cd "$PROJECT/$DOTDIR" && pwd -P)"
# A skills folder that is itself a link is never where miji is installed, wherever it leads (a dot folder that is a
# link to dotfiles is fine): it would serve a manual kept somewhere else.
[ ! -L "$PROJECT/$DOTDIR/skills" ] || die "$PROJECT/$DOTDIR/skills is a link; install into a real skills folder"

DEST="$PROJECT/$DOTDIR/skills"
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

# What this copy is: the checkout's version and the address it came from (its origin remote, credentials taken
# out), so `updates check --miji` can compare it with the newest release there. Nothing is fetched here.
VERSION_TEXT="$(head -n 1 "$CHECKOUT/VERSION" 2>/dev/null || true)"
ADDRESS=""
COMMIT=""
if [ -e "$CHECKOUT/.git" ] && command -v git >/dev/null 2>&1; then
  ADDRESS="$(git -C "$CHECKOUT" config --get remote.origin.url 2>/dev/null | head -n 1 \
    | sed -E 's#^([A-Za-z][A-Za-z0-9+.-]*://)[^/]*@#\1#' || true)"
  COMMIT="$(git -C "$CHECKOUT" rev-parse --verify --quiet HEAD 2>/dev/null || true)"
fi
# A folder on this machine is not recorded by its path, which would be committed with the project.
case "$ADDRESS" in
  file://*) ADDRESS="local checkout" ;;
  *://*|*@*:*|"") ;;
  *) ADDRESS="local checkout" ;;
esac
printf 'version: %s\naddress: %s\ncommit: %s\n' "$VERSION_TEXT" "$ADDRESS" "$COMMIT" > "$DEST/miji/INSTALLED"

command -v python3 >/dev/null 2>&1 || echo "warning: python3 was not found; miji's helper script needs Python 3" >&2

echo
echo "miji is in $DEST"
case "$TOOL" in
  claude) echo "Open the project in your agent tool and call the miji skill (/miji in Claude Code, @miji in OpenCode)" ;;
  *) echo "Open the project in OpenCode (or another tool that reads $DOTDIR/skills) and call the miji skill (@miji in OpenCode)."
     echo "Claude Code does not read $DOTDIR/skills." ;;
esac
