r"""Tests for the SETTINGS page (helpers.ui.settings_page): the tab generated
from the template and the schema, saved on change and applied live.

Run from the project root:  .venv\Scripts\python.exe tests\test_settings_page.py

Plan 4, Task 3. The page is built on a headless wxhud Surface and never
shown. The config is a fake over a nested dict (as ConfigManager.all()
gives it) that records every set() and never touches config.json; the
services are a fake that records start, stop and set_enabled; the folder
chooser is a fake, so no OS dialog ever opens. The template is the real
src/config.json.template. PASTE CONNECTION reads a fake clipboard: the real
one is never touched.
"""

import copy
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud import Button, Label, Note, PathField, Section, Segmented, TextField, Toggle  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import Painter, click, press, shortcut, type_text  # noqa: E402
from wxhud.theme import DEFAULT_THEME  # noqa: E402

from helpers.core.app_services import SWITCH_KEYS  # noqa: E402
from helpers.core.shared_config import SHARED_KEYS  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.atlas.spots import Spot  # noqa: E402
from helpers.realtime.payload import player_state_payload  # noqa: E402
from helpers.ui.settings_schema import SCHEMA  # noqa: E402

try:
    from helpers.ui.settings_page import SettingsPage  # noqa: E402
except ImportError as exc:
    check("helpers.ui.settings_page imports", False, f"{type(exc).__name__}: {exc}")
    finish()

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
# The template names no folder (zero setup): the values the page shows are those of
# a player whose LIVE and PTU the app has found.
FOUND = {"LIVE": "C:\\Games\\StarCitizen\\LIVE", "PTU": "D:\\Games\\StarCitizen\\PTU"}
VALUES = copy.deepcopy(TEMPLATE)
VALUES["game"]["installs"].update(FOUND)
TITLES = ["APPLICATION", "KEYS", "GAME", "OVERLAY", "WEB PANEL", "TELEMETRY AND GAME.LOG", "GROUP (REALTIME)"]
EDITABLE = (TextField, Toggle, Segmented, PathField)
ADVANCED = ("overlay.refresh_hz", "web.port", "telemetry.target", "telemetry.passphrase_env", "gamelog.poll_interval_s")


def leaves(tree, prefix=""):
    out = {}
    for name, value in tree.items():
        key = prefix + name
        if isinstance(value, dict):
            out.update(leaves(value, key + "."))
        else:
            out[key] = value
    return out


# -- fakes --------------------------------------------------------------------------

class FakeConfig:
    """ConfigManager's get/set/all/shared_values over a nested dict; records
    every set() and never touches config.json."""

    def __init__(self, values, shared=None):
        self.values = copy.deepcopy(values)
        self.shared = dict(shared or {})
        self.sets = []
        self.writes = []  # (key, save): whether each set() wrote config.json

    def get(self, key, default=None):
        if key in self.shared:
            return self.shared[key]
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.sets.append((key, value))
        self.writes.append((key, save))
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = copy.deepcopy(value)

    def all(self):
        return copy.deepcopy(self.values)

    def shared_values(self):
        return dict(self.shared)


class FakeServices:
    """AppServices' start/stop/running/set_enabled, recorded. set_enabled
    saves the switch key itself, as AppServices does."""

    def __init__(self, config, running=()):
        self.config = config
        self.on = set(running)
        self.calls = []

    def running(self, part):
        return part in self.on

    def last_error(self, _part):
        return ""

    def start(self, part):
        self.calls.append(("start", part))
        self.on.add(part)

    def stop(self, part):
        self.calls.append(("stop", part))
        self.on.discard(part)

    def set_enabled(self, part, on):
        self.calls.append(("set_enabled", part, bool(on)))
        self.config.set(SWITCH_KEYS[part], bool(on))
        if on:
            self.on.add(part)
        else:
            self.on.discard(part)


class FakeClipboard:
    """wxhud's clipboard seam: get_text() gives `text` and counts the reads;
    set_text() records what was written and holds it."""

    def __init__(self, text=""):
        self.text = text
        self.reads = 0
        self.written = []

    def get_text(self):
        self.reads += 1
        return self.text

    def set_text(self, s):
        self.written.append(s)
        self.text = s


class Env:
    def __init__(self, running=("telemetry", "overlay"), shared=None, clipboard_text=None):
        self.config = FakeConfig(VALUES, shared)
        self.services = FakeServices(self.config, running)
        self.chosen = []
        self.answer = [None]
        extra = {}
        if clipboard_text is not None:
            self.clipboard = extra["clipboard"] = FakeClipboard(clipboard_text)
        self.page = SettingsPage(self.config, self.services, "1.2.3", choose_folder=self._choose, **extra)
        self.surface = Surface(self.page.widget)
        self.surface.resize(900, 3200)

    def _choose(self, current):
        self.chosen.append(current)
        return self.answer[0]

    def row(self, key):
        return self.page.rows[key]

    def expand(self, title):
        sec = self.page.sections[title]
        if not sec.expanded:
            sec._toggle()

    def edit(self, field, text, enter=True):
        """Click into a text field (which selects all), type `text`, press Enter."""
        click(self.surface, *centre(field))
        shortcut(self.surface, "a", "ctrl")  # select all, focused before or not
        type_text(self.surface, text)
        if enter:
            press(self.surface, "enter")


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def walk(widget):
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        out.append(node)
        stack.extend(reversed(node.children))
    return out


def texts(widget):
    return [node.text for node in walk(widget)
            if isinstance(getattr(node, "text", None), str) and node.text]


def field_of(row):
    """The TextField a row edits (a PathField's own field)."""
    control = row.control
    return control.field if isinstance(control, PathField) else control


def click_option(surface, seg, label):
    index = seg.options.index(label)
    edges = seg._bounds(DEFAULT_THEME)
    x, y, w, h = seg.rect
    click(surface, (edges[index] + edges[index + 1]) / 2, y + h / 2)


def selectors(env):
    """{section: [(what each of its selectors offers, the one chosen)]}, read from the page."""
    return {title: [(tuple(node.options), node.index) for node in walk(block) if isinstance(node, Segmented)]
            for title, block in env.page.sections.items()}


def shown_error(row):
    return row.error.text if row.error.visible else ""


