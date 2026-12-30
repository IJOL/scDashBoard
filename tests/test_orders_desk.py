r"""Tests for the desk of the orders: who follows, who gives them, and the moment at which
each one is done in the game.

Run from the project root:  .venv\Scripts\python.exe tests\test_orders_desk.py

The game, the server's clock and the keys are made up. Most of it runs without threads, on
a time that only moves when the test says; at the end three real apps take their orders
from a creator over the made-up server of realtime_fakes.
"""

import hashlib
import logging
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:800])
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


from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.core.channels import FRAME_CHANNEL, PARTICIPANTS_CHANNEL  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from realtime_fakes import Bus, Config, Member, Pilot, Server, frame, wait  # noqa: E402

try:
    from helpers.core.channels import ORDERS_CHANNEL  # noqa: E402
    from helpers.core.telemetry_client import ActionCallError  # noqa: E402
    from helpers.realtime.orders import Order, follower_id, new_keys, signed  # noqa: E402
    from helpers.services import orders_desk  # noqa: E402
    from helpers.services.orders_desk import OrdersDesk  # noqa: E402
except ImportError as exc:
    check("the orders have a desk", False, f"{type(exc).__name__}: {exc}")
    finish()

PRIVATE, PUBLIC = new_keys()
GROUP = "11111111-2222-3333-4444-555555555555"
ON, OFF, TORCH, SALUTE = "v_lights_on", "v_lights_off", "toggle_flashlight", "emote_salute"
DELETE = 0x2E


class Now:
    """The server's clock, that only moves when the test says."""

    def __init__(self):
        self.ms, self.known, self.error_ms = 1_798_000_000_000.0, True, 10.0

    def now_ms(self):
        return self.ms if self.known else None

    def measure(self, _ask, tries=8):
        return self.known


class Keys:
    def __init__(self):
        self.held, self.down = False, set()

    def keys(self):
        return self.held, self.held

    def key(self, vk):
        return vk in self.down


class Game:
    """The app's services as the desk sees them: what was pressed in the game, and when. As
    the game does, it refuses the same action twice in 0.2 s; it may take `slow` ms to
    answer, with something happening `meanwhile`."""

    def __init__(self, now):
        self.now, self.pressed, self.answer, self.captures = now, [], ("OK", ""), types.SimpleNamespace(playing=False)
        self.too_soon, self.slow, self.meanwhile = 0, 0, None

    def trigger_action(self, name, hold_ms=None):
        at = round(self.now.ms)
        self.now.ms += self.slow
        meanwhile, self.meanwhile = self.meanwhile, None
        if meanwhile is not None:
            meanwhile()
        if any(name == before and at - when < 200 for when, before, _hold in self.pressed):
            self.too_soon += 1
            return "RATE_LIMITED", ""
        self.pressed.append((at, name, hold_ms))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def member(name):
    """The id of a made-up install, that nobody should ever read anywhere."""
    return hashlib.md5(name.encode()).hexdigest()


def on_foot(handle):
    return frame(handle)


def flying(handle):
    return frame(handle, vehicle={"state": {"class_name": "AEGS_Gladius", "health": 1.0}})


class App:
    """One app's desk, without threads: `run(ms)` lets the time go by."""

    def __init__(self, now, handle, member, private="", ship=True):
        self.now, self.handle, self.bus, self.game, self.keys, self.sent = now, handle, Bus(), Game(now), Keys(), []
        self.config = Config({"realtime.member_id": member, "realtime.username": handle, "overlay.orders_key": "delete"})
        if private:
            self.config["realtime.orders"] = {GROUP: {"key": private}}
        self.desk = OrdersDesk(self.bus, self.config, self.game, api_factory=lambda _config: None, keys=self.keys, clock=lambda: now, threads=False)
        self.connected = True
        self.desk.send = lambda event: (self.connected and self.sent.append(event) is None)
        self.id, self.ship = follower_id(member, GROUP), ship

    def sees(self, what):
        self.bus.publish(FRAME_CHANNEL, what)

    def enters(self):
        """In the group, and with the game on, that says where they are many times a second."""
        self.desk.entered(GROUP, "Parade", PUBLIC)
        self.sees(flying(self.handle) if self.ship else on_foot(self.handle))

    @property
    def state(self):
        return self.desk.state

    def run(self, ms, step=5):
        """The time goes by for this app alone."""
        for _ in range(round(ms / step)):
            self.now.ms += step
            self.desk.step()

    def press_key(self, vk=DELETE):
        self.keys.held = True
        self.desk.step()
        self.keys.down = {vk}
        self.desk.step()
        self.desk.step()
        self.keys.down, self.keys.held = set(), False
        self.desk.step()


def table(*members, ship=True):
    """The time, a creator and some members that follow, all of them in the group."""
    now = Now()
    ana = App(now, "Ana", "aaaaaaaaaaaaaaaa", PRIVATE, ship=ship)
    ana.enters()
    others = [App(now, name, member(name), ship=ship) for name in members]
    for app in others:
        app.desk.accept(GROUP)
        app.enters()
    group = Group(now, ana, others)
    group.talk()
    return (now, group, ana, *others)


class Group:
    """Takes what each one says to the others, and lets the time go by for all."""

    def __init__(self, now, ana, others):
        self.now, self.ana, self.apps, self.away = now, ana, [ana, *others], set()

    def talk(self):
        """Everybody's states reach everybody, and the creator's orders too."""
        for _ in range(2):
            told = {app.handle: app.desk.told() for app in self.apps if app.handle not in self.away}
            for app in self.apps:
                app.bus.publish(PARTICIPANTS_CHANNEL, [
                    {"handle": handle, "follow": what.get("follow", ""), "did": tuple(tuple(one) for one in what.get("did", ()))}
                    for handle, what in told.items() if handle != app.handle])
            for app in self.apps:
                events, app.sent = app.sent, []
                for event in events:
                    for other in self.apps:
                        if other.handle not in self.away:
                            other.desk.hear(event)

    def run(self, ms, step=5):
        for _ in range(round(ms / step)):
            self.now.ms += step
            for app in self.apps:
                app.desk.step()
        self.talk()


# 1. who is who ---------------------------------------------------------------------------------------------

