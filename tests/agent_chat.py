r"""Edge cases of the group's chat that tests/test_chat.py leaves out: a
flood, 100000 characters, line breaks, bidi and turning characters, a
message whose channel changed mid-flight, the throttle's boundaries, and
what say() takes from several threads at once.

Run from the project root:  .venv\Scripts\python.exe tests\agent_chat.py

No window, no wx.App, no network: the bridge is driven on a made-up server
like tests/test_chat.py's, and the app's door with a fake part. What is
said here is invented; none of it may ever reach a log.
"""

import asyncio
import contextlib
import tempfile
import threading
import time
import types
import unicodedata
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

_OWN = tempfile.TemporaryDirectory(prefix="scdash-agent-chat-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the settings of whoever runs this

from helpers.realtime import bridge as bridge_module  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402

from helpers.core.channels import CHAT_CHANNEL  # noqa: E402
from helpers.realtime.chat import CHAT_TYPE, TEXT_MAX, Throttle, clean  # noqa: E402

OFFLINE = "not connected to the group"

check("the plan's names are the plan's",
      CHAT_CHANNEL == "realtime.chat" and CHAT_TYPE == "chat" and TEXT_MAX == 200,
      (CHAT_CHANNEL, CHAT_TYPE, TEXT_MAX))
check("the design's rates are the defaults",
      (bridge_module.CHAT_EVERY_S, bridge_module.ECHO_WAIT_S) == (1.0, 6.0),
      (bridge_module.CHAT_EVERY_S, bridge_module.ECHO_WAIT_S))

bridge_module.refresh_shared = lambda _config: "defaults"  # no network
bridge_module.CHAT_EVERY_S, bridge_module.ECHO_WAIT_S = 0.05, 0.5  # this file only


# 1. the words ------------------------------------------------------------------------

def words():
    non_text = (None, 5, 5.5, True, False, b"x", bytearray(b"x"), ["x"], {"a": 1}, {1, 2},
                object(), float("nan"), float("inf"), complex(1, 2))
    check("what is not text is nothing", [clean(value) for value in non_text] == [""] * len(non_text),
          [type(v).__name__ for v, c in zip(non_text, [clean(v) for v in non_text]) if c != ""])

    class MyText(str):
        pass

    check("a subclass of text is text", clean(MyText("  hi \n there ")) == "hi there")
    check("the result is always a string", isinstance(clean(5), str) and isinstance(clean("x"), str))

    check("exactly 200 stay and one over is cut",
          clean("x" * 200) == "x" * 200 and clean("x" * 201) == "x" * 200)
    check("a hundred thousand characters come back as 200",
          len(clean("z" * 100000)) == 200 and set(clean("z" * 100000)) == {"z"})

    blanks = ("", " ", "\n", "\t\r\n", "\x0b\x0c", "\xa0", "\u2028", "\u3000", "\x1c\x1d\x1e\x1f", "\u2000\u200b")
    check("a line of blanks is nothing", all(clean(value) == "" for value in blanks),
          [ascii(v) for v in blanks if clean(v) != ""])

    check("line breaks and tabs become one space",
          clean("a\r\nb\tc") == "a b c" and clean("a\x0bb") == "a b" and clean("a\x0cb") == "a b")
    check("the odd white space is white space too",
          clean("a\x1cb") == "a b" and clean("a\x85b") == "a b" and clean("a\xa0b") == "a b")
    check("control characters go out",
          clean("a\x00b\x07c\x1bd\x7fe") == "abcde" and clean("a\x80b") == "ab")
    check("the turns and the rings go out",
          clean("a\u202db\u202ac\u202bd\u202ce") == "abcde"
          and clean("a\u2066b\u2068c\u2069d\u2067e") == "abcde"
          and clean("a\u200bb\u200cc\u200dd\u2060e\ufefff\u00adg") == "abcdefg",
          [ascii(clean(s)) for s in ("a\u202db\u202ac\u202bd\u202ce", "a\u2066b\u2068c\u2069d\u2067e",
                                     "a\u200bb\u200cc\u200dd\u2060e\ufefff\u00adg")])
    check("private use, surrogates and unassigned go out",
          clean("a\ue000b\uf8ffc\ud800d\u0378e\ufffff") == "abcdef" and clean("\U0010fffd") == "")
    check("accents, marks and emoji stay",
          clean("¿mañana allí?") == "¿mañana allí?" and clean("e\u0301") == "e\u0301"
          and clean("\U0001f600\u2764") == "\U0001f600\u2764" and clean("ß€中文") == "ß€中文")
    check("a forbidden character between two spaces leaves one space",
          clean("a \u200b b") == "a b" and clean("a\u200b  b") == "a b")
    check("two spaces become one", clean("a  b") == "a b")
    check("cut after collapsing: 198 x, a space, then y",
          clean("x" * 198 + "\n" + "y" * 50) == "x" * 198 + " y")

    nasty = "  a\u202eb\r\nc\u2066\td\x00e\u200bf\u00adg\ud800h\u0378i " + "x" * 300
    once = clean(nasty)
    check("cleaning a nasty line twice changes nothing", clean(once) == once)
    check("the result carries no forbidden category",
          all(unicodedata.category(ch) not in {"Cc", "Cf", "Co", "Cs", "Cn"} for ch in once),
          [hex(ord(ch)) for ch in once if unicodedata.category(ch) in {"Cc", "Cf", "Co", "Cs", "Cn"}])
    check("the nasty line keeps its words, joined where the turns stood, and its length",
          once.startswith("ab c defghi ") and len(once) == 200, ascii(once[:20]))


# 2. the limit --------------------------------------------------------------------------

def limit():
    gate = Throttle(1.0, 3)
    check("three at once pass and the fourth does not",
          [gate.allows("ana", 10.0) for _ in range(4)] == [True, True, True, False])
    check("just short of a second: nothing", gate.allows("ana", 10.999) is False)
    check("a second whole: one more", gate.allows("ana", 11.0) is True)
    check("... and the next one does not", gate.allows("ana", 11.0) is False)
    check("after a quiet minute there are three again, not sixty",
          [gate.allows("ana", 71.0) for _ in range(4)] == [True, True, True, False])

    slow = Throttle(0.5, 2)
    check("half a rate: two at once, one every two seconds",
          [slow.allows("k", 0.0) for _ in range(3)] == [True, True, False]
          and slow.allows("k", 1.0) is False and slow.allows("k", 2.0) is True)

    fast = Throttle(2.0, 1)
    check("double rate: one at once, one every half second",
          [fast.allows("k", 0.0) for _ in range(2)] == [True, False]
          and fast.allows("k", 0.4) is False and fast.allows("k", 0.5) is True)

    frozen = Throttle(0.0, 2)
    check("a rate of zero fills nothing after the burst",
          [frozen.allows("k", 0.0) for _ in range(2)] == [True, True] and frozen.allows("k", 1000.0) is False)
    check("a burst of zero lets nothing through",
          Throttle(1.0, 0).allows("k", 0.0) is False and Throttle(1.0, 0).allows("k", 100.0) is False)

    odd = Throttle(1.0, 1)
    check("a bucket for any hashable key, one at a time",
          [odd.allows(key, 0.0) for key in (42, ("a", 1), None, 3.5)] == [True, True, True, True]
          and odd.allows(42, 0.0) is False)

    crowd = Throttle(1.0, 3)
    for number in range(300):
        crowd.allows(f"invented-{number}", 20.0 + number / 1000)
    size = len(crowd)
    fresh = crowd.allows("invented-0", 30.0)
    check("256 keys at most, the oldest out and fresh when it returns",
          size == 256 and fresh is True and len(crowd) == 256, (size, fresh, len(crowd)))

    lru = Throttle(1.0, 1)
    lru.allows("a", 0.0)
    lru.allows("b", 0.0)
    lru.allows("a", 0.5)  # touched: a is the newest, b the oldest
    for number in range(255):
        lru.allows(f"n{number}", 0.6)
    size = len(lru)
    a_kept = lru.allows("a", 0.6) is False  # a's exhausted bucket is still there
    b_fresh = lru.allows("b", 0.6) is True   # b left: its bucket is new again
    check("the least recently used leaves, the touched one stays",
          size == 256 and a_kept and b_fresh and len(lru) == 256, (size, a_kept, b_fresh, len(lru)))

    many = Throttle(1.0, 3)
    errors = []

    def teller(worker):
        try:
            for number in range(200):
                result = many.allows(f"t{worker}-{number}", 0.0)
                if not isinstance(result, bool):
                    errors.append(result)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=teller, args=(w,)) for w in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    check("eight threads inventing keys at once: 256 at most, no raise",
          not errors and len(many) == 256, (errors[:2], len(many)))


