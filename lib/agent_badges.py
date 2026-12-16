#!/usr/bin/env python3
"""agent_badges: one color per agent, shown as a pane tint, a pane label and a status-line badge.
Works in the herdr CLI and the Herdr app.

  python3 agent_badges.py session-start   (SessionStart hook; reads hook JSON on stdin; in the Herdr app
                                          also registers how to resume this session after a reboot)
  python3 agent_badges.py session-end     (SessionEnd hook; resets the tint)
  python3 agent_badges.py apply           apply to every running Claude agent now
  python3 agent_badges.py reset           remove tints and labels from every Claude agent
  python3 agent_badges.py show            list agents and their colors
  python3 agent_badges.py where           which settings files are in use

Settings, most specific wins:
  1. your file: $HGRD_SETTINGS, else ~/.config/hgrd/settings.json,
     else ~/.claude/agent-badges.json (older name, still read)
  2. the built-in agents in defaults/agents.json, used only when you have no file of your own
     (or when yours says "_include_defaults": true). "hide": true on an agent drops it.
Fails silently in hooks: a badge must never break a session.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)


def _carry_over_old_name():
    """hgrd used to be called agent-grid: honour AGENTGRID_* settings and move its data folder once."""
    for k, v in list(os.environ.items()):
        if k.startswith("AGENTGRID_") and "HGRD_" + k[10:] not in os.environ:
            os.environ["HGRD_" + k[10:]] = v
    old, new = os.path.expanduser("~/.local/share/agentgrid"), os.path.expanduser("~/.local/share/hgrd")
    try:
        if os.path.isdir(old) and not os.path.islink(old) and not os.path.exists(new):
            os.rename(old, new)
            os.symlink(new, old)          # anything still using the old path keeps working
    except OSError:
        pass


_carry_over_old_name()
DEFAULTS = os.path.join(HERE, "..", "defaults", "agents.json")
NEW_CONF = os.path.expanduser("~/.config/hgrd/settings.json")
OLD_CONF = os.path.expanduser("~/.claude/agent-badges.json")


def conf_path():
    """Your own settings file: the one in use, or where a new one goes."""
    if os.environ.get("HGRD_SETTINGS"):
        return os.path.expanduser(os.environ["HGRD_SETTINGS"])
    for p in (NEW_CONF, os.path.expanduser("~/.config/agent-grid/settings.json"), OLD_CONF):
        if os.path.exists(p):
            return p
    return NEW_CONF


CONF = conf_path()


RECENTS = os.path.expanduser("~/.claude/agent-recents.json")
# Colors handed out to new agents, in order (Tokyo Night family plus extras), skipping ones in use.
PALETTE = ["#9ece6a", "#7aa2f7", "#f7768e", "#e0af68", "#2ac3de", "#bb9af7", "#ff9e64", "#73daca",
           "#ff7a93", "#b9f27c", "#db4b4b", "#7dcfff", "#c3e88d", "#f6c177", "#eb6f92", "#9ccfd8",
           "#c4a7e7", "#ea9a97", "#a6da95", "#8aadf4"]
EMOJI = ["🤖", "🔷", "🔶", "🟣", "🟢", "🔵", "🟠", "🟡", "⭐", "⚡", "🧩", "🛰️"]


def derive_tint(color, base="#0b0c12", amount=0.2):
    """Very dark tint of the agent's color, so pane text stays readable."""
    c, b = rgb(color), rgb(base)
    return "#" + "".join(f"{round(b[i] + (c[i] - b[i]) * amount):02x}" for i in range(3))


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return {}


def load_raw():
    """Your own settings file as written (empty if you have none)."""
    return read_json(CONF)


def merged():
    """Defaults (when they apply) overlaid with your file, field by field."""
    mine = load_raw()
    out = {}
    if not os.path.exists(CONF) or mine.get("_include_defaults"):
        for k, v in read_json(DEFAULTS).items():
            if not k.startswith("_") and isinstance(v, dict):
                out[k] = dict(v)
    for k, v in mine.items():
        if not k.startswith("_") and isinstance(v, dict):
            out[k] = {**out.get(k, {}), **v}
    return out


