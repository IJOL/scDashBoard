r"""Tests for the group's chat between apps: what is sent, what is accepted, and what
the player is told when a message does not leave.

Run from the project root:  .venv\Scripts\python.exe tests\test_chat.py

A made-up server joins several bridges in memory: what one sends on a channel reaches
everybody on it, the sender included, as Supabase does with `broadcast: self`. No
network, no window, and settings of its own.
"""

import asyncio
import contextlib
import tempfile
import threading
import time
import types
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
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


from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.realtime import bridge as bridge_module  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402

try:
    from helpers.core.channels import CHAT_CHANNEL  # noqa: E402
    from helpers.realtime.chat import CHAT_TYPE, TEXT_MAX, Throttle, clean  # noqa: E402
    from helpers.realtime.groups import JoinedGroup  # noqa: E402
except ImportError as exc:
    check("the chat's own module and channel are there", False, f"{type(exc).__name__}: {exc}")
    finish()

OFFLINE = "not connected to the group"


# 1. the words -----------------------------------------------------------------------

def words():
    check("a message is one line, with one space between words", clean("  two\non \t me ") == "two on me", clean("  two\non \t me "))
    check("at most 200 characters", TEXT_MAX == 200 and len(clean("x" * 5000)) == 200)
    check("what turns the text around, rings or hides goes out", clean("a\u202eb\x07c\u200bd\u2066e") == "abcde", ascii(clean("a\u202eb\x07c\u200bd\u2066e")))
    check("accents and the Spanish letters stay", clean("\u00bfma\u00f1ana all\u00ed?") == "\u00bfma\u00f1ana all\u00ed?")
    check("what is not text is nothing", [clean(value) for value in (None, 5, ["x"], {"a": 1}, b"x", True)] == [""] * 6)
    check("a line of blanks is nothing", clean(" \n\t ") == "")
    check("a pile of accents on one letter is two at most: more of them climb out of the line", clean("Z" + "\u0301" * 196 + "algo") == "Z\u0301\u0301algo"
          and clean("a\u0301\u0301\u200b\u0301\u0301b") == "a\u0301\u0301b", ascii(clean("a\u0301\u0301\u200b\u0301\u0301b")))
    check("... and an accent written apart from its letter stays", clean("man\u0303ana") == "man\u0303ana")


def throttle():
    gate = Throttle(rate=1.0, burst=3)
    check("three at once pass and the fourth does not", [gate.allows("ana", 10.0) for _ in range(4)] == [True, True, True, False])
    check("another pilot has their own", gate.allows("bea", 10.0))
    check("a second later there is room for one more", [gate.allows("ana", 11.0) for _ in range(2)] == [True, False])
    check("after a quiet minute there are three again, not sixty", [gate.allows("ana", 71.0) for _ in range(4)] == [True, True, True, False])
    crowd = Throttle(rate=1.0, burst=3)
    for number in range(300):
        crowd.allows(f"invented-{number}", 20.0 + number / 1000)
    check("it remembers 256 names at most", len(crowd) == 256, len(crowd))
    check("a clock that goes back does not break it", isinstance(crowd.allows("invented-299", 5.0), bool))


# 2. a made-up server ------------------------------------------------------------------

class Server:
    def __init__(self):
        self.channels = {}
        self.sent = []       # (channel name, sender, event_data)
        self.deaf = False    # what is sent goes nowhere, as on a dead connection
        self.broken = False  # sending fails, and the session ends

    def deliver(self, name, event, data):
        self.sent.append((name, data["username"], data["event_data"]))
        if self.deaf:
            return
        for channel in list(self.channels.get(name, [])):
            channel._handle_message(types.SimpleNamespace(event=event, payload={"type": "broadcast", "event": event, "payload": data}))

    def chats(self):
        return [(name, sender, data) for name, sender, data in self.sent if data.get("type") == CHAT_TYPE]