# What goes to the group, and the word that says so in APPLICATION: a key added to the
# payload fails here until the app says it too.
TOLD = {"handle": "your name", "cls": "ship", "status": "status", "mission": "mission", "goal": "its place", "location": "location", "spot": "location",
        "shard": "shard", "crime_stat": "tags", "armistice": "tags", "game_mode": "tags", "faces": "shields",
        "hull": "hull", "mode": "flight mode", "speed": "speed", "boost": "boost", "cm": "countermeasures",
        "alarms": "alarms", "lock": "alarms", "hit": "shields", "health": "health", "air": "air", "oxygen": "oxygen", "ceiling": "injuries", "eva": "EVA", "crew": "seat"}
ON_FOOT = "without a ship of your own"  # what comes after it goes only then


def sent_to_the_group():
    """The keys of what a player in a ship broadcasts, and of one on foot."""
    class Places:  # an atlas that finds the same place in every sentence
        def in_text(self, _text):
            return Spot("Nyx1", "Padre's Storage", (1.0, 2.0, 3.0))

        def of_location(self, _hierarchy):
            return Spot("Nyx1", "Nyx I", None)

    game, vitals = {"state": "GAME_STATE_IN_GAME"}, {"health": {"current": 80.0, "max": 90.0}, "oxygen": {"current": 1.0, "max": 1.0}}
    contract = {"tracked_contract": {"revision": 1, "details": {"title": "A contract"}}}
    ship = {"game": game, "actor": {"vitals": vitals, "state": {"player_name": "Ana", **contract}},
            "vehicle": {"state": {"class_name": "AEGS_Gladius", "health": 1.0}}}
    foot = {"game": game, "actor": {"vitals": vitals, "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", **contract}}}
    states = [player_state_payload(Tracker(places=Places).update(frame, 1.0), "Ana") for frame in (ship, foot)]
    return [(set(state) | set(state["combat"])) - {"type", "combat"} for state in states]


# 1. The tab is generated from the template -------------------------------------------