def load():
    out = {}
    for k, v in merged().items():
        if v.get("hide"):
            continue
        v = dict(v)
        v.setdefault("emoji", "🤖")
        v.setdefault("color", "#a9b1d6")
        v.setdefault("tint", derive_tint(v["color"]))
        v.setdefault("aliases", [])
        out[k] = v
    return out


def save_raw(raw):
    if not os.path.exists(CONF):                 # first file of your own: keep the built-in agents too
        raw.setdefault("_include_defaults", True)
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
    tmp = CONF + ".tmp"
    with open(tmp, "w") as f:
        json.dump(raw, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, CONF)


def set_color(name, color, emoji=None):
    raw = load_raw()
    e = raw.setdefault(name, {})
    e["color"] = color
    e["tint"] = derive_tint(color)
    if emoji:
        e["emoji"] = emoji
    e.setdefault("aliases", [])
    save_raw(raw)


def ensure(name):
    """Make sure an agent has a badge; new names get the next unused color. Returns (name, badge)."""
    n, b = resolve(name)
    if b:
        return n, b
    raw = load_raw()
    used = {v.get("color", "").lower() for v in merged().values()}
    color = next((c for c in PALETTE if c.lower() not in used), PALETTE[len(used) % len(PALETTE)])
    used_e = {v.get("emoji") for v in merged().values()}
    emoji = next((e for e in EMOJI if e not in used_e), "🤖")
    raw[name] = {"emoji": emoji, "color": color, "tint": derive_tint(color), "aliases": []}
    save_raw(raw)
    return resolve(name)


def recents():
    try:
        with open(RECENTS) as f:
            return json.load(f)
    except Exception:
        return {}


def note_recent(name, cwd):
    import time
    r = recents()
    r[name] = {"cwd": cwd, "last": int(time.time())}
    tmp = RECENTS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(r, f, indent=1)
    os.replace(tmp, RECENTS)


def home_folder(name):
    """Where an agent normally runs: last seen folder, its agent file's 'from ~/...', or ~/Developer/<name>."""
    r = recents().get(name, {})
    if r.get("cwd") and os.path.isdir(r["cwd"]):
        return r["cwd"]
    b = load().get(name, {})
    if b.get("cwd"):
        return os.path.expanduser(b["cwd"])
    for d in (f"~/Developer/{name}", f"~/Developer/GitRepository/{name}"):
        if os.path.isdir(os.path.expanduser(d)):
            return os.path.expanduser(d)
    return os.path.expanduser("~")


def resolve(hint=None, cwd=None):
    """Return (name, badge) for an agent name or folder; badge is None if unknown."""
    conf = load()
    for cand in [hint, os.path.basename((cwd or "").rstrip("/"))]:
        if not cand:
            continue
        for name, b in conf.items():
            if cand.lower() == name.lower() or cand.lower() in [a.lower() for a in b.get("aliases", [])]:
                return name, b
    return (hint or os.path.basename((cwd or "").rstrip("/")) or "?"), None


def rgb(hexs):
    h = hexs.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def badge_text(hint=None, cwd=None):
    """Colored status-line badge, e.g. ' 🧭 PLANNER ' white-on-color."""
    name, b = resolve(hint, cwd)
    if not b:
        return f"\033[1;30;47m {name.upper()} \033[0m"
    r, g, bl = rgb(b["color"])
    return f"\033[1;38;2;11;12;18;48;2;{r};{g};{bl}m {b['emoji']} {name.upper()} \033[0m"


def ps(pid, field):
    r = subprocess.run(["ps", "-o", f"{field}=", "-p", str(pid)], capture_output=True, text=True)
    return r.stdout.strip()


def claude_ancestor():
    """Walk up from this process to the Claude CLI; return (pid, tty, --agent name)."""
    pid = os.getppid()
    for _ in range(8):
        if not pid or pid == "1":
            break
        args = ps(pid, "command")
        if re.match(r"^(\S*/)?claude(\s|$)", args):
            m = re.search(r"--agent[ =](\S+)", args)
            tty = ps(pid, "tty")
            return pid, (tty if tty and tty != "??" else None), (m.group(1) if m else None)
        pid = ps(pid, "ppid")
    return None, None, None


