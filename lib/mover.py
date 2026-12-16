"""Moving Claude desks between the herdr CLI and the Herdr app.

A running terminal can't cross from one herdr to the other, but its conversation can: find the
desk's Claude session, let it exit where it is, then start `claude --agent NAME --resume SESSION`
in the same folder on the other side.
"""
import json, os, re, subprocess, time

import herdr_host as HH

SESSIONS = os.path.expanduser("~/.local/share/hgrd/sessions.json")
CORE_STATE = os.path.expanduser("~/.local/state/herdr-core/default/terminals.json")
READY = ("idle", "done")


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def agent_of(argv):
    m = re.search(r"--agent[ =]([A-Za-z0-9_\-]+)", " ".join(argv or []))
    return m.group(1) if m else None


def core_session(terminal):
    """Herdr app fallback: the session in the resume command herdr-core holds for a terminal."""
    d = read_json(CORE_STATE)
    items = d if isinstance(d, list) else d.get("terminals", d)
    items = items.values() if isinstance(items, dict) else items
    for t in items:
        if isinstance(t, dict) and (t.get("address") or t.get("id")) == terminal:
            for w in (t.get("resume") or {}).get("words", {}).values():
                argv = (w.get("record") or {}).get("argv") or []
                if "--resume" in argv:
                    return argv[argv.index("--resume") + 1]
    return None


def desks(host, resolve):
    """{name: desk} for Claude desks in one herdr. resolve(agent, cwd) -> name."""
    seen = read_json(SESSIONS)
    out = {}
    if host == "cli":
        d = HH.jrun("herdr", "pane", "list") or {}
        for p in (d.get("result") or {}).get("panes", []):
            if p.get("agent") != "claude":
                continue
            info = (HH.jrun("herdr", "pane", "process-info", "--pane", p["pane_id"]) or {})
            procs = ((info.get("result") or {}).get("process_info") or {}).get("foreground_processes", [])
            proc = next((x for x in procs if (x.get("argv") or [""])[0] == "claude" or x.get("argv0") == "claude"), None)
            if not proc:
                continue
            pid, cwd = proc.get("pid"), proc.get("cwd") or p.get("cwd")
            sid = (seen.get(str(pid)) or {}).get("session_id")
            if not sid:
                g = HH.jrun("herdr", "pane", "get", p["pane_id"]) or {}
                sid = (((g.get("result") or {}).get("pane") or {}).get("agent_session") or {}).get("value")
            agent = agent_of(proc.get("argv"))
            out[resolve(agent, cwd)] = {"host": "cli", "handle": p["pane_id"], "pid": pid, "cwd": cwd,
                                        "agent": agent, "session": sid, "status": p.get("agent_status") or ""}
    else:
        for a in HH.App().agents():
            g = HH.jrun("hc", "get", a["id"], "--json") or {}
            fg = g.get("foreground") or {}
            pid, cwd = fg.get("pid"), fg.get("cwd") or g.get("cwd")
            sid = (seen.get(str(pid)) or {}).get("session_id") or core_session(a["id"])
            agent = agent_of(fg.get("argv"))
            out[resolve(agent, cwd)] = {"host": "app", "handle": a["id"], "pid": pid, "cwd": cwd,
                                        "agent": agent, "session": sid, "status": a["status"]}
    return out


BACKGROUND = re.compile(r"\b\d+ (?:shells?|background tasks?|tasks?|agents?) (?:still )?running|Background work is running", re.I)


def screen(desk):
    """The desk's visible screen text (last part)."""
    if desk["host"] == "cli":
        raw = HH.run("herdr", "pane", "read", desk["handle"])[1]      # plain text (JSON on some versions)
        try:
            r = json.loads(raw).get("result") or {}
            text = r.get("text") or (r.get("read") or {}).get("text") or ""
        except ValueError:
            text = raw
    else:
        text = HH.run("hc", "read", desk["handle"])[1]
    return text[-4000:]