# 3. a made-up server ------------------------------------------------------------------

class Server:
    def __init__(self):
        self.channels = {}
        self.sent = []       # (channel name, sender, event_data)
        self.deaf = False    # what is sent goes nowhere, as on a dead connection
        self.boom = False    # sends raise after being recorded, as a connection that died mid-send

    def deliver(self, name, event, data):
        self.sent.append((name, data["username"], data["event_data"]))
        if self.deaf:
            return
        for channel in list(self.channels.get(name, [])):
            channel._handle_message(types.SimpleNamespace(event=event, payload={"type": "broadcast", "event": event, "payload": data}))

    def chats(self):
        return [(name, sender, data) for name, sender, data in self.sent
                if isinstance(data, dict) and data.get("type") == CHAT_TYPE]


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
        self.server.sent.append((self.name, data["username"], data["event_data"]))
        if self.server.boom:
            raise OSError("the connection reset")
        if self.server.deaf:
            return
        for channel in list(self.server.channels.get(self.name, [])):
            channel._handle_message(types.SimpleNamespace(event=event, payload={"type": "broadcast", "event": event, "payload": data}))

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


class Pilot:
    """One app's bridge on the made-up server, its session in a thread of its own."""

    def __init__(self, server, handle, channel="scdashboard", **extra):
        self.server, self.bus = server, Bus()
        self.bridge = RealtimeBridge(self.bus, Config({
            "realtime.supabase_key": "x", "realtime.supabase_url": "https://abc.supabase.co",
            "realtime.channel": channel, "realtime.broadcast_interval_s": 0.2}), channel_override=channel)
        self.bridge._frame = frame(handle, **extra)
        self.thread = None

    def join(self):
        async def connect(_url, _key):
            async def nothing():
                pass
            client = types.SimpleNamespace()
            client.realtime = types.SimpleNamespace(
                connect=nothing, close=nothing, _listen_task=asyncio.get_running_loop().create_future(),
                channel=lambda name, _config: Channel(self.server, name))
            return client

        self.thread = threading.Thread(target=lambda: asyncio.run(self.bridge._session(connect=connect)), daemon=True)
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


