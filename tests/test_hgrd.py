"""Unit tests that need neither herdr nor the Herdr app.  Run: python3 -m unittest discover tests"""
import glob, json, os, re, subprocess, sys, tempfile, unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "lib"))


def read(path):
    with open(path, errors="ignore") as f:
        return f.read()


def fresh_badges(settings_path):
    """Import agent_badges with a given settings file (the module reads it at import)."""
    os.environ["HGRD_SETTINGS"] = settings_path
    sys.modules.pop("agent_badges", None)
    import agent_badges
    return agent_badges


class Settings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "settings.json")

    def tearDown(self):
        os.environ.pop("HGRD_SETTINGS", None)

    def write(self, d):
        with open(self.path, "w") as f:
            json.dump(d, f)

    def test_no_file_gives_the_eight_defaults(self):
        AB = fresh_badges(self.path)
        self.assertEqual(sorted(AB.load()), sorted(["planner", "builder", "reviewer", "tester",
                                                    "researcher", "writer", "ops", "designer"]))

    def test_own_file_replaces_defaults(self):
        self.write({"mentor": {"emoji": "🎓", "color": "#9ece6a"}})
        AB = fresh_badges(self.path)
        self.assertEqual(list(AB.load()), ["mentor"])

    def test_include_defaults_overrides_and_hide(self):
        self.write({"_include_defaults": True, "tester": {"color": "#ffffff"}, "ops": {"hide": True},
                    "mentor": {"color": "#123456"}})
        L = fresh_badges(self.path).load()
        self.assertEqual(L["tester"]["color"], "#ffffff")
        self.assertEqual(L["tester"]["emoji"], "🧪")          # untouched fields come from the default
        self.assertNotIn("ops", L)
        self.assertIn("mentor", L)
        self.assertTrue(L["mentor"]["tint"].startswith("#"))   # tint worked out from color

    def test_first_new_agent_keeps_defaults(self):
        AB = fresh_badges(self.path)
        name, b = AB.ensure("newbie")
        self.assertEqual(name, "newbie")
        self.assertNotIn(b["color"], {v["color"] for k, v in AB.load().items() if k != "newbie"})
        self.assertIn("planner", fresh_badges(self.path).load())

    def test_aliases_resolve(self):
        self.write({"job-search": {"color": "#7aa2f7", "aliases": ["jobs"]}})
        AB = fresh_badges(self.path)
        self.assertEqual(AB.resolve("JOBS")[0], "job-search")
        self.assertEqual(AB.resolve(None, "/x/job-search")[0], "job-search")


class Where(unittest.TestCase):
    def run_where(self, env):
        e = {k: v for k, v in os.environ.items() if k not in ("HERDR_PANE_ID", "HC_TERMINAL_ID", "HGRD_HOST")}
        e.update(env)
        return subprocess.run([sys.executable, os.path.join(REPO, "lib", "herdr_host.py"), "where"],
                              capture_output=True, text=True, env=e).stdout.strip()

    def test_forced(self):
        self.assertEqual(self.run_where({"HGRD_HOST": "app", "HERDR_PANE_ID": "w1:p1"}), "app")

    def test_cli_pane(self):
        self.assertEqual(self.run_where({"HERDR_PANE_ID": "w1:p1"}), "cli")

    def test_app_terminal(self):
        self.assertEqual(self.run_where({"HC_TERMINAL_ID": "t3"}), "app")


