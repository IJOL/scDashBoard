r"""Tests for the ACTIONS tab (helpers.ui.actions_page): the game's actions, one click
for each press.

Run from the project root:  .venv\Scripts\python.exe tests\test_actions_page.py

Headless: the page is built on a wxhud Surface and never shown. The game is a fake
that writes down every press it gets, the runner holds each call until the check
lets it go, and the clock moves when the check says. The rule under test is §4 of
the SDK's terms: nothing but a click of the player on PRESS or HOLD sends anything.
"""

import copy
import datetime
import json
import logging
import sys
import time
import types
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

from wxhud.events import MouseEvent  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, double_click, press, shortcut, type_text, wheel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402

from helpers.core.channels import STATUS_CHANNEL  # noqa: E402
from helpers.core.telemetry_client import ActionCallError  # noqa: E402

try:
    from helpers.ui import actions_page
    from helpers.ui.actions_page import ActionsPage
except ImportError as exc:
    check("helpers.ui.actions_page imports", False, f"{type(exc).__name__}: {exc}")
    finish()

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
LAND, AUTOLAND = "v_toggle_landing_system", "v_toggle_autoland"
PING, EXIT = "v_invoke_ping", "pl_exit"
LIST = [{"name": PING, "category": "spaceship_scanning", "holdable": True},
        {"name": LAND, "category": "spaceship_movement", "holdable": False},
        {"name": EXIT, "category": "", "holdable": False},
        {"name": AUTOLAND, "category": "spaceship_movement", "holdable": True}]
EXPLAINS = "One click sends one action to the game; nothing here fires by itself."

HOPS = []
wx.CallAfter = lambda call, *args, **kwargs: HOPS.append(lambda: call(*args, **kwargs))


def hop():
    while HOPS:
        HOPS.pop(0)()


# -- fakes ---------------------------------------------------------------------------------

class FakeConfig:
    def __init__(self, **values):
        self.values = copy.deepcopy(TEMPLATE)
        for key, value in values.items():
            group, name = key.split("__")
            self.values[group][name] = value
        self.sets = []

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.sets.append((key, copy.deepcopy(value)))
        group, name = key.split(".")
        self.values[group][name] = copy.deepcopy(value)


class FakeServices:
    """AppServices as the page sees it; `presses` is what reached the game."""

    def __init__(self, listed):
        self.listed = listed  # what list_actions gives, or the code it fails with
        self.reply = ("OK", "")
        self.lists, self.presses = 0, []

    def list_actions(self):
        self.lists += 1
        if isinstance(self.listed, str):
            raise ActionCallError(self.listed)
        return copy.deepcopy(self.listed)

    def trigger_action(self, name, hold_ms=None):
        self.presses.append((name, hold_ms))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeBus:
    def __init__(self):
        self.live = {}

    def subscribe(self, channel, callback):
        self.live[len(self.live) + 1] = (channel, callback)
        return len(self.live)

    def unsubscribe(self, subscription):
        self.live.pop(subscription, None)

    def publish(self, channel, content):
        for wanted, callback in list(self.live.values()):
            if wanted == channel:
                callback(types.SimpleNamespace(content=content))


class Runner:
    """Holds each call off the wx thread until the check runs it."""

    def __init__(self):
        self.calls = []

    def __call__(self, work, done):
        self.calls.append((work, done))

    def go(self, count=None):
        for _ in range(len(self.calls) if count is None else count):
            work, done = self.calls.pop(0)
            done(work())


