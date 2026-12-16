#!/bin/bash
# Called by /wrap after the handoff is written. Runs detached: waits until this Claude goes idle,
# types /clear, waits, then types "resume". Works in the herdr CLI and the Herdr app.
# Optional arg: the pane (herdr CLI) or terminal (Herdr app) to clear; default: this one.
# Log: ~/.claude/handoff/autoclear.log
exec python3 "$(dirname "$(realpath "$0")")/../lib/herdr_host.py" autoclear "$@"
