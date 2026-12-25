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

from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, press, shortcut, type_text, wheel  # noqa: E402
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
    def __init__(self, listed=LIST, connected=True, size=(820, 640), **values):
        self.bus, self.config, self.services = FakeBus(), FakeConfig(**values), FakeServices(listed)
        self.captures, self.runner, self.clock = types.SimpleNamespace(playing=False), Runner(), [100.0]
        self.page = ActionsPage(self.bus, self.config, self.services, self.captures, runner=self.runner,
                                clock=lambda: self.clock[0], now=lambda: datetime.datetime(2026, 12, 25, 12, 31, 5))
        self.surface = Surface(self.page.widget)
        self.surface.resize(*size)
        if connected:
            self.status("connected")
            self.runner.go()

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
        return [line for line in self.page.log_texts() if line]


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


# 5. PRESS -----------------------------------------------------------------------------------------------

def press_checks():
    env = Env(actions__favourites=[LAND])
    env.open("SPACESHIP MOVEMENT")
    top, bottom = env.page.rows[LAND]
    check("PRESS is a button with that word", top.press.text == "PRESS" and top.hold is None)
    list_h = env.page.list.rect[3]
    check("nothing sent yet: no LAST SENT", not env.page.log_section.is_shown() and env.log == [])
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
    x, y, w, h = env.page.log_section.rect
    check("... which shows at once at the bottom, as tall as what it says, the list giving it the room",
          env.page.log_section.is_shown() and T.row_h < h < 3 * T.row_h and y + h <= 640
          and env.page.list.rect[1] + env.page.list.rect[3] <= y and env.page.list.rect[3] < list_h,
          (env.page.log_section.rect, env.page.list.rect))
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
    check("the log keeps the last four, newest first", [line.split("  ")[2] for line in env.log]
          == ["not connected", "sent", "failed: " + "x" * 119 + "\u2026", "too soon"], env.log)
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

    by_itself = ("The game gives no actions", "scDashBoard switches them on in its USER.cfg: start the game again once.")
    by_hand = ("The game gives no actions", "Switch them on in the game: Options > Comms, FOIP, VR & Head Tracking > "
                                            "Game Telemetry Actions.")
    for listed in ([], "PERMISSION_DENIED", "FAILED_PRECONDITION", "UNIMPLEMENTED"):
        env = Env(listed=listed)
        check(f"no actions ({listed or 'an empty list'}): what the app does about it", env.state == by_itself, env.state)
    env = Env(listed=[], telemetry__auto_enable=False)
    check("... or what the player can do, when the app may not write USER.cfg", env.state == by_hand, env.state)
    env = Env(listed="DEADLINE_EXCEEDED")
    check("another failure is said with its reason", env.state == ("Could not read the actions: no answer", "REFRESH asks again."),
          env.state)
    env.services.listed = LIST
    env.click(env.page.refresh_button)
    env.runner.go()
    check("... and REFRESH gets over it", env.state == ("4 actions", EXPLAINS), env.state)
    env.services.listed = "DEADLINE_EXCEEDED"
    env.click(env.page.refresh_button)
    env.runner.go()
    check("a refresh that fails keeps the list", env.titles and env.state[0] == "Could not read the actions: no answer", env.state)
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