# 4. what is said ----------------------------------------------------------------------

def say_edges():
    with table("Ana") as (server, ana):
        values = (None, 5, 5.5, True, False, b"x", bytearray(b"x"), ["x"], {"a": 1}, {1, 2},
                  object(), "", "  \n\t ", "\u200b\u202e")
        taken = [ana.bridge.say(value) for value in values]
        check("anything that says nothing is taken and sends nothing",
              taken == [""] * len(values) and ana.bus.said == [] and server.chats() == [],
              (taken, ana.bus.said, server.chats()))

        check("100000 characters are taken", ana.bridge.say("w" * 100000) == "")
        check("... shown at once as 200",
              len(ana.bus.said[-1]["text"]) == 200 and ana.bus.said[-1]["own"] is True, ana.bus.said[-1])
        check("... sent as 200",
              wait(lambda: len(server.chats()) == 1 and len(server.chats()[0][2]["text"]) == 200, 2.0),
              server.chats())

        ana.bridge.say("q" * 200)
        ana.bridge.say("r" * 201)
        ana.bridge.say("a\u202eb\r\nc\u2066\td")
        check("the limit goes whole, one over is cut, and the turns go out — in order",
              wait(lambda: [chat[2]["text"] for chat in server.chats()[:4]]
                   == ["w" * 200, "q" * 200, "r" * 200, "ab c d"], 3.0),
              [chat[2]["text"] for chat in server.chats()])

        ids = [chat[2]["id"] for chat in server.chats()]
        check("every id is eight hex digits",
              all(len(i) == 8 and all(c in "0123456789abcdef" for c in i) for i in ids), ids)
        check("... and each message has its own", len(set(ids)) == len(ids) == 4, ids)


