r"""Tests for how often one's own state goes to the group.

Supabase counts one message for sending a state and one more for each app that gets it. A
state each second is 110 messages a second with ten pilots: the free plan cuts the
connections over 100, and its two million a month last 18 hours with five. So a state goes
out when others would see something new in it, slower with more pilots, and what cannot wait
goes at once.

Run from the project root:  .venv\Scripts\python.exe tests\test_pace.py
"""

import copy
import random
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:700])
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
from realtime_fakes import Pilot, Server, frame, table, wait  # noqa: E402

try:
    from helpers.realtime.pace import Pace, differs, gap, urgent  # noqa: E402
except ImportError as exc:
    check("the pace has a module of its own", False, f"{type(exc).__name__}: {exc}")
    finish()

SHIP = {"type": "player_state", "handle": "Ana", "shard": "s1", "cls": "AEGS_Gladius", "faces": [0.9, 0.8, 1.0, 0.7], "hull": 0.8, "health": 100.0,
        "status": "FLYING", "mission": ["Bounty", "Go"], "location": "Pyro", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
        "combat": {"mode": "SCM", "speed": 200, "boost": 0.5, "cm": [18, 6], "alarms": [["thr", "minor"]], "hit": None, "lock": False}}
WALKER = {**SHIP, "cls": "", "faces": [], "hull": 0.0, "status": "ON FOOT", "combat": {"eva": False, "air": True, "crew": ""}}


def with_(state=SHIP, combat=None, **changes):
    """That state with other values, the ones of `combat` inside it."""
    changed = {**copy.deepcopy(state), **changes}
    if combat:
        changed["combat"] = {**changed["combat"], **combat}
    return changed


# 1. how often, and what is something new ------------------------------------------------------------

def gaps():
    got = {pilots: round(gap(pilots), 2) for pilots in (0, 1, 5, 7, 10, 20)}
    check("once a second up to five pilots, and slower from there", got == {0: 1.0, 1: 1.0, 5: 1.0, 7: 1.87, 10: 3.67, 20: 14.0}, got)
    check("never quicker than the setting", gap(1, 2.0) == 2.0 and gap(5, 0.2) == 1.0 and round(gap(1, 0.2), 2) == 0.2, (gap(1, 2.0), gap(5, 0.2), gap(1, 0.2)))


def news():
    small = {"hull": with_(hull=0.79), "a face": with_(faces=[0.9, 0.81, 1.0, 0.7]), "health": with_(health=99.5), "boost": with_(combat={"boost": 0.45}),
             "speed": with_(combat={"speed": 209}), "speed, when fast": (with_(combat={"speed": 1000}), with_(combat={"speed": 1049}))}
    large = {"hull": with_(hull=0.77), "a face": with_(faces=[0.9, 0.77, 1.0, 0.7]), "health": with_(health=98.5), "boost": with_(combat={"boost": 0.35}),
             "speed": with_(combat={"speed": 211}), "speed, when fast": (with_(combat={"speed": 1000}), with_(combat={"speed": 1055})),
             "to a stop": (with_(combat={"speed": 11}), with_(combat={"speed": 0}))}

    def seen(pair):
        return differs(*pair) if isinstance(pair, tuple) else differs(SHIP, pair)

    check("the same is nothing new", not differs(SHIP, copy.deepcopy(SHIP)) and not differs(WALKER, copy.deepcopy(WALKER)))
    got = {name: seen(pair) for name, pair in small.items()}
    check("what nobody would notice is not", not any(got.values()), got)
    got = {name: seen(pair) for name, pair in large.items()}
    check("what they would is", all(got.values()), got)
    plain = {"the ship": with_(cls="ANVL_Arrow"), "the shard": with_(shard="s2"), "the mission": with_(mission=["Bounty", "Come back"]), "no mission": with_(mission=None),
             "the place": with_(location="Nyx"), "crime": with_(crime_stat=1), "armistice": with_(armistice=True), "the game's mode": with_(game_mode="EA_Duel"),
             "the name": with_(handle="Bea"), "the status": with_(status="LANDED"), "decoys": with_(combat={"cm": [17, 6]}), "an alarm": with_(combat={"alarms": []}),
             "the side hit": with_(combat={"hit": 0}), "SCM or NAV": with_(combat={"mode": "NAV"}), "LOCK": with_(combat={"lock": True}),
             "fewer sides": with_(faces=[0.9]), "a key of another version": with_(follow="0a1b2c3d"), "a key gone": {k: v for k, v in SHIP.items() if k != "game_mode"}}
    got = {name: differs(SHIP, after) for name, after in plain.items()}
    check("anything else is, however small", all(got.values()), got)
    pairs = [(SHIP, WALKER), (WALKER, SHIP), (SHIP, with_(combat=None) | {"combat": None}), ({**SHIP, "combat": None}, SHIP), (WALKER, with_(WALKER, combat={"air": False}))]
    check("from the ship to the ground, down, or without air", all(differs(*pair) for pair in pairs), [differs(*pair) for pair in pairs])
    check("the time it was sent at says nothing", not differs({**SHIP, "timestamp": 1}, {**SHIP, "timestamp": 2}))


