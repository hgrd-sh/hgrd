<p align="center"><img src="assets/png/icon-256.png" alt="" width="96"></p>

<h1 align="center">hgrd</h1>
<p align="center"><em>herd your grids</em></p>

Say it "h-grid". hgrd puts your Claude Code agents into named 2×2 grids in [herdr](https://herdr.dev), in the herdr CLI or the Herdr app, each in its own color. Then it moves a grid between the two, or closes it to free memory, and brings every agent back on its own conversation.

<p align="center"><img src="assets/screens/menu-app.png" alt="The hgrd menu in the Herdr app: three grids, what is running in each, memory used, and the keys" width="720"></p>

## Why

Running eight or ten Claude Code agents means a lot of panes, a lot of memory in idle sessions, and layouts that are gone after a reboot. herdr keeps the CLI and the app separate on purpose, so nothing moved agents from one to the other. hgrd does.

- **Grids:** up to 4 agents per grid in a 2×2 layout, as many grids as you like.
- **Named and remembered:** `hgrd open "team"` goes to the grid, or rebuilds it with the same agents after you closed it.
- **A color per agent:** pane tint, an emoji pane name and a status-line badge, so you always know who you're typing to.
- **Works where you are:** every command acts in the herdr you typed it in (CLI or app), and won't start a second copy of an agent that's already running in the other one.
- **Move between the CLI and the app:** `hgrd move team --to app` exits each idle desk and resumes the same conversation (`claude --agent NAME --resume SESSION`, same folder) on the other side, in a grid with the same name. Busy agents are left alone.
- **Close and resume:** `hgrd close team` ends every Claude in a grid to free memory (about 480 MB per idle session in our tests); `hgrd open team` brings each one back on its conversation.
- **Desks come back after a reboot:** the herdr CLI resumes them itself; in the Herdr app, hgrd's hook registers `claude --agent NAME --resume SESSION` with herdr-core (OSC 7577), so a lost terminal reopens the same agent and conversation.
- **One menu in both herdrs:** a herdr plugin popup in the CLI and a command-palette entry in the app. Close, move and take apart ask before they act.
- **`/wrap` and `/wrap-all`** skills for Claude Code: save memory and a handoff note, then clear and resume automatically.

<p align="center"><img src="assets/screens/menu-cli.png" alt="The same hgrd menu in the herdr CLI" width="720"></p>

<p align="center"><img src="assets/screens/colors.png" alt="The color page: each grid as a card with a colored tile per agent" width="720"></p>

## Install

Needs **macOS**, Python 3.9+, [Claude Code](https://claude.com/claude-code), and herdr: the herdr CLI, the Herdr app (which brings the `hc` command), or both.

```sh
git clone https://github.com/hgrd-sh/hgrd ~/hgrd
~/hgrd/install.sh          # links the command, hooks, skills, app mods and plugin; moves any file it replaces into a backup folder
hgrd init                  # adds 8 starter agents to ~/.claude/agents (never overwrites)
hgrd open "team" planner builder reviewer tester
```

`install.sh` prints the Claude Code hooks to add to `~/.claude/settings.json` for colors and handoffs. It never edits that file itself.

### In the Herdr app

`install.sh` adds two entries to the app's command palette (`⇧⌘P`): **hgrd: your grids** (the same menu as the CLI popup, with sessions and memory per grid) and **hgrd: agent colors** (pick each agent's colour; panes repaint in both herdrs).

### As a herdr plugin

```sh
herdr plugin install hgrd-sh/hgrd        # or, from a clone: herdr plugin link ~/hgrd
```

Then bind a key in `~/.config/herdr/config.toml` (`prefix+a` is free by default) and run `herdr server reload-config`:

```toml
[[keys.command]]
key = "prefix+a"
type = "plugin_action"
command = "hgrd.menu"
description = "hgrd grids"
```

`prefix+a` opens a popup with your grids: `enter` open · `c` close · `m` move to the other herdr · `x` take apart · `n` new grid · `p` colors · `h` help · `q` quit. `c`, `m` and `x` show what they will do and wait for `y`. The plugin runs hgrd from its own folder; run `install.sh` as well if you also want the `hgrd` command, agent colors and `/wrap`.

## Commands

| Command | What it does |
|---|---|
| `hgrd open "NAME"` | Go to grid NAME; if it was closed, reopen it with the same agents |
| `hgrd open "NAME" A B C D` | Open a new grid called NAME with 1–4 agents |
| `hgrd open` (or `open .`) | List remembered grids, each marked `[cli]`, `[app]` or `[closed]` |
| `hgrd move NAME --to app` | Move a grid (or one agent) to the Herdr app, conversations kept; `--to cli` moves it back |
| `hgrd` | Pick agents from a list |
| `hgrd adopt "NAME"` | Treat an existing app space or CLI workspace of agents as a grid (nothing in it changes) |
| `hgrd swap A B` | Swap two agents' places in a grid |
| `hgrd menu` | A keyboard menu of your grids (what the herdr plugin's key opens) |
| `hgrd close NAME` / `close all` | End every Claude in a grid to free memory; `open NAME` resumes each conversation (`--fresh` to start clean). Skips busy desks unless `--force` |
| `hgrd off NAME` / `off all` | Take a grid apart; agents go back where they were. Nothing is stopped |
| `hgrd grids` / `list` | Open grids / agents and their colors |
| `hgrd colors [NAME]` | Pick colors on a local page, or one agent with the system color picker |
| `hgrd where` | Which herdr you're in and which settings file is used |
| `hgrd init` | Add the starter agents |
| `hgrd help` | A full help page with your live grids |

## Agents and colors

Out of the box you get 8 agents: 🧭 planner, 🛠️ builder, 🔍 reviewer, 🧪 tester, 📚 researcher, ✍️ writer, 🚀 ops, 🎨 designer (`defaults/agents.json`, starter files in `starters/agents/`).

Your own settings go in `~/.config/hgrd/settings.json` and replace the built-in list:

```json
{
  "_include_defaults": true,
  "mentor": { "emoji": "🎓", "color": "#9ece6a", "aliases": ["study"], "cwd": "~/code/notes" },
  "tester": { "color": "#ffffff" },
  "ops":    { "hide": true }
}
```

- `_include_defaults: true` keeps the 8 built-in agents alongside yours. Same name = override only the fields you set; `hide: true` drops one.
- `tint` (pane background) is worked out from `color` unless you set it.
- Any agent not listed gets the next free color the first time it starts.

## How it works

- **herdr CLI:** a grid is a workspace; agents are moved in with `herdr pane move` and back out on `off`.
- **Herdr app:** a grid is a space with one tab split 2×2. Running agents are moved in and out; your view is put back unless you asked to go to the grid.
- State: open grids in `~/.local/share/hgrd/grids/`, remembered grids in `~/.local/share/hgrd/saved.json`.

## Tests

```sh
python3 -m unittest discover tests
```

## Other agents

hgrd works with Claude Code today. Support for other agents (Codex, Gemini CLI, opencode, pi) needs a small adapter each: how to start it, find its conversation, exit it cleanly and resume it. Open an issue if you'd like one.

## Contributing

Issues are welcome: bugs, questions and requests. Code contributions aren't accepted; see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

hgrd is an independent project. It is not affiliated with or endorsed by herdr, the Herdr app or Anthropic.
