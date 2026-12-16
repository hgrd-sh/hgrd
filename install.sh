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
  if [ -e "$dst" ] || [ -L "$dst" ]; then      # keep the full path inside the backup so names never collide
    local keep="$BACKUP${dst#$HOME}"
    mkdir -p "$(dirname "$keep")"; mv "$dst" "$keep"; echo "  backed up $dst -> $keep"
  fi
  ln -s "$src" "$dst"; echo "  linked  $dst"
}

echo "hgrd: installing from $REPO"
link bin/hgrd                  "$HOME/.local/bin/hgrd"
link lib/agent_badges.py       "$HOME/.claude/hooks/agent_badges.py"
link hooks/autoclear.sh        "$HOME/.claude/hooks/autoclear.sh"
link hooks/wrap-all.sh         "$HOME/.claude/hooks/wrap-all.sh"
link hooks/handoff.py          "$HOME/.claude/hooks/handoff.py"
link skills/wrap               "$HOME/.claude/skills/wrap"
link skills/wrap-all           "$HOME/.claude/skills/wrap-all"
if [ -d "${HERDR_APP_HOME:-$HOME/.config/herdr-app}" ]; then   # Herdr app: the grids menu in the command palette
  link mods/hgrd               "${HERDR_APP_HOME:-$HOME/.config/herdr-app}/mods/hgrd"
  link mods/hgrd-colors        "${HERDR_APP_HOME:-$HOME/.config/herdr-app}/mods/hgrd-colors"
else
  echo "  skipped the Herdr app menus (no ~/.config/herdr-app yet; open the app once, then run install.sh again)"
fi
if command -v herdr >/dev/null 2>&1 && [ $DRY = 1 ]; then echo "  would link the hgrd plugin into herdr (unless already installed)"; fi
if command -v herdr >/dev/null 2>&1 && [ $DRY = 0 ]; then       # herdr CLI: the grids popup (bind hgrd.menu to a key)
  if herdr plugin list 2>&1 | grep -q "^- hgrd "; then echo "  plugin  hgrd already installed in herdr"
  else herdr plugin link "$REPO" >/dev/null 2>&1 && echo "  plugin  hgrd linked into herdr" || echo "  couldn't link the herdr plugin; try: herdr plugin link $REPO"; fi
fi
command -v herdr >/dev/null 2>&1 || echo "  skipped the herdr CLI plugin (herdr not found on PATH)"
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
