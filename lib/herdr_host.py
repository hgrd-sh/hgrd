#!/usr/bin/env python3
"""herdr_host: talk to whichever herdr you're in, the terminal one (herdr CLI) or the Herdr app.

  python3 herdr_host.py where               print "cli", "app" or "none"
  python3 herdr_host.py agents              list Claude agents here: id, name, status
  python3 herdr_host.py autoclear [ID]      wait until this Claude is idle, type /clear, then resume
  python3 herdr_host.py wrap-all [--dry-run]  send /wrap to every other idle Claude; list busy ones

Which herdr: HGRD_HOST=cli|app if set, else the one this terminal belongs to
(herdr sets HERDR_PANE_ID, the app sets HC_TERMINAL_ID), else whichever is running.
"""
import json, os, re, subprocess, sys, time

LOG = os.path.expanduser("~/.claude/handoff/autoclear.log")


def run(*args, timeout=20):
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)


def jrun(*args):
    code, out, _ = run(*args)
    try:
        return json.loads(out) if code == 0 or out.strip().startswith("{") else None
    except ValueError:
        return None


def where():
    forced = (os.environ.get("HGRD_HOST") or os.environ.get("AGENTGRID_HOST") or "").lower()
    if forced in ("cli", "app"):
        return forced
    if os.environ.get("HERDR_PANE_ID") or os.environ.get("HERDR_PLUGIN_ID"):   # a herdr CLI pane or plugin popup
        return "cli"
    if os.environ.get("HC_TERMINAL_ID"):
        return "app"
    if jrun("herdr", "pane", "list"):
        return "cli"
    if jrun("hc", "ls", "--json"):
        return "app"
    return "none"


class CLI:
    """The terminal herdr: panes like w12:p3."""
    name = "cli"

    def self_id(self):
        return os.environ.get("HERDR_PANE_ID")

    def agents(self):
        d = jrun("herdr", "pane", "list") or {}
        out = []
        for p in (d.get("result") or {}).get("panes", []):
            if p.get("agent") == "claude":
                out.append({"id": p["pane_id"], "name": p.get("terminal_title_stripped") or p["pane_id"],
                            "status": p.get("agent_status") or ""})
        return out

    def status(self, pid):
        d = jrun("herdr", "pane", "get", pid) or {}
        return ((d.get("result") or {}).get("pane") or {}).get("agent_status", "")

    def send(self, pid, text):
        return run("herdr", "pane", "run", pid, text)[0] == 0


class App:
    """The Herdr app (herdr-core, `hc`): terminals like t7."""
    name = "app"

    def self_id(self):
        return os.environ.get("HC_TERMINAL_ID")

    def agents(self):
        d = jrun("hc", "ls", "--json") or {}
        out = []
        for t in d.get("terminals", []):
            if t.get("agent") != "claude-code" or t.get("state") != "live":
                continue
            out.append({"id": t["address"], "name": agent_name(t["address"]) or t.get("where", t["address"]),
                        "status": t.get("status") or ""})
        return out

    def status(self, tid):
        d = jrun("hc", "get", tid, "--json") or {}
        return (d.get("status") or {}).get("state", "")

    def send(self, tid, text):
        """Type text as real keystrokes, then Enter. (`hc send` would wrap it in an <hc> note,
        so Claude would read "/clear" as a message instead of running the command.)"""
        keys = ["space" if c == " " else c for c in text]
        if run("hc", "keys", tid, *keys, timeout=30)[0] != 0:
            return False
        time.sleep(0.3)                                # let a slash-command menu settle
        return run("hc", "keys", tid, "enter", timeout=10)[0] == 0


def agent_name(tid):
    """The --agent name a Claude in an app terminal was started with, if any."""
    d = jrun("hc", "get", tid, "--json") or {}
    argv = (d.get("foreground") or {}).get("argv") or d.get("argv") or []
    m = re.search(r"--agent[ =]([A-Za-z0-9_\-]+)", " ".join(argv))
    return m.group(1) if m else None