class Channel:
    def __init__(self, server, name):
        self.server, self.name, self.callback = server, name, None
        self.presence = types.SimpleNamespace(state={})

    def on_presence_sync(self, _callback):
        pass

    on_presence_join = on_presence_leave = on_presence_sync

    def on_broadcast(self, event, callback):
        self.callback = callback

    async def subscribe(self, done):
        self.server.channels.setdefault(self.name, []).append(self)
        done("SUBSCRIBED")

    async def track(self, _payload):
        pass

    async def unsubscribe(self):
        with contextlib.suppress(ValueError):
            self.server.channels.get(self.name, []).remove(self)

    async def send_broadcast(self, event, data):
        if self.server.broken:
            raise ConnectionError("the connection is gone")
        self.server.deliver(self.name, event, data)

    def _handle_message(self, message):
        self.callback(message.payload)


class Config(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value, save=True):
        self[key] = value


class Bus:
    def __init__(self):
        self.said, self.states = [], []

    def publish(self, channel, content):
        if channel == CHAT_CHANNEL:
            self.said.append(content)
        elif channel == bridge_module.REALTIME_STATUS_CHANNEL:
            self.states.append(content)

    def subscribe(self, _channel, _callback):
        return "id"

    def unsubscribe(self, _subscription):
        pass


def frame(handle, **extra):
    return {"game": {"state": "GAME_STATE_IN_GAME"},
            "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": handle}}, **extra}


class Member:
    """A membership that is in that group already ("": Everyone)."""

    off = False

    def __init__(self, group_id, name, channel):
        self.group = JoinedGroup(group_id or None, name, channel)
        self.ready, self.changed = threading.Event(), threading.Event()
        self.ready.set()

    def joined(self):
        return self.group

    def stop(self, leave=False):
        pass


class Pilot:
    """One app's bridge on the made-up server, its session in a thread of its own."""

    def __init__(self, server, handle, channel="scdashboard", **extra):
        self.server, self.bus = server, Bus()
        self.bridge = RealtimeBridge(self.bus, Config({
            "realtime.supabase_key": "x", "realtime.supabase_url": "https://abc.supabase.co", "realtime.channel": channel,
            "realtime.broadcast_interval_s": 0.2}), channel_override=channel)
        self.bridge._frame = frame(handle, **extra)
        self.thread, self.ended = None, None  # `ended`: what the session answered

    def join(self):
        async def connect(_url, _key):
            async def nothing():
                pass
            client = types.SimpleNamespace()
            client.realtime = types.SimpleNamespace(
                connect=nothing, close=nothing, _listen_task=asyncio.get_running_loop().create_future(),
                channel=lambda name, _config: Channel(self.server, name))
            return client

        def session():
            with contextlib.suppress(ConnectionError):
                self.ended = asyncio.run(self.bridge._session(connect=connect))

        self.thread = threading.Thread(target=session, daemon=True)
        self.thread.start()
        wait(lambda: any(state.get("state") == "connected" for state in self.bus.states))
        return self

    def leave(self):
        self.bridge.stop()
        if self.thread is not None:
            self.thread.join(3)


