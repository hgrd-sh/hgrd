#!/usr/bin/env python3
"""Handoff between /wrap and the next session after /clear.

  handoff.py path    -> print this session's handoff file path (used by /wrap)
  handoff.py inject  -> SessionStart(clear) hook: load the handoff once, then archive it
Key = the session's working directory, so each agent/session folder gets its own note.
"""
import json, os, sys, time, hashlib

DIR = os.path.expanduser("~/.claude/handoff")

def key(cwd):
    base = os.path.basename(cwd.rstrip("/")) or "root"
    return f"{base}-{hashlib.sha1(cwd.encode()).hexdigest()[:8]}"

def path_for(cwd):
    return os.path.join(DIR, key(cwd) + ".md")

mode = sys.argv[1] if len(sys.argv) > 1 else "path"
os.makedirs(DIR, exist_ok=True)

if mode == "path":
    print(path_for(os.getcwd()))
elif mode == "inject":
    try:
        d = json.load(sys.stdin)
    except Exception:
        d = {}
    p = path_for(d.get("cwd") or os.getcwd())
    if not os.path.exists(p):
        sys.exit(0)
    note = open(p).read().strip()
    os.rename(p, p[:-3] + time.strftime("-%Y%m%d-%H%M%S") + ".used.md")
    ctx = ("Handoff from the previous session (written by /wrap just before this /clear):\n\n"
           f"{note}\n\n"
           "On the user's first message, reply with a 3-line status from this note "
           "(Next / in flight / one question) unless they ask for something else. "
           "Load more context only when the task needs it.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                             "additionalContext": ctx}}))