def write_tty(tty, seq):
    if not tty:
        return
    try:
        fd = os.open(f"/dev/{tty}", os.O_WRONLY | os.O_NOCTTY)
        os.write(fd, seq.encode()); os.close(fd)
    except OSError:
        pass


def tint(tty, b):
    write_tty(tty, f"\033]11;{b['tint']}\007" if b else "\033]111\007")


def herdr(*args):
    try:
        r = subprocess.run(["herdr", *args], capture_output=True, text=True, timeout=5)
        return json.loads(r.stdout) if r.stdout.strip().startswith("{") else None
    except Exception:
        return None


def app_pane(terminal):
    """The Herdr app pane showing a terminal (t7), or None."""
    try:
        r = subprocess.run(["herdr-app", "ls"], capture_output=True, text=True, timeout=5)
        for sp in json.loads(r.stdout).get("spaces", []):
            for tb in sp.get("tabs", []):
                for t in tb.get("terminals", []):
                    if t.get("terminal") == terminal and t.get("pane", "").startswith("p"):
                        return t["pane"]
    except Exception:
        pass
    return None


def app_label(terminal, name, b):
    pane = app_pane(terminal) if terminal else None
    if pane:
        subprocess.run(["herdr-app", "do", "pane.rename", "--pane", pane, "--name",
                        f"{b['emoji']} {name}" if b else ""], capture_output=True, timeout=5)


def label(pane, name, b):
    """Name the pane after its agent: herdr CLI pane id, or app terminal id like t7."""
    if not pane:
        return
    if re.match(r"^t\w+$", pane):
        return app_label(pane, name, b)
    if b:
        herdr("pane", "rename", pane, f"{b['emoji']} {name}")
    else:
        herdr("pane", "rename", pane, "--clear")


def session_start():
    try:
        d = json.load(sys.stdin)
    except Exception:
        d = {}
    cpid, tty, agent = claude_ancestor()
    cwd = d.get("cwd") or os.getcwd()
    name, b = resolve(d.get("agent_type") or agent, cwd)
    if not b and agent:                       # a named agent we haven't seen: give it a color
        name, b = ensure(agent)
    try:
        note_recent(name, cwd)
    except Exception:
        pass
    tint(tty, b)
    label(os.environ.get("HERDR_PANE_ID") or os.environ.get("HC_TERMINAL_ID"), name, b)
    register_resume(cpid, tty, agent, d.get("session_id"), cwd)
    note_session(cpid, agent, d.get("session_id"), cwd)


SESSIONS = os.path.expanduser("~/.local/share/hgrd/sessions.json")


def note_session(cpid, agent, session_id, cwd):
    """Remember which Claude session each running Claude process holds (for hgrd move)."""
    if not cpid or not session_id:
        return
    try:
        cur = read_json(SESSIONS)
        live = {}
        for k, v in cur.items():                     # drop processes that are gone
            try:
                os.kill(int(k), 0); live[k] = v
            except (OSError, ValueError):
                pass
        import time as _t
        live[str(cpid)] = {"session_id": session_id, "agent": agent, "cwd": cwd, "ts": int(_t.time())}
        os.makedirs(os.path.dirname(SESSIONS), exist_ok=True)
        tmp = SESSIONS + ".tmp"
        with open(tmp, "w") as f:
            json.dump(live, f, indent=1)
        os.replace(tmp, SESSIONS)
    except Exception:
        pass


def register_resume(cpid, tty, agent, session_id, cwd):
    """Herdr app: tell herdr-core how to bring this session back after a reboot or crash.
    (The herdr CLI does this itself through its Claude integration.)"""
    if os.environ.get("HERDR_PANE_ID") or not os.environ.get("HC_TERMINAL_ID") or not os.environ.get("OSC7577_TOKEN"):
        return
    if os.environ.get("HGRD_NO_RESUME"):
        return
    try:
        import herdr_host as HH
        argv = HH.resume_argv(agent, session_id)
        seq = HH.resume_report(cpid, argv, cwd) if argv else None
        if seq:
            write_tty(tty, seq)
    except Exception:
        pass


def session_end():
    _, tty, _ = claude_ancestor()
    write_tty(tty, "\033]111\007")
    if os.environ.get("HERDR_PANE_ID"):
        herdr("pane", "rename", os.environ["HERDR_PANE_ID"], "--clear")
    elif os.environ.get("HC_TERMINAL_ID"):
        app_label(os.environ["HC_TERMINAL_ID"], "", None)


