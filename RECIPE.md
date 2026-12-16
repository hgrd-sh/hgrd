# hgrd

A keyboard menu of your Claude Code grids in the Herdr app: what is open, what is running in each grid and how much memory it uses, with keys to open, close, move and take apart a grid. A second entry opens a page to recolor your agents.

![hgrd](preview.png)

## What you see

- **⇧⌘P → hgrd: your grids** opens an 860×420 dialog:
  - One row per grid: its name, where it is open (`[app]`, `[cli]` or `[closed]`), how many Claude sessions are running and their memory, and its agents. Busy agents are shown in the theme's working color with a `•`.
  - `+ new grid`: pick up to 4 running agents with space, open them with enter.
  - A total line: Claude sessions in grids, memory, and which herdr you are in.
  - Keys at the bottom: `↑↓` choose, `enter` open, `c` close, `m` move, `x` take apart, `n` new, `p` colors, `h` help, `q` quit.
- **⇧⌘P → hgrd: agent colors** opens a local page in your browser: one card per grid with a tile per agent showing its pane tint, label and status-line badge. Pick a color or type an emoji and the panes repaint.

## How it behaves

- **enter** goes to the grid, or reopens a closed grid with the same agents, each resuming its own conversation.
- **c close** ends every Claude session in the grid to free memory and saves each conversation. Busy agents are skipped.
- **m move** carries the grid to the herdr CLI (or back), each agent resuming the same conversation there. Busy agents and agents with background work are refused.
- **x take apart** puts the agents back where they were as separate tabs; nothing is stopped.
- `c`, `m` and `x` say what they will do and wait for `y`; any other key cancels.
- The dialog closes after opening a grid; after other actions it shows the result and the new state.

## Built from

- `mods/hgrd`: the dialog (`openOverlay` kind `dialog`, set in `mod.json`, with a `palette` entry). Reads `hgrd status --json` and runs every action as `exec("hgrd", [..., "--host", "app"])`, falling back to `~/.local/bin/hgrd`.
- `mods/hgrd-colors`: a palette entry that runs `hgrd colors --bg` and closes itself.
- `bin/hgrd` (Python 3, standard library only): the commands. Data in `~/.local/share/hgrd/` (open grids, remembered grids, saved conversations); agent colors in `~/.config/hgrd/settings.json`.
- In the app a grid is a space with one tab split 2×2. hgrd uses `hc` and `herdr-app do` (for example `space.close`) to build, focus and close it.
- The color page is a small server on 127.0.0.1 with a random port and a one-time token. It stops when the page closes.
- Runs programs: `hgrd`, and from it `hc`, `herdr-app`, `claude`, and `herdr` when the CLI is running. No network access.

## Install

```sh
git clone https://github.com/hgrd-sh/hgrd ~/hgrd
~/hgrd/install.sh
```

`install.sh` links the `hgrd` command and both mods into `~/.config/herdr-app/mods/`, and the herdr plugin if the herdr CLI is installed. It moves any file it replaces into a backup folder.

## Watch out

- macOS only. Works with Claude Code agents; other agents are not supported yet.
- Moving and closing need each agent's conversation id, which hgrd finds from Claude Code's session files. An agent it can't match is skipped and says why.
- Not affiliated with or endorsed by herdr, the Herdr app or Anthropic.