def roles():
    now = Now()
    ana, bea = App(now, "Ana", "a" * 16, PRIVATE), App(now, "Bea", "b" * 16)
    check("in no group for orders there is nothing", (ana.state.role, ana.desk.told()) == ("", {}) and ana.state.following is False, ana.state)
    for app in (ana, bea):
        app.desk.entered(GROUP, "Parade", PUBLIC)
    check("who has the key is the creator, and follows from the start", (ana.state.role, ana.state.group, ana.state.following, ana.state.place) == ("creator", "Parade", True, 0), ana.state)
    check("anybody else is a member, and does not follow until they say so", (bea.state.role, bea.state.following) == ("member", False) and bea.desk.told() == {}, bea.state)
    bea.desk.follow(True)
    check("... and then the others know, by a name that says nothing", bea.state.following and bea.desk.told() == {"follow": bea.id} and "b" * 8 not in str(bea.desk.told()), bea.desk.told())
    bea.desk.follow(False)
    check("... and stops", not bea.state.following and bea.desk.told() == {})
    carl = App(now, "Carl", "c" * 16)
    carl.desk.accept(GROUP)
    carl.desk.entered(GROUP, "Parade", PUBLIC)
    check("who has just accepted follows at once", carl.state.following)
    carl.desk.entered("", "", "")
    check("out of the group there is nothing left", carl.state.role == "" and not carl.state.following and carl.desk.told() == {}, carl.state)
    carl.desk.entered(GROUP, "Parade", PUBLIC)
    check("... and back in it, as when a setting restarts the group, one follows as before", carl.state.role == "member" and carl.state.following, carl.state)
    carl.desk.follow(False)
    carl.desk.entered("", "", "")
    carl.desk.entered(GROUP, "Parade", PUBLIC)
    check("... or does not, as before", carl.state.role == "member" and not carl.state.following, carl.state)
    carl.desk.follow(True)
    carl.desk.entered("another", "Other", PUBLIC)
    check("another group is another question", carl.state.group == "Other" and not carl.state.following, carl.state)
    carl = App(now, "Carl", "c" * 16)
    carl.desk.entered(GROUP, "Parade", PUBLIC)
    check("and each start of the app begins without following", carl.state.role == "member" and not carl.state.following, carl.state)
    dina = App(now, "Dina", "d" * 16, new_keys()[0])
    dina.desk.entered(GROUP, "Parade", PUBLIC)
    check("a key that is not the group's makes nobody its creator", dina.state.role == "member", dina.state)
    for odd in ("junk", "", None, 5):
        eve = App(now, "Eve", "e" * 16)
        eve.config["realtime.orders"] = {GROUP: {"key": odd, "line": odd}}
        eve.desk.entered(GROUP, "Parade", PUBLIC)
        check(f"... nor does a broken one ({odd!r})", eve.state.role == "member")
    ana.desk.entered(GROUP, "Parade", PUBLIC)
    before = len(ana.bus.on(ORDERS_CHANNEL))
    ana.desk.entered(GROUP, "Parade", PUBLIC)
    check("told the same twice, it says nothing", len(ana.bus.on(ORDERS_CHANNEL)) == before)
    check("what it knows is told on the bus, as it changes", bea.bus.on(ORDERS_CHANNEL)[-1] == bea.state and len(bea.bus.on(ORDERS_CHANNEL)) == 3, bea.bus.on(ORDERS_CHANNEL))


def the_key():
    now, group, ana, bea = table("Bea")
    bea.press_key()
    check("Alt+Shift+Delete stops, from the game", not bea.state.following, bea.state)
    bea.press_key()
    check("... and follows again", bea.state.following)
    bea.keys.down = {DELETE}
    bea.desk.step()
    bea.keys.held = True
    bea.desk.step()
    check("the key alone is the game's, also when Alt+Shift come after it", bea.state.following)
    bea.keys.down, bea.keys.held = set(), False
    bea.desk.step()
    bea.config["overlay.orders_key"] = "pageup"
    bea.press_key()
    check("another key does nothing", bea.state.following)
    bea.press_key(0x21)
    check("... until SETTINGS says so", not bea.state.following)
    bea.press_key(0x21)
    for off in ("off", "nonsense", None):
        bea.config["overlay.orders_key"] = off
        bea.press_key()
        check(f"switched off, no key does ({off})", bea.state.following)
    bea.config["overlay.orders_key"], bea.config["overlay.chat_key"] = "delete", "DELETE"
    bea.press_key()
    check("nor does the one that the chat had already: one press is one thing", bea.state.following)
    bea.config["overlay.chat_key"] = "insert"
    ana.press_key()
    check("the creator's does not take them out of their own group", ana.state.following and ana.state.role == "creator")
    lone = App(now, "Fay", "f" * 16)
    lone.press_key()
    check("out of these groups it does nothing", lone.state.role == "")


# 2. giving and doing ------------------------------------------------------------------------------------------

def pressing():
    now, group, ana, bea, carl = table("Bea", "Carl")
    start = now.ms
    check("the creator presses", ana.desk.press(SALUTE) == "")
    group.talk()
    check("nothing is done before its moment", all(app.game.pressed == [] for app in group.apps))
    group.run(2000)
    wanted = [(start + 1500, SALUTE, None)]
    check("a second and a half later everybody does it, the creator too, at the same moment", all(app.game.pressed == wanted for app in group.apps), [app.game.pressed for app in group.apps])
    ana.desk.press("v_invoke_ping", hold_ms=2000, step_ms=500)
    group.talk()
    group.run(4000)
    got = [app.game.pressed[-1] for app in group.apps]
    check("one by one, each by their number, and held as long as it says", [at - got[0][0] for at, _name, _hold in got] == [0, 500, 1000] and {row[1:] for row in got} == {("v_invoke_ping", 2000)}, got)
    check("a member cannot give any", bea.desk.press(SALUTE) == "you do not direct this group" and bea.desk.lights("blink", 500, 5) == "you do not direct this group" and bea.sent == [])
    ana.connected = False
    check("... nor the creator without a connection: they are told, and do nothing alone", ana.desk.press(SALUTE) == "not connected to the group", ana.desk.press(SALUTE))
    count = len(ana.game.pressed)
    group.run(2000)
    check("... really nothing", len(ana.game.pressed) == count)
    ana.connected = True
    now.known = False
    check("... nor before knowing the server's clock", ana.desk.press(SALUTE) == "the server's clock is not known yet")
    now.known = True
    for name in ("v_self_destruct", "v_eject", "v_emergency_exit", "v_jettison_volatile_cargo"):
        check(f"{name} never goes to the others", ana.desk.press(name) == "it never goes by order" and ana.sent == [])