class Resume(unittest.TestCase):
    """OSC 7577 reports must match herdr-core's own published test vectors."""
    def test_matches_core_vectors(self):
        import herdr_host as H
        tok, now = "dummy-token-replace-me", 1795543200
        r = H.resume_report(74877, ["nvim", "-S", "/home/user/.local/state/nvim/sessions/8f2c1d.vim"], token=tok, now=now)
        self.assertTrue(r.startswith("\x1b]7577;pid=74877:time=1795543200:argv=") and r.endswith("\x07"))
        self.assertIn("mac=9dbb99bfb856749a87563839d7ce9062818d78cf25909db93f309e0cd3b1909b", r)
        clear = H.resume_report(74877, None, token=tok, now=now)
        self.assertIn("clear=1:mac=c30603369f98fef581a4098be889175b0c74f0641e49f8b25f4326cb38f97c93", clear)

    def test_resume_argv(self):
        import herdr_host as H
        self.assertEqual(H.resume_argv("mentor", "abc"), ["claude", "--agent", "mentor", "--resume", "abc"])
        self.assertEqual(H.resume_argv(None, None), ["claude", "--continue"])
        self.assertIsNone(H.resume_argv("it's", "x"))

    def test_no_token_no_report(self):
        import herdr_host as H
        old = os.environ.pop("OSC7577_TOKEN", None)
        try:
            self.assertIsNone(H.resume_report(1, ["claude"]))
        finally:
            if old: os.environ["OSC7577_TOKEN"] = old


class Mover(unittest.TestCase):
    def test_agent_name_from_argv(self):
        import mover as MV
        self.assertEqual(MV.agent_of(["claude", "--agent", "analyst", "--resume", "x"]), "analyst")
        self.assertIsNone(MV.agent_of(["claude"]))

    def test_background_prompt_pattern(self):
        import mover as MV
        self.assertTrue(MV.BACKGROUND.search("Opus 5.5 · done 10:31 PM · 1 shell still running"))
        self.assertTrue(MV.BACKGROUND.search("  Background work is running"))
        self.assertFalse(MV.BACKGROUND.search("All tests are running fine"))

    def test_app_keystrokes_not_notes(self):
        """App sends must be typed keys (hc keys), never `hc send`, which wraps text in an <hc> note."""
        src = read(os.path.join(REPO, "lib", "herdr_host.py"))
        app_send = src[src.index("class App"):src.index("def agent_name")]
        self.assertIn('"hc", "keys"', app_send)
        self.assertNotIn('"hc", "send"', app_send)


class Starters(unittest.TestCase):
    def test_eight_valid_agent_files(self):
        files = sorted(glob.glob(os.path.join(REPO, "starters", "agents", "*.md")))
        defaults = {k for k in json.load(open(os.path.join(REPO, "defaults", "agents.json"))) if not k.startswith("_")}
        self.assertEqual({os.path.basename(f)[:-3] for f in files}, defaults)
        for f in files:
            fm = read(f).split("---")[1]
            self.assertRegex(fm, r"(?m)^name: [a-z]+$")
            self.assertRegex(fm, r'(?m)^description: ".+"$')

    def test_default_colors_distinct(self):
        d = json.load(open(os.path.join(REPO, "defaults", "agents.json")))
        colors = [v["color"] for k, v in d.items() if not k.startswith("_")]
        self.assertEqual(len(colors), len(set(colors)))