def many_tellers():
    with table("Ana") as (server, ana):
        results, errors = [], []

        def teller(number):
            try:
                for message in range(5):
                    results.append(ana.bridge.say(f"teller {number} says {message}"))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=teller, args=(n,)) for n in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        check("six tellers at once are all taken", not errors and results == [""] * 30, (errors[:2], results[:3]))
        check("... every own line shows at once, as own",
              len(ana.bus.said) == 30 and all(s["own"] and not s["lost"] for s in ana.bus.said), len(ana.bus.said))
        check("... each said once, none lost on the way",
              wait(lambda: len(server.chats()) == 30, 6.0)
              and sorted(chat[2]["text"] for chat in server.chats())
              == sorted(f"teller {n} says {m}" for n in range(6) for m in range(5))
              and len({chat[2]["id"] for chat in server.chats()}) == 30,
              len(server.chats()))


def channel_midflight():
    with table("Ana") as (server, ana):
        ana.bridge.say("warmup")
        check("the warmup leaves", wait(lambda: len(server.chats()) == 1, 2.0), server.chats())
        real_every = bridge_module.CHAT_EVERY_S
        bridge_module.CHAT_EVERY_S = 5.0  # the next line waits for the group to move
        try:
            ana.bridge.say("for my group")
            ana.bridge._channel_name = "grp-other"  # what a session does when it moves
            check("a line queued for the old group is told lost at once, never sent there",
                  wait(lambda: ("Ana", "for my group", True, True) in lines(ana), 2.0)
                  and all("for my group" not in str(chat) for chat in server.chats()),
                  (lines(ana), server.chats()))
        finally:
            bridge_module.CHAT_EVERY_S = real_every


def replay_edges():
    with table("Ana", "Bea") as (server, ana, bea):
        for pilot in (ana, bea):
            pilot.bridge._frame = frame("Somebody", **{REPLAY_KEY: True})
        time.sleep(0.3)  # what was on its way
        server.sent.clear()
        check("while a capture plays one can still talk, by one's own name", ana.bridge.say("watching") == "")
        check("... the other reads it", wait(lambda: lines(bea) == [("Ana", "watching", False, False)], 2.0), lines(bea))
        check("... though no state goes out",
              not any(data.get("type") == "player_state" for _n, _s, data in server.sent), server.sent)
        server.deliver("scdashboard", "scdashboard-event",
                       {"username": "Eve", "event_data": {"type": CHAT_TYPE, "id": "00000009", "text": "anyone live?"}})
        check("... and a peer's words reach the replaying app",
              wait(lambda: any(s["text"] == "anyone live?" for s in ana.bus.said), 2.0), lines(ana))


def other_channel():
    server = Server()
    ana = Pilot(server, "Ana").join()
    zoe = Pilot(server, "Zoe", channel="grp-other").join()
    try:
        check("what I say to my group is taken", ana.bridge.say("only mine") == "")
        time.sleep(0.3)  # the message has left by now
        check("... another group hears nothing of it", zoe.bus.said == [], zoe.bus.said)
        check("... my own group sees it sent",
              wait(lambda: any("only mine" in str(chat) for chat in server.chats()), 2.0), server.chats())
    finally:
        ana.leave()
        zoe.leave()


# 5. the lost line ----------------------------------------------------------------------