def background_shells(pid):
    """Shells Claude's Bash tool left running in the background (children of the Claude process)."""
    out = HH.run("ps", "-axo", "pid=,ppid=,command=")[1]
    return [line.split(None, 2)[0] for line in out.splitlines()
            if len(line.split(None, 2)) == 3 and line.split(None, 2)[1] == str(pid) and "shell-snapshots" in line]


def background_work(desk):
    """What is still running in a desk's background (a shell, a task), or None."""
    n = len(background_shells(desk["pid"]))
    if n:
        return f"{n} background shell{'s' if n > 1 else ''} running"
    m = BACKGROUND.search(screen(desk))
    return m.group(0) if m else None


def press_esc(desk):
    if desk["host"] == "cli":
        subprocess.run(["herdr", "pane", "send-keys", desk["handle"], "Escape"], capture_output=True, timeout=10)
    else:
        subprocess.run(["hc", "keys", desk["handle"], "esc"], capture_output=True, timeout=10)


def exit_desk(desk, wait=45):
    """Type /exit into a desk, wait for its Claude to end, then close the pane it leaves behind.
    If Claude asks first (background work still running), answer Stay and report failure."""
    h = HH.host(desk["host"])
    h.send(desk["handle"], "/exit")
    for i in range(wait * 2):
        if not alive(desk["pid"]):
            break
        if i % 4 == 3 and "Background work is running" in screen(desk):
            press_esc(desk)
            return False
        time.sleep(0.5)
    else:
        return False
    time.sleep(0.5)
    if desk["host"] == "cli":
        if HH.jrun("herdr", "pane", "get", desk["handle"]):
            subprocess.run(["herdr", "pane", "close", desk["handle"]], capture_output=True, timeout=10)
    else:
        g = HH.jrun("hc", "get", desk["handle"], "--json") or {}
        if g.get("state") == "live":
            import app_grid as AG
            pane = AG.pane_of(desk["handle"])
            if pane and pane.startswith("p"):
                subprocess.run(["herdr-app", "do", "pane.close", "--pane", pane], capture_output=True, timeout=10)
    return True


def kill_desk(desk, wait=10):
    """Close a desk's pane without asking (hgrd close --force). Claude keeps the conversation on disk."""
    if desk["host"] == "cli":
        subprocess.run(["herdr", "pane", "close", desk["handle"]], capture_output=True, timeout=10)
    else:
        import app_grid as AG
        pane = AG.pane_of(desk["handle"])
        subprocess.run(["hc", "kill", desk["handle"]], capture_output=True, timeout=10)
        if pane and pane.startswith("p"):
            subprocess.run(["herdr-app", "do", "pane.close", "--pane", pane], capture_output=True, timeout=10)
    for _ in range(wait * 2):
        if not alive(desk["pid"]):
            return True
        time.sleep(0.5)
    try:
        os.kill(int(desk["pid"]), 15)
    except (OSError, ValueError, TypeError):
        pass
    time.sleep(1)
    return not alive(desk["pid"])


def memory_mb(pid):
    """Resident memory of a process and everything under it, in MB."""
    out = HH.run("ps", "-axo", "pid=,ppid=,rss=")[1]
    rows = [line.split() for line in out.splitlines() if len(line.split()) == 3]
    kids, rss = {}, {}
    for p, pp, r in rows:
        kids.setdefault(pp, []).append(p); rss[p] = int(r)
    todo, total = [str(pid)], 0
    while todo:
        p = todo.pop(); total += rss.get(p, 0); todo += kids.get(p, [])
    return total // 1024


def ancestors(pid):
    """This process and its parents, as ints (so close never ends the session running it)."""
    out = HH.run("ps", "-axo", "pid=,ppid=")[1]
    parent = {int(a): int(b) for a, b in (line.split() for line in out.splitlines() if len(line.split()) == 2)}
    seen, p = set(), pid
    while p and p not in seen:
        seen.add(p); p = parent.get(p)
    return seen
