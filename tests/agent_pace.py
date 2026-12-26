r"""Edge cases of the pace that tests/test_pace.py (the arbiter) leaves out.

The arbiter beats on the waits it pins; these hold the edges beside them to
the exact number, and what the bridge does with presence and quiet frames
without a session at all: a hurry is not one's own, not for one that goes,
and a state that is not a state raises nothing. Plain dicts and made-up
times: no window, no network, no game.

Run from the project root:  .venv\Scripts\python.exe tests\agent_pace.py
"""

import sys
import tempfile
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
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402
from helpers.realtime.pace import Pace, differs, gap, urgent  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from realtime_fakes import Bus, Config, frame  # noqa: E402

SHIP = {"type": "player_state", "handle": "Ana", "shard": "s1", "cls": "AEGS_Gladius", "faces": [0.9, 0.8, 1.0, 0.7], "hull": 0.8, "health": 100.0,
        "status": "FLYING", "mission": ["Bounty", "Go"], "location": "Pyro", "crime_stat": 0, "armistice": False, "game_mode": "SC_Default",
        "combat": {"mode": "SCM", "speed": 200, "boost": 0.5, "cm": [18, 6], "alarms": [["thr", "minor"]], "hit": None, "lock": False}}


def with_(state=SHIP, **changes):
    return {**state, **changes}


def combat_of(state=SHIP, **changes):
    return {**state, "combat": {**state["combat"], **changes}}


def without(state, *keys):
    return {k: v for k, v in state.items() if k not in keys}


# 1. the gap's edges, beside the arbiter's numbers -------------------------------------------------------

def gap_edges():
    got = [gap(-3), gap(0), gap(1), gap(5), gap(6), gap(100)]
    check("zero or broken pilot counts never go under the setting, and more pilots are slower",
          got == [1.0, 1.0, 1.0, 1.0, 6 * 7 / 30, 100 * 101 / 30], got)
    check("a setting of its own is never beaten, however many the pilots",
          gap(100, 400.0) == 400.0 and gap(1, 0.0) == 2 / 30, (gap(100, 400.0), gap(1, 0.0)))


# 2. what a state is not ----------------------------------------------------------------------------------

def odd_states():
    check("a state that is not a dict is something new, and nothing raises",
          differs(None, {"a": 1}) and differs({"a": 1}, None) and not differs(None, None), None)
    check("a combat that is not a combat is something new, and nothing raises",
          differs(SHIP, with_(combat="x")) and differs(SHIP, with_(combat=[1, 2]))
          and not differs(with_(combat="x"), with_(combat="x")), None)
    check("a key gone against a key there is something new",
          differs(SHIP, without(SHIP, "hull")) and differs(SHIP, without(SHIP, "faces"))
          and differs(SHIP, without(SHIP, "health")) and differs(SHIP, without(SHIP, "combat")), None)
    check("the tolerance of the speed grows with the speed before: nine over none is nothing",
          not differs(combat_of(speed=0), combat_of(speed=9)) and differs(combat_of(speed=0), combat_of(speed=11)), None)
    check("a face that is not a number is something new, and nothing raises",
          differs(SHIP, with_(faces=["x", 0.8, 1.0, 0.7])) and differs(SHIP, with_(faces=[None, 0.8, 1.0, 0.7])), None)
    check("a status gone is something new, and can wait",
          differs(SHIP, without(SHIP, "status")) and not urgent(SHIP, without(SHIP, "status")), None)
    locked = with_(combat={**SHIP["combat"], "lock": True})
    check("a lock that comes cannot wait, also when there was no combat; with none there is no lock",
          urgent(without(SHIP, "combat"), locked) and not urgent(locked, without(SHIP, "combat"))
          and not urgent(SHIP, without(SHIP, "combat")) and not urgent(without(SHIP, "combat"), SHIP), None)
    check("urgent of a state that is not a dict is no, and nothing raises",
          not urgent(None, SHIP) and not urgent(SHIP, None) and not urgent(None, None), None)


# 3. the pace's edges, on made-up times -------------------------------------------------------------------

