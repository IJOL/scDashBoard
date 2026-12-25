r"""The tunnel of a jump gate, which the game does not name.

Seen in a recording of 2026-12-25 (Pyro to Nyx, 75 s): NAV, 0 m/s, the quantum drive idle,
and the place of the gate the ship went in by. One's own block said SHIELDS OFF (NAV) and
0 m/s, as of a ship that stands still, and the G jumped up to 200. Only one thing tells it
apart: the quantum fuel goes down all the time, two to five times a second, which with the
drive idle it did nowhere else, neither in that recording nor in the one of 2026-12-18.

Run from the project root:  .venv\Scripts\python.exe tests\test_tunnel.py
"""

import asyncio
import copy
import sys
import threading
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import (  # noqa: E402
    BITMAP_H, COL_STATUS, CYAN, STATUS_COLORS, W, Changes, compact_panel, panel, status_line,
)
from helpers.overlay.pvp import FULL  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.payload import combat_payload, participant_status, player_state_payload  # noqa: E402

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


FPS = 19.2
BASE = {
    "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default"},
    "actor": {"vitals": {"health": {"current": 100.0}},
              "state": {"player_name": "Me", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crew_role": "ACTOR_CREW_ROLE_PILOT",
                        "location": {"hierarchy": [{"display_name": "Pyro"}, {"display_name": "Nyx Gateway"}]}}},
}


def ship(fuel, speed=0.0006, mode="NAVIGATION", drive="IDLE", g=1.0, cls="RSI_Constellation_Taurus"):
    """A frame of a ship whose quantum tank is at `fuel` (None: the game says nothing of it)."""
    instruments = {"speed": speed, "g_meter": {"current": g}}
    if fuel is not None:
        instruments["quantum_fuel"] = fuel
    return {**copy.deepcopy(BASE), "vehicle": {"state": {
        "class_name": cls, "name": "Taurus", "health": 1.0, "shields": {"level": 0.0, "faces": [0.0] * 4},
        "power": {"powerplants": True}, "annunciators": {"thr": "ANNUNCIATOR_STATE_NOMINAL"}, "master_mode": {"mode": f"VEHICLE_MASTER_MODE_{mode}"},
        "quantum_travel": {"state": f"QUANTUM_TRAVEL_STATE_{drive}"}, "flight": {"state": {}, "instruments": instruments}}}}


class Flight:
    """A ship frame after frame; the fuel goes down by `burns` every `every` seconds."""

    def __init__(self, fuel=0.77):
        self.tracker, self.t, self.fuel, self.said = Tracker(), 10.0, fuel, []

    def fly(self, seconds, burns=0.0, every=0.2, **how):
        """The states of that stretch."""
        states, since = [], self.t
        for _ in range(round(seconds * FPS)):
            self.t += 1 / FPS
            if burns and self.t - since >= every:
                self.fuel, since = self.fuel - burns, self.t
            states.append(self.tracker.update(ship(self.fuel, **how), self.t))
        return states


BURN = 0.0001


# 1. Knowing it ----------------------------------------------------------------------------------------