class CLI(unittest.TestCase):
    def test_open_dot_lists_with_tags(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "grids"))
        with open(os.path.join(d, "saved.json"), "w") as f:
            json.dump({"team": ["planner", "builder"]}, f)
        env = {**os.environ, "HGRD_DIR": os.path.join(d, "grids"), "HGRD_HOST": "cli",
               "HGRD_SETTINGS": os.path.join(d, "settings.json")}
        out = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hgrd"), "open", "."],
                             capture_output=True, text=True, env=env).stdout
        self.assertIn("team", out)
        self.assertIn("[closed]", out)

    def test_close_unknown_grid_says_so(self):
        d = tempfile.mkdtemp()
        env = {**os.environ, "HGRD_DIR": os.path.join(d, "grids"), "HGRD_HOST": "cli",
               "HGRD_SETTINGS": os.path.join(d, "settings.json")}
        r = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hgrd"), "close", "nope"],
                           capture_output=True, text=True, env=env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no open grid called 'nope'", r.stdout + r.stderr)

    @unittest.skipIf(sys.version_info < (3, 11), "tomllib needs Python 3.11+")
    def test_plugin_manifest(self):
        import tomllib
        m = tomllib.load(open(os.path.join(REPO, "herdr-plugin.toml"), "rb"))
        for k in ("id", "name", "version", "min_herdr_version"):
            self.assertIn(k, m)
        self.assertRegex(m["id"], r"^[A-Za-z0-9.:_-]+$")
        for a in m["actions"] + m["panes"]:
            self.assertRegex(a["id"], r"^[A-Za-z0-9:_-]+$")      # local ids: no dots
        self.assertEqual(m["panes"][0]["command"][-2:], ["bin/hgrd", "menu"])

    def test_old_name_env_still_works(self):
        env = {**os.environ, "AGENTGRID_HOST": "app"}
        env.pop("HGRD_HOST", None)
        out = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'lib'); import herdr_host as H; print(H.where())"],
                             capture_output=True, text=True, env=env, cwd=REPO).stdout.strip()
        self.assertEqual(out, "app")

    def test_install_backs_up_without_collisions(self):
        home = tempfile.mkdtemp()
        os.makedirs(os.path.join(home, ".local/bin")); os.makedirs(os.path.join(home, ".config/herdr-app/mods/hgrd"))
        open(os.path.join(home, ".local/bin/hgrd"), "w").write("old file")            # same basename as the mod folder
        open(os.path.join(home, ".config/herdr-app/mods/hgrd/x"), "w").write("old mod")
        os.symlink("/somewhere/else", os.path.join(home, ".local/bin/agent-grid"))       # someone else's link
        env = {**os.environ, "HOME": home, "PATH": "/usr/bin:/bin"}                       # no herdr on PATH
        r = subprocess.run(["bash", os.path.join(REPO, "install.sh")], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.readlink(os.path.join(home, ".local/bin/agent-grid")), "/somewhere/else")   # untouched
        backups = glob.glob(os.path.join(home, ".local/share/hgrd/backup-*"))
        self.assertTrue(backups)
        self.assertEqual(open(os.path.join(backups[0], ".local/bin/hgrd")).read(), "old file")
        self.assertEqual(open(os.path.join(backups[0], ".config/herdr-app/mods/hgrd/x")).read(), "old mod")
        self.assertTrue(os.path.islink(os.path.join(home, ".local/bin/hgrd")))

    def test_no_herdr_cli_is_a_clear_message(self):
        d = tempfile.mkdtemp()
        env = {**os.environ, "PATH": "/usr/bin:/bin", "HGRD_DIR": os.path.join(d, "grids"), "HGRD_HOST": "cli",
               "HGRD_SETTINGS": os.path.join(d, "s.json")}
        r = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hgrd"), "grids"], capture_output=True, text=True, env=env)
        self.assertNotIn("Traceback", r.stderr)

    def test_help_mentions_both_herdrs(self):
        out = subprocess.run([sys.executable, os.path.join(REPO, "bin", "hgrd"), "--help"],
                             capture_output=True, text=True).stdout
        self.assertIn("Herdr app", out)
        self.assertIn("hgrd open", out)

    def test_no_personal_paths_in_code(self):
        for f in glob.glob(os.path.join(REPO, "**", "*"), recursive=True):
            if os.path.isfile(f) and not f.endswith((".png", ".pyc")) and "/tests/" not in f:
                self.assertNotRegex(read(f), r"/Users/[a-z]+/", f)


class Confirm(unittest.TestCase):
    """close, move and take apart must wait for y in both menus (one stray key once closed a grid)."""
    def test_cli_menu_asks_first(self):
        src = read(os.path.join(REPO, "bin", "hgrd"))
        self.assertIn('if act in ("close", "move", "off"):', src)
        self.assertIn('!= "y"', src)

    def test_app_menu_asks_first(self):
        src = read(os.path.join(REPO, "mods", "hgrd", "main.js"))
        for a in ('["close", g.name]', '["move", g.name', '["off", g.name]'):
            self.assertRegex(src, r"this\.ask\(" + re.escape(a), a)
        self.assertNotRegex(src, r"this\.run\(\[\"(close|move|off)\"")


if __name__ == "__main__":
    unittest.main()