def lost_edges():
    with table("Ana") as (server, ana):
        server.deaf = True
        began = time.monotonic()
        check("on a dead connection it is taken", ana.bridge.say("help me") == "")
        time.sleep(0.25)
        check("... and nothing is said of it before the wait is up", len(ana.bus.said) == 1, ana.bus.said)
        arrived = wait(lambda: len(ana.bus.said) == 2, 2.0)
        took = time.monotonic() - began
        check("told lost at the echo wait, once",
              arrived and took >= 0.4
              and ana.bus.said[1] == {"handle": "Ana", "text": "help me", "own": True, "lost": True},
              (round(took, 2), ana.bus.said))
        time.sleep(0.3)
        check("... and never again", len(ana.bus.said) == 2, ana.bus.said)

        # a line under our name with an id that is not ours, or that is not even text, is
        # another app's whose player has the same name: heard as theirs, no raise
        server.deaf = False
        for odd_ids in (("deadbeef", ["x"], {"a": 1}), (7, None, "aaaaaaaa")):
            ana.bus.said.clear()
            for odd_id in odd_ids:
                server.deliver("scdashboard", "scdashboard-event",
                               {"username": "Ana", "event_data": {"type": CHAT_TYPE, "id": odd_id, "text": "stranger"}})
            check(f"whatever the id, a line under our name that is not ours is theirs {odd_ids}",
                  lines(ana) == [("Ana", "stranger", False, False)] * 3, lines(ana))
            time.sleep(3.1)  # their three at once are back

        # a send that fails: the line is taken, and the echo that never comes tells it
        server.boom = True
        ana.bridge._frame = frame("Ana", **{REPLAY_KEY: True})  # no state to send while the send fails
        check("a line whose send fails is still taken", ana.bridge.say("broken send") == "")
        check("... and is told lost when the echo never comes",
              wait(lambda: lines(ana)[3:] == [("Ana", "broken send", True, False), ("Ana", "broken send", True, True)], 2.0), ana.bus.said)
        server.boom = False


# 6. what is received -------------------------------------------------------------------

def received_edges():
    with table("Ana") as (server, ana):
        def from_peer(data, handle="Eve"):
            server.deliver("scdashboard", "scdashboard-event", {"username": handle, "event_data": data})

        from_peer({"type": CHAT_TYPE, "id": "00000001", "text": "w" * 100000})
        said = ana.bus.said[-1]
        check("100000 characters arrive as 200", len(said["text"]) == 200 and set(said["text"]) == {"w"}, len(said["text"]))

        from_peer({"type": CHAT_TYPE, "id": "00000002", "text": "a\u202eb\r\nc\u2066\td"},
                  handle="Z\u202e o\u200be\n" + "z" * 500)
        said = ana.bus.said[-1]
        check("the turns and the line breaks go out of the words", said["text"] == "ab c d", ascii(said["text"]))
        check("... and of the name, which stays one bounded line",
              said["handle"].startswith("Z oe") and "\n" not in said["handle"]
              and "\u202e" not in said["handle"] and "\u200b" not in said["handle"] and len(said["handle"]) <= 120,
              ascii(said["handle"]))

        from_peer({"type": CHAT_TYPE, "id": "00000003", "text": "nameless"}, handle="\u200b\u200b")
        check("a name that says nothing reads as Unknown", ana.bus.said[-1]["handle"] == "Unknown", ana.bus.said[-1])

        for odd in ("text", ["x"], 7, None, {"type": CHAT_TYPE, "text": True},
                    {"type": CHAT_TYPE, "text": 7.5}, {"type": CHAT_TYPE, "text": ["a"]},
                    {"type": CHAT_TYPE, "text": {"a": 1}}):
            server.deliver("scdashboard", "scdashboard-event", {"username": "Odd", "event_data": odd})
        check("an absurd kind says nothing and stops nothing", ana.bus.said[-1]["text"] == "nameless", ana.bus.said[-1])

        for number, odd_id in enumerate((["x"], {"a": 1}, 7, None, "zz")):
            from_peer({"type": CHAT_TYPE, "id": odd_id, "text": f"id {number}"}, handle=f"Id_{number}")
        check("whatever the id, a peer's words are heard",
              [s["text"] for s in ana.bus.said[-5:]] == [f"id {n}" for n in range(5)], ana.bus.said[-5:])

        check("the bridge goes on", ana.bridge.say("still here") == ""
              and wait(lambda: any("still here" in str(chat) for chat in server.chats()), 2.0))


# 6b. the flood -------------------------------------------------------------------------