def pace_edges():
    changed = with_(hull=0.5)

    # Each wait is the gap times its own random factor: 0.85 to 1.15 of it.
    # The times start at 0 so the boundary is the exact number.
    for luck, wait in ((0.0, 0.85), (1.0, 1.15)):
        pace = Pace(1.0, rnd=lambda luck=luck: luck)
        pace.sent(SHIP, 0.0)
        got = (pace.due(changed, 1, wait - 0.02), pace.due(changed, 1, wait))
        check(f"the wait of a changed state is the gap times its own luck ({wait} s), to the number",
              got == (False, True), got)

    # What cannot wait goes a second after the last state, and not sooner.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 100.0)
    fire = with_(status="UNDER FIRE")
    check("the urgent state goes at a second from the last one, and not before",
          (pace.due(fire, 10, 100.99), pace.due(fire, 10, 101.0)) == (False, True), None)

    # With nothing new, one state every ten seconds, and not before.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 100.0)
    check("the still state goes at ten seconds from the last one, and not before",
          (pace.due(SHIP, 1, 109.99), pace.due(SHIP, 1, 110.0)) == (False, True), None)

    # The setting is never beaten, however the pilots multiply.
    pace = Pace(2.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 0.0)
    check("with a setting of two seconds a changed state waits two, not one",
          (pace.due(changed, 1, 1.99), pace.due(changed, 1, 2.0)) == (False, True), None)

    # Zero pilots: the gap of none is the setting.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 0.0)
    check("with nobody in the group the setting alone paces",
          (pace.due(changed, 0, 0.99), pace.due(changed, 0, 1.0)) == (False, True), None)

    # The count is the one of the moment, not of the last state.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 0.0)
    check("ten pilots now wait their gap, though one was there when it last went",
          (pace.due(changed, 10, 2.0), pace.due(changed, 10, 3.7)) == (False, True), None)

    # Each wait draws its own luck: 0.85, then 1.15, then 0.85 of one second.
    import itertools
    pace = Pace(1.0, rnd=itertools.cycle([0.0, 1.0, 0.0]).__next__)
    out, tick = [], 0
    while tick < 60:
        t = round(tick * 0.1, 3)
        state = with_(hull=0.1 + tick * 0.03)  # something new every tick
        if pace.due(state, 1, 100 + t + 0.001):
            pace.sent(state, 100 + t)
            out.append(t)
        tick += 1
    check("every wait is its own at random: 0.9 s, then 1.2 s, then 0.9 s of one second",
          out[:4] == [0.0, 0.9, 2.1, 3.0], out[:4])

    # Who has come gets whatever goes from then on: a state of one's own is the one they were owed.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(SHIP, 100.0)
    pace.hurry(102.0)
    pace.sent(SHIP, 101.0)  # a state of its own went before the hurry came
    got = [pace.due(SHIP, 1, 101.9), pace.due(SHIP, 1, 102.0), pace.due(SHIP, 1, 103.0)]
    check("a hurry is over when a state goes meanwhile", got == [False] * 3, got)

    # Who was there already when one joined gets the first state: nothing more is owed.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.hurry(45.0)
    pace.sent(SHIP, 40.0)  # the first one, at once
    check("... also when that is the first one",
          not pace.due(SHIP, 1, 45.0) and not pace.due(SHIP, 1, 49.9), None)

    # States that are not states raise nothing.
    pace = Pace(1.0, rnd=lambda: 0.5)
    pace.sent(None, 100.0)
    check("a state that is not a dict paces as nothing new, and raises nothing",
          not pace.due(None, 1, 105.0) and pace.due(None, 1, 110.1), None)


# 4. the bridge: presence and quiet, without a session ----------------------------------------------------

def presence_bridge():
    bridge = RealtimeBridge(Bus(), Config({"realtime.broadcast_interval_s": 0.2}))
    bridge._handle = "me"
    bridge._pace = Pace(1.0, rnd=lambda: 0.5)
    return bridge


def there(bridge, *handles):
    bridge._channel = type("Channel", (), {"presence": type("P", (), {"state": {h: [] for h in handles}})()})()


def hurried(bridge):
    """True when the pace was asked for one more state at some time in HELLO_S."""
    at = bridge._pace._hurry_at
    return at is not None and time.monotonic() - 0.1 <= at <= time.monotonic() + bridge_module.HELLO_S + 0.001


def presence_edges():
    check("(three seconds are the time to know it, and five the quiet)",
          bridge_module.HELLO_S == 3.0 and bridge_module.GAME_QUIET_S == 5.0,
          (bridge_module.HELLO_S, bridge_module.GAME_QUIET_S))

    bridge = presence_bridge()
    bridge._on_presence()  # no channel: nothing to read, nothing hurried
    check("with no channel there is nobody to tell of", bridge._pace._hurry_at is None, bridge._pace._hurry_at)

    there(bridge, "me")
    bridge._on_presence()
    check("one's own first track is not somebody coming", bridge._pace._hurry_at is None, bridge._pace._hurry_at)

    there(bridge, "me", "Bea")
    bridge._on_presence()
    check("somebody there: one more state within three seconds, at a random time",
          hurried(bridge) and bridge._online == {"me", "Bea"}, bridge._pace._hurry_at)

    before = bridge._pace._hurry_at
    there(bridge, "me")
    bridge._on_presence()
    check("somebody gone: nothing hurried for it, and the hurry that was stays",
          bridge._pace._hurry_at == before and bridge._online == {"me"}, bridge._pace._hurry_at)

    there(bridge, "me", "Bea", "Carl")
    bridge._last_ping = {"Bea": time.monotonic() - 1.0, "gone": time.monotonic() - 1.0}
    bridge._on_presence()
    check("two come: the soonest of the hurries is enough, and a gone pilot's ping leaves",
          hurried(bridge) and "Bea" in bridge._last_ping and "gone" not in bridge._last_ping, bridge._last_ping)

    bridge._dirty = False
    there(bridge, "me", "Bea", "Carl")
    bridge._on_presence()
    check("the pilots are told of every presence change", bridge._dirty, bridge._dirty)


def look_edges():
    bridge = presence_bridge()
    bridge._frame = None
    bridge._look(1.0)
    quiet_from_the_start = bridge._frame_seen_at is None

    bridge._frame = frame("me")
    bridge._look(1.0)
    first = bridge._frame_seen_at
    bridge._look(1.5)  # the same frame object: not a new one
    same = bridge._frame_seen_at

    bridge._frame = frame("me")  # a new one, that says the same
    bridge._look(1.6)
    again = bridge._frame_seen_at

    replayed = {**frame("me"), REPLAY_KEY: True}
    bridge._frame = replayed
    bridge._look(1.7)
    kept = bridge._frame_seen_at

    check("the quiet counts from the last new frame, and a capture is not a new one",
          quiet_from_the_start and first == 1.0 and same == 1.0 and again == 1.6 and kept == 1.6,
          (quiet_from_the_start, first, same, again, kept))


section("the gap's edges", gap_edges)
section("what a state is not", odd_states)
section("the pace's edges", pace_edges)
section("the bridge's presence", presence_edges)
section("the bridge's quiet", look_edges)
finish()