def host(kind=None):
    kind = kind or where()
    return {"cli": CLI, "app": App}.get(kind, lambda: None)()


# ---------- resume after a reboot (Herdr app) ----------
# herdr-core recovers a lost terminal in place by running the command its program last reported
# with OSC 7577: ESC ] 7577 ; pid=P:time=T:argv=B64,B64..:cwd=B64:mac=SHA256(body ":" token) BEL.
# The token comes from OSC7577_TOKEN in the terminal's environment; pid must be the reporting
# program (here: the Claude process), and the time within a minute of the core's clock.

def resume_report(pid, argv=None, cwd=None, token=None, now=None):
    """The OSC 7577 bytes that set (argv given) or clear (argv None) a terminal's resume command."""
    import base64, hashlib
    token = token or os.environ.get("OSC7577_TOKEN")
    if not token or not pid:
        return None
    b64 = lambda x: base64.b64encode(x.encode()).decode()
    body = f"pid={int(pid)}:time={int(now or time.time())}"
    if argv:
        body += ":argv=" + ",".join(b64(a) for a in argv)
        if cwd and os.path.isabs(cwd):
            body += ":cwd=" + b64(cwd)
    else:
        body += ":clear=1"
    mac = hashlib.sha256(f"{body}:{token}".encode()).hexdigest()
    return f"\033]7577;{body}:mac={mac}\007"


def resume_argv(agent=None, session_id=None):
    """How to bring a Claude session back: claude [--agent NAME] [--resume ID | --continue]."""
    argv = ["claude"]
    if agent:
        argv += ["--agent", agent]
    argv += ["--resume", session_id] if session_id else ["--continue"]
    if any("'" in a or any(ord(c) < 32 for c in a) for a in argv):
        return None
    return argv


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(f"{time.ctime()} {msg}\n")
    except OSError:
        pass


def wait_not(h, tid, state, secs):
    s = ""
    for _ in range(secs):
        s = h.status(tid)
        if s and s != state:
            break
        time.sleep(1)
    return s


def autoclear(tid=None):
    h = host()
    tid = tid or (h.self_id() if h else None)
    if not h or not tid:
        log("no herdr terminal here; skip"); return 1
    s = wait_not(h, tid, "working", 180)          # let Claude finish its /wrap reply
    time.sleep(2)
    log(f"{h.name} {tid} status={s} -> /clear")
    h.send(tid, "/clear")
    time.sleep(4)                                  # new session starts; hooks load the handoff
    wait_not(h, tid, "working", 30)
    log(f"{h.name} {tid} -> resume")
    h.send(tid, "resume")
    return 0


def wrap_all(dry=False):
    h = host()
    if not h:
        print("no herdr found (neither the herdr CLI nor the Herdr app is running)"); return 1
    me = h.self_id()
    sent, busy = [], []
    for a in h.agents():
        if a["id"] == me:
            continue
        if a["status"] == "idle":
            if dry or h.send(a["id"], "/wrap"):
                sent.append(a)
        else:
            busy.append(a)
    verb = "would send" if dry else "sent"
    for a in sent:
        print(f"{verb} /wrap -> {a['name']} ({a['id']})")
    for a in busy:
        print(f"skipped (busy: {a['status'] or 'unknown'}) -> {a['name']} ({a['id']})")
    if not sent and not busy:
        print(f"no other Claude agents in the herdr {'app' if h.name == 'app' else 'CLI'}")
    return 0


def main(a):
    cmd = a[0] if a else "where"
    if cmd == "where":
        print(where()); return 0
    if cmd == "agents":
        h = host()
        for x in (h.agents() if h else []):
            print(f"{x['id']:<10} {x['status']:<8} {x['name']}")
        return 0
    if cmd == "autoclear":
        return autoclear(a[1] if len(a) > 1 else None)
    if cmd == "wrap-all":
        return wrap_all(dry="--dry-run" in a)
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