class Env:
    def __init__(self, listed=LIST, connected=True, size=(820, 640), says=None, **values):
        self.asked, self.says = [], says  # the questions of the page, and what the player says to each
        self.bus, self.config, self.services = FakeBus(), FakeConfig(**values), FakeServices(listed)
        self.captures, self.runner, self.clock = types.SimpleNamespace(playing=False), Runner(), [100.0]
        self.page = ActionsPage(self.bus, self.config, self.services, self.captures, confirm=self.confirm, runner=self.runner,
                                clock=lambda: self.clock[0], now=lambda: datetime.datetime(2026, 12, 25, 12, 31, 5))
        self.surface = Surface(self.page.widget)
        self.surface.resize(*size)
        if connected:
            self.status("connected")
            self.runner.go()

    def confirm(self, title, message):
        self.asked.append((title, message))
        return self.says()

    def status(self, state, **details):
        self.bus.publish(STATUS_CHANNEL, {"state": state, **details})
        hop()

    def wait(self, seconds):
        self.clock[0] += seconds
        self.page.tick()

    def open(self, *titles):
        for title in titles:
            group = self.page.groups[title]
            x, y, w, _h = group.rect
            click(self.surface, x + w / 2, y + T.row_h / 2)

    def row(self, name, where=0):
        return self.page.rows[name][where]

    def click(self, widget, times=1):
        x, y, w, h = widget.rect
        for _ in range(times):
            click(self.surface, x + w / 2, y + h / 2)

    def search(self, text):
        self.click(self.page.search)
        shortcut(self.surface, "a", "ctrl")
        type_text(self.surface, text) if text else press(self.surface, "delete")

    @property
    def state(self):
        return self.page.state_line.text, self.page.hint_line.text

    @property
    def titles(self):
        """The groups on the page, from top to bottom, with their counts."""
        shown = sorted((group for group in self.page.groups.values() if group.is_shown()), key=lambda group: group.rect[1])
        return [(group.title, group.note, group.expanded) for group in shown]

    @property
    def log(self):
        return self.page.log_texts()


