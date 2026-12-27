r"""Regression tests for the realtime tester and the app's test-channel switch.

Run from the project root:  .venv\Scripts\python.exe tests\test_realtime_tester.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. the app's test-channel switch -------------------------------------------------
# 2026-12-19 (user): test the real realtime with fake pilots without involving
# anyone else ("sin liar a nadie más"). The group's channel comes from the
# shared settings and wins over local values, so a test run needs a switch
# that beats it for that run only.
import gui  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402


class FakeConfig:
    def __init__(self, values):
        self._values = values

    def get(self, path, default=None):
        return self._values.get(path, default)


check("no switch, no test channel", gui.realtime_channel_override(["gui.py"]) is None)
check("--realtime-channel names the test channel",
      gui.realtime_channel_override(["gui.py", "--realtime-channel", "scdashboard-test"]) == "scdashboard-test")
check("the switch without a name is ignored",
      gui.realtime_channel_override(["gui.py", "--realtime-channel"]) is None
      and gui.realtime_channel_override(["gui.py", "--realtime-channel", "--other"]) is None)
group = FakeConfig({"realtime.channel": "scdashboard"})
switched = RealtimeBridge(MessageBus(), group, channel_override="scdashboard-test")
check("the test channel wins over the group's channel", switched._channel_name == "scdashboard-test")
switched._load_settings()  # every session start re-reads the settings
check("and keeps winning when the settings are re-read", switched._channel_name == "scdashboard-test")
check("without the switch the group's channel stays",
      RealtimeBridge(MessageBus(), group)._channel_name == "scdashboard")

# 2. the tester keeps any number of fake pilots changing ---------------------------
# 2026-12-19 (user): "un script que mantenga la ilusión de 2 pilotos (cualquier
# número de pilotos) conectados en shards iguales o diferentes haciendo
# cambios fake que se vean en nuestro cliente".
import realtime_tester  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402

APP_SHARD = "ptu_use1b_13459838_010"
VOCABULARY = {"FLYING", "QUANTUM", "UNDER FIRE", "MISSILE", "LANDED", "ON FOOT", "SEATED", "DISABLED", "DOWN"}
five = realtime_tester.pilot_states(5, t=0.0, shard_mode="mixed", app_shard=APP_SHARD)
check("any number of pilots, each with a handle of its own",
      len(five) == 5 and len({handle for handle, _ in five}) == 5)
rows = [participant_from_envelope(handle, state) for handle, state in five]
accepted = (all(row["status"] in VOCABULARY and row["location"] and row["shard"] for row in rows)
            and all(row["status"] == state["status"] and row["location"] == state["location"]
                    for row, (_, state) in zip(rows, five)))
check("every pilot sends a row the app takes as sent", accepted, "" if accepted else rows)
later = realtime_tester.pilot_states(5, t=37.0, shard_mode="mixed", app_shard=APP_SHARD)
check("the pilots keep changing over time", five != later)
statuses = {state["status"] for t in range(0, 120, 3)
            for _, state in realtime_tester.pilot_states(4, t=float(t), shard_mode="mixed", app_shard=APP_SHARD)}
check("over two minutes they go through combat, quantum, landing and on foot",
      {"UNDER FIRE", "MISSILE", "QUANTUM", "LANDED", "ON FOOT", "FLYING"} <= statuses)
same = realtime_tester.pilot_states(3, t=0.0, shard_mode="same", app_shard=APP_SHARD)
different = realtime_tester.pilot_states(3, t=0.0, shard_mode="different", app_shard=APP_SHARD)
mixed = realtime_tester.pilot_states(4, t=0.0, shard_mode="mixed", app_shard=APP_SHARD)
check("same: every pilot on the app's shard", {state["shard"] for _, state in same} == {APP_SHARD})
check("different: each pilot on a shard of its own, none the app's",
      len({state["shard"] for _, state in different}) == 3
      and APP_SHARD not in {state["shard"] for _, state in different})
check("mixed: some on the app's shard, some elsewhere",
      APP_SHARD in {state["shard"] for _, state in mixed} and len({state["shard"] for _, state in mixed}) > 1)
check("before the app is heard, 'same' uses a LIVE-style shard",
      realtime_tester.pilot_states(1, t=0.0, shard_mode="same", app_shard="")[0][1]["shard"].startswith("pub_"))

# 3. the tester never runs on the group's channel ----------------------------------
check("the group's channel is refused", realtime_tester.refuse_channel("scdashboard", "scdashboard") != "")
check("a renamed group channel is refused too", realtime_tester.refuse_channel("wing-ops", "wing-ops") != "")
check("the template's default channel is refused whatever the group uses",
      realtime_tester.refuse_channel("scdashboard", "wing-ops") != "")
check("a private test channel is allowed", realtime_tester.refuse_channel("scdashboard-test", "scdashboard") == "")

# 4. what the tester reports about the app never fails on odd messages -------------
heard = realtime_tester.parse_broadcast({"payload": {"username": "Nachito", "event_data": {
    "type": "player_state", "status": "FLYING", "location": "Nyx", "shard": APP_SHARD, "hull": 0.9}}})
check("a broadcast from the app is read",
      heard == {"sender": "Nachito", "type": "player_state", "status": "FLYING", "location": "Nyx",
                "shard": APP_SHARD, "hull": 0.9, "combat": None, "text": None}, heard)
fight = {"mode": "SCM", "speed": 214, "boost": 0.31, "cm": [6, 2], "alarms": [["shld", "major"]], "hit": 0, "lock": True}
heard = realtime_tester.parse_broadcast({"payload": {"username": "Nachito", "event_data": {
    "type": "player_state", "status": "UNDER FIRE", "combat": fight}}})
check("and so is how its ship is holding up", heard is not None and heard.get("combat") == fight, heard)
check("odd messages read as None, never raise",
      all(realtime_tester.parse_broadcast(odd) is None
          for odd in ("x", {"payload": "x"}, {"payload": {"event_data": []}}, {"payload": {"username": ["x"]}})))

heard = realtime_tester.parse_broadcast({"payload": {"username": "Nachito", "event_data": {"type": "chat", "id": "0a1b2c3d", "text": "hello all"}}})
check("what the player says in the chat is read, and printed as said", heard is not None and heard["text"] == "hello all"
      and realtime_tester.printed(heard) == "<- Nachito says: hello all", heard)
check("... and their state as before", realtime_tester.printed({"sender": "Nachito", "type": "player_state", "status": "FLYING", "location": "Nyx", "shard": "x",
                                                                "hull": 0.9, "combat": None, "text": None})
      == "<- Nachito: player_state status=FLYING location='Nyx' shard=x hull=0.9")

# 5. the pilots talk ------------------------------------------------------------------
# 2026-12-25: the chat needs somebody at the other side.
from helpers.realtime.chat import TEXT_MAX, clean  # noqa: E402

said = {index: [(second, words) for second in range(600) for words in [realtime_tester.pilot_words(index, second)] if words] for index in range(realtime_tester.MAX_PILOTS)}
gaps = {b[0] - a[0] for talk in said.values() for a, b in zip(talk, talk[1:])}
check("each pilot says something every 20 to 40 s", bool(gaps) and 20 <= min(gaps) and max(gaps) <= 40 and all(talk[0][0] <= 40 for talk in said.values()), gaps)
moments = [second for talk in said.values() for second, _words in talk]
check("never two of them in the same second", len(moments) == len(set(moments)), len(moments) - len(set(moments)))
words = {text for talk in said.values() for _second, text in talk}
check("the group takes every word as it is", all(clean(text) == text for text in words), [text for text in words if clean(text) != text])
check("there is one as long as they can be, one with accents, and they do not repeat themselves", max(map(len, words)) == TEXT_MAX
      and any(not text.isascii() for text in words) and all(a[1] != b[1] for talk in said.values() for a, b in zip(talk, talk[1:])), sorted(map(len, words)))
first = {words for talk in list(said.values())[:2] for _second, words in talk[:12]}
check("with two pilots all of it is seen in a few minutes", first == words, words - first)

# 6. the pilots go through all the PVP overlay can show ------------------------------
# 2026-12-25: nobody can order a fight, so the invented pilots have one. With five of
# them each shows one case: a ship under fire, a ship in NAV, somebody on foot without
# air, a gunner in somebody else's turret, and an app older than the PVP mode.
TWO_MINUTES = [t / 2 for t in range(240)]
sent = {}  # handle -> everything it sent in two minutes
for t in TWO_MINUTES:
    for handle, state in realtime_tester.pilot_states(5, t=t, shard_mode="same", app_shard=APP_SHARD):
        sent.setdefault(handle, []).append(state)


def pilots_with(case):
    """The pilots that show this at some moment of the two minutes."""
    return {handle for handle, states in sent.items() if any(case(state, state.get("combat") or {}) for state in states)}


cases = {
    "a ship under fire, with the side hit and its alarms":
        pilots_with(lambda state, combat: state["cls"] and state["status"] == "UNDER FIRE"
                    and combat.get("hit") in (0, 1, 2, 3) and combat.get("alarms")),
    "a ship in NAV, on the move":
        pilots_with(lambda state, combat: state["cls"] and combat.get("mode") == "NAV" and combat.get("speed", 0) > 0),
    "somebody on foot without air":
        pilots_with(lambda state, combat: state["status"] == "ON FOOT" and combat.get("air") is False),
    "a gunner, seated, without a ship of their own":
        pilots_with(lambda state, combat: not state["cls"] and state["status"] == "SEATED"
                    and combat.get("crew") == "Gunner"),
    "an older app, that never says how its pilot is holding up":
        {handle for handle, states in sent.items() if not any("combat" in state for state in states)},
}
for case, pilots in cases.items():
    check(f"among five pilots there is {case}", bool(pilots))
check("each case has a pilot of its own",
      len(set().union(*cases.values())) == 5 and all(len(pilots) == 1 for pilots in cases.values()),
      {case[:24]: sorted(pilots) for case, pilots in cases.items()})

everything = [(handle, state) for handle, states in sent.items() for state in states]
check("what they send is plain JSON", all(json.loads(json.dumps(state)) == state for _, state in everything))
fights = [(handle, state) for handle, state in everything if "combat" in state]


def as_taken(combat):
    """What the app must make of it: the same, with its pairs as tuples."""
    pairs = {"cm": tuple(combat["cm"]), "alarms": [tuple(alarm) for alarm in combat["alarms"]]} if "cm" in combat else {}
    return {**combat, **pairs}


try:
    odd = [(handle, state["combat"]) for handle, state in fights
           if participant_from_envelope(handle, state)["combat"] != as_taken(state["combat"])]
    check("the app takes all of it as it was sent", bool(fights) and not odd, odd[:2])
except Exception as exc:  # reported, never a traceback
    check("the app takes all of it as it was sent", False, f"{type(exc).__name__}: {exc}")

ships = [(state["status"], state["combat"]) for _, state in fights if state["cls"]]
people = [state["combat"] for _, state in fights if not state["cls"]]
check("quantum is quantum in the status and in the mode",
      any(status == "QUANTUM" for status, _ in ships)
      and all((status == "QUANTUM") == (combat.get("mode") == "QT") for status, combat in ships))
down = [state["faces"] for _, state in everything if state["cls"]
        and (state["status"] == "QUANTUM" or (state.get("combat") or {}).get("mode") in ("NAV", "QT"))]
check("in NAV and in quantum the shields are down, as in the game", bool(down) and not any(map(any, down)), [faces for faces in down if any(faces)][:3])
check("and in SCM they are up, more or less", all(any(state["faces"]) for _, state in fights if state["combat"].get("mode") == "SCM"))
check("a landed ship does not move",
      any(status == "LANDED" for status, _ in ships)
      and all(combat.get("speed") == 0 for status, combat in ships if status == "LANDED"))
check("only a ship under fire, or with a missile coming, is hit",
      all(status in ("UNDER FIRE", "MISSILE") for status, combat in ships if combat.get("hit") is not None))
# 2026-12-25: somebody has the fighter targeted before the first shot, and until the last.
check("every ship says whether somebody has it targeted", bool(ships) and all(combat.get("lock") in (True, False) for _, combat in ships),
      [combat for _, combat in ships if combat.get("lock") not in (True, False)][:2])
before = [(then["status"], now["status"]) for states in sent.values() for then, now in zip(states, states[1:])
          if (then.get("combat") or {}).get("lock") is True]
check("the fighter is targeted while it still flies, and then come the shots", ("FLYING", "UNDER FIRE") in before, sorted(set(before)))
check("... all the time that it is under fire or a missile comes",
      all(combat.get("lock") is True for status, combat in ships if status in ("UNDER FIRE", "MISSILE")))
check("... and neither in quantum nor landed; nobody has the hauler targeted",
      not [status for status, combat in ships if combat.get("lock") and status not in ("FLYING", "UNDER FIRE", "MISSILE")]
      and len({handle for handle, state in fights if state["combat"].get("lock")}) == 1)
check("... but not always while it flies", {combat.get("lock") for status, combat in ships if status == "FLYING" and combat["mode"] == "SCM"} == {True, False})
levels = {level for _, combat in ships for _, level in combat.get("alarms", [])}
check("systems fail a little and fail badly, and there are ships with none failing",
      levels == {"minor", "major"} and any(combat.get("alarms") == [] for _, combat in ships), levels)
decoys = [combat["cm"][0] for _, combat in ships if combat.get("cm")]
boosts = [combat["boost"] for _, combat in ships if "boost" in combat]
check("countermeasures and boost run low, and there are ships with plenty",
      bool(decoys) and min(decoys) <= 8 < max(decoys) and bool(boosts) and min(boosts) < 0.35 < max(boosts),
      (decoys and (min(decoys), max(decoys)), boosts and (min(boosts), max(boosts))))
stocks = {handle: [state["combat"]["cm"] for state in states if state.get("combat") and state["cls"]]
          for handle, states in sent.items()}
stocks = {handle: cms for handle, cms in stocks.items() if cms}
check("countermeasures are spent, never found one by one: they only come back all at once",
      len(stocks) == 2 and all(now[kind] <= before[kind] or now == cms[0] for cms in stocks.values()
                               for before, now in zip(cms, cms[1:]) for kind in (0, 1)))
check("a ship that nobody shoots at keeps some", all(min(cms)[0] > 0 for cms in stocks.values()), {h: min(c) for h, c in stocks.items()})
check("people breathe or not, and float in space at times",
      {combat.get("air") for combat in people} == {True, False} and {combat.get("eva") for combat in people} == {True, False})

broken = [bad["event_data"] for bad in realtime_tester.malformed_payloads("TestPilot_1")
          if isinstance(bad["event_data"], dict) and isinstance(bad["event_data"].get("combat"), dict)]
try:
    taken = [participant_from_envelope("TestPilot_1", bad) for bad in broken]
    check("the broken broadcasts bring a broken fight too, in a ship, and the app cleans it",
          bool(taken) and all(row["ship"] and row["combat"] == {"mode": "", "speed": 0, "boost": 0.0, "cm": (0, 0),
                                                                "alarms": [], "hit": None, "lock": False} for row in taken), taken)
except Exception as exc:  # reported, never a traceback
    check("the broken broadcasts bring a broken fight too, in a ship, and the app cleans it", False,
          f"{type(exc).__name__}: {exc}")

# 7. pilots that follow the orders of a group ------------------------------------------------------
# 2026-12-25: whoever directs a group needs somebody to direct. They join a private group for orders
# with its password, and say how far from its moment they did each one.
from helpers.realtime.groups import GroupInfo  # noqa: E402
from helpers.realtime.orders import Order, follower_id, new_keys, signed  # noqa: E402

groups = {name: GroupInfo(name[:2], name, private, permanent, 3, orders) for name, private, permanent, orders in (
    ("Everyone", False, True, False), ("Night Ops", True, False, True), ("Parade", False, False, True), ("Convoy", True, False, False), ("Old", True, False, None))}
got = {name: realtime_tester.refuse_group(groups.get(name), name) for name in (*groups, "Nobody's")}
check("only a private group made for orders takes invented pilots", got["Night Ops"] == "" and all(got[name] for name in got if name != "Night Ops"), got)
check("... and each refusal says why", "Everyone" in got["Everyone"] and "public" in got["Parade"] and "orders" in got["Convoy"] and "orders" in got["Old"] and "no group" in got["Nobody's"], got)
check("a group is found by its name, whatever the letter case", realtime_tester.find_group(list(groups.values()), " night OPS ") is groups["Night Ops"] and realtime_tester.find_group(list(groups.values()), "night") is None)


class Clock:
    """The server's time, that moves when the check says."""

    def __init__(self):
        self.ms, self.error_ms = 1_798_000_000_000.0, 12.0

    def now_ms(self):
        return self.ms

    def measure(self, _ask, tries=8):
        return True