def not_theirs():
    """Who should do nothing, and what should not be done."""
    now, group, ana, bea, carl, dina, eve = table("Bea", "Carl", "Dina", "Eve")
    bea.press_key()
    carl.sees({"game": {"state": "GAME_STATE_FRONT_END"}})
    dina.game.captures.playing = True
    ana.desk.press(SALUTE)
    group.talk()
    eve.sees(frame("Eve", **{REPLAY_KEY: True}))
    group.run(2000)
    got = {app.handle: len(app.game.pressed) for app in group.apps}
    check("stopped, at the main menu, or with a capture playing: nothing is done", got == {"Ana": 1, "Bea": 0, "Carl": 0, "Dina": 0, "Eve": 0}, got)
    carl.sees(flying("Carl"))
    dina.game.captures.playing = False
    ana.desk.press(SALUTE)
    group.talk()
    now.ms += 700
    carl.sees({"game": {"state": "GAME_STATE_LOADING"}})  # between the order and its moment
    dina.desk.entered("", "", "")
    group.run(1500)
    check("... nor when it changes just before", (len(carl.game.pressed), len(dina.game.pressed)) == (0, 0), (carl.game.pressed, dina.game.pressed))
    now, group, ana, bea = table("Bea")
    forged = signed(Order("0f0f0f0f", GROUP, "Mallory", int(now.ms) + 1500, "press", (ana.id, bea.id), SALUTE), new_keys()[0])
    old = signed(Order("0e0e0e0e", GROUP, "Ana", int(now.ms) - 60_000, "press", (ana.id, bea.id), SALUTE), PRIVATE)
    for event in (forged, old, {"type": "order"}, None):
        bea.desk.hear(event)
    group.run(3000)
    check("an order that is not the creator's, or is old, is not done", bea.game.pressed == [] and bea.state.order == "", (bea.game.pressed, bea.state))
    quiet = App(now, "Gil", "g" * 16)
    quiet.desk.accept(GROUP)
    quiet.enters()
    quiet.desk.hear(signed(Order("0d0d0d0d", GROUP, "Ana", int(now.ms) + 1500, "press", (ana.id, bea.id), SALUTE), PRIVATE))
    quiet.run(2000)
    check("who has no number yet waits for one", quiet.game.pressed == [], quiet.game.pressed)
    now.ms += 6000
    bea.desk.hear(signed(Order("0c0c0c0c", GROUP, "Ana", int(now.ms) + 1500, "press", (ana.id, bea.id), SALUTE), PRIVATE))
    now.ms += 6000  # the PC slept
    bea.desk.step()
    check("a PC that slept through it does not do it when it wakes", bea.game.pressed == [], bea.game.pressed)


def no_clock():
    now, group, ana, bea = table("Bea")
    bea_now = Now()
    bea_now.known = False
    lost = App(bea_now, "Bea", member("Bea"))
    lost.desk.accept(GROUP)
    lost.enters()
    lost.desk.hear(signed(Order("0b0b0b0b", GROUP, "Ana", int(now.ms) + 1500, "press", (ana.id, lost.id), SALUTE), PRIVATE))
    began = time.monotonic()
    while not lost.game.pressed and time.monotonic() - began < 3:
        lost.desk.step()
        time.sleep(0.01)
    took = time.monotonic() - began
    check("without the server's clock an order is done a second and a half after it comes", 1.3 <= took <= 1.8, took)


def lights():
    now, group, ana, bea, carl = table("Bea", "Carl")
    start = now.ms + 1500
    check("a rhythm of lights", ana.desk.lights("run", 500, 5) == "")
    group.talk()
    group.run(7500)
    shown = [[(at - start, name) for at, name, _hold in app.game.pressed] for app in group.apps]
    check("each one does its own part of it", shown[0][:3] == [(0, ON), (500, OFF), (1500, ON)] and shown[1][:3] == [(0, OFF), (500, ON), (1000, OFF)] and shown[2][:3] == [(0, OFF), (1000, ON), (1500, OFF)], shown)
    check("... and all of them end with the lights on, together at the most", all(rows[-1][1] == ON and rows[-1][0] <= 5000 for rows in shown), [rows[-1] for rows in shown])
    for app in group.apps:
        app.game.pressed.clear()
    ana.desk.lights("blink", 500, 30)
    group.talk()
    group.run(2100)  # one beat on, and then off
    ana.desk.press(SALUTE)
    group.talk()
    group.run(3000)
    names = [name for _at, name, _hold in bea.game.pressed]
    check("an emote goes on top of a rhythm, that goes on", SALUTE in names and names.count(ON) + names.count(OFF) == len(names) - 1 and names[-1] in (ON, OFF), names)
    ana.desk.lights("turns", 500, 5)
    group.talk()
    group.run(8000)
    at = [when for when, name, _hold in bea.game.pressed if name in (ON, OFF)]
    check("another rhythm takes its place", max(at) <= now.ms - 1000 and all(b - a >= 200 for a, b in zip(at, at[1:])) and bea.game.pressed[-1][1] == ON, bea.game.pressed[-6:])
    now, group, ana, bea = table("Bea", ship=False)
    ana.desk.lights("blink", 500, 5)
    group.talk()
    group.run(7500)
    check("on foot it is the flashlight, that ends as it began", {name for _at, name, _hold in bea.game.pressed} == {TORCH} and len(bea.game.pressed) == 10, bea.game.pressed)


def cut_short():
    """In the middle of thirty seconds of lights: nothing more is pressed, and nobody is
    left in the dark."""
    def in_the_dark(ship=True):
        now, group, ana, bea = table("Bea", ship=ship)
        ana.desk.lights("blink", 1000, 30)
        group.talk()
        group.run(1500 + 1000 + 300)  # on, off
        return now, group, ana, bea

    ends = {
        "the key": lambda group, ana, bea: bea.press_key(),
        "the button": lambda group, ana, bea: bea.desk.follow(False),
        "leaving the group": lambda group, ana, bea: bea.desk.entered("", "", ""),
        "the creator's STOP": lambda group, ana, bea: (ana.desk.stop_lights(), group.talk()),
        "the creator's key": lambda group, ana, bea: (ana.press_key(), group.talk()),
        "the app closing": lambda group, ana, bea: bea.desk.close(),
    }
    for name, end in ends.items():
        now, group, ana, bea = in_the_dark()
        dark = bea.game.pressed[-1][1]
        end(group, ana, bea)
        bea.desk.step()
        after = len(bea.game.pressed)
        group.run(6000)
        check(f"{name}: it ends there, with the lights on", dark == OFF and bea.game.pressed[-1][1] == ON and len(bea.game.pressed) == after and after <= 4, (dark, bea.game.pressed))
    now, group, ana, bea = in_the_dark(ship=False)
    group.run(700)  # on again: with a flashlight that is what has to be undone
    lit = len(bea.game.pressed) % 2 == 1
    bea.desk.follow(False)
    bea.desk.step()
    group.run(3000)
    check("... and on foot with the flashlight off", lit and len(bea.game.pressed) % 2 == 0, bea.game.pressed)
    now, group, ana, bea = in_the_dark()
    bea.desk.follow(False)
    bea.desk.step()
    count = len(bea.game.pressed)
    bea.desk.follow(False)
    ana.desk.stop_lights()
    group.talk()
    group.run(1000)
    check("stopping what has stopped presses nothing", len(bea.game.pressed) == count, bea.game.pressed)
    now, group, ana, bea = in_the_dark()
    group.away.add("Ana")
    ana.desk.close()
    group.run(40_000)
    check("the creator's app closes: the others end the rhythm that they have", bea.game.pressed[-1][1] == ON and 28 <= len(bea.game.pressed) <= 32, len(bea.game.pressed))
    now, group, ana, bea = in_the_dark()
    bea.game.answer = ActionCallError("NOT_CONNECTED")
    group.run(5000)
    check("the game closes: nothing breaks", bea.state.following)