def build_checks():
    env = Env()
    page = env.page
    check("widget is a wxhud ScrollView", isinstance(page.widget, ScrollView), type(page.widget).__name__)
    titles = [node.title for node in walk(page.widget) if isinstance(node, Section)]
    check("one Section per settings section, in order", titles == TITLES, titles)
    check("page.sections names the five Sections", list(page.sections) == TITLES, list(page.sections))
    application = texts(page.sections["APPLICATION"])
    check("APPLICATION shows the version with one v", "scDashBoard v1.2.3" in application, application)
    prefixed = SettingsPage(env.config, env.services, "v1.2.3", choose_folder=env._choose)
    shown = texts(prefixed.sections["APPLICATION"])
    check("a version that already starts with v gets no second one (version.VERSION does)",
          "scDashBoard v1.2.3" in shown and not any("vv1.2.3" in t for t in shown), shown)
    check("APPLICATION says what the app reads (telemetry on this PC, the Game.log)",
          any("telemetry" in t.lower() and "Game.log" in t for t in application), application)
    check("... and what it looks for in the game's own files, and on the clipboard", any("the planets and places of its files" in t for t in application) and
          any("/showlocation leaves on the clipboard" in t for t in application), application)
    check("... and what it sends to the game, the player's clicks",
          any("sends the game only the actions you click" in t for t in application), application)
    told = " ".join(application)
    in_a_ship, on_foot = sent_to_the_group()
    check("this test knows a word for everything that goes to the group", in_a_ship | on_foot == set(TOLD), (in_a_ship | on_foot) ^ set(TOLD))
    untold = {key: word for key, word in TOLD.items() if word not in told}
    check("APPLICATION says all that goes to the group, only while the group switch is on",
          not untold and "only while the group switch is on" in told, untold or application)
    check("... and what the player writes in the chat", "what you write in the chat" in told.partition(ON_FOOT)[0], told)
    check("... and where they call to meet", "where you call to meet" in told.partition(ON_FOOT)[0] and "meetings" in SCHEMA["realtime.enabled"].help, told)
    point = SCHEMA["overlay.point"].help
    check("what is copied in other programs is left alone, and the switch says so", "other programs" in point and "read whole" not in point, point)
    always, _on_foot, then = told.partition(ON_FOOT)
    misplaced = {key: word for key, word in TOLD.items() if word not in (then if key not in in_a_ship else always)}
    check("... and what goes only without a ship apart from what always goes", then and not misplaced, misplaced)
    painter = Painter(wx.GraphicsContext.Create(wx.MemoryDC(wx.Bitmap(8, 8))), DEFAULT_THEME)
    first = next(t for t in application if t.startswith("Reads the game"))
    lines = application[application.index(first):application.index("Start with Windows")]
    for width, which in ((818, "usual"), (558, "smallest")):  # the window's, less its edges
        env.surface.resize(width, 3200)
        cut = [node.text for node in walk(page.sections["APPLICATION"]) if isinstance(node, Label) and node.text in lines
               and painter.text_width(node.text, node.size or DEFAULT_THEME.size_body, node.weight) > node.rect[2]]
        check(f"... in lines that the window shows whole at its {which} width", len(lines) > 1 and not cut, cut or lines)
    lines = lines[next(n for n, t in enumerate(lines) if t.startswith("Sends to the group")):]
    tops = [node.rect[1] for node in walk(page.sections["APPLICATION"]) if isinstance(node, Label) and node.text in lines]
    check("... that read as one text, closer than two rows", tops == sorted(tops) and tops[-1] - tops[0] <= 18 * (len(tops) - 1), tops)
    env.surface.resize(900, 3200)
    expected = {key for key in leaves(TEMPLATE) if not (key in SCHEMA and SCHEMA[key].hidden)}
    check("every template setting has a row, a hidden one none", set(page.rows) == expected,
          f"missing {sorted(expected - set(page.rows))}; extra {sorted(set(page.rows) - expected)}")

    def kind_of(key):
        return type(env.row(key).control).__name__

    bools = ("overlay.enabled", "overlay.compact", "telemetry.auto_connect", "gamelog.enabled", "realtime.enabled")
    check("bool settings are Toggles showing the value",
          all(isinstance(env.row(k).control, Toggle) and env.row(k).control.value == env.config.get(k)
              for k in bools), {k: kind_of(k) for k in bools})
    environment = env.row("game.environment").control
    check("game.environment is a Segmented, upper case, auto plus the installed channels",
          isinstance(environment, Segmented) and environment.options == ["AUTO", "LIVE", "PTU"]
          and environment.index == 0, (kind_of("game.environment"), getattr(environment, "options", None)))
    installs = [f"game.installs.{name}" for name in ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX")]
    check("each install is a PathField", all(isinstance(env.row(k).control, PathField) for k in installs),
          {k: kind_of(k) for k in installs})
    check("the LIVE folder shows the saved folder",
          field_of(env.row("game.installs.LIVE")).text == FOUND["LIVE"])
    key = env.row("realtime.server_key").control
    check("the server's key is a masked TextField", isinstance(key, TextField) and key.masked is True,
          kind_of("realtime.server_key"))
    plain = ("overlay.position", "telemetry.target", "telemetry.passphrase_env", "realtime.username",
             "realtime.server_url", "overlay.refresh_hz", "gamelog.poll_interval_s")
    check("text, int and float settings are plain TextFields",
          all(isinstance(env.row(k).control, TextField) and not env.row(k).control.masked for k in plain),
          {k: kind_of(k) for k in plain})
    check("numbers show as text", (env.row("overlay.refresh_hz").control.text,
                                   env.row("gamelog.poll_interval_s").control.text) == ("10", "0.5"),
          (env.row("overlay.refresh_hz").control.text, env.row("gamelog.poll_interval_s").control.text))
    for shared in SHARED_KEYS:
        row = env.row(shared)
        editable = [type(node).__name__ for node in walk(row.widget) if isinstance(node, EDITABLE)]
        check(f"{shared} is locked: no editable control, 'Set for the whole group'",
              not editable and "Set for the whole group" in texts(row.widget), (editable, texts(row.widget)))
    check("advanced settings start hidden", all(not env.row(k).widget.visible for k in ADVANCED),
          {k: env.row(k).widget.visible for k in ADVANCED})
    env.expand("OVERLAY")
    env.expand("WEB PANEL")
    env.expand("TELEMETRY AND GAME.LOG")
    check("ADVANCED shows them", all(env.row(k).widget.visible for k in ADVANCED),
          {k: env.row(k).widget.visible for k in ADVANCED})


# 2. Toggles save at once ---------------------------------------------------------------

def toggle_checks():
    env = Env()
    click(env.surface, *centre(env.row("overlay.enabled").control))
    check("a switch goes through set_enabled once", env.services.calls == [("set_enabled", "overlay", False)],
          env.services.calls)
    check("the switch key is saved once, by set_enabled", env.config.sets == [("overlay.enabled", False)],
          env.config.sets)
    check("the row says it saved", "saved" in env.row("overlay.enabled").note.text, env.row("overlay.enabled").note.text)

    other = Env()
    click(other.surface, *centre(other.row("overlay.compact").control))
    check("another bool is saved at once", other.config.sets == [("overlay.compact", True)], other.config.sets)
    check("the layout restarts nothing: the overlay takes it as it runs, and keeps its mission", other.services.calls == [], other.services.calls)

    # Zero setup (2026-12-25): the app turns the game's telemetry on by itself, and this
    # switch stops it. The running stream has nothing to do with it.
    setup = Env()
    row = setup.row("telemetry.auto_enable")
    shown = texts(setup.page.sections["TELEMETRY AND GAME.LOG"])
    check("the game's telemetry is turned on by the app unless switched off here",
          "Turn the game's telemetry on" in shown and row.control.value is True, (row.control.value, shown[:12]))
    click(setup.surface, *centre(row.control))
    check("flipping it saves the key and restarts nothing",
          setup.config.sets == [("telemetry.auto_enable", False)] and setup.services.calls == [],
          (setup.config.sets, setup.services.calls))
    secret = Env()
    row = secret.row("telemetry.passphrase")
    check("the telemetry passphrase is there, hidden, with the lines the plan fixed",
          "Telemetry passphrase" in shown and row.control.masked
          and {"The game and its telemetry programs share it; scDashBoard writes it in USER.cfg. A change works from the "
               "next game start.",
               "Keeps the game's telemetry lines (data, shard, actions) in its USER.cfg; they work from its next start. "
               "Off takes them out."} <= set(shown), shown[:14])
    secret.edit(row.control, "two words")
    check("a passphrase the game might not take is refused, saying why",
          secret.config.sets == [] and shown_error(row)
          == "Not saved: Letters and digits, with single hyphens between them; 128 at most.", shown_error(row))
    secret.edit(row.control, "one-two-three")
    check("a good one is saved and restarts nothing: the running stream goes on",
          secret.config.sets == [("telemetry.passphrase", "one-two-three")] and secret.services.calls == []
          and shown_error(row) == "", (len(secret.config.sets), secret.services.calls, shown_error(row)))


# 3. Text fields save on Enter or blur, never per keystroke -------------------------------

def number_checks():
    env = Env()
    env.expand("OVERLAY")
    row = env.row("overlay.refresh_hz")
    env.edit(row.control, "17", enter=False)
    check("typing alone saves nothing", env.config.sets == [], env.config.sets)
    press(env.surface, "enter")
    check("Enter saves the parsed int once", env.config.sets == [("overlay.refresh_hz", 17)]
          and type(env.config.sets[0][1]) is int if env.config.sets else False, env.config.sets)
    check("and restarts the running overlay", env.services.calls == [("stop", "overlay"), ("start", "overlay")],
          env.services.calls)
    check("the field shows the saved value and no error", (row.control.text, shown_error(row)) == ("17", ""),
          (row.control.text, shown_error(row)))
    check("the row says it saved", "saved" in row.note.text, row.note.text)
    press(env.surface, "enter")
    check("a second Enter with nothing changed saves nothing", len(env.config.sets) == 1, env.config.sets)


def refused_checks():
    env = Env()
    env.expand("OVERLAY")
    row = env.row("overlay.refresh_hz")
    env.edit(row.control, "abc")
    check("letters are not saved", env.config.sets == [], env.config.sets)
    check("the error shows under the field", bool(shown_error(row)), shown_error(row))
    check("the error says the value was not saved", shown_error(row).startswith("Not saved:"), shown_error(row))
    check("the typed text stays until Escape or blur", row.control.text == "abc", row.control.text)
    press(env.surface, "escape")
    check("Escape brings the saved value back and hides the error", (row.control.text, shown_error(row)) == ("10", ""),
          (row.control.text, shown_error(row)))
    env.edit(row.control, "99")
    check("a number past the range is refused", env.config.sets == [], env.config.sets)
    check("the error names the range", "1" in shown_error(row) and "30" in shown_error(row), shown_error(row))
    env.surface.focus(None)
    check("focus loss brings the saved value back", row.control.text == "10", row.control.text)
    check("and the error stays, to say why", bool(shown_error(row)), shown_error(row))
    check("still nothing saved", env.config.sets == [], env.config.sets)
    env.edit(row.control, "20")
    check("a good value after a refused one saves and clears the error",
          env.config.sets == [("overlay.refresh_hz", 20)] and shown_error(row) == "", (env.config.sets, shown_error(row)))


def text_checks():
    env = Env()
    row = env.row("overlay.position")
    env.edit(row.control, "100,200")
    check("a text setting saves on Enter", env.config.sets == [("overlay.position", "100,200")], env.config.sets)
    check("an overlay key restarts the running overlay", env.services.calls == [("stop", "overlay"), ("start", "overlay")],
          env.services.calls)
    env.edit(row.control, "  auto  ")
    check("text is saved trimmed and shown trimmed",
          env.config.sets[-1:] == [("overlay.position", "auto")] and row.control.text == "auto",
          (env.config.sets, row.control.text))
    stopped = Env(running=("telemetry",))
    stopped.edit(stopped.row("overlay.position").control, "5,5")
    check("an overlay key leaves a stopped overlay stopped", stopped.services.calls == [], stopped.services.calls)
    env.edit(env.row("realtime.username").control, "Nacho_Ortega", enter=False)
    env.surface.focus(None)
    check("focus loss saves an edited text field", env.config.sets[-1:] == [("realtime.username", "Nacho_Ortega")],
          env.config.sets)
    group = Env(running=("telemetry", "realtime"))
    whole_key = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"
    group.edit(group.row("realtime.server_key").control, f"  {whole_key}  ")
    check("the secret is saved trimmed", group.config.sets == [("realtime.server_key", whole_key)],
          group.config.sets)
    check("a group key restarts the running group", group.services.calls == [("stop", "realtime"), ("start", "realtime")],
          group.services.calls)


# 4. The game settings and the environment choices ----------------------------------------

def environment_checks():
    env = Env(running=("telemetry", "overlay"))
    eptu = env.row("game.installs.EPTU")
    env.edit(field_of(eptu), "D:\\SC\\EPTU")
    check("an install folder typed and Entered is saved",
          env.config.sets == [("game.installs.EPTU", "D:\\SC\\EPTU")], env.config.sets)
    check("a game key restarts the running telemetry and not the stopped Game.log",
          env.services.calls == [("stop", "telemetry"), ("start", "telemetry")], env.services.calls)
    environment = env.row("game.environment").control
    check("the environment choices gain the installed channel", environment.options == ["AUTO", "LIVE", "PTU", "EPTU"],
          environment.options)
    env.answer[0] = "D:\\SC\\HOTFIX"
    click(env.surface, *centre(env.row("game.installs.HOTFIX").control.button))
    check("the folder button asks the page's chooser with the current text", env.chosen == [""], env.chosen)
    check("the chosen folder is saved", env.config.sets[-1:] == [("game.installs.HOTFIX", "D:\\SC\\HOTFIX")],
          env.config.sets)
    environment = env.row("game.environment").control
    check("and joins the choices", environment.options == ["AUTO", "LIVE", "PTU", "EPTU", "HOTFIX"], environment.options)
    count = len(env.config.sets)
    env.answer[0] = None
    click(env.surface, *centre(env.row("game.installs.TECH-PREVIEW").control.button))
    check("a cancelled chooser saves nothing", len(env.config.sets) == count, env.config.sets)
    env.services.calls.clear()
    click_option(env.surface, env.row("game.environment").control, "PTU")
    check("choosing PTU saves it at once", env.config.sets[-1:] == [("game.environment", "PTU")], env.config.sets)
    check("and restarts the running telemetry", env.services.calls == [("stop", "telemetry"), ("start", "telemetry")],
          env.services.calls)
    click(env.surface, *centre(field_of(eptu)))
    shortcut(env.surface, "a", "ctrl")
    press(env.surface, "backspace")
    press(env.surface, "enter")
    check("an emptied folder is saved empty", env.config.sets[-1:] == [("game.installs.EPTU", "")], env.config.sets)
    environment = env.row("game.environment").control
    check("and leaves the choices", environment.options == ["AUTO", "LIVE", "PTU", "HOTFIX"], environment.options)


def mode_checks():
    """The overlay's PVE / PVP mode (2026-12-25, user)."""
    env = Env(running=("telemetry", "overlay"))
    shown, row = texts(env.page.sections["OVERLAY"]), env.row("overlay.mode")
    check("SETTINGS > OVERLAY has the mode, with what each one shows", "Mode" in shown and row.control.options == ["PVE", "PVP"]
          and row.control.index == 0 and "PVE shows everybody's missions; PVP how their ships and people are holding up. "
          "Alt+Shift over the overlay shows a button for it." in shown, (shown, row.control.options))
    click_option(env.surface, row.control, "PVP")
    check("choosing PVP saves it, and the overlay takes it as it runs: no restart, which would lose its mission",
          env.config.sets == [("overlay.mode", "pvp")] and env.services.calls == [], (env.config.sets, env.services.calls))


def zoom_checks():
    """How large the overlay is drawn (2026-12-25, user)."""
    env = Env(running=("telemetry", "overlay"))
    shown, row = texts(env.page.sections["OVERLAY"]), env.row("overlay.zoom")
    sizes = ["1\u00d7", "1.25\u00d7", "1.5\u00d7", "1.75\u00d7", "2\u00d7", "2.5\u00d7", "3\u00d7", "4\u00d7"]
    check("SETTINGS > OVERLAY has the zoom, by steps", "Zoom" in shown and row.control.options == sizes and row.control.index == 0
          and "How large the overlay is drawn. Alt+Shift over it shows \u2212 and + for it; what does not fit the screen is drawn as large as it does." in shown,
          (row.control.options, shown))
    click_option(env.surface, row.control, "2.5\u00d7")
    check("choosing one saves the number and restarts nothing", env.config.sets == [("overlay.zoom", 2.5)] and env.services.calls == [],
          (env.config.sets, env.services.calls))
    env.surface.resize(558, 3200)
    check("the eight fit in the smallest window", row.control.rect[0] + row.control.rect[2] <= 558, row.control.rect)
    before = selectors(env)
    env.page.refresh()  # the window does it each time SETTINGS is shown
    check("shown again, each section has the selectors it had", selectors(env) == before, (before, selectors(env)))
    env.config.values["overlay"]["zoom"] = 3.0
    env.page.refresh()
    check("a 3 written 3.0 is the same", dict(selectors(env)["OVERLAY"]).get(tuple(sizes)) == 6, selectors(env)["OVERLAY"])


def without_window_keys(env):
    """Some of those that the overlay's keys may be are, at first, the app's other ones."""
    env.config.values["keys"].update(window="", overlay="", panel="", save_spot="", locate="")
    env.page.refresh()
    return env


class FakeHotkeys:
    """helpers.core.hotkeys.Hotkeys, as SETTINGS asks it: who waits for a combination."""

    def __init__(self):
        self.waiting = None

    def record(self, done):
        self.waiting = done

    def forget(self):
        self.waiting = None

    def press(self, combination):
        done, self.waiting = self.waiting, None
        done(combination)


def window_keys_checks():
    """The keys that open the three windows (2026-12-29, user): any combination, by pressing it."""
    env = Env()
    env.services.hotkeys = keys = FakeHotkeys()
    env.page = SettingsPage(env.config, env.services, "1.2.3")
    env.surface = Surface(env.page.widget)
    env.surface.resize(900, 3400)
    rows = {name: env.row(f"keys.{name}") for name in ("window", "overlay", "panel", "save_spot", "locate")}
    said = lambda: {name: row.control.button.text for name, row in rows.items()}  # noqa: E731
    check("SETTINGS > KEYS says the five", said() == {"window": "ALT+SHIFT+PAGE UP", "overlay": "ALT+SHIFT+UP", "panel": "ALT+SHIFT+DOWN", "save_spot": "ALT+SHIFT+END", "locate": "ALT+SHIFT+HOME"}, said())
    check("... with what each one does", {"This window", "Overlay", "Web panel", "Save this spot", "Locate me"} <= set(texts(env.page.sections["KEYS"])), texts(env.page.sections["KEYS"]))
    window = rows["window"].control
    click(env.surface, *centre(window.button))
    check("a click asks for the keys", keys.waiting is not None and "PRESS THE KEYS" in window.button.text, window.button.text)
    keys.press("ctrl+shift+f9")
    check("the combination is saved, and restarts nothing", env.config.sets == [("keys.window", "ctrl+shift+f9")] and env.services.calls == [] and window.button.text == "CTRL+SHIFT+F9", (env.config.sets, window.button.text))
    env.config.sets.clear()
    for combination, why in (("alt+shift+up", "The overlay's key uses it."), ("alt+shift+insert", "The chat key uses it."), ("alt+shift+delete", "The orders key uses it."),
                             ("alt+shift+b", "The mouse's key uses it."), ("alt+shift+home", "The locate me key uses it."), ("ctrl+alt+delete", "Windows uses it.")):
        click(env.surface, *centre(window.button))
        keys.press(combination)
        check(f"{combination} is refused, and why", env.config.sets == [] and shown_error(rows["window"]) == f"Not saved: {why}" and window.button.text == "CTRL+SHIFT+F9", (env.config.sets, shown_error(rows["window"]), window.button.text))
    click(env.surface, *centre(window.button))
    keys.press(None)
    check("Escape leaves it as it was", env.config.sets == [] and window.button.text == "CTRL+SHIFT+F9", window.button.text)
    click(env.surface, *centre(window.button))
    click(env.surface, *centre(window.button))
    check("a second click too", keys.waiting is None and window.button.text == "CTRL+SHIFT+F9", window.button.text)
    click(env.surface, *centre(window.button))
    env.page.tick(visible=False)
    check("SETTINGS goes from the screen while it waits: it waits no more", keys.waiting is None and window.button.text == "CTRL+SHIFT+F9", window.button.text)
    click(env.surface, *centre(window.none))
    check("NONE takes it away", env.config.sets == [("keys.window", "")] and window.button.text == "NONE" and not window.none.visible, (env.config.sets, window.button.text))
    env.config.sets.clear()
    chat = env.row("overlay.chat_key")
    click_option(env.surface, chat.control, "HOME")
    check("the overlay's keys do not take one of these", env.config.sets == [] and shown_error(chat) == "Not saved: The locate me key uses it.", (env.config.sets, shown_error(chat)))
    click(env.surface, *centre(rows["locate"].control.none))
    check("... until it is free", shown_error(chat) == "", shown_error(chat))
    env.config.values["keys"]["panel"] = "alt+num5"
    env.page.refresh()
    check("shown again it reads what there is", rows["panel"].control.button.text == "ALT+NUM 5", rows["panel"].control.button.text)
    env.surface.resize(558, 3400)
    check("it fits in the smallest window, also while it asks", (click(env.surface, *centre(window.button)), window.rect[0] + window.rect[2] <= 558)[1], window.rect)


def chat_key_checks():
    """What opens the line to write to the group from the game (2026-12-25, user: Alt+Shift+Insert)."""
    env = without_window_keys(Env(running=("telemetry", "overlay")))
    shown, row = texts(env.page.sections["OVERLAY"]), env.row("overlay.chat_key")
    check("SETTINGS > OVERLAY has the chat's key", "Chat key" in shown and row.control.options == ["HOME", "END", "INSERT", "DELETE", "PAGEUP", "PAGEDOWN", "OFF"] and row.control.index == 2
          and "With Alt+Shift it opens a line to write to your group. The game does not get your keys until Enter or Esc." in shown, (row.control.options, shown))
    click_option(env.surface, row.control, "PAGEUP")
    check("another one is saved and restarts nothing", env.config.sets == [("overlay.chat_key", "pageup")] and env.services.calls == [], (env.config.sets, env.services.calls))
    env.surface.resize(558, 3200)
    check("the six fit in the smallest window", row.control.rect[0] + row.control.rect[2] <= 558, row.control.rect)
    from helpers.overlay.grab import CHAT_KEYS
    check("... and are the ones that the overlay knows", list(CHAT_KEYS) + ["off"] == list(SCHEMA["overlay.chat_key"].choices), CHAT_KEYS)


def orders_key_checks():
    """What stops the orders of the group from the game (2026-12-25, user: Alt+Shift+Delete), and never the chat's."""
    env = without_window_keys(Env(running=("telemetry", "overlay", "realtime")))
    shown, row = texts(env.page.sections["OVERLAY"]), env.row("overlay.orders_key")
    check("SETTINGS > OVERLAY has the orders' key", "Orders key" in shown and row.control.options == env.row("overlay.chat_key").control.options and row.control.index == 3
          and "With Alt+Shift it stops or follows the orders of your group." in shown, (row.control.options, row.control.index, shown))
    click_option(env.surface, row.control, "PAGEUP")
    check("another one is saved and restarts nothing", env.config.sets == [("overlay.orders_key", "pageup")] and env.services.calls == [], (env.config.sets, env.services.calls))
    env.config.sets.clear()
    click_option(env.surface, row.control, "INSERT")
    check("the chat's is refused, and the one that there was stays", env.config.sets == [] and row.control.options[row.control.index] == "PAGEUP" and shown_error(row) == "Not saved: The chat key uses it.", (env.config.sets, row.control.index, shown_error(row)))
    chat = env.row("overlay.chat_key")
    click_option(env.surface, chat.control, "PAGEUP")
    check("... and the other way round", env.config.sets == [] and chat.control.options[chat.control.index] == "INSERT" and shown_error(chat) == "Not saved: The orders key uses it.", (env.config.sets, chat.control.index, shown_error(chat)))
    click_option(env.surface, row.control, "HOME")
    click_option(env.surface, chat.control, "PAGEUP")
    check("one that is free is taken, and says nothing more", env.config.sets == [("overlay.orders_key", "home"), ("overlay.chat_key", "pageup")] and shown_error(row) == shown_error(chat) == "", (env.config.sets, shown_error(row), shown_error(chat)))
    click_option(env.surface, row.control, "OFF")
    click_option(env.surface, chat.control, "OFF")
    check("both may be off", env.config.sets[-2:] == [("overlay.orders_key", "off"), ("overlay.chat_key", "off")], env.config.sets)
    env.surface.resize(558, 3200)
    check("the six fit in the smallest window", row.control.rect[0] + row.control.rect[2] <= 558, row.control.rect)



def map_key_checks():
    """What opens the map (2026-12-27): three keys that cannot be the same one."""
    env = without_window_keys(Env(running=("telemetry", "overlay")))
    shown, row = texts(env.page.sections["OVERLAY"]), env.row("overlay.map_key")
    check("SETTINGS > OVERLAY has the map's key", "Map key" in shown and row.control.options == env.row("overlay.chat_key").control.options and
          row.control.options[row.control.index] == "PAGEDOWN" and any("map" in text and "Alt+Shift" in text for text in shown), (row.control.options, row.control.index))
    check("whether it is open is nobody's setting", "overlay.map" not in env.page.rows and SCHEMA["overlay.map"].hidden and TEMPLATE["overlay"]["map"] is False)
    for other, word in (("INSERT", "chat"), ("DELETE", "orders")):
        click_option(env.surface, row.control, other)
        check(f"the {word}'s is refused", env.config.sets == [] and row.control.options[row.control.index] == "PAGEDOWN" and shown_error(row) == f"Not saved: The {word} key uses it.", (env.config.sets, shown_error(row)))
    chat = env.row("overlay.chat_key")
    click_option(env.surface, chat.control, "PAGEDOWN")
    check("... and the map's to them", env.config.sets == [] and shown_error(chat) == "Not saved: The map key uses it.", (env.config.sets, shown_error(chat)))
    click_option(env.surface, row.control, "HOME")
    check("one that is free is saved, restarts nothing, and clears what was said of the others", env.config.sets == [("overlay.map_key", "home")] and env.services.calls == [] and
          shown_error(row) == shown_error(chat) == "", (env.config.sets, env.services.calls, shown_error(chat)))

def shown_error(row):
    return row.error.text if row.error.visible else ""


def following_checks():
    """SETTINGS on the screen while the overlay's own buttons are clicked."""
    env = Env(running=("telemetry", "overlay"))
    click(env.surface, *centre(field_of(env.row("realtime.server_url"))))
    type_text(env.surface, "https://half")
    env.config.values["overlay"].update({"zoom": 2, "mode": "pvp", "compact": True})
    env.config.sets.clear()
    env.page.tick(visible=False)
    check("in the tray, or on another tab, it reads nothing", env.row("overlay.zoom").control.index == 0)
    env.page.tick(visible=True)
    shown = [index for _options, index in selectors(env)["OVERLAY"]], env.row("overlay.compact").control.value
    check("on the screen, the mode, the zoom and the layout follow the overlay", shown == ([1, 4, 2, 3, 5], True), shown)  # and the three keys stay
    check("... saving and restarting nothing, and the field being edited is left alone", env.config.sets == [] and env.services.calls == []
          and field_of(env.row("realtime.server_url")).text.endswith("https://half"), (env.config.sets, field_of(env.row("realtime.server_url")).text))
    click_option(env.surface, env.row("overlay.mode").control, "PVE")
    check("and a click there does what it says", env.config.sets[-1:] == [("overlay.mode", "pve")], env.config.sets)
    env.page.close()
    env.config.values["overlay"]["zoom"] = 3
    env.page.tick(visible=True)
    check("closed, it is over", env.row("overlay.zoom").control.index == 4)


def chooser_checks():
    env = Env()
    env.answer[0] = None
    for name in ("LIVE", "PTU", "EPTU", "TECH-PREVIEW", "HOTFIX"):
        click(env.surface, *centre(env.row(f"game.installs.{name}").control.button))
    check("every folder button asks the page's chooser (never the OS dialog)", len(env.chosen) == 5, env.chosen)


# 5. Locked settings ----------------------------------------------------------------------

def locked_checks():
    env = Env(shared={"realtime.channel": "group-x"})
    row = env.row("realtime.channel")
    check("a locked setting shows the group's value", "group-x" in texts(row.widget), texts(row.widget))
    click(env.surface, *centre(row.widget))
    check("clicking a locked setting saves nothing", env.config.sets == [] and env.services.calls == [],
          (env.config.sets, env.services.calls))


# 6. refresh() --------------------------------------------------------------------------

def refresh_checks():
    env = Env()
    env.config.values["overlay"]["enabled"] = False
    env.config.values["overlay"]["position"] = "7,7"
    env.config.values["game"]["installs"]["EPTU"] = "D:\\SC\\EPTU"
    env.config.shared["realtime.channel"] = "new-group"
    env.page.refresh()
    check("refresh() re-reads a switch", env.row("overlay.enabled").control.value is False)
    check("refresh() re-reads a text setting", env.row("overlay.position").control.text == "7,7",
          env.row("overlay.position").control.text)
    check("refresh() re-reads the installs and the environment choices",
          env.row("game.environment").control.options == ["AUTO", "LIVE", "PTU", "EPTU"],
          env.row("game.environment").control.options)
    check("refresh() shows the group's new values", "new-group" in texts(env.row("realtime.channel").widget),
          texts(env.row("realtime.channel").widget))
    check("refresh() saves nothing", env.config.sets == [], env.config.sets)
    position = env.row("overlay.position").control
    env.edit(position, "5,5", enter=False)
    env.config.values["overlay"]["position"] = "9,9"
    env.page.refresh()
    check("refresh() never overwrites a field being edited", position.text == "5,5", position.text)
    env.surface.focus(None)
    check("the edit is then saved on focus loss", env.config.sets[-1:] == [("overlay.position", "5,5")], env.config.sets)


def close_checks():
    env = Env()
    env.page.close()
    env.page.close()
    check("close() runs twice without an error", True)


# 11. PASTE CONNECTION: the two lines the group posts on Discord ----------------------------

U = "https://server.example.dev"
K = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"


def press_paste(env):
    click(env.surface, *centre(env.page.paste_button))


def paste_error(env):
    return env.page.paste_error.text if env.page.paste_error.visible else ""


def paste_checks():
    from helpers.realtime.connection import EMPTY, NO_KEY, TWO_KEYS
    from helpers.ui.settings_page import PASTE_HELP

    env = Env(clipboard_text=f"{U}\n{K}")
    first = env.page.sections["GROUP (REALTIME)"]._plain[0]
    button = env.page.paste_button
    check("the GROUP section starts with PASTE CONNECTION",
          any(node is button for node in walk(first)) and isinstance(button, Button)
          and button.text == "PASTE CONNECTION" and PASTE_HELP in texts(first), texts(first))
    url_field = env.row("realtime.server_url").control
    key_field = env.row("realtime.server_key").control
    env.edit(env.row("overlay.position").control, "5,5")  # another row's note is showing
    env.config.sets.clear()
    env.services.calls.clear()
    press_paste(env)
    check("the button reads the clipboard once", env.clipboard.reads == 1, env.clipboard.reads)
    check("a paste saves both, then switches the group on",
          env.config.sets == [("realtime.server_url", U), ("realtime.server_key", K), ("realtime.enabled", True)],
          env.config.sets)
    check("a stopped group is switched on, not stopped first",
          env.services.calls == [("set_enabled", "realtime", True)], env.services.calls)
    pasted = [w for w in env.config.writes if w[0] in ("realtime.server_url", "realtime.server_key")]
    check("one write of config.json for both: the URL waits for the key",
          pasted[-2:] == [("realtime.server_url", False), ("realtime.server_key", True)], env.config.writes)
    check("the URL field shows the pasted URL", (url_field.text, url_field.saved) == (U, U), url_field.text)
    check("the key field holds the key, masked",
          (key_field.text, key_field.saved, key_field.masked) == (K, K, True), key_field.masked)
    check("the group switch shows on", env.row("realtime.enabled").control.value is True)
    check("the paste row says it saved", env.page.paste_note.text == "\u2713 saved", env.page.paste_note.text)
    check("the previous row's note goes", env.row("overlay.position").note.text == "",
          env.row("overlay.position").note.text)
    check("no error under the button", paste_error(env) == "" and env.page.paste_error.text == "",
          env.page.paste_error.text)

    running = Env(running=("telemetry", "overlay", "realtime"), clipboard_text=f"{U}\n{K}")
    press_paste(running)
    check("a running group restarts once",
          running.services.calls == [("stop", "realtime"), ("set_enabled", "realtime", True)],
          running.services.calls)

    enabled = Env(clipboard_text=f"{U}\n{K}")
    enabled.config.values["realtime"]["enabled"] = True
    press_paste(enabled)
    check("enabled but not running: started, no stop first",
          enabled.services.calls == [("set_enabled", "realtime", True)], enabled.services.calls)

    half = Env(clipboard_text=U)
    url_before = half.row("realtime.server_url").control.text
    key_before = half.row("realtime.server_key").control.text
    press_paste(half)
    check("url only: nothing saved, no service touched",
          half.config.sets == [] and half.services.calls == [], (half.config.sets, half.services.calls))
    check("url only: both fields keep their text",
          (half.row("realtime.server_url").control.text, half.row("realtime.server_key").control.text)
          == (url_before, key_before))
    check("url only: the reason under the button", paste_error(half) == "Not saved: " + NO_KEY, paste_error(half))
    check("url only: no saved note", half.page.paste_note.text == "", half.page.paste_note.text)

    empty = Env(clipboard_text="")
    press_paste(empty)
    check("empty clipboard: the reason, nothing saved",
          paste_error(empty) == "Not saved: " + EMPTY and empty.config.sets == [] and empty.services.calls == [],
          (paste_error(empty), empty.config.sets))
    empty.clipboard.text = f"{U}\n{K}"
    press_paste(empty)
    check("a good paste after a refused one hides the error",
          paste_error(empty) == "" and empty.page.paste_note.text == "\u2713 saved",
          (paste_error(empty), empty.page.paste_note.text))
    empty.clipboard.text = U
    press_paste(empty)
    check("a refused paste after a good one drops the saved note: never both on screen",
          paste_error(empty) == "Not saved: " + NO_KEY and empty.page.paste_note.text == "",
          (paste_error(empty), empty.page.paste_note.text))

    messages = []

    class Grab(logging.Handler):
        def emit(self, record):
            messages.append(record.getMessage())

    root = logging.getLogger()
    grab, level = Grab(logging.DEBUG), root.level
    root.addHandler(grab)
    root.setLevel(logging.DEBUG)
    try:
        logged = Env(running=("realtime",), clipboard_text=f"Hi!\n{U}\n{K}")
        press_paste(logged)
        twice = Env(clipboard_text=f"{U}\n{K}\n{K[:-1]}x")
        press_paste(twice)
    finally:
        root.removeHandler(grab)
        root.setLevel(level)
    check("the paste is logged, without its values",
          any("group connection pasted" in m for m in messages) and not any(U in m for m in messages), messages)
    check("the key never reaches the log", not any(K in m for m in messages), messages)
    check("two keys: refused, and the error holds neither key",
          paste_error(twice) == "Not saved: " + TWO_KEYS and K not in paste_error(twice)
          and K[:-1] not in paste_error(twice), paste_error(twice))


# 12. COPY CONNECTION: this PC's two lines, ready to post -----------------------------------

def press_copy(env):
    click(env.surface, *centre(env.page.copy_button))


def connected(env, url, key):
    env.config.values["realtime"]["server_url"] = url
    env.config.values["realtime"]["server_key"] = key


def copy_checks():
    from helpers.realtime.connection import parse_connection

    env = Env(clipboard_text="")
    first = env.page.sections["GROUP (REALTIME)"]._plain[0]
    button = env.page.copy_button
    check("COPY CONNECTION sits in the first GROUP row, beside PASTE CONNECTION",
          any(node is button for node in walk(first)) and any(node is env.page.paste_button for node in walk(first))
          and isinstance(button, Button) and button.text == "COPY CONNECTION", texts(first))
    connected(env, U, K)
    press_copy(env)
    check("the two lines go to the clipboard, URL then key", env.clipboard.written == [f"{U}\n{K}"],
          len(env.clipboard.written))
    check("PASTE CONNECTION reads what COPY CONNECTION wrote",
          env.clipboard.written and parse_connection(env.clipboard.written[0]) == (U, K))
    check("copying saves nothing and touches no service",
          env.config.sets == [] and env.services.calls == [], (env.config.sets, env.services.calls))
    check("the row says it copied", env.page.paste_note.text == "\u2713 copied", env.page.paste_note.text)
    check("no error under the buttons", paste_error(env) == "", paste_error(env))

    nothing = Env(clipboard_text="before")
    press_copy(nothing)
    check("nothing to copy: the clipboard is left alone", nothing.clipboard.written == [], nothing.clipboard.written)
    check("nothing to copy: the reason under the buttons",
          paste_error(nothing) == "Not copied: there is no server and key to copy yet", paste_error(nothing))
    check("nothing to copy: no note", nothing.page.paste_note.text == "", nothing.page.paste_note.text)

    no_url = Env(clipboard_text="")
    connected(no_url, "", K)
    press_copy(no_url)
    check("a key without a server: refused, nothing written",
          no_url.clipboard.written == [] and paste_error(no_url) == "Not copied: there is no server to copy yet",
          paste_error(no_url))
    no_key = Env(clipboard_text="")
    connected(no_key, U, "")
    press_copy(no_key)
    check("a server without a key: refused, nothing written",
          no_key.clipboard.written == [] and paste_error(no_key) == "Not copied: there is no key to copy yet",
          paste_error(no_key))

    both = Env(clipboard_text=f"{U}\n{K}")
    press_paste(both)
    both.clipboard.text = ""
    press_copy(both)
    check("after a paste, COPY CONNECTION copies the pasted connection",
          both.clipboard.written == [f"{U}\n{K}"], both.clipboard.written)
    connected(both, f" {U}/ ", f" {K} ")  # typed by hand
    press_copy(both)
    check("... and one typed by hand goes clean, as the app reads it", both.clipboard.written[-1] == f"{U}\n{K}", both.clipboard.written[-1])
    connected(both, "", "")
    press_copy(both)
    check("a refused copy drops the earlier note: never both on screen",
          both.page.paste_note.text == "" and paste_error(both).startswith("Not copied:"),
          (both.page.paste_note.text, paste_error(both)))

    messages = []

    class Grab(logging.Handler):
        def emit(self, record):
            messages.append(record.getMessage())

    root = logging.getLogger()
    grab, level = Grab(logging.DEBUG), root.level
    root.addHandler(grab)
    root.setLevel(logging.DEBUG)
    try:
        logged = Env(clipboard_text="")
        connected(logged, U, K)
        press_copy(logged)
    finally:
        root.removeHandler(grab)
        root.setLevel(level)
    check("the copy is logged, without its values",
          any("group connection copied" in m for m in messages) and not any(K in m or U in m for m in messages),
          messages)


section("build", build_checks)
section("toggles", toggle_checks)
section("numbers", number_checks)
section("refused values", refused_checks)
section("text", text_checks)
section("environment", environment_checks)
section("the overlay's mode", mode_checks)
section("the overlay's zoom", zoom_checks)
section("the windows' keys", window_keys_checks)
section("the chat's key", chat_key_checks)
section("the orders' key", orders_key_checks)
section("the map's key", map_key_checks)
section("following the overlay's buttons", following_checks)
section("chooser", chooser_checks)
section("locked", locked_checks)
section("refresh", refresh_checks)
section("close", close_checks)
section("paste", paste_checks)
section("copy", copy_checks)
finish()