def hurries():
    worse = ["FLYING", "UNDER FIRE", "MISSILE", "DISABLED", "DOWN"]
    got = [[urgent(with_(status=before), with_(status=after)) for after in worse] for before in worse]
    check("trouble cannot wait: under fire, a missile, disabled, down, each worse than the one before", got == [[after > before for after in range(5)] for before in range(5)], got)
    got = [urgent(SHIP, with_(combat={"lock": True})), urgent(with_(combat={"lock": True}), SHIP), urgent(with_(status="QUANTUM"), with_(status="LANDED")), urgent(SHIP, WALKER)]
    check("nor LOCK, when it comes; that it has gone, and where one goes, can", got == [True, False, False, False], got)
    got = [urgent(SHIP, copy.deepcopy(SHIP)), urgent(SHIP, with_(hull=0.1)), urgent(SHIP, with_(combat={"hit": 1, "speed": 0})), urgent(WALKER, {**WALKER, "combat": None})]
    check("the rest can", got == [False] * 4, got)


# 2. when a state goes out, on a made-up clock ------------------------------------------------------------

def even():
    """No chance: each wait is what `gap` says."""
    return 0.5


def times(states, pilots=1, base=1.0, until=30.0, step=0.1, rnd=even):
    """When each state went out; `states(t)` is what one would send at that time."""
    pace, out = Pace(base, rnd=rnd), []
    for tick in range(round(until / step)):
        t = round(tick * step, 3)
        if pace.due(states(t), pilots, 100 + t + 0.001):  # a hair late, as every loop is
            pace.sent(states(t), 100 + t)
            out.append(t)
    return out


def pacing():
    check("the first one at once, and with nothing new one each ten seconds", times(lambda _t: SHIP, until=35) == [0.0, 10.0, 20.0, 30.0], times(lambda _t: SHIP, until=35))
    falling = lambda t: with_(hull=max(0.0, 0.9 - t / 40))  # noqa: E731
    got = times(falling, pilots=5, until=10)
    check("with news all the time, one a second", len(got) == 10 and all(0.95 <= b - a <= 1.15 for a, b in zip(got, got[1:])), got)
    got = times(falling, pilots=10, until=20)
    check("... and each 3.7 s when we are ten", len(got) == 6 and all(3.6 <= b - a <= 3.85 for a, b in zip(got, got[1:])), got)
    got = times(lambda t: with_(hull=0.5) if t >= 4.0 else SHIP, until=9)
    check("one thing changes: it goes at once, for nobody spoke for a while", got == [0.0, 4.0], got)
    fire = lambda t: with_(status="UNDER FIRE" if 5.0 <= t < 5.2 else "FLYING", hull=max(0.0, 0.9 - t / 40))  # noqa: E731
    got = [t for t in times(fire, pilots=10, until=9) if t > 4]
    check("under fire it goes at once, and that it is over with the next one", got[0] == 5.0 and 3.6 <= got[1] - got[0] <= 3.85, got)
    flicker = lambda t: with_(status="UNDER FIRE" if int(t) % 2 else "FLYING")  # noqa: E731
    got = times(flicker, pilots=10, until=30)
    check("a fight, where it comes and goes each second, is a state each two seconds at most", 8 <= len(got) <= 16 and all(b - a >= 0.95 for a, b in zip(got, got[1:])), got)

    pace = Pace(1.0, rnd=even)
    pace.sent(SHIP, 100.0)
    pace.hurry(102.0)
    got = [pace.due(SHIP, 5, 101.9), pace.due(SHIP, 5, 102.0)]
    pace.sent(SHIP, 102.0)
    check("somebody has come: one more, with nothing new, and only one", got == [False, True] and not pace.due(SHIP, 5, 103.0) and not pace.due(SHIP, 5, 111.9), got)
    pace.hurry(108.0)
    pace.hurry(105.0)
    pace.hurry(107.0)
    check("... several have: the soonest is enough", (pace.due(SHIP, 5, 104.9), pace.due(SHIP, 5, 105.0)) == (False, True))
    pace.sent(with_(hull=0.5), 104.95)  # by itself, and they were there already
    check("... and one that goes by itself meanwhile will do", not pace.due(with_(hull=0.5), 5, 105.0) and not pace.due(with_(hull=0.5), 5, 114.0))
    for luck, wanted in ((0.0, 3.12), (1.0, 4.22)):
        got = times(falling, pilots=10, until=20, rnd=lambda luck=luck: luck)
        check(f"each wait is up to 15 % shorter or longer ({wanted} s): who starts together does not go on together", all(wanted - 0.05 <= b - a <= wanted + 0.15 for a, b in zip(got, got[1:])), got)