def wait(ready, seconds=3.0):
    """True as soon as `ready` is; False when it never was."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.02)
    return ready()


@contextlib.contextmanager
def table(*handles, **how):
    """A server and its pilots, already connected."""
    server = Server()
    pilots = [Pilot(server, handle, **how).join() for handle in handles]
    try:
        yield (server, *pilots)
    finally:
        for pilot in pilots:
            pilot.leave()


def lines(pilot):
    return [(said["handle"], said["text"], said["own"], said["lost"]) for said in pilot.bus.said]


bridge_module.refresh_shared = lambda _config: "defaults"  # no network
EVERY, ECHO = bridge_module.CHAT_EVERY_S, bridge_module.ECHO_WAIT_S
bridge_module.CHAT_EVERY_S, bridge_module.ECHO_WAIT_S = 0.3, 0.8
FIRST, bridge_module.FIRST_FRAME_WAIT_S = bridge_module.FIRST_FRAME_WAIT_S, 0.3


# 3. from one app to the others -----------------------------------------------------------

def talking():
    check("one message a second, and six seconds to know that it left", (EVERY, ECHO) == (1.0, 6.0), (EVERY, ECHO))
    with table("Ana", "Bea") as (server, ana, bea):
        check("the group takes what I say", ana.bridge.say("two on me") == "")
        check("mine shows at once, as mine", lines(ana) == [("Ana", "two on me", True, False)], lines(ana))
        check("the other pilot reads it", wait(lambda: lines(bea) == [("Ana", "two on me", False, False)]), lines(bea))
        name, sender, data = server.chats()[0]
        check("it goes in the envelope of everything else, with an id",
              (name, sender, data["text"]) == ("scdashboard", "Ana", "two on me") and len(data["id"]) == 8, server.chats())
        time.sleep(bridge_module.ECHO_WAIT_S + 0.4)
        check("it came back from the server: nothing more is said of it", len(ana.bus.said) == 1, lines(ana))

        ana.bridge.say("  one\nline ")
        ana.bridge.say("then another")
        began = time.monotonic()
        check("both arrive, in order", wait(lambda: [line[1] for line in lines(bea)][1:] == ["one line", "then another"]), lines(bea))
        check("... a while apart, not in a burst", time.monotonic() - began >= bridge_module.CHAT_EVERY_S * 0.8, time.monotonic() - began)
        check("nothing written, nothing sent", ana.bridge.say("  \n ") == "" and not wait(lambda: len(server.chats()) > 3, 0.5)
              and len(ana.bus.said) == 3, server.chats())


def one_name():
    """Two friends that the game has not named yet are both Unknown; and there is the
    same player on two PCs."""
    with table("Unknown", "Unknown", "Vexa") as (server, one, other, third):
        one.bridge.say("anybody up?")
        other.bridge.say("I am")
        check("two pilots with one name read each other", wait(lambda: ("Unknown", "I am", False, False) in lines(one) and ("Unknown", "anybody up?", False, False) in lines(other)),
              (lines(one), lines(other)))
        time.sleep(bridge_module.ECHO_WAIT_S + 0.3)
        check("... each has its own once, and none is lost", sorted(lines(one)) == [("Unknown", "I am", False, False), ("Unknown", "anybody up?", True, False)]
              and sorted(lines(other)) == [("Unknown", "I am", True, False), ("Unknown", "anybody up?", False, False)] and len(third.bus.said) == 2, (lines(one), lines(other)))


def named_later():
    """The app starts with Windows, and the game an hour later."""
    check("it waits three seconds for the game to say a name, not a minute", FIRST == 3.0, FIRST)
    server = Server()
    ana = Pilot(server, "Ana")
    ana.bridge._frame = None
    names = lambda: [state["handle"] for state in ana.bus.states if state.get("state") == "connected"]  # noqa: E731
    try:
        ana.join()
        check("with the game closed one is in the group all the same", names() == ["Unknown"] and ana.bridge.say("hello") == "", ana.bus.states)
        for other in ({"game": {"state": "GAME_STATE_FRONT_END"}}, frame(""), frame("Somebody", **{REPLAY_KEY: True})):
            ana.bridge._frame = other
            time.sleep(0.25)
        check("... at the main menu, and with a capture playing, too", ana.ended is None and names() == ["Unknown"], (ana.ended, names()))
        ana.bridge._frame = frame("Ana")
        check("when the game says the name one joins again, with it", wait(lambda: ana.ended == (True, True)), ana.ended)
        last = server.chats()[0][2]
        ana.bus.states.clear()
        ana.ended = None
        ana.join()
        time.sleep(0.4)
        check("... and stays", names() == ["Ana"] and ana.ended is None, (names(), ana.ended))
        before = len(ana.bus.said)
        server.deliver("scdashboard", "scdashboard-event", {"username": "Unknown", "event_data": last})
        check("... and what one said under the other name is still one's own", len(ana.bus.said) == before, lines(ana)[before:])
    finally:
        ana.leave()


def for_one_group():
    """The window says for which group the words are: one is deleted, and the app goes
    to Everyone by itself, between the words and the Enter."""
    for mine, name, other in (("g1", "Night Ops", ""), ("", "Everyone", "g1")):
        server = Server()
        ana = Pilot(server, "Ana")
        ana.bridge._membership = Member(mine, name, "grp-1" if mine else None)
        ana.join()
        try:
            check(f"what is written for another group is not taken ({name})", ana.bridge.say("the code is 4512", other) == "the group has changed"
                  and not wait(lambda: server.chats() != [], 0.4) and ana.bus.said == [], (server.chats(), ana.bus.said))
            check(f"... and what is for this one is ({name})", ana.bridge.say("for us", mine) == "" and wait(lambda: [chat[0] for chat in server.chats()]
                  == ["grp-1" if mine else "scdashboard"]), server.chats())
            ana.bridge._membership.off = True
            check(f"on a project without groups there is only one ({name})", ana.bridge.say("hi", other) == "")
        finally:
            ana.leave()
    with table("Ana") as (server, ana):  # a test channel has no groups
        check("nor on a test channel", ana.bridge.say("hi", "g1") == "" and ana.bridge.say("hi", "") == "")


def offline():
    server = Server()
    ana = Pilot(server, "Ana")
    check("before connecting it says so and sends nothing", ana.bridge.say("hello") == OFFLINE and ana.bus.said == [], ana.bus.said)
    ana.join()
    ana.leave()
    check("and after stopping too", ana.bridge.say("hello") == OFFLINE and ana.bus.said == [] and server.chats() == [], ana.bus.said)


def lost():
    with table("Ana", "Bea") as (server, ana, bea):
        server.deaf = True
        check("on a dead connection it is taken", ana.bridge.say("help") == "")
        check("... and when it does not come back I am told, once",
              wait(lambda: lines(ana)[1:] == [("Ana", "help", True, True)]) and not wait(lambda: len(ana.bus.said) > 2, 0.5), lines(ana))
        late = server.chats()[0]
        server.deaf = False
        server.deliver("scdashboard", "scdashboard-event", {"username": "Ana", "event_data": late[2]})
        check("an echo that comes late takes it back: it had left after all", wait(lambda: lines(ana)[2:] == [("Ana", "help", True, False)]), lines(ana))
        server.deliver("scdashboard", "scdashboard-event", {"username": "Ana", "event_data": late[2]})
        check("... once", not wait(lambda: len(ana.bus.said) > 3, 0.4), lines(ana))


def another_group():
    """The group is deleted between the click and the send."""
    with table("Ana") as (server, ana):
        stranger = Pilot(server, "Zoe", channel="grp-other").join()
        try:
            ana.bridge.say("first")
            ana.bridge.say("only for my group")
            ana.bridge._channel_name = "grp-other"  # what a session does when it moves
            check("a message for one group never goes to another",
                  wait(lambda: ("Ana", "only for my group", True, True) in lines(ana)) and "only for my group" not in str(server.chats()), server.chats())
        finally:
            stranger.leave()


def received():
    with table("Ana") as (server, ana):
        def from_peer(data, handle="Eve"):
            server.deliver("scdashboard", "scdashboard-event", {"username": handle, "event_data": data})

        for odd in ({"type": CHAT_TYPE}, {"type": CHAT_TYPE, "text": None}, {"type": CHAT_TYPE, "text": ["a"]}, {"type": CHAT_TYPE, "text": " \n"},
                    {"type": CHAT_TYPE, "id": {"a": 1}, "text": 7}):
            from_peer(odd)
        check("what says nothing is not shown and stops nothing", ana.bus.said == [], lines(ana))
        from_peer({"type": CHAT_TYPE, "id": ["x"], "text": "a\u202eb\nc" + "x" * 5000}, handle="Ev\ne" + "e" * 500)
        said = ana.bus.said[-1] if ana.bus.said else {}
        check("a wild one is cleaned, and so is its name", len(said.get("text", "")) == 200 and said["text"].startswith("ab cx")
              and "\n" not in said["handle"] and len(said["handle"]) <= 120, said)
        ana.bus.said.clear()
        for number in range(6):
            from_peer({"type": CHAT_TYPE, "id": f"{number:08x}", "text": f"spam {number}"}, handle="Mallory")
        check("from the fourth at once the same pilot is not heard", [said["text"] for said in ana.bus.said] == ["spam 0", "spam 1", "spam 2"], lines(ana))
        ana.bus.said.clear()
        for number in range(40):
            from_peer({"type": CHAT_TYPE, "id": f"{number:08x}", "text": "flood"}, handle=f"Invented_{number}")
        check("nor a crowd of invented ones", 1 <= len(ana.bus.said) <= 10, len(ana.bus.said))
        check("and the bridge goes on", ana.bridge.say("still here") == "" and wait(lambda: any("still here" in str(chat) for chat in server.chats())))


def flooded():
    with table("Ana") as (server, ana):
        def says(handle, text):
            server.deliver("scdashboard", "scdashboard-event", {"username": handle, "event_data": {"type": CHAT_TYPE, "id": "00000000", "text": text}})

        for number in range(60):
            says("Mallory", f"spam {number}")
        says("Bea", "help")
        check("a pilot that floods is not heard, and does not silence the others", [line[:2] for line in lines(ana)]
              == [("Mallory", "spam 0"), ("Mallory", "spam 1"), ("Mallory", "spam 2"), ("Bea", "help")], lines(ana))
        for number in range(12):
            says("Mallory" + "\u200b" * (number + 1), f"hidden {number}")
        check("... nor with letters that nobody sees after the name", not any("hidden" in line[1] for line in lines(ana)), lines(ana))
        began = time.perf_counter()
        for number in range(20):
            says(f"Zoe_{number}" + "z" * 250_000, "w" * 250_000)
        check("twenty messages of a quarter of a megabyte, and names as long, cost a blink", time.perf_counter() - began < 0.2, time.perf_counter() - began)


def cut_off():
    """The connection dies, or the group is switched off, with words on their way: the
    player is told at once, not when it comes back."""
    patient, bridge_module.ECHO_WAIT_S = bridge_module.ECHO_WAIT_S, 30.0
    try:
        with table("Ana") as (server, ana):
            server.deaf = True
            ana.bridge.say("help")
            ana.bridge.say("and quickly")
            wait(lambda: server.chats() != [])
            server.broken = True
            told = [("Ana", "help", True, True), ("Ana", "and quickly", True, True)]
            check("the connection dies with one on its way and one waiting: both are told as lost, once", wait(lambda: lines(ana)[2:] == told, 2.0)
                  and not wait(lambda: len(ana.bus.said) > 4, 0.3), lines(ana))
        with table("Ana") as (server, ana):
            server.deaf = True
            ana.bridge.say("bye")
            ana.bridge.stop()
            check("so is what had not come back when the group is switched off", lines(ana)[1:] == [("Ana", "bye", True, True)], lines(ana))
        with table("Ana", "Bea") as (server, ana, bea):
            ana.bridge.say("bye")
            wait(lambda: bea.bus.said != [])
            ana.bridge.stop()
            check("... and what had come back is not", len(ana.bus.said) == 1, lines(ana))
    finally:
        bridge_module.ECHO_WAIT_S = patient


def quitting():
    """Two quick lines, and the app is closed: they waited for their second each, and
    went with it. Nobody is there any more to be told that they were lost."""
    with table("Ana", "Bea") as (server, ana, bea):
        for text in ("good game", "same time tomorrow", "bye"):
            ana.bridge.say(text)
        began = time.monotonic()
        ana.bridge.stop(leave_group=True)
        took = time.monotonic() - began
        check("the app quits: what waited for its turn goes first", wait(lambda: [line[1] for line in lines(bea)] == ["good game", "same time tomorrow", "bye"], 2.0), lines(bea))
        check("... at once, and none is told lost", took < 1.5 and not any(line[3] for line in lines(ana)), (took, lines(ana)))
    with table("Ana", "Bea") as (server, ana, bea):
        for number in range(3):
            ana.bridge.say(f"message {number}")
        ana.bridge.stop()  # the switch, JOIN, LEAVE: the player is there, and is told
        check("switching the group off sends none of them, and says so", wait(lambda: sum(line[3] for line in lines(ana)) >= 2) and len(lines(bea)) <= 1, (lines(ana), lines(bea)))
    server = Server()
    ana = Pilot(server, "Ana")
    ana.bridge._membership = Member("", "Everyone", None)
    ana.bridge._membership.stop = lambda leave=False: time.sleep(0.6)  # the LEAVE takes its time
    ana.join()
    for number in range(8):
        ana.bridge.say(f"line {number}")
    ana.bridge.stop(leave_group=True)
    sent, told = len(server.chats()), sum(line[3] for line in lines(ana))
    check("three at most go when the app quits, for the others hear no more at once, however long it takes to leave the group", 3 <= sent <= 4 and sent + told == 8, (sent, told))
    with table("Ana") as (server, ana):
        server.broken = True
        ana.bridge.say("nobody there")
        ana.bridge.say("nor now")
        began = time.monotonic()
        ana.bridge.stop(leave_group=True)
        check("with the connection dead, quitting does not wait for them", time.monotonic() - began < 1.5, time.monotonic() - began)


def replaying():
    with table("Ana", "Bea") as (server, ana, bea):
        for pilot in (ana, bea):
            pilot.bridge._frame = frame("Somebody", **{REPLAY_KEY: True})
        time.sleep(0.3)  # what was on its way
        server.sent.clear()
        check("with a capture playing one can talk, by one's own name", ana.bridge.say("watching a replay") == "" and wait(lambda: lines(bea) == [("Ana", "watching a replay", False, False)]), lines(bea))
        check("... though one's state is not sent", not any(data.get("type") == "player_state" for _n, _s, data in server.sent))


# 4. the app's door to it ----------------------------------------------------------------------------

def services():
    from helpers.core.app_services import AppServices
    said = []
    fake = types.SimpleNamespace(start=lambda: None, stop=lambda leave_group=False: None,
                                 say=lambda text, group: said.append((text, group)) or ("" if text == "hello" else OFFLINE))
    app = AppServices(Bus(), Config(), types.SimpleNamespace(is_running=False), None, factories={"realtime": lambda bus, config: fake})
    check("with the group switched off, the app says so and sends nothing", app.say("hello") == "the group is switched off" and said == [], (app.say("hello"), said))
    app.start("realtime")
    check("with it on, the answer is the group's", (app.say("hello", "g1"), app.say("again")) == ("", OFFLINE) and said == [("hello", "g1"), ("again", None)], said)
    app.stop("realtime")
    check("and off again", app.say("hello") == "the group is switched off" and len(said) == 2, said)


section("the words", words)
section("the limit", throttle)
section("talking", talking)
section("one name", one_name)
section("named later", named_later)
section("for one group", for_one_group)
section("offline", offline)
section("lost", lost)
section("another group", another_group)
section("received", received)
section("flooded", flooded)
section("cut off", cut_off)
section("quitting", quitting)
section("replaying", replaying)
section("services", services)
finish()