def known():
    flight = Flight()
    still = flight.fly(5)
    check("a ship that stands still is in no tunnel", not any(S.in_tunnel for S in still))
    inside = flight.fly(20, BURN)
    first = next((n for n, S in enumerate(inside) if S.in_tunnel), None)
    check("in the tunnel it is known in less than a second, and all the way", first is not None and first / FPS < 1 and all(S.in_tunnel for S in inside[first:]), first)
    check("... also with the fuel going down more slowly, as it does at times", all(S.in_tunnel for S in flight.fly(10, BURN, every=0.45)))
    after = flight.fly(5)
    last = max(n for n, S in enumerate(after) if S.in_tunnel) if any(S.in_tunnel for S in after) else -1
    check("out of it, it is over in some two seconds", 0 <= last / FPS <= 2.5 and not after[-1].in_tunnel, last / FPS)

    for name, how in {"a quantum jump, which has a name of its own": {"drive": "TRAVELING"}, "a ship that moves": {"speed": 120.0}, "SCM": {"mode": "SCM"}}.items():
        flight = Flight()
        check(f"{name} is no tunnel, whatever the fuel does", not any(S.in_tunnel for S in flight.fly(10, BURN, **how)))
    flight = Flight()
    flight.fly(5, BURN, drive="TRAVELING")
    flight.fuel -= BURN  # what the last instant of the jump took is told a frame later
    check("nor is the end of a quantum jump", not any(S.in_tunnel for S in flight.fly(5)))
    flight = Flight()
    check("nor a tank that is being filled", not any(S.in_tunnel for S in flight.fly(10, -BURN)))
    flight = Flight(None)
    check("the game says nothing of the fuel: nothing is known", not any(S.in_tunnel for S in flight.fly(5)))
    tracker, t, found = Tracker(), 0.0, []
    for n in range(12):  # from one ship to another, each with less in its tank, three seconds in each
        for _ in range(58):
            t += 1 / FPS
            found.append(tracker.update(ship(0.9 - n / 20, cls=f"A_{n}"), t).in_tunnel)
    check("nor another ship with less fuel", not any(found))
    flight = Flight()
    flight.fly(5, BURN)
    S = flight.tracker.update(copy.deepcopy(BASE), flight.t + 0.05)
    check("without a ship there is no tunnel", S.in_tunnel is False and S.in_quantum is False)
    flight = Flight()
    flight.fly(5, BURN)
    dead = ship(flight.fuel - BURN)
    dead["actor"]["vitals"]["health"] = {}
    S = flight.tracker.update(dead, flight.t + 0.05)
    check("nor for a dead pilot", S.dead and S.in_tunnel is False, (S.dead, S.in_tunnel))


# 2. What one sees -----------------------------------------------------------------------------------------

class Drawn(GdipCanvas):
    """A real canvas that writes down every word."""

    def __init__(self, draw, S):
        super().__init__(W, BITMAP_H)
        self.words = {}
        self.begin()
        draw(self, S)
        self.end()

    def text(self, x, y, s, size, color, align="l", weight=400, **more):
        self.words[s] = tuple(color[:3])
        super().text(x, y, s, size, color, align, weight, **more)


def seen():
    flight = Flight()
    outside, inside = flight.fly(3, g=1.0)[-1], flight.fly(5, BURN, g=163.4)[-1]
    check("one's own block says it", status_line(inside) == ("JUMP TUNNEL", CYAN) and status_line(outside)[0] != "JUMP TUNNEL", (status_line(inside), status_line(outside)))
    for name, draw in (("full", panel), ("compact", compact_panel)):
        words = Drawn(draw, inside).words
        check(f"{name}: with the drive's mode, and no speed: the game says 0", words.get("QT") == CYAN and "--" in words and not [w for w in words if "m/s" in w], words)
    words = Drawn(panel, inside).words
    check("... nor the G, which are not the pilot's: up to 200 of them", any(w.startswith("G --") for w in words) and not any("G 25" in w for w in words), words)
    check("... while out of it all of them are told", any(w.startswith("G 1.0") for w in Drawn(panel, outside).words) and any("m/s" in w for w in Drawn(panel, outside).words))
    flight.tracker.update(ship(flight.fuel), flight.t)
    hit = ship(flight.fuel - BURN, g=1.0)
    hit["vehicle"]["state"]["annunciators"]["misl"] = "ANNUNCIATOR_STATE_MAJOR_ON"
    check("a missile goes first there too", status_line(flight.tracker.update(hit, flight.t + 0.05))[0] == "MISSILE LOCK")

    changes, flight = Changes(), Flight()
    drawn = [changes.visible(S) for S in flight.fly(5)]
    into = [changes.visible(S) for S in flight.fly(3, BURN)]
    check("it is drawn when it goes in", not any(drawn[20:]) and into.count(True) in (1, 2), (drawn.count(True), into.count(True)))
    shaken = []
    for n in range(60):
        shaken += [changes.visible(S) for S in flight.fly(0.1, BURN, every=0.05, g=float(n * 3))]
    check("... and the G that jump inside draw nothing", not any(shaken), shaken.count(True))
    check("... and when it comes out", [changes.visible(S) for S in flight.fly(4)].count(True) >= 1)