def ten_pilots():
    """The messages of ten pilots, as Supabase counts them, second by second."""
    chance = random.Random(7)

    def play(states, until=60.0, together=False):
        clocks = [(Pace(1.0, rnd=chance.random), 0.0 if together else chance.uniform(0, 4)) for _ in range(10)]
        out, step = [], 0.1
        for tick in range(round(until / step)):
            t = tick * step
            for number, (pace, since) in enumerate(clocks):
                state = states(number, t)
                if t >= since and pace.due(state, 10, t):
                    pace.sent(state, t)
                    out.append(t)
        second = [11 * sum(a <= t < a + 1 for t in out) for a in range(round(until))]
        return second, 11 * sum(t >= 10 for t in out) / (until - 10)

    fighting = lambda number, t: with_(hull=(t * 7 + number) % 10 / 10, combat={"speed": int(t * 90) % 900})  # noqa: E731
    second, average = play(fighting)
    check("ten pilots fighting: some thirty messages a second, never a hundred", 25 <= average <= 34 and max(second) < 100, (average, max(second)))
    second, average = play(fighting, together=True)
    check("... also when all of them start in the same instant, but for that one", 25 <= average <= 34 and second[0] == 110 and max(second[15:]) < 100, (average, second[:20]))
    second, average = play(lambda number, t: with_(status="UNDER FIRE" if t >= 30 else "FLYING", hull=(t * 7 + number) % 10 / 10))
    check("all of them hit at once: one state each in that second, and the ten seconds around it stay under forty", second[30] <= 132 and sum(second[25:35]) / 10 < 40,
          (second[30], sum(second[25:35]) / 10))
    # as in a recorded fight: one is hit each second or two, for a second, and all the rest changes too
    hits = [[chance.random() < 0.5 for _ in range(60)] for _ in range(10)]
    second, average = play(lambda number, t: with_(status="UNDER FIRE" if hits[number][int(t)] else "FLYING", hull=(t * 7 + number) % 10 / 10))
    worst = max(sum(second[a:a + 10]) / 10 for a in range(5, 51))
    check("ten in a real fight, hit again and again: any ten seconds stay about forty", worst <= 45 and average < 40, (worst, average))
    second, average = play(lambda number, t: SHIP)
    check("all of them still: a dozen a second at most", average < 13, average)


# 3. the bridge ---------------------------------------------------------------------------------------------

def states(server, sender=None):
    return [data for _name, _who, data in server.of_kind("player_state", sender)]


def flying(handle, hull=0.8, **more):
    return frame(handle, vehicle={"state": {"class_name": "AEGS_Gladius", "health": hull, "power": {"powerplants": True}, **more}})


def the_bridge():
    server = Server()
    ana = Pilot(server, "Ana")
    ana.bridge._frame = flying("Ana")
    try:
        ana.join()
        for _ in range(20):
            ana.bridge._frame = flying("Ana")  # a new frame, that says the same
            time.sleep(0.05)
        check("a game that says the same again and again sends one state", len(states(server)) == 1, len(states(server)))
        for number in range(20):
            ana.bridge._frame = flying("Ana", 0.8 - number / 40)
            time.sleep(0.05)
        check("one that changes, one each time the setting says", 4 <= len(states(server)) <= 8, len(states(server)))
        before = len(states(server))
        ana.bridge._frame = flying("Ana", 0.3, annunciators={"hit": "ANNUNCIATOR_STATE_MAJOR_ON"})
        check("under fire it goes at once", wait(lambda: states(server)[-1]["status"] == "UNDER FIRE", 0.7) and len(states(server)) <= before + 2, states(server)[-1]["status"])
    finally:
        ana.leave()


