"""Grids in the Herdr app (herdr-app + hc). The herdr CLI side lives in bin/hgrd.

A grid is an app space named "🧩 NAME" with one tab split 2x2. Agents not running are started
in it; agents already running in the app are moved in (focus a grid pane, take the agent's pane
away, give it a new pane beside the focused one) and moved back on `off`. The person's view is
put back afterwards unless they asked to go to the grid.
"""
import json, os, shlex, subprocess, time

import herdr_host as HH

PLAN = [None, ("right", 0), ("down", 0), ("down", 1)]   # 2x2: top-left, top-right, bottom-left, bottom-right


class AppError(Exception):
    pass


def app(*args, ok_fail=False):
    """Run `herdr-app <args>`; return its JSON."""
    try:
        r = subprocess.run(["herdr-app", *args], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        if ok_fail:
            return {}
        raise AppError(f"herdr-app {' '.join(args[:2])} failed: {e}")
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {}
    if (r.returncode != 0 or "error" in d) and not ok_fail:
        raise AppError(f"herdr-app {' '.join(args[:2])}: {d.get('error') or (r.stderr or r.stdout).strip()[:200]}")
    return d


def do(cmd, **kw):
    args = ["do", cmd]
    for k, v in kw.items():
        if v is None:
            continue
        args += [f"--{k}", json.dumps(v) if isinstance(v, (list, bool)) else str(v)]
    return app(*args)


def layout():
    """Spaces with their tabs and terminals: [{id, name, tabs: [{id, terminals: [{terminal, pane}]}]}]."""
    return app("ls").get("spaces", [])


def find_terminal(tid, spaces=None):
    """(space, tab, pane) holding a terminal, or (None, None, None)."""
    for sp in spaces or layout():
        for tb in sp.get("tabs", []):
            for t in tb.get("terminals", []):
                if t.get("terminal") == tid:
                    return sp, tb, t.get("pane")
    return None, None, None


def status():
    return app("status", ok_fail=True)


def restore(view):
    """Put the person's view back where it was."""
    if not view.get("space"):
        return
    ids = {sp["id"] for sp in layout()}
    if view["space"] not in ids:
        return
    do("space.select", id=view["space"])
    if view.get("tab"):
        app("do", "tab.select", "--id", view["tab"], ok_fail=True)
    if view.get("focused_pane"):
        app("do", "pane.focus", "--pane", view["focused_pane"], ok_fail=True)


def start_argv(cmd, folder):
    return ["sh", "-c", f"cd {shlex.quote(folder)} && exec {cmd}"]


def running():
    """{agent name: terminal id} for Claude agents in the app started with --agent."""
    out = {}
    for a in HH.App().agents():
        n = HH.agent_name(a["id"])
        if n:
            out[n] = a["id"]
    return out


def pane_of(tid):
    return find_terminal(tid)[2]


def move(tid, beside_pane, place):
    """Move a running terminal next to beside_pane (place right/down) or into a new tab there."""
    do("pane.focus", pane=beside_pane)
    do("terminal.park", terminal=tid)
    for _ in range(20):                               # park is applied after the core replies
        if not (pane_of(tid) or "").startswith("p"):
            break
        time.sleep(0.15)
    do("terminal.keep", terminal=tid, place=place)
    for _ in range(30):
        p = pane_of(tid)
        if p and p.startswith("p"):
            return p
        time.sleep(0.15)
    raise AppError(f"couldn't move terminal {tid}")


def open_grid(label, names, home_folder, start_cmd, badge_of, save_state, focus=True):
    """Build the grid. save_state(state) is called as it goes, so `off` can always clean up."""
    view = status()
    run = running()
    spaces = layout()
    state = {"host": "app", "label": label, "names": names, "slots": [], "space": None}
    placed = []
    try:
        for i, n in enumerate(names):
            if n in run:                                         # already running in the app: move it in
                tid = run[n]
                sp, tb, _ = find_terminal(tid, spaces)
                slot = {"name": n, "kind": "moved", "terminal": tid,
                        "from_space": sp and sp["id"], "from_name": sp and sp.get("name")}
                if i == 0:
                    r = do("space.new", name=label, folder=os.path.expanduser("~"), tab="grid", focus=False)
                    state["space"] = r["space"]; save_state(state)
                    holder = pane_of(r["terminal"])
                    pane = move(tid, holder, "right")
                    do("pane.close", pane=holder)
                else:
                    d, t = PLAN[i]
                    pane = move(tid, placed[t], d)
            else:                                                # start it
                argv = start_argv(start_cmd(n), home_folder(n))
                slot = {"name": n, "kind": "started"}
                if i == 0:
                    r = do("space.new", name=label, folder=home_folder(n), tab="grid", argv=argv, focus=False)
                    state["space"] = r["space"]; tid = r["terminal"]
                else:
                    d, t = PLAN[i]
                    r = do("pane.split", direction=d, pane=placed[t], argv=argv)
                    tid = r["terminal"]
                pane = r.get("pane") or pane_of(tid)
                slot["terminal"] = tid
            state["slots"].append(slot); save_state(state)
            placed.append(pane)
            e = badge_of(n)
            app("do", "pane.rename", "--pane", pane, "--name", f"{e} {n}" if e else n, ok_fail=True)
    finally:
        if focus and state["space"]:
            do("space.select", id=state["space"])
            if placed:
                app("do", "pane.focus", "--pane", placed[0], ok_fail=True)
        else:
            restore(view)
    return state


def close_grid(state, say=print):
    """Move moved agents back, give started ones their own space, close the grid space."""
    view = status()
    g = state.get("space")
    try:
        for s in state.get("slots", []):
            spaces = layout()
            sp, tb, pane = find_terminal(s.get("terminal"), spaces)
            if not sp:
                say(f"  {s['name']}: not running any more"); continue
            if sp["id"] != g:
                say(f"  {s['name']}: already out of the grid"); continue
            home = next((x for x in spaces if x["id"] == s.get("from_space")), None)
            if s["kind"] == "moved" and home and home["tabs"] and home["tabs"][0]["terminals"]:
                anchor = home["tabs"][0]["terminals"][0]["pane"]
                move(s["terminal"], anchor, "tab")
                say(f"  {s['name']}: back in '{home.get('name')}'")
            else:
                r = do("space.new", name=s["name"], folder=os.path.expanduser("~"), focus=False)
                holder = pane_of(r["terminal"])
                move(s["terminal"], holder, "right")
                do("pane.close", pane=holder)
                say(f"  {s['name']}: in its own space '{s['name']}'")
        left = next((x for x in layout() if x["id"] == g), None)
        if left and not any(tb["terminals"] for tb in left["tabs"]):
            app("do", "space.close", "--id", g, "--confirmed", "true", ok_fail=True)
        elif left:
            say("  the grid space still has other terminals in it, so it was left open")
    finally:
        restore(view)


def focus_grid(state):
    g = state.get("space")
    if g not in {sp["id"] for sp in layout()}:
        return False
    do("space.select", id=g)
    return True


def in_grid(states):
    """{terminal: grid label} for agents sitting in an open app grid."""
    out, spaces = {}, layout()
    for st in states:
        for sl in st.get("slots", []):
            sp, _, _ = find_terminal(sl.get("terminal"), spaces)
            if sp and sp["id"] == st.get("space"):
                out[sl["terminal"]] = st.get("label")
    return out


def swap(state, ta, tb_):
    pa, pb = pane_of(ta), pane_of(tb_)
    do("pane.swap", pane=pa, target=pb)


def alive(state):
    return state.get("space") in {sp["id"] for sp in layout()}
