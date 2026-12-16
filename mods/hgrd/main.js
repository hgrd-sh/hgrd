// hgrd — herd your grids, inside the Herdr app.
// Opened from the command palette ("hgrd: your grids") as an overlay.
// Lists every grid with where it lives, what is running and how much memory it uses.
// ↑/↓ choose · Enter open · c close · m move · x take apart · n new · p colors · h help · Esc/q close.
// All the work is done by the `hgrd` command (installed by hgrd's install.sh).

import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { exec, home, props, closeOverlay, theme, checking } from "herdr";

const strip = (s) => (s || "").replace(/\x1b\[[0-9;]*m/g, "").trim();
const mb = (n) => (n >= 1024 ? `${(n / 1024).toFixed(1)} GB` : `${n} MB`);

async function hgrd(args) {
  const argv = [...args, "--host", "app"];
  let r = await exec("hgrd", argv, { timeout: 180000 });
  if (r.code === 127 || /not found|No such file/i.test(r.stderr || "")) {
    r = await exec(`${home()}/.local/bin/hgrd`, argv, { timeout: 180000 });
  }
  return r;
}

export default class Hgrd extends View {
  init(_props, cx) {
    this.handle = cx.focus_handle();
    this.handle.focus();
    this.data = null;
    this.cur = 0;
    this.msg = "";
    this.busy = "";
    this.picking = null; // new grid: { cur, chosen: [] }
    this.confirm = null; // { args, doing, ask }: close / move / take apart wait for y
    if (checking()) {
      this.data = { here: "app", grids: [], free_agents: [], recent_agents: [] };
      return;
    }
    this.load(cx);
  }

  load(cx) {
    cx.spawn(async (cx) => {
      const r = await hgrd(["status", "--json"]);
      try {
        this.data = JSON.parse(r.stdout);
      } catch (e) {
        this.data = { here: "app", grids: [], free_agents: [], recent_agents: [] };
        this.msg = r.code === 127 ? "The hgrd command isn't installed. Run install.sh from the hgrd repo." : strip(r.stderr) || "Couldn't read your grids.";
      }
      cx.notify();
    });
  }

  rows() {
    return [...(this.data?.grids ?? []), { name: null }];
  }

  act(what, cx) {
    const g = this.rows()[this.cur];
    if (what === "new" || (what === "open" && !g.name)) {
      this.picking = { cur: 0, chosen: [] };
      return cx.notify();
    }
    if (what === "help") return this.run(["help"], "Opening the help page…", cx);
    if (what === "colors") return this.run(["colors", "--bg"], "Opening the color page…", cx);
    if (!g.name) return this.say("Pick a grid first", cx);
    if (what === "open") return this.run(["open", g.name], `Opening ${g.name}…`, cx);
    const running = (g.running ?? []).map((d) => d.name);
    if (what === "close" && !g.host) return this.say(`'${g.name}' is already closed`, cx);
    if (what === "close")
      return this.ask(["close", g.name], `Closing ${g.name}, saving each conversation…`,
        `Close ${g.name}? Ends ${running.join(", ") || "nothing (none running)"}; busy ones are skipped, conversations kept.`, cx);
    if (what === "move") {
      if (!g.host) return this.say(`'${g.name}' is closed; open it first`, cx);
      const to = g.host === "cli" ? "app" : "cli";
      return this.ask(["move", g.name, "--to", to], `Moving ${g.name} to the ${to === "app" ? "Herdr app" : "herdr CLI"}…`,
        `Move ${g.name} to the ${to === "app" ? "Herdr app" : "herdr CLI"}? Its agents restart there with their conversations.`, cx);
    }
    if (what === "off") {
      if (g.host !== "app") return this.say(g.host ? `'${g.name}' lives in the herdr CLI; take it apart there` : `'${g.name}' is already closed`, cx);
      return this.ask(["off", g.name], `Taking ${g.name} apart…`,
        `Take ${g.name} apart? The agents keep running as separate tabs; the grid layout goes.`, cx);
    }
  }

  ask(args, doing, question, cx) {
    this.confirm = { args, doing, question };
    this.msg = "";
    cx.notify();
  }

  say(m, cx) {
    this.msg = m;
    cx.notify();
  }

  run(args, doing, cx) {
    if (this.busy) return;
    this.busy = doing;
    this.msg = "";
    cx.notify();
    cx.spawn(async (cx) => {
      const r = await hgrd(args);
      const out = strip([r.stdout, r.stderr].filter(Boolean).join("\n"));
      this.busy = "";
      this.msg = out.split("\n").slice(-4).join("\n") || (r.code === 0 ? "Done" : "Something went wrong");
      if (args[0] === "open" && r.code === 0) return closeOverlay(props()?.overlay);
      const s = await hgrd(["status", "--json"]);
      try {
        this.data = JSON.parse(s.stdout);
      } catch (e) {}
      cx.notify();
    });
  }

  pickKey(key, cx) {
    const p = this.picking;
    const list = this.data?.recent_agents ?? [];
    if (key === "escape" || key === "q") this.picking = null;
    else if (key === "up" || key === "k") p.cur = Math.max(0, p.cur - 1);
    else if (key === "down" || key === "j") p.cur = Math.min(list.length - 1, p.cur + 1);
    else if (key === "space") {
      const n = list[p.cur];
      if (p.chosen.includes(n)) p.chosen = p.chosen.filter((x) => x !== n);
      else if (p.chosen.length < 4) p.chosen.push(n);
      else this.msg = "Four at most";
    } else if (key === "enter") {
      const names = p.chosen.length ? p.chosen : [list[p.cur]].filter(Boolean);
      this.picking = null;
      if (names.length) return this.run(names, `Opening a grid with ${names.join(", ")}…`, cx);
    } else return false;
    cx.notify();
    return true;
  }

  onKey(e, cx) {
    if (this.busy) return;
    const key = e.key;
    if (this.picking) {
      if (this.pickKey(key, cx)) cx.stop_propagation();
      return;
    }
    if (this.confirm) {
      const c = this.confirm;
      this.confirm = null;
      cx.stop_propagation();
      if (key === "y") return this.run(c.args, c.doing, cx);
      return this.say("Cancelled, nothing changed", cx);
    }
    const n = this.rows().length;
    const map = { enter: "open", o: "open", c: "close", m: "move", x: "off", n: "new", p: "colors", h: "help" };
    if (key === "escape" || key === "q") closeOverlay(props()?.overlay);
    else if (key === "up" || key === "k") (this.cur = Math.max(0, this.cur - 1)), (this.msg = "");
    else if (key === "down" || key === "j") (this.cur = Math.min(n - 1, this.cur + 1)), (this.msg = "");
    else if (map[key]) return this.act(map[key], cx), cx.stop_propagation();
    else return;
    cx.notify();
    cx.stop_propagation();
  }

  render(cx) {
    const t = theme();
    const tagColor = { cli: t.ansi6 || t.accent, app: t.ansi5 || t.accent };
    const tag = (h) =>
      div().w(64).text_color(h ? tagColor[h] : t.dim).font_semibold().child(h ? `[${h}]` : "[closed]");
    const head = h_flex()
      .items_center()
      .gap(10)
      .child(div().text_size(16).font_semibold().text_color(t.foreground).child("🧩 hgrd"))
      .child(div().text_color(t.muted).child("herd your grids"))
      .child(div().flex_1())
      .child(div().text_size(11).text_color(t.dim).child("Esc"));

    let body;
    if (!this.data) {
      body = h_flex().gap(8).text_color(t.muted).child(div().frames(["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"], 90)).child("Looking at your grids…");
    } else if (this.picking) {
      const list = this.data.recent_agents ?? [];
      body = v_flex()
        .gap(2)
        .child(div().text_color(t.muted).pb(6).child("New grid: pick up to 4 agents (space to tick, enter to open)"))
        .children(
          list.map((n, i) => {
            const on = this.picking.chosen.includes(n);
            const sel = i === this.picking.cur;
            return h_flex()
              .id(`a-${n}`)
              .gap(10)
              .px(10)
              .py(4)
              .rounded(6)
              .bg(sel ? t.selected : t.popover)
              .cursor_pointer()
              .on_click((_e, cx) => {
                this.picking.cur = i;
                this.pickKey("space", cx);
              })
              .child(div().w(22).text_color(on ? t.done || t.accent : t.dim).child(on ? `${this.picking.chosen.indexOf(n) + 1}✓` : "·"))
              .child(div().text_color(t.foreground).child(n));
          }),
        );
    } else {
      const rows = this.rows();
      const width = 14;
      body = v_flex()
        .gap(2)
        .children(
          rows.map((g, i) => {
            const sel = i === this.cur;
            const base = h_flex()
              .id(`g-${i}`)
              .items_center()
              .gap(12)
              .px(10)
              .py(6)
              .rounded(6)
              .bg(sel ? t.selected : t.popover)
              .border_l_2()
              .border_color(sel ? t.accent : t.popover)
              .cursor_pointer()
              .hover((s) => s.bg(t.hover))
              .on_click((_e, cx) => {
                this.cur = i;
                this.msg = "";
                cx.notify();
              });
            if (!g.name) return base.child(div().text_color(t.done || t.accent).child("+ new grid")).child(div().text_color(t.dim).child("pick up to 4 agents"));
            const run = g.running ?? [];
            const busy = new Set(run.filter((d) => d.busy).map((d) => d.name));
            const up = new Set(run.map((d) => d.name));
            return base
              .child(div().w(width * 8).font_semibold().text_color(t.foreground).child(g.name))
              .child(tag(g.host))
              .child(div().w(150).text_color(t.muted).child(run.length ? `${run.length} running · ${mb(g.mb)}` : g.host ? "not running" : ""))
              .child(
                h_flex()
                  .flex_1()
                  .gap(6)
                  .flex_wrap()
                  .children(
                    g.agents.map((n) =>
                      div()
                        .text_color(busy.has(n) ? t.working || t.ansi3 : g.host && !up.has(n) ? t.dim : t.muted)
                        .child(busy.has(n) ? `${n}•` : n),
                    ),
                  ),
              );
          }),
        );
    }

    const grids = this.data?.grids ?? [];
    const total = grids.reduce((a, g) => a + (g.mb || 0), 0);
    const count = grids.reduce((a, g) => a + (g.running?.length || 0), 0);
    const key = (k, color, label) =>
      h_flex().gap(4).child(div().font_semibold().text_color(color).child(k)).child(div().text_color(t.dim).child(label));
    const keys = this.picking
      ? h_flex().gap(14).child(key("space", t.foreground, "tick")).child(key("enter", t.ansi2 || t.done, "open")).child(key("esc", t.muted, "back"))
      : h_flex()
          .gap(14)
          .flex_wrap()
          .child(key("↑↓", t.foreground, "choose"))
          .child(key("enter", t.ansi2 || t.done, "open"))
          .child(key("c", t.ansi1 || t.blocked, "close"))
          .child(key("m", t.ansi5 || t.accent, "move"))
          .child(key("x", t.ansi3 || t.working, "take apart"))
          .child(key("n", t.ansi2 || t.done, "new"))
          .child(key("p", t.ansi3 || t.working, "colors"))
          .child(key("h", t.ansi6 || t.accent, "help"))
          .child(key("q", t.muted, "quit"));

    return v_flex()
      .id("hgrd")
      .track_focus(this.handle)
      .on_key_down((e, cx) => this.onKey(e, cx))
      .size_full()
      .p(18)
      .gap(14)
      .rounded(10)
      .bg(t.popover)
      .text_size(13)
      .child(head)
      .child(body)
      .child(
        div()
          .text_color(t.dim)
          .child(this.data ? `${count} Claude sessions in grids · ${mb(total)} · you're in the Herdr app` : ""),
      )
      .child(
        this.confirm
          ? h_flex().gap(10).flex_wrap()
              .child(div().font_semibold().text_color(t.ansi1 || t.blocked).child(this.confirm.question))
              .child(h_flex().gap(4).child(div().font_semibold().text_color(t.foreground).child("y")).child(div().text_color(t.dim).child("yes · any other key cancels")))
          : this.busy
          ? h_flex().gap(8).text_color(t.working || t.accent).child(div().frames(["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"], 90)).child(this.busy)
          : div().text_color(this.msg ? t.foreground : t.dim).child(this.msg || ""),
      )
      .child(keys);
  }
}