def claude_panes():
    d = herdr("pane", "list") or {}
    out = []
    for p in (d.get("result") or {}).get("panes", []):
        if p.get("agent") != "claude":
            continue
        info = herdr("pane", "process-info", "--pane", p["pane_id"]) or {}
        out.append((p, json.dumps(info)))
    return out


def tty_for(pane, info_json):
    for pid in re.findall(r'"foreground_process_group_id"\s*:\s*(\d+)', info_json) + re.findall(r'"pid"\s*:\s*(\d+)', info_json):
        t = ps(pid, "tty")
        if t and t != "??":
            return t
    return None


def agent_for(pane, info_json):
    m = re.search(r'--agent[ =]([A-Za-z0-9_\-]+)', info_json)
    return m.group(1) if m else (pane.get("terminal_title_stripped") or None)


def app_agents():
    """[(terminal, tty, agent name, cwd)] for Claude agents in the Herdr app."""
    import herdr_host as HH
    out = []
    for a in HH.App().agents():
        d = HH.jrun("hc", "get", a["id"], "--json") or {}
        fg = d.get("foreground") or {}
        tty = ps(fg["pid"], "tty") if fg.get("pid") else None
        out.append((a["id"], tty if tty and tty != "??" else None, HH.agent_name(a["id"]), fg.get("cwd") or d.get("cwd")))
    return out


def apply_all(reset=False):
    """Repaint every Claude agent in every herdr that is running (CLI and app), not just the one typed in."""
    import herdr_host as HH
    done = False
    if HH.jrun("hc", "ls", "--json"):
        _apply_app(reset); done = True
    if HH.jrun("herdr", "pane", "list"):
        _apply_cli(reset); done = True
    if not done:
        print("no herdr is running")


def _apply_app(reset=False):
    if True:
        rows = []
        for tid, tty, agent, cwd in app_agents():
            name, b = resolve(agent, cwd)
            if reset:
                write_tty(tty, "\033]111\007"); app_label(tid, "", None)
            else:
                tint(tty, b); app_label(tid, name, b)
            rows.append(f"  {tid:<8} {tty or '?':<9} {(b['emoji'] + ' ') if b else '  '}{name}")
        print(("reset" if reset else "applied") + f" {len(rows)} Claude agent(s) in the Herdr app:")
        print("\n".join(rows) if rows else "  none found")


def _apply_cli(reset=False):
    rows = []
    for p, info in claude_panes():
        tty = tty_for(p, info)
        name, b = resolve(agent_for(p, info), p.get("cwd"))
        if reset:
            write_tty(tty, "\033]111\007"); herdr("pane", "rename", p["pane_id"], "--clear")
        else:
            tint(tty, b); label(p["pane_id"], name, b)
            try:
                note_recent(name, p.get("cwd"))
            except Exception:
                pass
        rows.append(f"  {p['pane_id']:<8} {tty or '?':<9} {(b['emoji'] + ' ') if b else '  '}{name}{'' if b or reset else '  (no badge set)'}")
    print(("reset" if reset else "applied") + f" {len(rows)} Claude pane(s) in the herdr CLI:")
    print("\n".join(rows) if rows else "  none found")


def where():
    print(f"your settings: {CONF}" + ("" if os.path.exists(CONF) else "  (none yet: using the built-in agents)"))
    print(f"built-in agents: {os.path.realpath(DEFAULTS)}")
    print("built-in agents in use: " + ("yes" if not os.path.exists(CONF) or load_raw().get("_include_defaults") else "no (your file replaces them)"))


def show():
    for name, b in load().items():
        r, g, bl = rgb(b["color"]); tr, tg, tb = rgb(b["tint"])
        print(f"\033[48;2;{tr};{tg};{tb}m  \033[0m " + badge_text(name) + f"  {', '.join(b.get('aliases', []))}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
    try:
        {"session-start": session_start, "session-end": session_end, "apply": apply_all,
         "reset": lambda: apply_all(reset=True), "show": show, "where": where}.get(cmd, show)()
    except Exception:
        if cmd in ("session-start", "session-end"):
            sys.exit(0)
        raise