class Lamp(Game):
    """A game whose lights are known. `rule(action, n)` says of the n-th press (answer, whether it happened)."""

    def __init__(self, now, rule=lambda _action, _n: ("OK", True), on=True):
        super().__init__(now)
        self.rule, self.on, self.asked = rule, on, []

    def trigger_action(self, name, hold_ms=None):
        self.asked.append((round(self.now.ms), name))
        answer, happens = self.rule(name, len(self.asked))
        if happens:
            self.on = {ON: True, OFF: False}.get(name, not self.on)
        if answer in ("DEADLINE_EXCEEDED", "NOT_CONNECTED"):
            raise ActionCallError(answer)
        return answer, ""


def lamp(rule, ship=True, kind="blink"):
    """Bea follows a rhythm of a beat a second with that game."""
    now, group, ana, bea = table("Bea", ship=ship)
    bea.desk._services = bea.game = Lamp(now, rule, on=ship)
    ana.desk.lights(kind, 1000, 30)
    group.talk()
    return now, group, ana, bea


def a_late_stop():
    now, group, ana, bea = table("Bea")
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(4000)
    check("the creator stops", ana.desk.stop_lights() == "")
    stop, ana.sent = ana.sent, []
    bea.run(5000)
    going = len(bea.game.pressed)
    for event in stop:
        bea.desk.hear(event)
    bea.run(3000)
    check("a STOP that takes five seconds to come still stops", going >= 6 and len(bea.game.pressed) <= going + 1 and bea.game.pressed[-1][1] == ON and not any(bea.desk._reader.refused.values()),
          (going, bea.game.pressed[-3:], bea.desk._reader.refused))
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(1000)
    ana.desk.lights("turns", 1000, 30)
    group.talk()
    group.run(1000)
    ana.desk.stop_lights()
    group.talk()
    group.run(200)
    count = len(bea.game.pressed)
    group.run(5000)
    check("it stops the rhythm under way and the one on its way, both given before it", len(bea.game.pressed) == count and bea.game.pressed[-1][1] == ON, bea.game.pressed[count - 2:])

    now, group, ana, bea = table("Bea")
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(3000)
    ana.desk.stop_lights()
    kept, ana.sent = ana.sent, []  # it never got to her, and another member has kept it
    bea.desk.follow(False)
    bea.desk.follow(True)
    group.run(4000)
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(2800)  # on, off: in the dark
    before = list(bea.game.pressed)
    for event in kept:
        bea.desk.hear(event)
    bea.desk.step()
    check("an old one said again does not touch a rhythm that was given after it", bea.game.pressed == before and before[-1][1] == OFF, bea.game.pressed[len(before) - 1:])
    group.run(5000)
    check("... which goes on", len(bea.game.pressed) >= len(before) + 4, len(bea.game.pressed) - len(before))


def nobody_in_the_dark():
    """The last press does not go, or nobody knows whether it did."""
    until = {}
    now, group, ana, bea = lamp(lambda _action, _n: ("OK", True) if now.ms >= until.get("ms", 0) else ("FILTERED", False))
    group.run(2800)
    until["ms"] = now.ms + 3000  # a menu, for three seconds
    ana.desk.stop_lights()
    group.talk()
    check("a menu is open as it ends: it is dark", bea.game.on is False)
    group.run(6000)
    check("... and the lights are asked for until it closes", bea.game.on is True and len(bea.game.asked) <= 12, (bea.game.on, bea.game.asked[2:]))

    now, group, ana, bea = lamp(lambda _action, _n: ("OK", True) if now.ms >= until.get("ms", 0) else ("FILTERED", False))
    until["ms"] = 0
    group.run(2800)
    until["ms"] = float("inf")
    count = len(bea.game.asked)
    ana.desk.stop_lights()
    group.talk()
    group.run(40_000, step=50)
    check("one that never closes is not asked for ever", 4 <= len(bea.game.asked) - count <= 20, len(bea.game.asked) - count)
    check("... and the creator knows that it stayed so", dict(ana.state.answers) == {"Bea": "FILTERED"}, ana.state.answers)

    # the first beat of the second in ODD / EVEN is off: the game does it, and its answer is lost
    now, group, ana, bea = lamp(lambda _action, n: ("DEADLINE_EXCEEDED", True) if n == 1 else ("OK", True), kind="turns")
    group.run(1800)
    check("the game puts them out and says nothing", bea.game.on is False and len(bea.game.asked) == 1, bea.game.asked)
    bea.desk.follow(False)
    bea.desk.step()
    group.run(1000)
    check("... they are put on all the same", bea.game.on is True, bea.game.asked)

    now, group, ana, bea = lamp(lambda _action, n: ("DEADLINE_EXCEEDED", True) if n == 2 else ("OK", True), ship=False)
    group.run(2800)  # on, off, with the answer of the second lost
    bea.desk.follow(False)
    bea.desk.step()
    group.run(3000)
    check("a flashlight is only a switch: after an answer that is lost it is not switched again", bea.game.on is False and len(bea.game.asked) == 2, (bea.game.on, bea.game.asked))
    now, group, ana, bea = lamp(lambda _action, n: ("FILTERED", False) if n in (2, 3) else ("OK", True), ship=False)
    group.run(1800)  # on
    bea.desk.follow(False)
    bea.desk.step()
    group.run(3000)
    check("... after one that is a no, it is", bea.game.on is False and len(bea.game.asked) == 4, (bea.game.on, bea.game.asked))

    now, group, ana, bea = lamp(lambda _action, _n: ("MAP_INACTIVE", False))  # a passenger
    group.run(4000)
    ana.desk.stop_lights()
    group.talk()
    group.run(30_000, step=50)
    check("a passenger's game says no to all: it is told, and left in peace", dict(ana.state.answers) == {"Bea": "MAP_INACTIVE"} and len(bea.game.asked) <= 25, (ana.state.answers, len(bea.game.asked)))
    count = len(bea.game.asked)
    group.run(10_000, step=50)
    check("... for good", len(bea.game.asked) == count)

    now, group, ana, bea = lamp(lambda _action, _n: ("OK", True) if now.ms >= until["ms"] else ("FILTERED", False))
    until["ms"] = 0
    group.run(2800)
    until["ms"] = now.ms + 2500
    ana.desk.stop_lights()
    ana.desk.lights("blink", 1000, 5)
    group.talk()
    group.run(9000)
    beats = [name for _at, name in bea.game.asked if _at >= until["ms"]]
    check("a new rhythm begins while the old one was still asking: it is its lights now", bea.game.on is True and beats[:3] in ([OFF, ON, OFF], [ON, OFF, ON]), beats)


