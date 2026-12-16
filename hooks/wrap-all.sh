#!/bin/bash
# Send "/wrap" to every other idle Claude agent (herdr CLI or Herdr app, wherever this runs)
# and list the busy ones it skipped. --dry-run: only say what it would send.
exec python3 "$(dirname "$(realpath "$0")")/../lib/herdr_host.py" wrap-all "$@"
