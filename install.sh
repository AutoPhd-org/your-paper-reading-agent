#!/usr/bin/env bash
# Install the ppagent plugin into every coding agent CLI found: Claude Code, Codex, Antigravity.
#
#   ./install.sh            Claude Code and Codex install from GitHub; Antigravity from this clone
#   ./install.sh --local    install everything from this clone (for development)
#   ./install.sh --dry-run  print the commands without running them
#
# Run through curl, it first clones the repository to $PPAGENT_HOME
# (default ~/.local/share/ppagent), because Antigravity installs from a folder.
set -euo pipefail

REPO_SLUG="${PPAGENT_REPO:-AutoPhd-org/your-paper-reading-agent}"
MARKETPLACE="daily-paper-reading"
PLUGIN="ppagent"
LOCAL=0
DRY=0
for arg in "$@"; do
  case "$arg" in
    --local) LOCAL=1 ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
run() {
  say "  + $*"
  if [ "$DRY" = 1 ]; then return 0; fi
  "$@"
}

# A checkout of the repository: this one when run from a clone, otherwise fetch it.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/plugins/$PLUGIN/.claude-plugin/plugin.json" ]; then
  ROOT="$SCRIPT_DIR"
else
  ROOT="${PPAGENT_HOME:-$HOME/.local/share/ppagent}"
  say "Repository: $ROOT"
  if [ -d "$ROOT/.git" ]; then
    run git -C "$ROOT" pull --ff-only --quiet
  else
    run git clone --quiet "https://github.com/$REPO_SLUG.git" "$ROOT"
  fi
fi
SOURCE="$REPO_SLUG"
if [ "$LOCAL" = 1 ]; then SOURCE="$ROOT"; fi

if ! command -v python3 >/dev/null 2>&1; then
  say "warning: python3 was not found. The plugin's helper scripts need Python 3.9 or newer."
fi

found=0
if command -v claude >/dev/null 2>&1; then
  found=1
  say "Claude Code:"
  run claude plugin marketplace add "$SOURCE" || run claude plugin marketplace update "$MARKETPLACE" || true
  run claude plugin install "$PLUGIN@$MARKETPLACE" || true
fi
if command -v codex >/dev/null 2>&1; then
  found=1
  say "Codex:"
  run codex plugin marketplace add "$SOURCE" || run codex plugin marketplace upgrade "$MARKETPLACE" || true
  run codex plugin add "$PLUGIN@$MARKETPLACE" || true
  say "  Codex sandboxes network access by default: approve it when the skill runs its scripts."
fi
if command -v agy >/dev/null 2>&1; then
  found=1
  say "Antigravity:"
  run agy plugin install "$ROOT/plugins/$PLUGIN" || true
fi

if [ "$found" = 0 ]; then
  say "No claude, codex or agy command found. See README.md for manual installation."
  exit 1
fi
say "Done. Start a new agent session and ask it to deep-read an arXiv paper, e.g. 2606.01075."