def flood():
    with table("Ana") as (server, ana):
        def from_peer(data, handle):
            server.deliver("scdashboard", "scdashboard-event", {"username": handle, "event_data": data})

        for number in range(10):
            from_peer({"type": CHAT_TYPE, "id": f"{number:08x}", "text": f"burst {number}"}, "Mallory")
        check("ten at once from one pilot: three are heard",
              [said["text"] for said in ana.bus.said] == ["burst 0", "burst 1", "burst 2"], lines(ana))
        ana.bus.said.clear()
        time.sleep(1.05)
        from_peer({"type": CHAT_TYPE, "id": "aaaaaaa1", "text": "after the wait"}, "Mallory")
        check("... a second later the same pilot is heard again",
              [said["text"] for said in ana.bus.said] == ["after the wait"], lines(ana))
        from_peer({"type": CHAT_TYPE, "id": "aaaaaaa2", "text": "and now"}, "Mallory")
        check("... but not twice in the same second",
              [said["text"] for said in ana.bus.said] == ["after the wait"], lines(ana))

    with table("Ana") as (server, ana):  # a fresh table: the crowd bucket starts full
        def from_peer(data, handle):
            server.deliver("scdashboard", "scdashboard-event", {"username": handle, "event_data": data})

        for number in range(11):
            from_peer({"type": CHAT_TYPE, "id": f"{number:08x}", "text": f"crowd {number}"}, f"Many_{number}")
        check("ten at once from anyone together, the eleventh dropped",
              len(ana.bus.said) == 10 and [said["text"] for said in ana.bus.said] == [f"crowd {n}" for n in range(10)],
              lines(ana))


# 7. the quiet log ----------------------------------------------------------------------

def silence():
    import logging

    records = []

    class Sink(logging.Handler):
        def emit(self, record):
            records.append(record)

    sink = Sink(level=logging.DEBUG)
    root = logging.getLogger()
    root.addHandler(sink)
    try:
        with table("Ana") as (server, ana):
            ana.bridge.say("quiet own words")
            server.deliver("scdashboard", "scdashboard-event",
                           {"username": "Eve", "event_data": {"type": CHAT_TYPE, "id": "00000001", "text": "quiet peer words"}})
            server.deaf = True
            ana.bridge.say("quiet lost words")
            check("the lost line comes", wait(lambda: any(s["lost"] for s in ana.bus.said), 2.0), ana.bus.said)
            server.deaf = False
            for number in range(6):
                server.deliver("scdashboard", "scdashboard-event",
                               {"username": "Mallory", "event_data": {"type": CHAT_TYPE, "id": f"{number:08x}",
                                                                      "text": f"quiet dropped words {number}"}})
            server.boom = True
            ana.bridge._frame = frame("Ana", **{REPLAY_KEY: True})  # no state to send while the send fails
            ana.bridge.say("quiet failed words")
            check("the failed line is told lost too",
                  wait(lambda: len(ana.bus.said) >= 4 and ana.bus.said[-1]["text"] == "quiet failed words"
                       and ana.bus.said[-1]["lost"] is True, 2.0), ana.bus.said)
            server.boom = False
    finally:
        root.removeHandler(sink)

    spoken = ["quiet own words", "quiet peer words", "quiet lost words", "quiet failed words"]
    spoken += [f"quiet dropped words {n}" for n in range(6)]
    leaked = [record.getMessage() for record in records
              if any(word in record.getMessage() or word in str(record.args) for word in spoken)]
    check("what is said never goes to the log, dropped, lost or failed as it is", not leaked, leaked[:3])


# 8. the app's door ---------------------------------------------------------------------

def door():
    from helpers.core.app_services import AppServices

    asked = []
    fake = types.SimpleNamespace(start=lambda: None, stop=lambda leave_group=False: None,
                                 say=lambda text, group: asked.append(text) or "")
    app = AppServices(Bus(), Config({}), types.SimpleNamespace(is_running=False), None,
                      factories={"realtime": lambda bus, config: fake})
    check("with the group off the door says so and asks nothing",
          app.say("hi") == "the group is switched off" and asked == [], asked)
    app.start("realtime")
    check("with it on the door gives the bridge's answer, raw",
          app.say("  hi  ") == "" and asked == ["  hi  "], asked)
    app.stop("realtime")
    check("off again the door says so and asks nothing more",
          app.say("hi") == "the group is switched off" and len(asked) == 1, asked)


section("the words", words)
section("the limit", limit)
section("what is said", say_edges)
section("many tellers", many_tellers)
section("the group moves", channel_midflight)
section("replaying", replay_edges)
section("another channel", other_channel)
section("the lost line", lost_edges)
section("what is received", received_edges)
section("the flood", flood)
section("the quiet log", silence)
section("the app's door", door)
finish()