# 3. What the group sees --------------------------------------------------------------------------------------

def told():
    flight = Flight()
    S = flight.fly(5, BURN)[-1]
    check("the group sees it too, in one word", participant_status(S) == "TUNNEL" and player_state_payload(S, "Me")["status"] == "TUNNEL", participant_status(S))
    check("... in the colour of who travels", STATUS_COLORS.get("TUNNEL") == CYAN, STATUS_COLORS.get("TUNNEL"))
    canvas = GdipCanvas(W, 40)
    check("... which has room in every row", canvas.text_width("TUNNEL", 10.5, 700) <= min(COL_STATUS[1], FULL.status[1]))
    combat = combat_payload(S)
    check("in PVP the mode is the drive's, so that no app says 0 m/s", (combat["mode"], combat["alarms"]) == ("QT", []), combat)
    S = flight.fly(5)[-1]
    check("out of it, the usual", participant_status(S) == "FLYING" and combat_payload(S)["mode"] == "NAV", (participant_status(S), combat_payload(S)["mode"]))


class Channel:
    """The group's channel, that writes down each state that goes out."""

    def __init__(self, sent):
        self.sent, self.presence, self._handle_message = sent, types.SimpleNamespace(state={}), lambda _message: None

    on_presence_sync = on_presence_join = on_presence_leave = lambda self, _callback: None

    def on_broadcast(self, event, callback):
        pass

    async def subscribe(self, done):
        done("SUBSCRIBED")

    async def track(self, _payload):
        pass

    unsubscribe = lambda self: asyncio.sleep(0)  # noqa: E731

    async def send_broadcast(self, _event, data):
        if data["event_data"].get("type") == "player_state":
            self.sent.append(data["event_data"])


def sent_by_the_bridge():
    """What takes several frames to know has to reach the group too: the bridge sends a
    state a second, and until 2026-12-25 it looked at the game only then."""
    from helpers.realtime import bridge as module

    class Bus:
        subscribe = lambda self, channel, call: "id"
        unsubscribe = lambda self, sub: None
        publish = lambda self, channel, content: None

    class Config(dict):
        def get(self, key, default=None):
            return dict.get(self, key, default)

    sent, flight = [], Flight()
    bridge = module.RealtimeBridge(Bus(), Config({"realtime.supabase_key": "x", "realtime.supabase_url": "https://abc.supabase.co"}), channel_override="a test")

    async def connect(_url, _key):
        return types.SimpleNamespace(realtime=types.SimpleNamespace(
            connect=lambda: asyncio.sleep(0), close=lambda: asyncio.sleep(0), _listen_task=asyncio.get_running_loop().create_future(),
            channel=lambda _name, _config: Channel(sent)))

    def play():
        """The game: twenty frames a second, in the tunnel."""
        until = time.monotonic() + 3.6
        while time.monotonic() < until:
            flight.fuel -= BURN / 4
            bridge._frame = ship(flight.fuel)
            time.sleep(0.05)
        bridge._stop.set()

    bridge._frame = ship(flight.fuel)
    real, module.refresh_shared = module.refresh_shared, lambda _config: "defaults"  # no network
    try:
        game = threading.Thread(target=play)
        game.start()
        asyncio.run(bridge._session(connect=connect))
        game.join()
    finally:
        module.refresh_shared = real
    said = [state["status"] for state in sent]
    check("the group is told of it by the app itself", said[:1] == ["FLYING"] and said[-1:] == ["TUNNEL"], said)


section("knowing it", known)
section("what one sees", seen)
section("what the group sees", told)
section("what goes out", sent_by_the_bridge)
print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
