---
name: wrap
description: Checkpoint before a /clear — save anything durable from this session to memory, write a short handoff note that the next session loads automatically after /clear, then tell the user it is safe to clear. Use only when the user types /wrap or asks to wrap up before clearing.
---

# /wrap — save, then hand off to the next session

The user wants to `/clear` this session without losing anything. You save, then a detached helper types `/clear` and `resume` into this terminal once you are idle. Works in the herdr CLI and the Herdr app.

**`/wrap all`:** first run `~/.claude/hooks/wrap-all.sh` (sends `/wrap` to every other idle Claude agent in this herdr; busy ones are skipped and listed), then do the steps below for this session.

1. **Memory.** Review this conversation for facts worth keeping across sessions: user preferences or corrections, decisions, project state not recorded in code or git. Save them using your memory rules (update existing files rather than duplicating; add index lines to MEMORY.md). If the project has a status/"Next" line in memory, update it. Skip anything already saved or only relevant to this conversation.
2. **Uncommitted work.** If the working directory is a git repo with uncommitted changes you made, list them in the handoff (do not commit unless the user has asked).
3. **Handoff note.** Run `python3 ~/.claude/hooks/handoff.py path` to get the handoff file path for this session, then write it (overwrite) with at most ~15 lines:
   - `Next:` the one thing to do next
   - `In flight:` open threads, pending agents, uncommitted files
   - `Memory:` names of memory files you just saved/updated
   - Do not paste file contents or long logs.
4. **Auto-clear.** If `$HERDR_PANE_ID` (herdr CLI) or `$HC_TERMINAL_ID` (Herdr app) is set, run exactly: `nohup ~/.claude/hooks/autoclear.sh >/dev/null 2>&1 &` as your last tool call. It finds this terminal itself, waits until you are idle, types `/clear`, then `resume`. If neither is set, skip this and tell the user to type /clear.
5. **Reply** in 2–4 lines: what you saved (memory file names), the Next line, and "Clearing in a few seconds — don't type until it resumes." (or "Safe to /clear" if no herdr).

The handoff is loaded once by a SessionStart hook on the first /clear after it is written, then archived, so a later plain /clear starts clean.