# 3. the numbers --------------------------------------------------------------------------------------------------

def numbers():
    now, group, ana, bea, carl, dina = table("Bea", "Carl", "Dina")
    places = lambda: [app.state.place for app in group.apps]  # noqa: E731
    check("each has a number, as they came, the creator the first", places() == [0, 1, 2, 3] and {app.state.count for app in group.apps} == {4}, places())
    check("the creator sees who follows, of all that there are", sorted(handle for handle, _id in ana.state.followers) == ["Bea", "Carl", "Dina"] and ana.state.others == 3, ana.state)
    carl.press_key()
    group.talk()
    check("one stops: nobody moves, and there is one follower less", [app.state.place for app in (ana, bea, dina)] == [0, 1, 3] and ana.state.count == 4 and len(ana.state.followers) == 2 and ana.state.others == 3, (places(), ana.state))
    ana.desk.press(SALUTE, step_ms=500)
    group.talk()
    group.run(4000)
    got = [(app.handle, app.game.pressed[0][0] - ana.game.pressed[0][0]) for app in group.apps if app.game.pressed]
    check("... and their place is a silent beat", got == [("Ana", 0), ("Bea", 500), ("Dina", 1500)], got)
    carl.press_key()
    group.talk()
    check("they come back to their own number", places() == [0, 1, 2, 3], places())
    group.away.add("Bea")
    group.talk()
    ana.desk.renumber()
    group.talk()
    check("RENUMBER closes the gap", [app.state.place for app in (ana, carl, dina)] == [0, 1, 2] and ana.state.count == 3, (places(), ana.state))
    group.away.clear()
    group.talk()
    group.run(1500)  # they are said once a second at most
    check("... and who comes back later goes last", bea.state.place == 3 and ana.state.count == 4, places())
    check("the numbers are kept with the group", ana.config["realtime.orders"][GROUP]["line"] == [ana.id, carl.id, dina.id, bea.id] and ana.config["realtime.orders"][GROUP]["key"] == PRIVATE, ana.config["realtime.orders"])
    again = App(now, "Ana", "a" * 16)
    again.config["realtime.orders"] = ana.config["realtime.orders"]
    again.desk.entered(GROUP, "Parade", PUBLIC)
    check("... for when the creator's app starts again", again.state.role == "creator" and again.state.count == 4, again.state)
    ana.sent.clear()
    ana.run(31_000, step=100)
    kinds = [event["body"] for event in ana.sent]
    check("they are said again each half a minute, for who did not hear", len(kinds) == 1 and '"line"' in kinds[0], kinds)
    crowd = [{"handle": f"P{n}", "follow": f"{n:08x}", "did": ()} for n in range(200)]
    ana.bus.publish(PARTICIPANTS_CHANNEL, crowd)
    check("a crowd fits up to sixty-four", ana.state.count == 64, ana.state.count)
    for odd in ([{"handle": "x"}], [{"handle": "x", "follow": 5, "did": "y"}], [], [{"handle": "x", "follow": "", "did": None}], [None], None,
                [{"handle": "x", "follow": "not an id", "did": ((1, 2), ("a",), None)}]):
        ana.bus.publish(PARTICIPANTS_CHANNEL, odd)
    check("odd rows break nothing", ana.state.role == "creator")


def answers():
    now, group, ana, bea, carl, dina, eve = table("Bea", "Carl", "Dina", "Eve")
    carl.game.answer = ("MAP_INACTIVE", "")
    dina.game.answer = ActionCallError("NOT_CONNECTED")
    eve.sees({"game": {"state": "GAME_STATE_FRONT_END"}})
    ana.desk.press(SALUTE)
    group.talk()
    check("an order that comes is told, with who gives it and when", (bea.state.order, bea.state.by) == ("Emote salute", "Ana") and 1.4 <= bea.state.in_s() <= 1.5, (bea.state, bea.state.in_s()))
    group.run(2000)
    got = dict(ana.state.answers)
    check("the creator knows what each one's game said", got == {"Bea": "OK", "Carl": "MAP_INACTIVE", "Dina": "NOT_CONNECTED", "Eve": "NOT_IN_GAME"}, got)
    check("... and each one what their own did", (bea.state.did, carl.state.did, ana.state.did) == ("OK", "MAP_INACTIVE", "OK"), (bea.state.did, carl.state.did))
    ana.desk.lights("run", 500, 5)
    group.talk()
    check("another order: the answers are its own", (ana.state.order, ana.state.answers, bea.state.did) == ("Lights: run", (), ""), ana.state)
    group.run(7500)
    check("of a rhythm, whether it went", dict(ana.state.answers).get("Bea") == "OK" and dict(ana.state.answers).get("Carl") == "MAP_INACTIVE", ana.state.answers)
    now, group, ana, bea, carl = table("Bea", "Carl")
    ana.desk.press(SALUTE)
    now.ms += 600
    ana.desk.press("v_invoke_ping", hold_ms=1000, step_ms=500)
    group.talk()
    check("two in a row: the creator has the two, the last one first, with who was following", [(one.order.action, one.asked, one.answers, one.own) for one in ana.state.sent]
          == [("v_invoke_ping", ("Bea", "Carl"), (), ""), (SALUTE, ("Bea", "Carl"), (), "")], ana.state.sent)
    group.run(3500)
    check("... and the answers of both", [(dict(one.answers), one.own) for one in ana.state.sent] == [({"Bea": "OK", "Carl": "OK"}, "OK")] * 2, ana.state.sent)
    group.away.add("Bea")
    group.talk()
    check("... also of who has gone since", dict(ana.state.answers) == {"Bea": "OK", "Carl": "OK"}, ana.state.answers)
    for _ in range(8):
        now.ms += 4000
        ana.desk.press(SALUTE)
        group.talk()
    check("it keeps the last few, not all of them", 4 <= len(ana.state.sent) <= 8, len(ana.state.sent))
    line = [("Fay", (1, 2)), ("Gil", "x")]
    ana.bus.publish(PARTICIPANTS_CHANNEL, [{"handle": handle, "follow": "", "did": (did,)} for handle, did in line])
    check("... and an answer that is none adds nothing", not {"Fay", "Gil"} & {handle for one in ana.state.sent for handle, _answer in one.answers})
    now, group, ana, bea = table("Bea", ship=False)
    ana.desk.lights("run", 1000, 1)  # a single beat, and it is not theirs
    group.talk()
    group.run(3000)
    check("who had no part in a rhythm did it too", bea.game.pressed == [] and dict(ana.state.answers) == {"Bea": "OK"}, (bea.game.pressed, ana.state.answers))