def centre(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def shown_texts(widget):
    """The texts to be seen in a part of the page, from top to bottom."""
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        if node.is_shown() and isinstance(getattr(node, "text", None), str) and node.text:
            out.append(node.text)
        stack.extend(reversed(node.children))
    return out


class AtOnce:
    """A runner whose game answers before the next click, as a local one does."""

    def __call__(self, work, done):
        done(work())


def sixty():
    return [{"name": f"v_action_{i:02d}", "category": f"category_{i % 6:02d}", "holdable": i % 2 == 0} for i in range(60)]


# 1. The list ---------------------------------------------------------------------------------

def list_checks():
    env = Env(connected=False)
    check("before telemetry connects nothing is asked for", env.services.lists == 0 and env.runner.calls == [])
    env.bus.publish(STATUS_CHANNEL, {"state": "connected"})
    check("the page moves on the wx thread only: a status waits for its hop", env.runner.calls == [] and len(HOPS) == 1)
    hop()
    check("connecting asks for the list, off the wx thread", len(env.runner.calls) == 1 and env.services.lists == 0)
    check("... and says so", env.state[0] == "Reading the game's actions", env.state)
    env.status("connected")
    env.click(env.page.refresh_button)
    check("a list on its way is not asked for twice", len(env.runner.calls) == 1, len(env.runner.calls))
    env.runner.go()
    check("the groups are closed at first, in alphabetical order, with their counts",
          env.titles == [("OTHER", "1", False), ("SPACESHIP MOVEMENT", "2", False), ("SPACESHIP SCANNING", "1", False)],
          env.titles)
    check("how many there are, and what a click does", env.state == ("4 actions", EXPLAINS), env.state)
    check("no favourites yet: no FAVOURITES", not env.page.favourites_section.is_shown())
    asked = env.services.lists
    env.bus.publish("telemetry.frame", {})
    hop()
    env.wait(60)
    check("frames and time ask for nothing", env.services.lists == asked and env.runner.calls == [])
    env.click(env.page.refresh_button)
    env.runner.go()
    check("REFRESH asks again", env.services.lists == asked + 1)
    one = Env(listed=LIST[:1])
    check("one action is one action", one.state[0] == "1 action", one.state)

    env = Env()
    env.status("error", code="UNAVAILABLE")
    env.click(env.page.refresh_button)
    check("REFRESH without a game asks for nothing", env.runner.calls == [])
    env.status("connected")
    env.status("error", code="UNAVAILABLE")
    env.status("connected")
    env.runner.go(1)
    check("a connection that comes back while the first request is still out asks again when that one ends",
          len(env.runner.calls) == 1, len(env.runner.calls))


section("the list", list_checks)


# 2. Opening groups, and the same list again -----------------------------------------------------

def group_checks():
    env = Env()
    check("a closed group has no rows yet", env.page.rows == {}, list(env.page.rows))
    env.open("SPACESHIP MOVEMENT")
    check("opened, its actions are in alphabetical order, in words",
          [row.label.text for row in sorted((rows[0] for rows in env.page.rows.values()), key=lambda row: row.widget.rect[1])]
          == ["Toggle autoland", "Toggle landing system"], list(env.page.rows))
    row = env.row(LAND)
    before = row.press.rect
    env.click(env.page.refresh_button)
    env.runner.go()
    check("the same list again changes nothing under the pointer",
          env.row(LAND) is row and row.press.rect == before and row.widget.is_shown())
    env.services.listed = LIST[:2]
    env.click(env.page.refresh_button)
    env.runner.go()
    check("another list shows, and the group stays open",
          env.titles == [("SPACESHIP MOVEMENT", "1", True), ("SPACESHIP SCANNING", "1", False)] and list(env.page.rows) == [LAND],
          (env.titles, list(env.page.rows)))


section("groups", group_checks)


# 3. Favourites -------------------------------------------------------------------------------------

def favourite_checks():
    env = Env()
    env.open("SPACESHIP MOVEMENT", "SPACESHIP SCANNING")
    env.click(env.row(PING).star)
    env.click(env.row(LAND, -1).star)
    check("a star saves the action and shows it in FAVOURITES at once, in the order they were marked",
          env.config.values["actions"]["favourites"] == [PING, LAND] and env.page.favourites_section.is_shown()
          and len(env.page.rows[PING]) == 2 and env.row(PING).widget.rect[1] < env.row(LAND).widget.rect[1]
          < env.page.groups["OTHER"].rect[1], (env.config.values["actions"]["favourites"], {k: len(v) for k, v in env.page.rows.items()}))
    top, bottom = env.page.rows[PING]
    check("both rows of it line up, from the star to PRESS",
          (top.star.rect[0], top.press.rect[0]) == (bottom.star.rect[0], bottom.press.rect[0]),
          (top.star.rect, bottom.star.rect, top.press.rect, bottom.press.rect))
    check("both rows of it have the filled star", [row.star.icon for row in env.page.rows[PING]] == ["star-filled"] * 2
          and env.row(AUTOLAND).star.icon == "star")
    env.click(env.row(PING, 0).star)
    check("a second click takes it out", env.config.values["actions"]["favourites"] == [LAND] and len(env.page.rows[PING]) == 1)
    env.click(env.row(LAND, 0).star)
    check("... and without any FAVOURITES goes", not env.page.favourites_section.is_shown())

    env = Env()
    env.open("SPACESHIP MOVEMENT")
    env.click(env.row(LAND).press)
    env.click(env.row(LAND).star)
    rows = env.page.rows[LAND]
    check("a row made with the answer on its way says so, with its buttons off",
          len(rows) == 2 and {row.answer.text for row in rows} == {"\u2026"} and not any(row.press.enabled for row in rows))
    env.runner.go()
    check("... and both get the answer", {row.answer.text for row in env.page.rows[LAND]} == {"sent"} and env.row(LAND).press.enabled)
    env = Env(actions__favourites=["v_gone", EXIT, 7])
    check("a favourite the game does not list now is not shown", list(env.page.rows) == [EXIT] and env.titles[0][0] == "OTHER",
          list(env.page.rows))
    env.open("SPACESHIP SCANNING")
    env.click(env.row(PING).star)
    check("... but stays saved", env.config.values["actions"]["favourites"] == ["v_gone", EXIT, 7, PING],
          env.config.values["actions"]["favourites"])
    odd = Env(actions__favourites="v_invoke_ping", actions__hold_ms=[1])
    check("saved values of another kind are no favourites and no lengths", odd.page.rows == {} and odd.state[0] == "4 actions")


section("favourites", favourite_checks)


def place_checks():
    """What the player is looking at stays where it is."""
    env = Env(listed=sixty())
    env.open("CATEGORY 01", "CATEGORY 03")
    x, y, w, h = env.page.list.rect
    wheel(env.surface, x + w / 2, y + h / 2, -6)
    was = env.page.list.offset
    row = next(row for rows in env.page.rows.values() for row in rows if y + 60 < row.star.rect[1] < y + h - 60)
    top = row.star.rect
    env.click(row.star)
    again = env.row(row.action.name, -1)
    check("a star far down the list stays under the pointer, though FAVOURITES has grown above", was > 100
          and again.star is not row.star and again.star.rect == top and env.page.favourites_section.visible,
          (was, top, again.star.rect))
    env.click(again.star)
    check("... and when it is unmarked", env.row(row.action.name).star.rect == top and not env.page.favourites_section.visible,
          (top, env.row(row.action.name).star.rect))
    env.click(env.row(row.action.name).star)
    again, was = env.row(row.action.name, -1), env.page.list.offset
    env.services.listed = list(reversed(sixty()))
    env.click(env.page.refresh_button)
    env.runner.go()
    check("the same actions in another order are the same list", env.row(row.action.name, -1) is again and env.page.list.offset == was)
    env.services.listed = [item for item in sixty() if item["name"] not in ("v_action_02", "v_action_08")]  # in a closed group
    env.click(env.page.refresh_button)
    env.runner.go()
    check("a list that has changed stays in its place too", env.state[0] == "58 actions" and env.page.list.offset == was,
          (env.state, was, env.page.list.offset))
    env.search("action")
    check("a search begins at the top", env.page.list.offset == 0, env.page.list.offset)
    env = Env(listed=sixty())
    env.open("CATEGORY 01")
    env.click(env.row("v_action_19").star)
    check("at the top of the list FAVOURITES shows, in sight",
          env.config.values["actions"]["favourites"] == ["v_action_19"] and env.page.list.offset == 0
          and env.row("v_action_19").widget.rect[1] >= env.page.list.rect[1],
          (env.config.values["actions"]["favourites"], env.page.list.offset))
    env = Env(listed=sixty())
    env.open("CATEGORY 01")
    star = env.row("v_action_07").star
    env.surface.focus(star)
    press(env.surface, "space")
    check("a star marked with the keyboard keeps the keyboard", env.config.values["actions"]["favourites"] == ["v_action_07"]
          and env.surface.focused is env.row("v_action_07", -1).star, env.surface.focused)
    press(env.surface, "space")
    check("... and unmarks it", env.config.values["actions"]["favourites"] == []
          and env.surface.focused is env.row("v_action_07").star, env.surface.focused)


section("what the player looks at", place_checks)


# 4. The search ----------------------------------------------------------------------------------------

def search_checks():
    env = Env(actions__favourites=[PING])
    env.open("OTHER")
    env.search("exit")
    env.open("OTHER")  # closes it, in this search
    env.search("toggle landing")
    check("the search opens the groups with a match and hides the rest, favourites included",
          env.titles == [("SPACESHIP MOVEMENT", "1", True)] and list(env.page.rows) == [LAND]
          and not env.page.favourites_section.is_shown(), (env.titles, list(env.page.rows)))
    env.open("SPACESHIP MOVEMENT")
    check("a group can be closed while searching", env.titles == [("SPACESHIP MOVEMENT", "1", False)], env.titles)
    env.search("land")
    check("a word may be anywhere in the name", env.titles == [("SPACESHIP MOVEMENT", "2", True)] and set(env.page.rows) == {LAND, AUTOLAND},
          env.titles)
    env.search("zzz")
    check("nothing found is said", env.titles == [] and env.page.nothing.is_shown() and env.page.nothing.text == "No action matches")
    env.search("")
    check("once cleared the groups are as the player had them",
          env.titles == [("OTHER", "1", True), ("SPACESHIP MOVEMENT", "2", False), ("SPACESHIP SCANNING", "1", False)]
          and env.page.favourites_section.is_shown() and not env.page.nothing.is_shown(), env.titles)


section("the search", search_checks)


def escape_checks():
    """Escape clears the search, whatever was typed before."""
    env = Env()
    env.search("ping")
    press(env.surface, "escape")
    check("Escape empties the search and brings the whole list back", env.page.search.text == ""
          and env.titles == [("OTHER", "1", False), ("SPACESHIP MOVEMENT", "2", False), ("SPACESHIP SCANNING", "1", False)],
          (env.page.search.text, env.titles))
    env.search("ping")
    press(env.surface, "enter")
    env.search("")
    press(env.surface, "escape")
    check("... and never brings an old search back", env.page.search.text == "" and len(env.titles) == 3,
          (env.page.search.text, env.titles))


section("Escape in the search", escape_checks)


# 5. PRESS -----------------------------------------------------------------------------------------------

def press_checks():
    env = Env(actions__favourites=[LAND])
    env.open("SPACESHIP MOVEMENT")
    top, bottom = env.page.rows[LAND]
    check("PRESS is a button with that word", top.press.text == "PRESS" and top.hold is None)
    places = env.page.list.rect, env.page.log_section.rect
    check("nothing sent yet: LAST SENT says so, at the bottom", env.page.log_section.is_shown() and env.log == []
          and "Nothing sent yet" in shown_texts(env.page.log_section), shown_texts(env.page.log_section))
    env.click(top.press)
    check("a click makes one call, off the wx thread", env.services.presses == [] and len(env.runner.calls) == 1)
    check("... and the buttons of that action are off until the answer, in both places, and only those",
          not top.press.enabled and not bottom.press.enabled and env.row(AUTOLAND).press.enabled)
    env.click(top.press, times=3)
    env.click(bottom.press)
    env.runner.go()
    check("clicks meanwhile send nothing more", env.services.presses == [(LAND, None)], env.services.presses)
    check("the answer shows beside both, in green", {(row.answer.text, row.answer.color) for row in (top, bottom)} == {("sent", T.green)},
          [(row.answer.text, row.answer.color) for row in (top, bottom)])
    check("... and the buttons are back", top.press.enabled and bottom.press.enabled)
    check("... and in LAST SENT", env.log == ["12:31:05  Toggle landing system  sent"], env.log)
    check("... in place of that", shown_texts(env.page.log_section) == ["12:31:05  Toggle landing system  sent"],
          shown_texts(env.page.log_section))
    env.wait(2.4)
    before = top.answer.text
    env.wait(0.2)
    check("the answer goes after 2.5 s", (before, top.answer.text, bottom.answer.text) == ("sent", "", ""))
    for reply, text, colour, logged in (
        (("FILTERED", "in a\nmenu"), "blocked by the game", T.amber, "blocked by the game: in a menu"),
        (("RATE_LIMITED", ""), "too soon", T.amber, "too soon"),
        (("FAILED", "x" * 300), "failed", T.red, "failed: " + "x" * 119 + "\u2026"),
        (("OK", "chatty"), "sent", T.green, "sent"),
        (ActionCallError("NOT_CONNECTED"), "not connected", T.red, "not connected"),
    ):
        env.services.reply = reply
        env.click(top.press)
        env.runner.go()
        check(f"the answer {text!r} shows in its colour, and the log says why",
              (top.answer.text, top.answer.color) == (text, colour) and env.log[0] == f"12:31:05  Toggle landing system  {logged}",
              (top.answer.text, env.log[:1]))
    check("the log keeps the last three, newest first", [line.split("  ")[2] for line in env.log]
          == ["not connected", "sent", "failed: " + "x" * 119 + "\u2026"]
          and shown_texts(env.page.log_section) == env.log, (env.log, shown_texts(env.page.log_section)))
    check("and nothing on the page has moved with any answer", (env.page.list.rect, env.page.log_section.rect) == places,
          (places, env.page.list.rect, env.page.log_section.rect))
    env.services.reply = RuntimeError("a bug")
    env.click(top.press)
    env.runner.go()
    check("a bug of ours is a failure, and the button comes back", top.answer.text == "failed" and top.press.enabled, top.answer.text)


section("PRESS", press_checks)


# 6. HOLD ---------------------------------------------------------------------------------------------------

def hold_checks():
    env = Env(actions__favourites=[PING])
    env.open("SPACESHIP SCANNING", "SPACESHIP MOVEMENT")
    top, bottom = env.page.rows[PING]
    check("only an action that can be held has HOLD, with five lengths and 1 s chosen",
          top.hold.text == "HOLD" and top.length.options == ["0.5", "1", "2", "5", "10"] and top.length.index == 1
          and env.row(LAND).hold is None and env.row(LAND).length is None, top.length.options)
    env.click(top.hold)
    env.runner.go()
    check("HOLD sends the length", env.services.presses == [(PING, 1000)] and env.log == ["12:31:05  Invoke ping, held 1 s  sent"],
          (env.services.presses, env.log))
    x, y, w, h = top.length.rect
    click(env.surface, x + w - 6, y + h / 2)
    check("another length is saved, shows in both rows and sends nothing",
          env.config.values["actions"]["hold_ms"] == {PING: 10000} and bottom.length.index == 4 and len(env.services.presses) == 1,
          env.config.values["actions"]["hold_ms"])
    env.click(bottom.hold)
    env.click(bottom.press)
    check("... HOLD and PRESS of an action wait for the same answer", len(env.runner.calls) == 1 and not top.press.enabled)
    env.runner.go()
    env.click(bottom.press)
    env.runner.go()
    check("PRESS is still a tap", env.services.presses[1:] == [(PING, 10000), (PING, None)], env.services.presses)
    env = Env(actions__favourites=[PING, AUTOLAND], actions__hold_ms={PING: 5000, AUTOLAND: 1234, "v_gone": 2000})
    check("a saved length comes back, and one that is not offered counts as 1 s",
          (env.row(PING).length.index, env.row(AUTOLAND).length.index) == (3, 1))
    x, y, w, h = env.row(AUTOLAND).length.rect
    click(env.surface, x + 3, y + h / 2)
    check("saving one keeps the others", env.config.values["actions"]["hold_ms"] == {PING: 5000, AUTOLAND: 500, "v_gone": 2000},
          env.config.values["actions"]["hold_ms"])


section("HOLD", hold_checks)


# What cannot be undone ------------------------------------------------------------------------

def no_way_back_checks():
    """The game's own list has self destruct and eject, one click away from a slip."""
    listed = [{"name": "v_self_destruct", "category": "spaceship_general", "holdable": True},
              {"name": "v_flightready", "category": "spaceship_general", "holdable": False}]
    env = Env(listed=listed, says=lambda: False)
    env.open("SPACESHIP GENERAL")
    row, plain = env.row("v_self_destruct"), env.row("v_flightready")
    check("its buttons are red, and only its", (row.press.kind, row.hold.kind, plain.press.kind) == ("danger", "danger", "normal"),
          (row.press.kind, row.hold.kind, plain.press.kind))
    env.click(row.press)
    check("a click asks first, by its name", env.asked == [("Self destruct", "Send it to the game? It cannot be undone.")], env.asked)
    check("no is no: nothing goes, and nothing is on its way", env.runner.calls == [] and env.services.presses == []
          and row.answer.text == "" and row.press.enabled and env.log == [], (row.answer.text, env.log))
    env.click(row.hold)
    check("HOLD asks too", len(env.asked) == 2 and env.runner.calls == [])
    env.says = lambda: True
    env.click(row.press)
    env.runner.go()
    check("yes sends it, once", env.services.presses == [("v_self_destruct", None)] and len(env.asked) == 3, env.services.presses)
    env.click(plain.press)
    env.runner.go()
    check("the others go with their click alone", env.services.presses[1:] == [("v_flightready", None)] and len(env.asked) == 3)

    def capture_starts():
        env.captures.playing = True
        return True

    def game_closes():
        env.status("error", code="UNAVAILABLE")
        return True

    def app_quits():
        env.page.close()
        return True

    for what, meanwhile in (("a capture that starts", capture_starts), ("a game that closes", game_closes),
                            ("the app that quits", app_quits)):
        env = Env(listed=listed, says=meanwhile)
        env.open("SPACESHIP GENERAL")
        env.click(env.row("v_self_destruct").press)
        check(f"{what} while the question is open: yes sends nothing", len(env.asked) == 1 and env.runner.calls == []
              and env.services.presses == [], env.services.presses)


section("what cannot be undone", no_way_back_checks)


# 7. Nothing but a click sends --------------------------------------------------------------------------------

def deliberate_checks():
    env = Env(actions__favourites=[PING, LAND])
    env.open("SPACESHIP MOVEMENT")
    env.click(env.row(LAND).press)
    env.services.reply = ("FAILED", "")
    env.runner.go()
    sent = list(env.services.presses)
    rows = [row for rows in env.page.rows.values() for row in rows]
    buttons = [button for row in rows for button in (row.press, row.hold) if button]
    reached = []
    for _ in range(60):
        press(env.surface, "tab")
        reached.append(env.surface.focused)
    check("Tab goes through the whole page, and never to PRESS or HOLD",
          all(row.star in reached for row in rows) and all(row.length in reached for row in rows if row.length)
          and all(group in reached for group in env.page.groups.values()) and len(buttons) == 6
          and not [button for button in buttons if button in reached], (len(set(reached)), len(buttons)))
    for button in buttons:
        env.surface.focus(env.page.search)
        env.surface.focus(button)
        press(env.surface, "enter")
        press(env.surface, "space")
    env.search("")
    env.runner.go()
    check("no key sends: one held down would repeat it", env.services.presses == sent, env.services.presses)
    env.status("error", code="UNAVAILABLE")
    env.status("connected")
    env.runner.go()
    env.wait(5)
    env.click(env.page.refresh_button)
    env.runner.go()
    check("nor a failure, a reconnection, a refresh or the time", env.services.presses == sent, env.services.presses)
    env = Env(actions__favourites=[LAND])
    row = env.row(LAND)
    env.captures.playing = True  # since the last tick: the button is still on
    env.click(row.press)
    check("nor a click in the moment a capture starts", env.runner.calls == [])
    env.captures.playing = False
    x, y, w, h = row.press.rect
    from wxhud.testing import drag
    drag(env.surface, (x + w / 2, y + h / 2), (x + w / 2, y + 200))
    check("a press dragged off the button sends nothing", env.runner.calls == [])


section("nothing but a click", deliberate_checks)


def meant_checks():
    """A click sends what it was meant for, once."""
    env = Env(actions__favourites=[PING, LAND])
    env.page._runner = AtOnce()
    double_click(env.surface, *centre(env.row(LAND).press))
    double_click(env.surface, *centre(env.row(PING).hold))
    check("a double click sends once, also when the game answers in between", env.services.presses == [(LAND, None), (PING, 1000)],
          env.services.presses)
    env.click(env.row(LAND).press, times=2)
    check("two clicks apart send twice", env.services.presses[2:] == [(LAND, None)] * 2, env.services.presses)
    for double in (False, True):
        risky, sent = 0, []
        for down in range(3, 20, 4):  # wherever on the title the pointer is
            env = Env(listed=sixty())
            env.page._runner = AtOnce()
            env.open("CATEGORY 04", "CATEGORY 05")
            x, y, w, h = env.page.list.rect
            wheel(env.surface, x + w / 2, y + h / 2, -100)
            title = (env.row("v_action_05").press.rect[0] + 5, env.page.groups["CATEGORY 05"].rect[1] + down)
            click(env.surface, *title)
            buttons = [button for rows in env.page.rows.values() for row in rows for button in (row.press, row.hold) if button]
            risky += env.surface.root.hit(*title) in buttons
            if double:
                env.surface.dispatch_mouse(MouseEvent("down", *title, double=True))
                env.surface.dispatch_mouse(MouseEvent("up", *title))
            else:
                click(env.surface, *title)
            sent += env.services.presses
        check("(precondition) closing the last group brings a PRESS under the pointer", risky > 0, risky)
        check(f"a second click there sends nothing (double: {double})", sent == [], sent)


section("the click that was meant", meant_checks)


# 8. Without the game -----------------------------------------------------------------------------------------------

def missing_checks():
    env = Env(connected=False, actions__favourites=[LAND])
    away = ("Not connected to the game", "Its actions show here when telemetry connects.")
    check("not connected is said", env.state == away, env.state)
    env.status("connected")
    env.runner.go()
    row = env.row(LAND)
    env.click(row.press)
    env.status("error", code="UNAVAILABLE")
    check("the game closed with an answer on its way: said, the rows stay, their buttons off",
          env.state == away and row.widget.is_shown() and not row.press.enabled, env.state)
    env.services.reply = ActionCallError("NOT_CONNECTED")
    env.runner.go()
    check("... the late answer shows, and the buttons stay off", row.answer.text == "not connected" and not row.press.enabled)
    env.status("connecting")
    check("... also while it tries again", env.state == away)
    env.status("connected")
    env.runner.go()
    check("... and come back with the game", row.press.enabled and env.state == ("4 actions", EXPLAINS), env.state)
    env.captures.playing = True
    env.status("stopped")
    env.page.tick()
    check("a capture playing is said, with the buttons off",
          env.state == ("A capture is playing", "Actions wait until it stops.") and not row.press.enabled, env.state)
    env.captures.playing = False
    env.page.tick()
    check("... until it stops", env.state == away, env.state)

    by_itself = ("The game's actions are off", "scDashBoard switches them on in its USER.cfg: start the game again once.")
    by_hand = ("The game's actions are off", "Switch them on in the game: Options > Comms, FOIP, VR & Head Tracking > "
                                             "Game Telemetry Actions.")
    for listed in ("PERMISSION_DENIED", "FAILED_PRECONDITION", "UNIMPLEMENTED"):
        env = Env(listed=listed)
        check(f"a list refused ({listed}): what the app does about it", env.state == by_itself, env.state)
    env = Env(listed="PERMISSION_DENIED", telemetry__auto_enable=False)
    check("... or what the player can do, when the app may not write USER.cfg", env.state == by_hand, env.state)
    env = Env(listed=[])
    check("an empty list: the game may be loading", env.state == (
        "The game gives no actions", "If it is loading, press REFRESH once you are in; if not, start the game again once."), env.state)

    env = Env(actions__favourites=[LAND])  # telemetry was on before the app, and the actions were not
    env.services.reply = ActionCallError("PERMISSION_DENIED")
    row = env.row(LAND)
    env.click(row.press)
    env.runner.go()
    check("a press refused says the actions are off, as a list refused does", env.state == by_itself
          and row.answer.text == "off in the game" and not row.press.enabled and env.log == ["12:31:05  Toggle landing system  off in the game"],
          (env.state, row.answer.text, env.log))
    env.services.reply = ("OK", "")
    env.click(env.page.refresh_button)
    env.runner.go()
    env.click(env.row(LAND).press)
    env.runner.go()
    check("... until REFRESH, once they are on", env.state == ("4 actions", EXPLAINS) and env.log[0].endswith("sent"), (env.state, env.log))
    env = Env(listed="DEADLINE_EXCEEDED")
    check("another failure is said with its reason", env.state == ("Could not read the actions: no answer", "REFRESH asks again."),
          env.state)
    env.services.listed = LIST
    env.click(env.page.refresh_button)
    check("... and is not said any more while it asks again", env.state[0] == "Reading the game's actions", env.state)
    env.runner.go()
    check("... and REFRESH gets over it", env.state == ("4 actions", EXPLAINS), env.state)
    env.services.listed = "DEADLINE_EXCEEDED"
    env.click(env.page.refresh_button)
    env.runner.go()
    check("a refresh that fails keeps the list", env.titles and env.state[0] == "Could not read the actions: no answer", env.state)
    env.click(env.page.refresh_button)
    check("... and the failure goes while it asks again", env.state == ("4 actions", EXPLAINS), env.state)
    env.runner.go()
    env.open("SPACESHIP MOVEMENT")
    env.click(env.row(LAND).press)
    env.runner.go()
    check("... and its actions still work", env.services.presses == [(LAND, None)], env.services.presses)


section("without the game", missing_checks)


# 9. A long list, and the smallest window ----------------------------------------------------------------------------

def long_checks():
    many = [{"name": f"v_do_something_rather_long_{i:03d}", "category": f"category_{i % 20:02d}", "holdable": i % 3 == 0}
            for i in range(400)]
    for size in ((560, 420), (820, 640)):
        env = Env(listed=many, size=size)
        started = time.perf_counter()
        env.search("something")
        took = time.perf_counter() - started
        rows = [row for rows in env.page.rows.values() for row in rows]
        check(f"400 actions open at {size[0]} x {size[1]} in a moment", len(rows) == 400 and took < 6.0, f"{took:.2f} s for 9 keys")
        x, y, w, h = env.page.list.rect
        wrong = [row.label.text for row in rows if row.press.rect[0] + row.press.rect[2] > x + w - 6 or row.press.rect[2] < 40
                 or row.label.rect[2] < 60 or (row.hold and row.hold.rect[2] < 36)]
        check("... every button is whole and inside the page, and the name has room", not wrong, wrong[:3])
        wheel(env.surface, x + w / 2, y + h / 2, -500)
        last = max(rows, key=lambda row: row.widget.rect[1])
        check("... and it scrolls to the last one", y <= last.widget.rect[1] and last.widget.rect[1] + last.widget.rect[3] <= y + h + 1,
              (last.widget.rect, env.page.list.rect))
        env.click(last.press)
        env.runner.go()
        check("... which can be pressed", env.services.presses == [(last.action.name, None)], env.services.presses)


section("a long list", long_checks)


# 10. The end --------------------------------------------------------------------------------------------------------------

def close_checks():
    env = Env(actions__favourites=[LAND])
    env.click(env.row(LAND).press)
    env.click(env.page.refresh_button)
    env.services.listed = LIST[:1]
    groups = dict(env.page.groups)
    env.page.close()
    check("no subscription is left", env.bus.live == {}, env.bus.live)
    row = env.row(LAND)
    env.runner.go()
    env.wait(5)
    env.page.close()
    check("late answers change nothing, and a second close() does nothing", row.answer.text == "\u2026" and env.log == []
          and env.page.groups == groups and env.state[0] == "4 actions", (row.answer.text, env.log, env.state))
    env = Env()
    env.bus.publish(STATUS_CHANNEL, {"state": "error"})
    env.page.close()
    hop()
    check("nor does a status on its way", env.state[0] == "4 actions", env.state)


section("the end", close_checks)
finish()