private, public = new_keys()
clock = Clock()
followers = [realtime_tester.Follower(f"TestPilot_{n}", f"{n:032x}", groups["Night Ops"], public, None, in_ship=n != 2, clock=lambda: clock, threads=False) for n in (1, 2, 3)]
line = ("c" * 8, *(follower_id(f"{n:032x}", groups["Night Ops"].id) for n in (1, 2, 3)))


def give(number, kind="press", action="emote_salute", **more):
    event = signed(Order(f"{number:08x}", groups["Night Ops"].id, "Ana", int(clock.ms) + 1500, kind, line, action if kind == "press" else "", **more), private)
    for follower in followers:
        follower.hear(event)


def run(ms, late=0):
    """The time goes by; each look is `late` ms after what it should."""
    said = []
    for _ in range(ms // 100):
        clock.ms += 100
        for follower in followers:
            clock.ms += late
            follower.desk.step()
            clock.ms -= late
            said += follower.report()
    return said


check("they follow from the start, and say so with their state", [follower.told().get("follow") for follower in followers] == list(line[1:]), [follower.told() for follower in followers])
give(1, step_ms=500)
said = run(4000, late=7)
check("an order: each says what it pressed, with its number, and how far from its moment", sorted(said) == [f"TestPilot_{n} (number {n + 1}): Emote salute, 7 ms from its moment" for n in (1, 2, 3)], said)
check("... and tells it to who gave it", [follower.told()["did"] for follower in followers] == [[["00000001", "OK"]]] * 3, [follower.told() for follower in followers])
give(2, "blink", step_ms=500, seconds=5)
said = run(8000)
check("a rhythm: how many times, and the worst of them", sorted(said) == ["TestPilot_1 (number 2): Lights: blink, 11 presses, 0 ms from their moment at most", "TestPilot_2 (number 3): Lights: blink, 10 presses, 0 ms from their moment at most",
                                                                           "TestPilot_3 (number 4): Lights: blink, 11 presses, 0 ms from their moment at most"], said)
give(3, "run", step_ms=1000, seconds=1)
said = run(4000)
check("one with no part in it says so", "TestPilot_2 (number 3): Lights: run, nothing to press" in said, said)
forged = signed(Order("0000000f", groups["Night Ops"].id, "Mallory", int(clock.ms) + 1500, "press", line, "emote_salute"), new_keys()[0])
for follower in followers:
    follower.hear(forged)
check("an order that is not the creator's says nothing", run(3000) == [])
for follower in followers:
    follower.close()
check("they leave nothing behind", all(follower.told() == {} for follower in followers))

import time  # noqa: E402
import types  # noqa: E402

from helpers.core import config_utils, shared_config  # noqa: E402
from helpers.realtime.groups import HEARTBEAT_S  # noqa: E402

beats = []
joined = object.__new__(realtime_tester.Joined)  # its beat only
joined._api = types.SimpleNamespace(heartbeat=lambda *whom: beats.append(whom) or True)
joined.group, joined.members = types.SimpleNamespace(id="g"), {"TestPilot_1": "m1"}
joined._beat = time.monotonic() - HEARTBEAT_S + 1
early = joined.beat(), len(beats)
joined._beat = time.monotonic() - HEARTBEAT_S
check("in a group they say that they are there as often as the app, and no more", (early, joined.beat(), len(beats)) == ((True, 0), True, 1), (early, beats))


class Given:
    """The app's configuration, with a server of those."""

    def __init__(self, url):
        self.values = {"realtime.server_url": url, "realtime.server_key": "scd_x"}

    def get(self, path, default=None):
        return self.values.get(path, default)


asked, real = [], (config_utils.ConfigManager.get_instance, shared_config.fetch_shared)
shared_config.fetch_shared = lambda url, key, *rest: asked.append(url) or {}
try:
    got = []
    for url in ("http://server.example.dev", "https://server.example.dev"):
        config_utils.ConfigManager.get_instance = lambda url=url: Given(url)
        got.append(realtime_tester.load_settings())
finally:
    config_utils.ConfigManager.get_instance, shared_config.fetch_shared = real
check("the key goes to no address that the app would not use", [(one["url"], one["key"]) for one in got] == [("", ""), ("https://server.example.dev", "scd_x")]
      and asked == ["https://server.example.dev"], (asked, [one["url"] for one in got]))

# --places: the pilots are somewhere on a planet, so that the map can be tried alone (2026-12-27) ---------------
import json as _json  # noqa: E402
import tempfile as _tempfile  # noqa: E402

from helpers.atlas.spots import Finder  # noqa: E402
from helpers.realtime.pace import urgent  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from small_atlas import BODIES, NAMED  # noqa: E402

if not hasattr(realtime_tester, "planet_from"):
    check("the tester knows of places", False, "no planet_from()")
else:
    def no_planet(file, planet=""):
        """Why the pilots are on no planet of that atlas, or "" when they are."""
        try:
            realtime_tester.planet_from(file, planet)
        except ValueError as exc:
            return str(exc)
        return ""

    with _tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "LIVE.json"
        named = [*NAMED, *(("", f"Town {n}", "Nyx1", (100.0 * n - 450.0, 890.0 - 10 * n, 3.0 * n)) for n in range(9))]
        file.write_text(_json.dumps({"version": 1, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [[*body, "", None] for body in BODIES],
                                     "places": [[ident, name, "Site", "", body, *km, ""] for ident, name, body, km in named]}), encoding="utf-8")
        places, called = realtime_tester.planet_from(file)
        check("the places are of one planet, the one that has most, and each has a name of its own", {spot.body for spot in places} == {"Nyx1"} and len({spot.name for spot in places}) == len(places) >= 9
              and not [spot for spot in places if spot.name in ("Derelict Outpost", "Survey Site")] and all(spot.km for spot in places), places[:3])
        check("... or of the planet that one asks for", {spot.body for spot in realtime_tester.planet_from(file, "Stanton2b")[0]} == {"Stanton2b"})
        check("... called as the game calls it to who is there, and not by its id", (called, realtime_tester.planet_from(file, "Stanton2b")[1]) == ("Nyx \u203a Nyx I", "Stanton \u203a Daymar"), called)
        check("without an atlas it says who makes it", "none.json" in no_planet(Path(folder) / "none.json") and "the app makes it" in no_planet(Path(folder) / "none.json"), no_planet(Path(folder) / "none.json"))
        check("with a planet that is not there, or that has no places, it says which have some", all("Nyx1 (Nyx I), Stanton1 (Hurston), Stanton2b (Daymar)" in no_planet(file, planet) and "Fuego" not in no_planet(file, planet)
              for planet in ("Mars", "Pyro5e")), no_planet(file, "Mars"))
        began = 1_800_000_000.0

        def rows(t, count=5):
            return [participant_from_envelope(handle, _json.loads(_json.dumps(state))) for handle, state in realtime_tester.pilot_states(count, t, places=places, began=began, planet=called)]
        real_time, realtime_tester.time.time = realtime_tester.time.time, lambda: began + 500
        try:
            seen = [rows(float(t)) for t in range(0, 200, 3)]
        finally:
            realtime_tester.time.time = real_time
        flat = [row for one in seen for row in one]
        check("the app reads where they are and where their contracts are, on that planet", all(row["spot"] is None or row["spot"] in places for row in flat) and any(row["spot"] for row in flat) and
              all(row["goal"] is None or row["goal"] in places for row in flat) and sum(row["goal"] is not None for row in flat) > len(flat) / 2, flat[0]["spot"])
        check("... each at a place of their own", len({one[n]["spot"].name for one in seen[:1] for n in range(5) if one[n]["spot"]}) >= 3)
        said = {(row["status"] == "QUANTUM", row["location"]) for row in flat if row["handle"] != "TestPilot_5"}
        check("their location is that planet's, or the system alone in quantum travel, and the older app keeps its own", said == {(False, "Nyx \u203a Nyx I"), (True, "Nyx")} and seen[0][4]["location"] == "ArcCorp \u203a Area18", said)
        check("one in quantum travel is nowhere", all(row["spot"] is None for row in flat if row["status"] == "QUANTUM") and any(row["status"] == "QUANTUM" for row in flat))
        check("the place of the contract is in its objective, as in the game", all(row["goal"].name in row["mission"][1] for row in flat if row["goal"] and row["mission"]))
        meets = [[row["meet"] for row in one if row["meet"]] for one in seen]
        check("after some seconds one calls a meeting, and another one a minute later", meets[0] == [] and 2 <= len(dict.fromkeys(meet for one in meets for meet in one)) <= 5 and max(map(len, meets)) == 1,
              [len(one) for one in meets])
        moments = {meet.spot.name: {other.at for one in meets for other in one if other.spot == meet.spot and abs(other.at - meet.at) < 1} for one in meets for meet in one}
        check("... with the moment that it was called, the same in every state", all(len(times) == 1 for times in moments.values()) and all(began < at < began + 200 for times in moments.values() for at in times), moments)
        plain = realtime_tester.pilot_states(5, 60.0)
        check("without places they say nothing of them, as today", all(not {"spot", "goal", "meet"} & set(state) for _handle, state in plain))
        late = realtime_tester.pilot_states(5, 100.0, places=places, began=began)
        check("the app that is older than the maps says nothing of them", any(not {"spot", "goal", "meet"} & set(state) for _handle, state in late))
        first, then = (dict(realtime_tester.pilot_states(5, t, places=places, began=began)) for t in (1.0, 199.0))
        check("a meeting goes at once, as in the app", any(urgent({**then[handle], "meet": None}, then[handle]) for handle in then if then[handle].get("meet")) or not any(state.get("meet") for state in then.values()))

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