def how_long():
    """What the window and the overlay need to say when."""
    now, group, ana, bea = table("Bea")
    ana.desk.press("v_invoke_ping", step_ms=1000)
    group.talk()
    check("one by one, each is told of their own moment", (round(ana.state.in_s(), 2), round(bea.state.in_s(), 2)) == (1.5, 2.5) and bea.state.past_s() < 0, (ana.state.in_s(), bea.state.in_s()))
    group.run(3000)
    check("... and how long ago it was", round(bea.state.past_s(), 2) == 0.5 and round(bea.state.in_s(), 2) == -0.5, (bea.state.past_s(), bea.state.in_s()))
    ana.desk.lights("blink", 1000, 10)
    group.talk()
    group.run(4000)
    check("a rhythm lasts: it has begun, and it has not ended", bea.state.in_s() == -2.5 and bea.state.past_s() == -7.5 and ana.state.past_s() == -7.5, (bea.state.in_s(), bea.state.past_s()))
    ana.desk.stop_lights()
    group.talk()
    check("... until it is stopped", 0 <= bea.state.past_s() < 0.1 and 0 <= ana.state.past_s() < 0.1, (bea.state.past_s(), ana.state.past_s()))
    check("with no order there is none", App(now, "Fay", "f" * 16).state.past_s() > 1000)


def it_does_not_come_back():
    """What proves that an order got to the group is that it comes back."""
    now, group, ana, bea = table("Bea")
    check("it goes", ana.desk.press(SALUTE) == "" and ana.state.order == "Emote salute" and ana.state.did == "", ana.state)
    ana.sent.clear()  # the connection was dead
    group.run(2000)
    check("an order that does not come back is not done alone, and the creator knows", ana.game.pressed == [] and ana.state.did == "LOST" and ana.state.sent[0].own == "LOST", (ana.game.pressed, ana.state))
    ana.desk.press(SALUTE)
    late, ana.sent = ana.sent, []
    group.run(1700)
    for event in late:
        ana.desk.hear(event)
    ana.desk.step()
    check("... and one that comes back a little late is done after all", len(ana.game.pressed) == 1 and ana.state.did == "OK", (ana.game.pressed, ana.state))


def too_many():
    now, group, ana, bea = table("Bea")
    said = []
    for _ in range(6):
        said.append(ana.desk.press("v_invoke_ping"))
        group.talk()
        now.ms += 250
    check("the creator is told before the others start to ignore them", said == [""] * 4 + ["four in two seconds at most"] * 2, said)
    ana.desk.stop_lights()
    group.talk()
    check("... and STOP always goes", bea.state.order == "Invoke ping" and not any(bea.desk._reader.refused.values()), bea.desk._reader.refused)
    group.run(3000)
    check("... and all that went are done by everybody", len(ana.game.pressed) == len(bea.game.pressed) == 4, (ana.game.pressed, bea.game.pressed))
    check("a moment later there is room again", ana.desk.press("v_invoke_ping") == "")