def all_enter():
    """Ten enter within two seconds: each one that comes must not have all the others say it all again."""
    server, names = Server(), [f"P{number}" for number in range(10)]
    pilots = [Pilot(server, name, interval=1.0) for name in names]
    try:
        for pilot in pilots:
            pilot.bridge._frame = flying(pilot.handle)
            threading.Thread(target=pilot.join, daemon=True).start()
            time.sleep(0.2)
        end = time.monotonic() + 4.0
        while time.monotonic() < end:
            for pilot in pilots:
                pilot.bridge._frame = flying(pilot.handle)  # the same, again and again
            time.sleep(0.05)
        sent = [len(states(server, name)) for name in names]
        check("ten enter in two seconds: some two states each, the first and one for who came after", sum(sent) <= 26 and min(sent) >= 1, sent)
    finally:
        for pilot in pilots:
            pilot.leave()


def pings():
    """Each app says every half a minute that it is there: who starts together must not go on
    together, ten of them in the same second."""
    kept, asked = bridge_module.random.uniform, []

    def half(low, high):
        asked.append((low, high))
        return low + (high - low) / 2

    bridge_module.random.uniform = half
    server = Server()
    ana = Pilot(server, "Ana", interval=10)
    ana.config["realtime.heartbeat_interval_s"] = 1.0
    try:
        began = time.monotonic()
        ana.join()
        joined = time.monotonic() - began
        time.sleep(0.3)
        check("one is seen in the group at once, and the first ping waits", server.channels["scdashboard"][0].tracked is not None and server.of_kind("ping") == [] and (0, 1.0) in asked, (server.of_kind("ping"), asked))
        check("... for a time at random within its interval", wait(lambda: len(server.of_kind("ping")) == 1, 0.6), (len(server.of_kind("ping")), joined))
        first = time.monotonic()
        wait(lambda: len(server.of_kind("ping")) == 2, 1.5)
        check("... and from then on, one in each", 0.8 <= time.monotonic() - first <= 1.3, time.monotonic() - first)
    finally:
        bridge_module.random.uniform = kept
        ana.leave()


def quiet_game():
    kept, bridge_module.GAME_QUIET_S = bridge_module.GAME_QUIET_S, 0.6
    server = Server()
    ana = Pilot(server, "Ana")
    try:
        ana.join()
        time.sleep(0.3)
        came = len(states(server))
        time.sleep(0.6)
        ana.bridge._pace.hurry(0.0)  # one that would go at once
        time.sleep(0.5)
        check("the game closes: the last state is not said again and again", came == 1 and len(states(server)) == 1, (came, len(states(server))))
        ana.bridge._frame = flying("Ana")
        check("... and they go on when it is back", wait(lambda: len(states(server)) == 2, 1.0), len(states(server)))
        check("(five seconds are the time to know it)", kept == 5.0, kept)
    finally:
        bridge_module.GAME_QUIET_S = kept
        ana.leave()


def somebody_comes():
    kept, bridge_module.HELLO_S = bridge_module.HELLO_S, 0.6
    try:
        with table("Ana", "Bea") as (server, ana, bea):
            for pilot in (ana, bea):
                pilot.bridge._frame = flying(pilot.handle)
            wait(lambda: len(states(server, "Ana")) >= 1 and len(states(server, "Bea")) >= 1)
            time.sleep(1.0)
            before = len(states(server, "Ana")), len(states(server, "Bea"))
            time.sleep(0.8)
            check("nothing new, nothing said", (len(states(server, "Ana")), len(states(server, "Bea"))) == before, before)
            carl = Pilot(server, "Carl").join()

            def keep_alive():
                for pilot in (ana, bea):
                    pilot.bridge._frame = flying(pilot.handle)
                return all(len(states(server, name)) > count for name, count in zip(("Ana", "Bea"), before))
            try:
                check("somebody comes: they have everybody's state in a moment", wait(keep_alive, 1.5), before)
                time.sleep(0.8)
                after = len(states(server, "Ana")), len(states(server, "Bea"))
                check("... once", after == (before[0] + 1, before[1] + 1), (before, after))
            finally:
                carl.leave()
            time.sleep(0.8)
            check("somebody goes: nobody says anything for it", (len(states(server, "Ana")), len(states(server, "Bea"))) == after, after)
            check("(three seconds, at random, so that not all of them speak at once)", kept == 3.0, kept)
    finally:
        bridge_module.HELLO_S = kept


section("how often", gaps)
section("what is new", news)
section("what cannot wait", hurries)
section("the pace", pacing)
section("ten pilots", ten_pilots)
section("the bridge", the_bridge)
section("all enter at once", all_enter)
section("the pings", pings)
section("a quiet game", quiet_game)
section("somebody comes", somebody_comes)
finish()
