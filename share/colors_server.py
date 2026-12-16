"""Color page for hgrd: a tiny server on 127.0.0.1 (random port + secret token) that serves one page,
saves colors to your hgrd settings file and repaints running panes. Stops when the page closes
(or after 20 idle minutes, or Ctrl-C)."""
import json, os, secrets, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
import agent_badges as AB  # noqa: E402

TOKEN = secrets.token_urlsafe(16)
IDLE = 20 * 60
last = [time.time()]
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "colors.html")


def agents_json():
    rec = AB.recents()
    out = []
    for n, b in AB.load().items():
        out.append({"name": n, "emoji": b["emoji"], "color": b["color"], "tint": b["tint"],
                    "last": rec.get(n, {}).get("last", 0)})
    out.sort(key=lambda x: (-x["last"], x["name"]))
    return out


HGRD = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "bin", "hgrd")


def grids_json():
    """Your grids, from the same 'hgrd status --json' the menus use, so the page and menus agree."""
    try:
        r = subprocess.run([sys.executable, "-I", HGRD, "status", "--json"], capture_output=True, text=True, timeout=20)
        d = json.loads(r.stdout)
        return [{"name": g["name"], "host": g["host"], "agents": g["agents"],
                 "busy": [x["name"] for x in g.get("running", []) if x.get("busy")]} for g in d.get("grids", [])]
    except Exception:
        return []


def repaint():
    threading.Thread(target=lambda: subprocess.run(
        [sys.executable, AB.__file__, "apply"],
        capture_output=True), daemon=True).start()


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def ok(self, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(data)

    def authed(self):
        return f"t={TOKEN}" in self.path

    def do_GET(self):
        last[0] = time.time()
        if not self.authed():
            self.send_error(403); return
        if self.path.startswith("/grids"):
            self.ok(json.dumps(grids_json()))
        elif self.path.startswith("/agents"):
            self.ok(json.dumps(agents_json()))
        else:
            self.ok(open(PAGE, encoding="utf-8").read().replace("__TOKEN__", TOKEN), "text/html; charset=utf-8")

    def do_POST(self):
        last[0] = time.time()
        if not self.authed():
            self.send_error(403); return
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        if self.path.startswith("/save"):
            name, color = body.get("name"), (body.get("color") or "").lower()
            if name not in AB.load() or not (len(color) == 7 and color.startswith("#")):
                self.send_error(400); return
            emoji = (body.get("emoji") or "").strip()[:4] or None
            AB.set_color(name, color, emoji)
            repaint()
            self.ok(json.dumps({"ok": True, "tint": AB.derive_tint(color)}))
        elif self.path.startswith("/bye"):
            self.ok("{}")
            threading.Thread(target=lambda: (time.sleep(1.5), os._exit(0)), daemon=True).start()
        else:
            self.send_error(404)


def serve(open_browser=True):
    srv = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("HGRD_PORT", "0"))), H)
    url = f"http://127.0.0.1:{srv.server_address[1]}/?t={TOKEN}"
    print(f"color page: {url}\n(stops when you close the page; Ctrl-C to stop now)")
    sys.stdout.flush()

    def idle():
        while True:
            time.sleep(30)
            if time.time() - last[0] > IDLE:
                os._exit(0)
    threading.Thread(target=idle, daemon=True).start()
    if open_browser and os.environ.get("HGRD_NO_OPEN") != "1":
        subprocess.run(["open", url])
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