def a_slow_game():
    now, group, ana, bea = table("Bea")
    ana.desk.lights("blink", 500, 10)
    group.talk()
    start = now.ms + 1500
    bea.game.slow = 1200  # it answers when two more beats have come
    bea.run(14_000)
    rows = bea.game.pressed
    check("a game that is slow to answer is not asked for what is past", rows and all((name == ON) == (int((at - start) // 500) % 2 == 0) for at, name, _hold in rows[:-1]) and len(rows) <= 10, [(at - start, name) for at, name, _hold in rows])
    check("... and ends with the lights on", rows[-1][1] == ON, rows[-1])
    now, group, ana, bea = table("Bea")
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(2000)
    bea.game.slow, bea.game.meanwhile = 300, lambda: bea.desk.follow(False)
    bea.run(2000)
    check("stopped while the game was putting them out: they are put on again", [name for _at, name, _hold in bea.game.pressed] == [ON, OFF, ON], bea.game.pressed)
    now, group, ana, bea = table("Bea")
    ana.desk.lights("blink", 1000, 30)
    group.talk()
    group.run(1400)
    bea.game.slow, bea.game.meanwhile = 300, lambda: bea.desk.follow(False)
    bea.run(2000)
    check("... also at the very first beat", [name for _at, name, _hold in bea.game.pressed] == [ON], bea.game.pressed)


# 4. nothing said that should not be, and nothing left behind ----------------------------------------------------------

def discreet():
    heard = []

    class Heard(logging.Handler):
        def emit(self, record):
            heard.append(record.getMessage())

    handler = Heard()
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.DEBUG)
    try:
        now, group, ana, bea = table("Bea")
        ana.desk.press(SALUTE)
        group.talk()
        group.run(2000)
        ana.desk.press("v_eject")
        everything = str(heard) + str([app.bus.published for app in group.apps]) + str([app.desk.told() for app in group.apps]) + repr(ana.desk)
        check("neither the key nor who is behind a number is said anywhere", PRIVATE not in everything and "a" * 16 not in everything and member("Bea") not in everything, everything[:300])
    finally:
        logging.getLogger().removeHandler(handler)


def its_clock():
    """The server's time is asked for in a thread of its own, only in these groups."""
    asked, kept = [], (orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S)

    class Asked(Now):
        def measure(self, ask, tries=8):
            asked.append(ask())
            self.known = len(asked) != 1
            return self.known

    now = Asked()
    now.known = False
    desk = OrdersDesk(Bus(), Config({"realtime.member_id": "a" * 16}), Game(now), api_factory=lambda _config: types.SimpleNamespace(clock=lambda: 5.0), keys=Keys(), clock=lambda: now)
    orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S = 0.5, 0.05
    try:
        time.sleep(0.1)
        check("out of these groups nobody asks for the server's time", asked == [])
        desk.entered(GROUP, "Parade", PUBLIC)
        check("on entering one it is asked for, and again soon when it did not come", wait(lambda: len(asked) == 2, 0.4), asked)
        time.sleep(0.2)
        check("... and once known, only now and then", len(asked) == 2 and wait(lambda: len(asked) == 3, 0.6), asked)
        desk.entered("", "", "")
        time.sleep(0.05)
        count = len(asked)
        time.sleep(0.7)
        check("... and no more out of it", len(asked) == count, asked)
        desk.entered(GROUP, "Parade", PUBLIC)
        check("... until the next one", wait(lambda: len(asked) > count, 0.4), asked)
    finally:
        orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S = kept
        desk.close()


def a_poor_clock():
    """A measure that may be wrong by a lot is taken again soon, a few times."""
    asked, kept = [], (orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S)

    class Poor(Now):
        def measure(self, _ask, tries=8):
            asked.append(1)
            self.error_ms = errors[min(len(asked), len(errors)) - 1]
            return True

    orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S = 30, 0.03
    try:
        for errors, wanted, what in (([700.0, 400.0, 30.0], 3, "until it is good"), ([700.0], 6, "and no more than a few times, with a connection that is always so")):
            asked.clear()
            now = Poor()
            desk = OrdersDesk(Bus(), Config({"realtime.member_id": "a" * 16}), Game(now), api_factory=lambda _config: types.SimpleNamespace(clock=lambda: 5.0), keys=Keys(), clock=lambda now=now: now)
            desk.entered(GROUP, "Parade", PUBLIC)
            time.sleep(0.5)
            desk.close()
            check(f"a poor measure of the server's time is taken again soon, {what}", len(asked) == wanted, len(asked))
    finally:
        orders_desk.CLOCK_EVERY_S, orders_desk.CLOCK_AGAIN_S = kept


def in_the_dark_with_threads():
    """The app closes in the middle of a rhythm, with the desk's own thread at it."""
    now = Now()
    real = time.perf_counter
    now.now_ms = lambda: 1_798_000_000_000 + real() * 1000
    game = Game(types.SimpleNamespace(ms=0))
    game.trigger_action = lambda name, hold_ms=None: (game.pressed.append((real(), name, hold_ms)), ("OK", ""))[1]
    bus, me = Bus(), follower_id("b" * 16, GROUP)
    desk = OrdersDesk(bus, Config({"realtime.member_id": "b" * 16}), game, api_factory=lambda _config: None, keys=Keys(), clock=lambda: now)
    desk.accept(GROUP)
    desk.entered(GROUP, "Parade", PUBLIC)
    bus.publish(FRAME_CHANNEL, flying("Bea"))
    desk.hear(signed(Order("0a0a0a0a", GROUP, "Ana", int(now.now_ms()) + 100, "turns", ("ffffffff", me), step_ms=200, seconds=30), PRIVATE))
    check("a rhythm begins", wait(lambda: len(game.pressed) >= 3, 2.0), game.pressed)
    wait(lambda: game.pressed[-1][1] == OFF, 1.0)
    began = real()
    desk.close()
    took = real() - began
    count = len(game.pressed)
    time.sleep(0.5)
    check("the app closes: the lights are on, nothing more is pressed, and it did not take long", game.pressed[-1][1] == ON and len(game.pressed) == count and took < 0.5, (took, game.pressed[-3:]))
    gaps = [b[0] - a[0] for a, b in zip(game.pressed[:-1], game.pressed[1:-1])]
    check("... and each beat was in its moment", all(abs(gap - 0.2) < 0.03 for gap in gaps), gaps)


class Hand:
    """The player's hand on the keyboard."""

    def __init__(self):
        self.held = False

    def keys(self):
        return self.held, self.held

    def key(self, vk):
        return self.held and vk == DELETE

    def taps(self, seconds=0.2):
        self.held = True
        time.sleep(seconds)
        self.held = False


def live(answers_in, hand=None, private=""):
    """A desk with its own threads, in the group, and a game that takes that long to answer."""
    now = Now()
    now.now_ms = lambda: 1_798_000_000_000 + time.perf_counter() * 1000
    game = Game(types.SimpleNamespace(ms=0))
    game.began = []

    def trigger(name, hold_ms=None):
        game.began.append((time.perf_counter(), name))
        time.sleep(answers_in)
        return "OK", ""

    game.trigger_action = trigger
    config = Config({"realtime.member_id": "b" * 16, "overlay.orders_key": "delete"})
    if private:
        config["realtime.orders"] = {GROUP: {"key": private}}
    desk = OrdersDesk(Bus(), config, game, api_factory=lambda _config: None, keys=hand or Hand(), clock=lambda: now)
    desk.accept(GROUP)
    desk.entered(GROUP, "Parade", PUBLIC)
    desk._bus.publish(FRAME_CHANNEL, flying("Bea"))
    return desk, game, now


def rhythm_for(desk, now, step_ms=200, kind="blink"):
    me = follower_id("b" * 16, GROUP)
    line = (me,) if desk.state.role == "creator" else ("ffffffff", me)
    desk.hear(signed(Order("0a0a0a0a", GROUP, "Ana", int(now.now_ms()) + 100, kind, line, step_ms=step_ms, seconds=30), PRIVATE))


def the_key_with_a_slow_game():
    """The game takes longer to answer than a beat: that is when one wants to stop."""
    hand = Hand()
    desk, game, now = live(0.6, hand)
    try:
        rhythm_for(desk, now)
        wait(lambda: len(game.began) >= 2, 3)
        hand.taps()
        check("a short press of the key stops, whatever the game is doing", not desk.state.following, desk.state)
        time.sleep(1.4)
        count = len(game.began)
        time.sleep(0.5)
        check("... with one press more at most, that puts the lights on", len(game.began) == count and game.began[-1][1] == ON, game.began[-3:])
    finally:
        desk.close()
    hand = Hand()
    desk, game, now = live(0.6, hand, private=PRIVATE)
    sent = []
    desk.send = lambda event: sent.append(event) is None
    try:
        rhythm_for(desk, now)
        wait(lambda: len(game.began) >= 2, 3)
        sent.clear()
        hand.taps()
        check("the creator's stops everybody's too", any('"stop"' in event["body"] for event in sent), [event["body"][:90] for event in sent])
    finally:
        desk.close()


def closing_with_a_slow_game():
    kept = orders_desk.CLOSE_WAIT_S, orders_desk.CALL_TIMEOUT_S
    orders_desk.CLOSE_WAIT_S, orders_desk.CALL_TIMEOUT_S = 0.2, 1.0
    try:
        desk, game, now = live(0.7)
        rhythm_for(desk, now, step_ms=1000)
        wait(lambda: len(game.began) == 2, 3)  # it is putting them out
        began = time.perf_counter()
        desk.close()
        took = time.perf_counter() - began
        check("the app closes while the game puts the lights out: it waits for them to be on again", [name for _at, name in game.began] == [ON, OFF, ON] and took < 1.6, (took, game.began))
        desk, game, now = live(0.7)
        rhythm_for(desk, now, step_ms=1000)
        wait(lambda: len(game.began) == 1, 3)
        time.sleep(0.8)  # on, and the game has said so
        began = time.perf_counter()
        desk.close()
        check("with them on it waits for nothing", time.perf_counter() - began < 0.15, time.perf_counter() - began)
    finally:
        orders_desk.CLOSE_WAIT_S, orders_desk.CALL_TIMEOUT_S = kept


def threads():
    before = {thread.name for thread in threading.enumerate()}
    now = Now()
    bus, config = Bus(), Config({"realtime.member_id": "a" * 16, "overlay.orders_key": "delete"})
    desk = OrdersDesk(bus, config, Game(now), api_factory=lambda _config: None, keys=Keys(), clock=lambda: now)
    check("out of these groups it has no thread, and listens to nothing", {thread.name for thread in threading.enumerate()} == before and bus.listeners == [], bus.listeners)
    desk.entered(GROUP, "Parade", PUBLIC)
    inside = {thread.name for thread in threading.enumerate()} - before
    check("in one it has its own", any("orders" in name for name in inside), inside)
    desk.entered("", "", "")
    check("... and out of it again, none", wait(lambda: not {thread.name for thread in threading.enumerate()} - before, 2.0) and bus.listeners == [], ({thread.name for thread in threading.enumerate()} - before, bus.listeners))
    desk.entered(GROUP, "Parade", PUBLIC)
    desk.close()
    desk.close()
    check("closed twice is closed", wait(lambda: not {thread.name for thread in threading.enumerate()} - before, 2.0) and desk.state.role == "")
    desk.entered(GROUP, "Parade", PUBLIC)
    check("... for good", desk.state.role == "" and bus.listeners == [], bus.listeners)


def over_the_channel():
    """A creator and three members, each with their own bridge and threads."""
    class Real:
        """The same clock for all, that runs."""
        error_ms = 5.0

        def now_ms(self):
            return time.perf_counter() * 1000 + 1_798_000_000_000

        def measure(self, _ask, tries=8):
            return True

    class RealGame(Game):
        def trigger_action(self, name, hold_ms=None):
            self.pressed.append((time.perf_counter() * 1000, name, hold_ms))
            return "OK", ""

    server, pilots = Server(), []
    try:
        for handle in ("Ana", "Bea", "Carl", "Dina"):
            now = Real()
            pilot = Pilot(server, handle, channel="grp-g", member=Member(GROUP, "Parade", "grp-g", orders_key=PUBLIC), ship=None)
            pilot.game = RealGame(now)
            pilot.config.update({"realtime.member_id": member(handle), "overlay.orders_key": "delete"})
            if handle == "Ana":
                pilot.config["realtime.orders"] = {GROUP: {"key": PRIVATE}}
            pilot.desk = OrdersDesk(pilot.bus, pilot.config, pilot.game, api_factory=lambda _config: None, keys=Keys(), clock=lambda now=now: now)
            pilot.bridge.attach(pilot.desk)
            pilot.desk.accept(GROUP)
            pilot.bridge._frame = flying(handle)
            pilot.join()
            pilot.desk.entered(GROUP, "Parade", PUBLIC)
            pilots.append(pilot)
        stop = threading.Event()

        def games():
            while not stop.is_set():
                for pilot in pilots:
                    pilot.bus.publish(FRAME_CHANNEL, flying(pilot.handle))
                    pilot.bridge._frame = flying(pilot.handle)
                time.sleep(0.05)

        threading.Thread(target=games, daemon=True).start()
        ana = pilots[0]
        check("over the channel everybody has a number in a few seconds", wait(lambda: sorted(str(pilot.desk.state.place) for pilot in pilots) == ["0", "1", "2", "3"], 8.0), [pilot.desk.state for pilot in pilots])
        began = time.perf_counter() * 1000
        check("an order goes", ana.desk.press(SALUTE) == "", ana.desk.press)
        wait(lambda: all(pilot.game.pressed for pilot in pilots), 4.0)
        when = [pilot.game.pressed[0][0] - began for pilot in pilots if pilot.game.pressed]
        check("... and four games do it within a blink of each other", len(when) == 4 and max(when) - min(when) < 40 and 1450 < min(when) < 1620, when)
        check("... once", not wait(lambda: any(len(pilot.game.pressed) > 1 for pilot in pilots), 0.5), [pilot.game.pressed for pilot in pilots])
        check("the answers come back with everybody's state", wait(lambda: sorted(ana.desk.state.answers) == [("Bea", "OK"), ("Carl", "OK"), ("Dina", "OK")], 6.0), ana.desk.state.answers)
        check("... and in no message of their own", {data.get("type") for _name, _who, data in server.sent} <= {"player_state", "ping", "order"}, {data.get("type") for _name, _who, data in server.sent})
        stop.set()
    finally:
        for pilot in pilots:
            pilot.leave()
            pilot.desk.close()


section("who is who", roles)
section("the key", the_key)
section("pressing", pressing)
section("not theirs", not_theirs)
section("no clock", no_clock)
section("lights", lights)
section("cut short", cut_short)
section("a late STOP", a_late_stop)
section("nobody in the dark", nobody_in_the_dark)
section("numbers", numbers)
section("answers", answers)
section("how long", how_long)
section("it does not come back", it_does_not_come_back)
section("too many", too_many)
section("a slow game", a_slow_game)
section("discreet", discreet)
section("its clock", its_clock)
section("a poor clock", a_poor_clock)
section("the key, with a slow game", the_key_with_a_slow_game)
section("closing, with a slow game", closing_with_a_slow_game)
section("in the dark, with threads", in_the_dark_with_threads)
section("threads", threads)
section("over the channel", over_the_channel)
finish()
