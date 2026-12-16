#!/bin/bash
# Install hgrd by linking this repo's files into place. Safe to run again.
#   ./install.sh            link everything (existing files are backed up first)
#   ./install.sh --dry-run  show what it would do
# It never edits ~/.claude/settings.json; it prints the hook lines to add instead.
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
BACKUP="$HOME/.local/share/hgrd/backup-$(date +%Y%m%d-%H%M%S)"

link() {  # link SRC DST
  local src="$REPO/$1" dst="$2"
  if [ -L "$dst" ] && [ "$(readlink "$dst")" = "$src" ]; then echo "  ok      $dst"; return; fi
  if [ $DRY = 1 ]; then echo "  would link $dst -> $src"; return; fi
  mkdir -p "$(dirname "$dst")"
  if [ -e "$dst" ] || [ -L "$dst" ]; then
    mkdir -p "$BACKUP"; mv "$dst" "$BACKUP/"; echo "  backed up $dst -> $BACKUP/"
  fi
  ln -s "$src" "$dst"; echo "  linked  $dst"
}

echo "hgrd: installing from $REPO"
link bin/hgrd                  "$HOME/.local/bin/hgrd"
for alias in agent-grid agentgrid; do         # older names keep working
  [ -L "$HOME/.local/bin/$alias" ] && [ "$(readlink "$HOME/.local/bin/$alias")" != "hgrd" ] && [ $DRY = 0 ] && rm "$HOME/.local/bin/$alias"
  [ -e "$HOME/.local/bin/$alias" ] || { [ $DRY = 1 ] && echo "  would alias $alias" || { ln -s hgrd "$HOME/.local/bin/$alias"; echo "  alias   $alias -> hgrd"; }; }
done
link lib/agent_badges.py       "$HOME/.claude/hooks/agent_badges.py"
link hooks/autoclear.sh        "$HOME/.claude/hooks/autoclear.sh"
link hooks/wrap-all.sh         "$HOME/.claude/hooks/wrap-all.sh"
link hooks/handoff.py          "$HOME/.claude/hooks/handoff.py"
link skills/wrap               "$HOME/.claude/skills/wrap"
link skills/wrap-all           "$HOME/.claude/skills/wrap-all"
if [ -d "${HERDR_APP_HOME:-$HOME/.config/herdr-app}" ]; then   # Herdr app: the grids menu in the command palette
  link mods/hgrd               "${HERDR_APP_HOME:-$HOME/.config/herdr-app}/mods/hgrd"
fi
if command -v herdr >/dev/null 2>&1 && [ $DRY = 0 ]; then       # herdr CLI: the grids popup (bind hgrd.menu to a key)
  herdr plugin list 2>/dev/null | grep -q "^- hgrd " || { herdr plugin link "$REPO" >/dev/null 2>&1 && echo "  plugin  hgrd linked into herdr"; }
fi
chmod +x "$REPO/bin/hgrd" "$REPO/hooks/"*.sh 2>/dev/null || true

case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "  note: add ~/.local/bin to your PATH";; esac

if ! grep -q "agent_badges.py session-start" "$HOME/.claude/settings.json" 2>/dev/null; then
cat <<HOOKS

To get agent colors and /wrap handoffs, add these hooks to ~/.claude/settings.json
(merge into any "hooks" block you already have):

  "hooks": {
    "SessionStart": [
      { "hooks": [{ "type": "command", "command": "python3 $HOME/.claude/hooks/agent_badges.py session-start" }] },
      { "matcher": "clear", "hooks": [{ "type": "command", "command": "python3 $HOME/.claude/hooks/handoff.py inject" }] }
    ],
    "SessionEnd": [
      { "hooks": [{ "type": "command", "command": "python3 $HOME/.claude/hooks/agent_badges.py session-end" }] }
    ]
  }
HOOKS
fi
echo
echo "Next: hgrd init   (adds 8 starter agents)   ·   hgrd help"
