---
name: wrap-all
description: Wrap every Claude session at once — send /wrap to every other idle Claude agent in herdr (CLI or app), then wrap this session too. Use only when the user types /wrap-all or asks to wrap all agents/sessions.
---

# /wrap-all — wrap every agent, then this one

1. Run `~/.claude/hooks/wrap-all.sh`. It works in the herdr CLI and the Herdr app, sends `/wrap` to every other **idle** Claude agent there (it skips this one), and lists the busy ones it skipped. Note both lists.
2. Do not send the skipped (busy) agents anything.
3. Now wrap this session: follow the `/wrap` skill (`~/.claude/skills/wrap/SKILL.md`) steps 1–4 exactly (memory, uncommitted work, handoff note, auto-clear as the last tool call).
4. **Reply** in up to 5 lines: which panes got `/wrap`, which were skipped as busy (so the user can /wrap them later), what you saved here, the Next line, and "Clearing in a few seconds — don't type until it resumes." (or "Safe to /clear" if no herdr).
