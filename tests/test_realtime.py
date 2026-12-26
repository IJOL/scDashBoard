r"""Tests for the realtime bridge and what it carries.

Run from the project root:  .venv\Scripts\python.exe tests\test_realtime.py

No network and no window: a bridge with no server, the own-state payload and what is read
of the others', the library's own receive loop through a made-up socket, and the group a
session goes to.
"""

import base64
import json
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

# Never the settings of whoever runs this: with a compact overlay in theirs, a check of its height failed.
_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"

from helpers.overlay.state import Tracker  # noqa: E402
from helpers.realtime.payload import (  # noqa: E402
    merge_participants,
    participant_from_envelope,
    participant_status,
    player_state_payload,
)

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


# 1. (the connection itself: tests/test_connection_text.py)

# 2. own-state payload and participant rows -----------------------------------

def frame(**overrides):
    base = {
        "header": {"sequence": "1"},
        "game": {"state": "GAME_STATE_IN_GAME",
                 "debug": {"shard_name": "Cato", "shard_id": "shard-1"}},
        "actor": {
            "vitals": {"health": {"current": 100.0}},
            "state": {
                "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED",
                "player_name": "Nachito",
                "tracked_contract": {
                    "revision": 1,
                    "details": {
                        "title": "A Chance to Impress",
                        "current_objective": {"text": "Go to Glaciem Ring"},
                        "objectives_completed": 1,
                        "objectives_total": 3,
                    },
                },
            },
        },
        "vehicle": {
            "state": {
                "name": "RSI Constellation Taurus GS",
                "class_name": "RSI_Constellation_Taurus_GS",
                "health": 0.85,
                "shields": {"level": 0.9, "faces": [0.9, 0.8, 1.0, 0.7]},
                "power": {"powerplants": True, "shield_generators": True},
                "annunciators": {"pwr": "ANNUNCIATOR_STATE_NOMINAL"},
                "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"},
                "flight": {
                    "state": {"is_landed": False},
                    "instruments": {"speed": 120.0, "hydrogen_fuel": 0.8},
                },
            },
        },
    }
    for key, value in overrides.items():
        base[key] = value
    return base


state = Tracker().update(frame(), 1.0)
payload_out = player_state_payload(state, "Nachito")
check("payload status and shape",
      payload_out["type"] == "player_state" and payload_out["handle"] == "Nachito"
      and payload_out["status"] == "FLYING" and payload_out["cls"] == "RSI_Constellation_Taurus_GS")
check("payload carries the shard", payload_out["shard"] == "Cato")
check("payload mission pair is title > last open objective",
      payload_out["mission"] == ["A Chance to Impress", "Go to Glaciem Ring"])
check("payload faces rounded", payload_out["faces"] == [0.9, 0.8, 1.0, 0.7])

row = participant_from_envelope("IronMike", payload_out)
check("envelope rebuilds the panel row",
      row["handle"] == "IronMike" and row["ship"] == "CONSTELLATION TAURUS"
      and row["status"] == "FLYING" and row["hull"] == 0.85
      and row["faces"] == [0.9, 0.8, 1.0, 0.7] and row["health"] == payload_out["health"] > 0
      and row["mission"] == ("A Chance to Impress", "Go to Glaciem Ring")
      and row["shard"] == "Cato")

check("no mission broadcasts None",
      player_state_payload(Tracker().update(frame(actor={"vitals": {"health": {"current": 100.0}},
                                                        "state": {"player_name": "X"}}), 1.0), "X")["mission"] is None)


# 3. status vocabulary ---------------------------------------------------------

def status_of(**frame_overrides):
    return participant_status(Tracker().update(frame(**frame_overrides), 1.0))


check("dead is DOWN", status_of(actor={"vitals": {"health": {"current": 0.0}}, "state": frame()["actor"]["state"]}) == "DOWN")
walking = dict(frame()["actor"], state=dict(frame()["actor"]["state"], locomotion="ACTOR_LOCOMOTION_STATE_ON_FOOT"))
check("no ship is ON FOOT",
      status_of(vehicle=None, actor=walking) == "ON FOOT")
check("plant off is DISABLED",
      status_of(vehicle={"state": dict(frame()["vehicle"]["state"], power={"powerplants": False})}) == "DISABLED")
check("hit annunciator major is UNDER FIRE",
      status_of(vehicle={"state": dict(frame()["vehicle"]["state"],
                                       annunciators={"hit": "ANNUNCIATOR_STATE_MAJOR_FLASHING"})}) == "UNDER FIRE")
check("quantum travel is QUANTUM",
      status_of(vehicle={"state": dict(frame()["vehicle"]["state"],
                                       quantum_travel={"state": "QUANTUM_TRAVEL_STATE_TRAVELING"})}) == "QUANTUM")
check("landed is LANDED",
      status_of(vehicle={"state": dict(frame()["vehicle"]["state"],
                                       flight={"state": {"is_landed": True},
                                               "instruments": frame()["vehicle"]["state"]["flight"]["instruments"]})}) == "LANDED")
check("a missile warning is MISSILE, above UNDER FIRE",
      status_of(vehicle={"state": dict(frame()["vehicle"]["state"],
                                       annunciators={"misl": "ANNUNCIATOR_STATE_MAJOR_FLASHING",
                                                     "hit": "ANNUNCIATOR_STATE_MAJOR_FLASHING"})}) == "MISSILE")

# The main menu and the loading screen are not a death (2026-12-21, user): the game
# sends no actor there (5.0 capture), and the group saw DOWN in red.
MENU_FRAME = {"header": {"sequence": "1"},
              "game": {"state": "GAME_STATE_FRONT_END", "game_mode": "SC_Frontend", "debug": {"shard_id": "local_shard"}}}
LOADING_FRAME = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_LOADING", "debug": {"shard_id": "local_shard"}}}
menu_status = participant_status(Tracker().update(MENU_FRAME, 1.0))
check("at the main menu the group sees MENU, not DOWN", menu_status == "MENU", menu_status)
loading_status = participant_status(Tracker().update(LOADING_FRAME, 1.0))
check("on the loading screen the group sees LOADING", loading_status == "LOADING", loading_status)
check("a real death in game is still DOWN",
      status_of(actor={"vitals": {}, "state": frame()["actor"]["state"]}) == "DOWN")
menu_payload = player_state_payload(Tracker().update(MENU_FRAME, 1.0), "Nachito")
check("the broadcast at the main menu says MENU", menu_payload["status"] == "MENU", menu_payload["status"])

# Final review: at the menu the game's shard is only local_shard; broadcast, it showed
# in amber on every in-game friend's overlay ("on another shard") — the very signal
# the user asked to replace. It is nobody's shard: not kept, not sent, and dropped on
# arrival from a peer still on v0.1.2 (which sends DOWN and local_shard at the menu).
check("at the menu no shard is broadcast (local_shard is nobody's shard)",
      menu_payload["shard"] == "", menu_payload["shard"])
old_peer_row = participant_from_envelope("Old", dict(menu_payload, status="DOWN", shard="local_shard"))
check("a v0.1.2 peer's local_shard is dropped on arrival", old_peer_row["shard"] == "", old_peer_row["shard"])
joining = Tracker()
joining.update(LOADING_FRAME, 1.0)
joined = joining.update({"header": {"sequence": "2"},
                         "game": {"state": "GAME_STATE_LOADING", "debug": {"shard_id": "pub_euw1b_13459838_230"}}}, 1.1)
joined_shard = player_state_payload(joined, "Nachito")["shard"]
check("while loading into the PU the real shard is kept and sent", joined_shard == "pub_euw1b_13459838_230",
      joined_shard)

# 3b. location, CrimeStat and armistice travel with the player state ----------------

LOC = {"hierarchy": [{"name": "nyx", "display_name": "Nyx System"}, {"display_name": "Nyx"},
                     {"display_name": "People's Service Station Alpha"}], "armistice_zone": True}
located = Tracker().update(frame(actor={"vitals": {"health": {"current": 100.0}},
                                        "state": dict(frame()["actor"]["state"], location=LOC, crime_stat=2)}), 1.0)
sent = player_state_payload(located, "Nachito")
check("payload carries location, crime stat and armistice",
      sent["location"] == "Nyx › People's Service Station Alpha" and sent["crime_stat"] == 2 and sent["armistice"] is True)
row2 = participant_from_envelope("IronMike", sent)
check("the row is rebuilt with location, crime stat and armistice",
      row2["location"] == "Nyx › People's Service Station Alpha" and row2["crime_stat"] == 2 and row2["armistice"] is True)
old = participant_from_envelope("Old", {"type": "player_state", "status": "FLYING"})
check("an old client's row gets safe defaults",
      old["location"] == "" and old["crime_stat"] == 0 and old["armistice"] is False)
check("an ill-typed crime stat is 0",
      participant_from_envelope("X", {"crime_stat": "x"})["crime_stat"] == 0
      and participant_from_envelope("X", {"crime_stat": -3})["crime_stat"] == 0
      and participant_from_envelope("X", {"crime_stat": 2.0})["crime_stat"] == 2)
check("only a real true is armistice", participant_from_envelope("X", {"armistice": "false"})["armistice"] is False)
check("a non-text location is ignored", participant_from_envelope("X", {"location": ["a"]})["location"] == "")

# 3c. a peer's texts become one bounded line, whatever the peer sends ------------
# Each peer row is ONE overlay line. A value that is not text, has line
# breaks, or runs for thousands of characters must not crash the redraw,
# spill into the next row, or stall the wx main loop (final review of
# 2026-12-19, findings 1 and 2). 120 characters is the cap: far more than
# any column shows.

PEER_CAP = 120


def peer_row(handle="Peer", **event_data):
    """The row rebuilt from one received player_state, or the error it raised."""
    try:
        return participant_from_envelope(handle, dict(event_data, type="player_state"))
    except Exception as exc:  # reported by the checks below
        return {"error": repr(exc)}


def check_peer(name, cond, rows):
    """check() that prints the offending rows only when it fails."""
    check(name, cond, "" if cond else rows)


non_text = [5, ["a"], {"id": "x"}, True]
check_peer("a non-text shard becomes empty",
           all(peer_row(shard=value).get("shard") == "" for value in non_text),
           [peer_row(shard=value) for value in non_text])
check_peer("a non-text ship class or status does not break the row",
           peer_row(cls=5).get("ship") == "" and peer_row(status=["x"]).get("status") == "FLYING",
           [peer_row(cls=5), peer_row(status=["x"])])
broken = peer_row("Bad\nName", location="Nyx\n› Levski", status="UNDER\nFIRE",
                  shard="pub_euw1b_1\n_2", mission=["Title\nline two", "Go\tthere\r\n"])
check_peer("line breaks and tabs collapse to single spaces",
           broken.get("handle") == "Bad Name" and broken.get("location") == "Nyx › Levski"
           and broken.get("status") == "UNDER FIRE" and broken.get("shard") == "pub_euw1b_1 _2"
           and broken.get("mission") == ("Title line two", "Go there"), broken)
huge = peer_row("H" * 5000, location="L" * 12000, mission=["T" * 12000, "O" * 12000])
check_peer("peer texts are capped at 120 characters",
           len(huge.get("location", "")) == PEER_CAP and len(huge.get("handle", "")) == PEER_CAP
           and [len(text) for text in huge.get("mission") or ()] == [PEER_CAP, PEER_CAP],
           {key: len(value) if isinstance(value, str) else value for key, value in huge.items()
            if key in ("location", "handle", "error")})
check_peer("a malformed mission is dropped or completed, never a crash",
           peer_row(mission="text").get("mission") is None
           and peer_row(mission=[5, 6]).get("mission") is None
           and peer_row(mission=["Only a title"]).get("mission") == ("Only a title", ""),
           [peer_row(mission="text"), peer_row(mission=[5, 6]), peer_row(mission=["Only a title"])])
check_peer("a non-text handle reads as Unknown", peer_row(7).get("handle") == "Unknown", peer_row(7))

# 3d. a peer's numbers are validated and kept in range ----------------------------
# A value that is not a number, not finite, or out of range must neither
# raise (realtime runs the callback inside its receive loop: one exception
# stops every later broadcast) nor draw outside its bar or column.

junk = peer_row(faces="abc", hull="x", health=[1])
check_peer("non-numbers read as empty, not an error",
           junk.get("faces") == [] and junk.get("hull") == 0.0 and junk.get("health") == 0.0, junk)
mixed = peer_row(faces=[0.5, "x", None, True, 2.0, -1.0, float("nan")])
check_peer("each shield face is a number in 0..1",
           mixed.get("faces") == [0.5, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0], mixed)
check_peer("at most 8 shield faces are kept",
           len(peer_row(faces=[1.0] * 1000).get("faces") or []) == 8, peer_row(faces=[1.0] * 3).get("faces"))
ranges = [peer_row(hull=1.7, health=250), peer_row(hull=-0.2, health=-5),
          peer_row(hull=float("inf"), health=float("nan")), peer_row(hull=10 ** 400, health=True)]
check_peer("hull is clamped to 0..1 and health to 0..100",
           [(r.get("hull"), r.get("health")) for r in ranges]
           == [(1.0, 100.0), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0)], ranges)
check_peer("CrimeStat is capped at 9 and non-finite reads as 0",
           peer_row(crime_stat=10 ** 12).get("crime_stat") == 9
           and peer_row(crime_stat=float("inf")).get("crime_stat") == 0
           and peer_row(crime_stat=float("nan")).get("crime_stat") == 0
           and peer_row(crime_stat=5).get("crime_stat") == 5,
           [peer_row(crime_stat=v) for v in (10 ** 12, float("inf"), float("nan"), 5)])


# 4. the merge drops self, offline and stale rows ------------------------------

now = 1000.0
states = {
    "Nachito": (now - 1.0, {"handle": "Nachito"}),
    "IronMike": (now - 2.0, {"handle": "IronMike"}),
    "Vega": (now - 200.0, {"handle": "Vega"}),
}
rows = merge_participants(states, {"Nachito", "IronMike"}, now, 120.0, "Nachito")
check("merge keeps online fresh peers only", [r["handle"] for r in rows] == ["IronMike"])
rows = merge_participants(states, {"Vega"}, now, 120.0, "Nachito")
check("merge drops stale rows even when online", [r["handle"] for r in rows] == [])
rows = merge_participants(states, {"IronMike", "Vega"}, now, 250.0, "Nachito")
check("merge keeps rows within the window", [r["handle"] for r in rows] == ["IronMike", "Vega"])

# 5. peer silence (review item 14): a peer that left presence must never
#    trigger the stale reconnect, so the loop cannot reconnect forever.
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.realtime.bridge import RealtimeBridge  # noqa: E402


class FakeChannel:
    def __init__(self):
        self.presence = types.SimpleNamespace(state={})


bridge = RealtimeBridge(MessageBus())
bridge._handle = "me"
bridge._channel = FakeChannel()
t0 = time.monotonic()
bridge._on_broadcast({"payload": {"username": "peer", "event_data": {"type": "ping"}}})
bridge._on_presence()  # presence still empty: the peer ping is pruned at once
check("ping of a peer not in presence is pruned", bridge._last_ping == {})

bridge._channel.presence.state = {"me": [], "peer": []}
bridge._on_broadcast({"payload": {"username": "peer", "event_data": {"type": "ping"}}})
bridge._on_presence()
check("an online peer's ping counts toward silence",
      bridge._silence_exceeded(t0 + bridge._stale_after + 10))
bridge._channel.presence.state = {"me": []}  # the peer closed their app
bridge._on_presence()
check("a peer that left presence does not trigger a reconnect",
      not bridge._silence_exceeded(t0 + bridge._stale_after + 10))

# 5b. a malformed broadcast is dropped and reception goes on ---------------------
# realtime 2.34.3 calls the broadcast callback inside its receive loop
# (_listen -> channel._handle_message) with no try/except: one exception
# from _on_broadcast ends the loop, and no later broadcast arrives until
# the session reconnects. A broken or foreign client must not cause that.
import logging  # noqa: E402

drop_records = []


class DropHandler(logging.Handler):
    def emit(self, record):
        drop_records.append(record)


bridge_log = logging.getLogger("helpers.realtime.bridge")
drop_handler = DropHandler(level=logging.WARNING)
bridge_log.addHandler(drop_handler)
hardened = RealtimeBridge(MessageBus())
hardened._handle = "me"
malformed = [
    "not a dict",
    {"payload": "text"},
    {"payload": {"username": "P", "event_data": ["x"]}},
    {"payload": {"username": ["unhashable"], "event_data": {"type": "ping"}}},
    {"payload": {"username": {"x": 1}, "event_data": {"type": "player_state"}}},
    {"payload": {"username": "P", "event_data": {"type": "player_state", "faces": "abc", "hull": "x"}}},
]
escaped = []
for message in malformed:
    try:
        hardened._on_broadcast(message)
    except Exception as exc:  # what realtime's receive loop would die of
        escaped.append(f"{str(message)[:60]} -> {exc!r}")
check("a malformed broadcast never raises out of the callback", not escaped, escaped)
hardened._on_broadcast({"payload": {"username": "Good", "event_data": {"type": "player_state", "hull": 0.5}}})
check("the next good broadcast still lands",
      "Good" in hardened._states and hardened._states["Good"][1]["hull"] == 0.5)
bridge_log.removeHandler(drop_handler)
warnings = [r.getMessage() for r in drop_records if r.levelno >= logging.WARNING]
check("dropped broadcasts are logged once, not once per message",
      len(warnings) == 1, "" if len(warnings) == 1 else warnings)
# The table key must stay the raw handle: it is matched against the peer's
# presence key, which arrives unnormalized (a configured realtime.username
# may hold two spaces in a row). Only the drawn handle is normalized.
spaced = RealtimeBridge(MessageBus())
spaced._handle = "me"
spaced._channel = FakeChannel()
spaced._channel.presence.state = {"me": [], "Pepe  Navarro": []}
spaced._on_presence()
spaced._on_broadcast({"payload": {"username": "Pepe  Navarro", "event_data": {"type": "player_state"}}})
spaced_rows = merge_participants(spaced._states, spaced._online, time.monotonic(), 120.0, "me")
spaced_ok = [row["handle"] for row in spaced_rows] == ["Pepe Navarro"]
check("a handle with odd spacing still matches its presence key",
      spaced_ok, "" if spaced_ok else list(spaced._states))


# a session with no server, and the shared settings before each one ---------------------------

import asyncio  # noqa: E402

from helpers.realtime.bridge import PLAYER_STATE_TYPE  # noqa: E402


class FakeConfig:
    def __init__(self, values):
        self._values = values

    def get(self, path, default=None):
        return self._values.get(path, default)


class StatusBus:
    """Records what the bridge publishes; enough for _session's early exits."""

    def __init__(self, sink):
        self._sink = sink

    def publish(self, channel, content, *args, **kwargs):
        self._sink.append(content)

    def subscribe(self, *args, **kwargs):
        return None

    def unsubscribe(self, *args, **kwargs):
        pass


# 2.34 delivers broadcasts as a TypedDict {"event", "payload", "meta"}.
typed = RealtimeBridge(StatusBus([]), FakeConfig({"realtime.server_key": "scd_x"}))
typed._handle = "Me"
typed._on_broadcast({"event": "scdashboard-event", "meta": {"id": "1"},
                     "payload": {"username": "Other", "event_data": {"type": PLAYER_STATE_TYPE}}})
check("TypedDict broadcast reaches the participant table", "Other" in typed._states)

# Without a server, or with one that is no https:// address, it says what to do, and tries nothing.
for given in ({}, {"realtime.server_key": "scd_x"}, {"realtime.server_url": "https://server.example.dev"},
              {"realtime.server_url": "http://server.example.dev", "realtime.server_key": "scd_x"}):
    statuses = []
    quiet = RealtimeBridge(StatusBus(statuses), FakeConfig(given))
    result = asyncio.run(quiet._session())
    check(f"no server ({', '.join(sorted(given)) or 'nothing set'}): off, and how to have one",
          result == (False, False) and statuses and statuses[-1] == {
              "state": "disabled", "detail": "no connection yet: use PASTE CONNECTION in SETTINGS"}, repr(statuses[-1:]))

# Every session starts by refreshing the group settings and re-reading them.
values = {"realtime.server_key": "scd_x", "realtime.channel": "before"}
reloading = RealtimeBridge(StatusBus(statuses := []), FakeConfig(values))
values["realtime.channel"] = "after"  # what a shared refresh would change
asyncio.run(reloading._session())
check("session start publishes the shared refresh result",
      {"state": "shared_config", "result": "no-key"} in statuses, repr(statuses))
check("session start re-reads the settings", reloading._channel_name == "after")
values.update({"realtime.server_url": "https://one.example.dev"})
reloading._load_settings()
one = reloading._url, reloading._key
values.update({"realtime.server_url": "https://two.example.dev", "realtime.server_key": "scd_y"})
reloading._load_settings()
check("... the server and its key too", (one, (reloading._url, reloading._key)) == (("https://one.example.dev", "scd_x"), ("https://two.example.dev", "scd_y")), (one, reloading._url))

# 5c. the real receive loop survives malformed messages ---------------------------
# Drives realtime 2.34.3's own receive loop (client._listen ->
# channel._handle_message) through a fake websocket, no network, with the
# bridge wired exactly as _session wires it. Presence is the path the
# broadcast guard cannot reach: the library copies each tracked meta over
# the server's presence_ref (presence._transform_state), so a peer that
# tracks {"presence_ref": [...]} makes the library's own set comprehensions
# raise. A library update that reroutes the dispatch fails these checks.
from realtime._async.client import AsyncRealtimeClient  # noqa: E402

TOPIC = "realtime:scdashboard"


class FakeSocket:
    """Async iterator over raw server frames, like a websockets connection."""

    def __init__(self, client, frames):
        self._client = client
        self._frames = list(frames)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._frames:
            self._client._ws_connection = None  # _listen then returns quietly
            raise StopAsyncIteration
        return self._frames.pop(0)


def server_frame(event, payload):
    return json.dumps({"event": event, "topic": TOPIC, "ref": None, "payload": payload})


def peer_broadcast(username, event_data):
    return server_frame("broadcast", {"type": "broadcast", "event": "scdashboard-event",
                                      "payload": {"username": username, "event_data": event_data}})


async def listen(frames):
    client = AsyncRealtimeClient("https://example.invalid", token="x", auto_reconnect=False)
    receiver = RealtimeBridge(StatusBus([]), FakeConfig({}))
    receiver._handle = "me"
    channel = client.channel("scdashboard", {"config": {"presence": {"key": "me"}, "broadcast": {"self": True}}})
    receiver._channel = channel
    receiver._wire_channel(channel)
    client._ws_connection = FakeSocket(client, frames)
    try:
        await client._listen()
    except Exception as exc:  # what ends realtime's listen task in production
        return receiver, exc
    return receiver, None


evil_meta = {"phx_ref": "r2", "presence_ref": ["x"]}
loop_cases = {
    "a peer re-tracking with a list presence_ref": [
        server_frame("presence_state", {"me": {"metas": [{"phx_ref": "r1"}]}, "Evil": {"metas": [evil_meta]}}),
        server_frame("presence_diff", {"joins": {"Evil": {"metas": [{"phx_ref": "r3", "presence_ref": ["x"]}]}},
                                       "leaves": {"Evil": {"metas": [evil_meta]}}}),
    ],
    "a join under a known key with a dict presence_ref": [
        server_frame("presence_state", {"me": {"metas": [{"phx_ref": "r1"}]}, "A": {"metas": [{"phx_ref": "r5"}]}}),
        server_frame("presence_diff", {"joins": {"A": {"metas": [{"phx_ref": "r6", "presence_ref": {"k": 1}}]}},
                                       "leaves": {}}),
    ],
    "a broadcast whose event_data is a list": [peer_broadcast("A", ["x"])],
}
for case, frames in loop_cases.items():
    receiver, error = asyncio.run(listen(frames + [peer_broadcast("Z", {"type": "player_state", "hull": 0.5})]))
    survived = error is None and "Z" in receiver._states
    check(f"the receive loop survives {case}, and a later broadcast lands",
          survived, "" if survived else repr(error))

# 6. a capture played in the app never goes out as the own state --------------------
# 2026-12-19 (user): while a capture plays, the own state is not broadcast;
# presence and pings go on, so the group is still seen and still sees me.
from helpers.realtime.bridge import broadcastable  # noqa: E402

live_frame = frame()
live_frame["actor"]["state"]["player_name"] = "Nacho"
replayed_frame = frame()
replayed_frame["actor"]["state"]["player_name"] = "Hippoman"  # whoever recorded the capture
replayed_frame["_replay"] = True
check("a live frame is broadcastable", broadcastable(live_frame))
check("a replayed frame is not", not broadcastable(replayed_frame))
check("no frame yet is not", not broadcastable(None))
replaying = RealtimeBridge(StatusBus([]), FakeConfig({"realtime.server_key": "scd_x"}))
replaying._handle = "Nacho"
replaying._frame = live_frame
envelope = replaying._own_envelope(0.0)
check("the own state goes out from live data",
      bool(envelope) and envelope["username"] == "Nacho" and envelope["event_data"]["type"] == PLAYER_STATE_TYPE,
      envelope)
replaying._frame = replayed_frame
check("nothing goes out while a capture plays", replaying._own_envelope(1.0) is None)
check("the capture's pilot never becomes the presence handle", replaying._handle_from_frame() != "Hippoman")
# Final review: a reconnect during a replay keeps the handle the bridge already
# knew, instead of joining (and, after Stop, broadcasting) under the fallback.
check("a reconnect during a replay keeps the handle already known", replaying._handle_from_frame() == "Nacho",
      replaying._handle_from_frame())
newcomer = RealtimeBridge(StatusBus([]), FakeConfig({"realtime.server_key": "scd_x"}))
newcomer._frame = replayed_frame
check("with no handle known yet, a replay names nobody", newcomer._handle_from_frame() is None)
replaying._frame = live_frame
check("live data names the handle again", replaying._handle_from_frame() == "Nacho")

# Review items 54 to 58: drop accounting, the players table, and the dead
# receive loop of a solo session. ---------------------------------------------
from helpers.realtime import bridge as bridge_module  # noqa: E402
from helpers.realtime.payload import _crime_stat  # noqa: E402

# The sessions below have a URL and a key: without this they would ask the
# real groups server for their channel. The groups section passes its own.
bridge_module.api_from_config = lambda _config: None

check("crime stat text reads 0 like the other peer numbers (item 56)",
      _crime_stat("3") == 0 and _crime_stat(3) == 3 and _crime_stat(True) == 0
      and _crime_stat(None) == 0 and _crime_stat(2.7) == 2)

drop_records2 = []


class DropHandler2(logging.Handler):
    def emit(self, record):
        drop_records2.append(record.getMessage())


drop_log = logging.getLogger("helpers.realtime.bridge")
drop_handler2 = DropHandler2(level=logging.WARNING)
drop_log.addHandler(drop_handler2)
dropper = RealtimeBridge(MessageBus())
dropper._handle = "me"
dropper._note_drop("broadcast", ValueError("boom"), "BadPeer")   # logged at once
dropper._note_drop("broadcast", ValueError("boom2"), "BadPeer")  # counted only
check("the drop warning names the sender (item 55)",
      any("BadPeer" in line for line in drop_records2), drop_records2)
dropper._drop_logged_at = time.monotonic() - bridge_module.DROP_LOG_INTERVAL_S - 1
dropper._flush_drops(time.monotonic())
drop_log.removeHandler(drop_handler2)
check("a quiet sender's pending drops are flushed by the check (item 54)",
      dropper._dropped == 0 and any("1 malformed" in line and "BadPeer" in line
                                    for line in drop_records2), drop_records2)

grow = RealtimeBridge(MessageBus())
grow._handle = "me"
base_t = time.monotonic()
for i in range(1000):
    grow._states[f"h{i}"] = (base_t + i, {"handle": f"h{i}"})
grow._online = set()
grow._prune_states(base_t + 1000 + grow._stale_after + 1)
check("offline stale rows leave the players table (item 57)", len(grow._states) == 0)
capped = RealtimeBridge(MessageBus())
capped._handle = "me"
for i in range(1000):
    capped._states[f"h{i}"] = (base_t + i, {"handle": f"h{i}"})
capped._online = {f"h{i}" for i in range(1000)}
capped._prune_states(base_t + 1)
check("the players table is capped, oldest out (item 57)",
      len(capped._states) == capped.MAX_STATE_ROWS, len(capped._states))


class FakeSessionChannel:
    def __init__(self):
        self.presence = types.SimpleNamespace(state={})
        self._handle_message = lambda _message: None

    def on_presence_sync(self, _cb):
        pass

    def on_presence_join(self, _cb):
        pass

    def on_presence_leave(self, _cb):
        pass

    def on_broadcast(self, event=None, callback=None):
        pass

    async def subscribe(self, _on_subscribe):
        _on_subscribe("SUBSCRIBED")

    async def send_broadcast(self, _event, _payload):
        pass

    async def track(self, _presence):
        pass

    async def unsubscribe(self):
        pass


class FakeRealtime:
    def __init__(self, listen_task):
        self._listen_task = listen_task

    async def connect(self):
        pass

    async def close(self):
        pass

    def channel(self, _name, _config):
        return FakeSessionChannel()


class FakeClient:
    def __init__(self, listen_task):
        self.realtime = FakeRealtime(listen_task)


async def dead_connect(_url, _key):
    loop = asyncio.get_running_loop()
    task = loop.create_future()
    task.set_result(None)  # a receive loop that already ended
    return FakeClient(task)


dead_statuses = []
dead = RealtimeBridge(StatusBus(dead_statuses), FakeConfig({
    "realtime.server_key": "x", "realtime.server_url": "https://server.example.dev"}))
dead_frame = frame()
dead_frame["actor"]["state"]["player_name"] = "Solo"
dead._frame = dead_frame
real_refresh = bridge_module.refresh_shared
bridge_module.refresh_shared = lambda _config: "defaults"  # no network in tests
try:
    dead_result = asyncio.run(dead._session(connect=dead_connect))
finally:
    bridge_module.refresh_shared = real_refresh
check("a dead receive loop reconnects even in a solo session (item 58)",
      dead_result == (True, True)
      and dead_statuses and dead_statuses[-1]["state"] == "error"
      and "receive loop" in dead_statuses[-1].get("detail", ""),
      (dead_result, dead_statuses[-1:] if dead_statuses else None))

# The key was changed: the first call of a session says so, and nothing else is asked for. It asks again,
# for it may be good later, but ever more seldom: each call is one of everybody's day.
WRONG_KEY = "the server does not take this key: copy the new connection and use PASTE CONNECTION in SETTINGS"
SECRET = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"


class Waits:
    """A bridge's stop that writes down how long it is told to wait each time, and comes after some."""

    def __init__(self, many):
        self.many, self.waits = many, []

    def is_set(self):
        return len(self.waits) >= self.many

    def wait(self, seconds=None):
        self.waits.append(seconds)
        return self.is_set()


def with_refresh(answers, call):
    """`call()` with a shared refresh that gives those answers, the last one for ever."""
    left = list(answers)
    bridge_module.refresh_shared = lambda _config: left.pop(0) if len(left) > 1 else left[0]
    try:
        return call()
    finally:
        bridge_module.refresh_shared = real_refresh


def refusing(error):
    """A connection whose opening fails with that."""
    async def connect():
        raise error

    async def open_it(_url, _key):
        return types.SimpleNamespace(realtime=types.SimpleNamespace(connect=connect, close=connect))
    return open_it


def turned(statuses=None):
    made = RealtimeBridge(StatusBus(statuses if statuses is not None else []), FakeConfig({
        "realtime.server_key": SECRET, "realtime.server_url": "https://server.example.dev"}))
    made._frame = dead_frame
    return made


async def never(_url, _key):
    raise AssertionError("it was asked to connect")

statuses = []
result = with_refresh(["wrong-key"], lambda: asyncio.run(turned(statuses)._session(connect=never)))
check("a key that the server does not take: it says what to do, and does not try the channels",
      result == (True, False) and statuses[-1] == {"state": "error", "detail": WRONG_KEY}, (result, statuses[-1:]))
asking = turned()
asking._stop = Waits(7)
with_refresh(["wrong-key"], asking._run)
check("... and asks again ever more seldom, ten minutes at most", asking._stop.waits == [30.0, 60.0, 120.0, 240.0, 480.0, 600.0, 600.0], asking._stop.waits)
asking = turned()
asking._stop = Waits(4)
asking._session = lambda real=asking._session: real(connect=refusing(OSError("down")))
with_refresh(["wrong-key", "wrong-key", "ok", "wrong-key"], asking._run)
check("... from the start again once it was taken, and any other failure waits as ever", asking._stop.waits == [30.0, 60.0, 1.0, 30.0], asking._stop.waits)

from websockets.datastructures import Headers  # noqa: E402
from websockets.exceptions import InvalidStatus, InvalidURI  # noqa: E402
from websockets.http11 import Response as HttpResponse  # noqa: E402

heard, texts = [], {}


class Hear(logging.Handler):
    def emit(self, record):
        heard.append(record.getMessage())


hearing = Hear()
logging.getLogger("helpers.realtime.bridge").addHandler(hearing)
for name, error in (("401", InvalidStatus(HttpResponse(401, "Unauthorized", Headers()))), ("429", InvalidStatus(HttpResponse(429, "Too Many Requests", Headers()))),
                    ("500", InvalidStatus(HttpResponse(500, "Internal Server Error", Headers()))), ("418", InvalidStatus(HttpResponse(418, "Teapot", Headers()))),
                    ("odd", InvalidURI(f"wss://server.example.dev/#/realtime/v1/websocket?apikey={SECRET}", "fragment identifier is meaningless"))):
    statuses = []
    bridge_of_it = turned(statuses)
    with_refresh(["ok"], lambda: asyncio.run(bridge_of_it._session(connect=refusing(error))))
    texts[name] = {key: value for key, value in statuses[-1].items() if key != "state"}
logging.getLogger("helpers.realtime.bridge").removeHandler(hearing)
midnight = time.strftime("%H:%M", time.localtime((int(time.time()) // 86400 + 1) * 86400))  # of UTC, by the clock here
later = f"the server cannot answer now; if its day is spent, it comes back at {midnight}"
check("the channels refused in words: the key, the day that is spent", (texts["401"], texts["429"], texts["500"]) == ({"detail": WRONG_KEY}, {"detail": later}, {"detail": later}), texts)
check("... and any other as it comes", texts["418"].get("code") == "InvalidStatus" and "418" in texts["418"].get("details", ""), texts["418"])
check("the key is in no line of the log nor of the screen, whatever the library says", heard != [] and SECRET not in repr((heard, texts)), repr(texts).replace(SECRET, "<the key>"))

statuses = []
begun = RealtimeBridge(StatusBus(statuses), FakeConfig({}))
begun.start()
begun.stop()
check("a new connection says that it is connecting, before anything: what the one before said is not of this one", statuses[:1] == [{"state": "connecting"}], statuses[:2])

# Item 63: the cap evicts offline rows before online ones.
pruned = RealtimeBridge(MessageBus())
pruned._handle = "me"
prune_t = time.monotonic()
for i in range(1000):
    pruned._states[f"off{i}"] = (prune_t + i, {"handle": f"off{i}"})
for i in range(2):
    pruned._states[f"on{i}"] = (prune_t + i, {"handle": f"on{i}"})
pruned._online = {"on0", "on1"}
pruned._prune_states(prune_t + 1000 + pruned._stale_after + 1)
check("offline stale rows go, online stale stay (item 57)",
      set(pruned._states) == {"on0", "on1"}, sorted(pruned._states))
# The cap itself, with a flood of fresh offline rows and stale online ones.
flooded2 = RealtimeBridge(MessageBus())
flooded2._handle = "me"
for i in range(2):
    flooded2._states[f"on{i}"] = (prune_t - flooded2._stale_after - 5, {"handle": f"on{i}"})
for i in range(70):
    flooded2._states[f"off{i}"] = (prune_t, {"handle": f"off{i}"})
flooded2._online = {"on0", "on1"}
flooded2._prune_states(prune_t + 1)
check("a fresh offline flood does not evict online stale rows (item 63)",
      set(flooded2._states) >= {"on0", "on1"}
      and len(flooded2._states) == flooded2.MAX_STATE_ROWS, len(flooded2._states))
flooded = RealtimeBridge(MessageBus())
flooded._handle = "me"
for i in range(5):
    flooded._states[f"on{i}"] = (prune_t + 5, {"handle": f"on{i}"})
for i in range(64):
    flooded._states[f"off{i}"] = (prune_t + 100 + i, {"handle": f"off{i}"})
flooded._online = {f"on{i}" for i in range(5)}
flooded._prune_states(prune_t + 200)
check("the cap evicts offline rows before online ones (item 63)",
      all(f"on{i}" in flooded._states for i in range(5))
      and len(flooded._states) == flooded.MAX_STATE_ROWS, len(flooded._states))

# Item 65: a live receive loop never reconnects, and the guard attribute
# still exists on the pinned realtime client.
import threading  # noqa: E402

alive_statuses = []
alive = RealtimeBridge(StatusBus(alive_statuses), FakeConfig({
    "realtime.server_key": "x", "realtime.server_url": "https://server.example.dev"}))
alive_frame = frame()
alive_frame["actor"]["state"]["player_name"] = "Solo"
alive._frame = alive_frame


async def pending_connect(_url, _key):
    task = asyncio.get_running_loop().create_future()  # pending: loop alive
    return FakeClient(task)


# The 5 s check runs on the first loop pass, so a short timer is enough (72).
stopper = threading.Timer(0.5, alive._stop.set)
stopper.start()
real_refresh = bridge_module.refresh_shared
bridge_module.refresh_shared = lambda _config: "defaults"  # no network in tests
try:
    alive_result = asyncio.run(alive._session(connect=pending_connect))
finally:
    stopper.cancel()
    bridge_module.refresh_shared = real_refresh
check("a live receive loop never reconnects (item 65 guard)",
      alive_result == (False, True)
      and not any("receive loop" in (s.get("detail") or "") for s in alive_statuses),
      (alive_result, alive_statuses[-2:]))

from realtime._async.client import AsyncRealtimeClient  # noqa: E402

guard_client = AsyncRealtimeClient("https://example.invalid", token="x", auto_reconnect=False)
check("the realtime client still exposes _listen_task (item 65 guard)",
      hasattr(guard_client, "_listen_task") and guard_client._listen_task is None,
      getattr(guard_client, "_listen_task", "<missing>"))

# Item 71: the dead-loop log names the cause of the ended task.
cause_records = []


class CauseHandler(logging.Handler):
    def emit(self, record):
        cause_records.append(record.getMessage())


cause_log = logging.getLogger("helpers.realtime.bridge")
cause_handler = CauseHandler(level=logging.WARNING)
cause_log.addHandler(cause_handler)


async def dying_connect(_url, _key):
    task = asyncio.get_running_loop().create_future()
    task.set_exception(RuntimeError("loop died"))
    return FakeClient(task)


dying = RealtimeBridge(StatusBus([]), FakeConfig({
    "realtime.server_key": "x", "realtime.server_url": "https://server.example.dev"}))
dying_frame = frame()
dying_frame["actor"]["state"]["player_name"] = "Solo"
dying._frame = dying_frame
real_refresh = bridge_module.refresh_shared
bridge_module.refresh_shared = lambda _config: "defaults"  # no network in tests
try:
    asyncio.run(dying._session(connect=dying_connect))
finally:
    bridge_module.refresh_shared = real_refresh
    cause_log.removeHandler(cause_handler)
check("the dead-loop log names the cause (item 71)",
      any("RuntimeError" in message for message in cause_records), cause_records)


# Game mode (2026-12-21, user): sent with the state, read back as one bounded line.
moded = Tracker().update(frame(game={"state": "GAME_STATE_IN_GAME", "game_mode": "EA_SquadronBattle",
                                     "debug": {"shard_name": "Cato"}}), 1.0)
sent_mode = player_state_payload(moded, "Nachito")
check("the payload carries the game mode", sent_mode.get("game_mode") == "EA_SquadronBattle", sent_mode.get("game_mode"))
check("the row reads it back", participant_from_envelope("IronMike", sent_mode).get("game_mode") == "EA_SquadronBattle")
check("an old client's row has an empty game mode",
      participant_from_envelope("Old", {"type": "player_state"}).get("game_mode") == "")
check("a non-text game mode is ignored", participant_from_envelope("X", {"game_mode": ["EA_Duel"]}).get("game_mode") == "")
check("a long game mode is cut to one bounded line",
      len(participant_from_envelope("X", {"game_mode": "EA_" + "x" * 500}).get("game_mode") or "x" * 999) <= 120)


# Groups (2026-12-22): the bridge joins the current group, heartbeats it and
# falls back to Everyone when it is gone. No network: a fake groups API.
from helpers.realtime import groups as groups_module  # noqa: E402
from helpers.realtime.groups import GroupsError  # noqa: E402

GROUP_PASSWORD = "secret1"
GROUP_TOKEN = "0c8a3f0e-6f4e-4b52-9a39-3c3a1e4c9b1f"


class GroupsConfig:
    """Flat dotted keys with set(), as the groups helpers need."""

    def __init__(self, values):
        self.values = dict(values)

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value


class FakeGroupsApi:
    """Scripted join and heartbeat answers (an exception is raised)."""

    def __init__(self, joins=(), beats=()):
        self.joins = list(joins)
        self.beats = list(beats)
        self.calls = []

    def join(self, group_id, password, member, handle):
        self.calls.append(("join", group_id, password, member, handle))
        answer = self.joins.pop(0) if self.joins else None
        if isinstance(answer, Exception):
            raise answer
        return answer

    def heartbeat(self, group_id, member, handle):
        self.calls.append(("heartbeat", group_id, member, handle))
        answer = self.beats.pop(0) if self.beats else True
        if isinstance(answer, Exception):
            raise answer
        return answer

    def leave(self, group_id, member):
        self.calls.append(("leave", group_id, member))

    def orders_key(self, group_id):
        return ""  # none of them takes orders


class NamingRealtime(FakeRealtime):
    """Records the channel names the session subscribes to."""

    def __init__(self, listen_task, names):
        super().__init__(listen_task)
        self._names = names

    def channel(self, name, _config):
        self._names.append(name)
        return FakeSessionChannel()


group_logs = []


class GroupLogs(logging.Handler):
    def emit(self, record):
        group_logs.append(record.getMessage())


group_log_handler = GroupLogs(logging.DEBUG)
logging.getLogger().addHandler(group_log_handler)


def group_bridge(stored=None, api=None, override=None, with_frame=True):
    """A bridge on a fake groups API, its membership made but not started."""
    values = {"realtime.server_key": "x", "realtime.server_url": "https://server.example.dev",
              "realtime.channel": "scdashboard", "realtime.member_id": "a1b2c3d4e5f6", "realtime.group": stored,
              "realtime.username": "Fallback"}
    config = GroupsConfig(values)
    statuses, made = [], []

    def factory(cfg):
        made.append(cfg)
        return api

    bridge = RealtimeBridge(StatusBus(statuses), config, channel_override=override, groups_api_factory=factory)
    if with_frame:
        solo = frame()
        solo["actor"]["state"]["player_name"] = "Solo"
        bridge._frame = solo
    bridge._membership = bridge._make_membership()
    return types.SimpleNamespace(bridge=bridge, config=config, statuses=statuses, made=made)


def run_session(env, stop_after=0.6, during=None):
    """One _session of `env.bridge`; `during(env)` runs 0.3 s in."""
    names = []

    async def naming_connect(_url, _key):
        task = asyncio.get_running_loop().create_future()  # a live receive loop
        client = FakeClient(task)
        client.realtime = NamingRealtime(task, names)
        return client

    stopper = threading.Timer(stop_after, env.bridge._stop.set)
    stopper.start()
    poke = threading.Timer(0.3, lambda: during(env)) if during else None
    if poke:
        poke.start()
    real_refresh = bridge_module.refresh_shared
    bridge_module.refresh_shared = lambda _config: "defaults"
    try:
        result = asyncio.run(env.bridge._session(connect=naming_connect))
    finally:
        stopper.cancel()
        if poke:
            poke.cancel()
        bridge_module.refresh_shared = real_refresh
    connected = [s for s in env.statuses if s.get("state") == "connected"]
    return types.SimpleNamespace(result=result, names=names, connected=connected[-1] if connected else {})


def group_checks():
    public = {"id": "g", "name": "Bounty", "private": False, "password": ""}
    env = group_bridge(stored=public, api=FakeGroupsApi(joins=["grp-g"]))
    env.bridge._membership.step()
    run = run_session(env)
    check("a stored public group: its channel subscribed, its name told",
          run.names == ["grp-g"] and run.connected.get("group") == "Bounty", (run.names, run.connected))

    env = group_bridge(api=FakeGroupsApi(joins=[None]))
    env.bridge._membership.step()
    run = run_session(env)
    check("no stored group: Everyone on the shared channel",
          run.names == ["scdashboard"] and run.connected.get("group") == "Everyone", (run.names, run.connected))

    env = group_bridge(stored=public, api=FakeGroupsApi(joins=[GroupsError("missing")]))
    env.bridge._membership.step()
    run = run_session(env)
    check("missing functions keep the shared channel",
          run.names == ["scdashboard"] and run.connected.get("group") == "Everyone", (run.names, run.connected))

    env = group_bridge(stored=public, api=FakeGroupsApi(joins=[GroupsError("network")]))
    env.bridge._membership.step()
    run = run_session(env, stop_after=0.5)
    check("the session waits for its group's channel, and a stop ends the wait",
          run.result == (False, False) and run.names == [], (run.result, run.names))

    env = group_bridge(stored=public, api=FakeGroupsApi(joins=["grp-g"]))
    env.bridge._membership.step()
    run = run_session(env, stop_after=3.0, during=lambda e: e.bridge._membership.changed.set())
    check("a group that is gone moves the session to the new channel",
          run.result == (True, True) and run.names == ["grp-g"], (run.result, run.names))

    api = FakeGroupsApi(joins=[None])
    env = group_bridge(api=api, with_frame=False)
    env.bridge._membership.step()
    check("membership joins before any telemetry handle, with the fallback name (no 60 s wait)",
          api.calls == [("join", None, "", "a1b2c3d4e5f6", "Fallback")], api.calls)

    env = group_bridge(api=FakeGroupsApi(joins=["grp-g"]), override="scdashboard-test")
    run = run_session(env)
    check("the test channel skips groups", env.made == [] and env.bridge._membership is None
          and run.names == ["scdashboard-test"], (env.made, run.names))

    env = group_bridge(api=None)
    run = run_session(env)
    check("no connection for groups: Everyone on the shared channel",
          env.bridge._membership is None and run.names == ["scdashboard"]
          and run.connected.get("group") == "Everyone", (run.names, run.connected))

    api = FakeGroupsApi(joins=[None])
    env = group_bridge(api=api)
    env.bridge._membership = None
    env.bridge._run = lambda: None  # no session: only the membership's lifetime
    env.bridge.start()
    ready = env.bridge._membership is not None and env.bridge._membership.ready.wait(2.0)
    membership = env.bridge._membership
    env.bridge.stop()
    check("start() starts the membership at once and stop() stops it",
          ready and membership._stop.is_set() and api.calls[:1] == [("join", None, "", "a1b2c3d4e5f6", "Solo")],
          (ready, api.calls))
    membership._thread.join(2.0)
    check("a plain stop (the group switched off) leaves nothing", not [c for c in api.calls if c[0] == "leave"],
          api.calls)

    api = FakeGroupsApi(joins=["grp-g"])
    env = group_bridge(stored={"id": "g", "name": "Bounty", "private": False, "password": ""}, api=api)
    env.bridge._membership = None
    env.bridge._run = lambda: None
    env.bridge.start()
    env.bridge._membership.ready.wait(2.0)
    env.bridge.stop(leave_group=True)
    check("stop(leave_group) (the app quits) leaves the group", [c for c in api.calls if c[0] == "leave"]
          == [("leave", "g", "a1b2c3d4e5f6")], api.calls)

    private = {"id": "p", "name": "Night Ops", "private": True, "password": GROUP_PASSWORD}
    env = group_bridge(stored=private, api=FakeGroupsApi(joins=["grp-" + "ab" * 32]))
    env.bridge._membership.step()
    run = run_session(env)
    check("no group password in any status",
          not any(GROUP_PASSWORD in repr(s) for s in env.statuses), env.statuses)


group_checks()

PILE = "\u0301" * 90
piled = participant_from_envelope("Z" + PILE, {"type": "player_state", "handle": "Z" + PILE, "cls": "C" + PILE, "status": "S" + PILE, "shard": "H" + PILE,
                                               "mission": ["M" + PILE, "O" + PILE], "location": "L" + PILE})
check("no text of a peer is a pile of accents, which climbs over the rows above", repr(piled).count("Z") and all(
    text.count("\u0301") <= 2 for value in piled.values() for text in ([value] if isinstance(value, str) else value if isinstance(value, tuple) else [])
    if isinstance(text, str)), ascii(piled)[:300])


def stop_checks():
    """The window's thread stops the group on every switch, JOIN and LEAVE: a session slow to close must not freeze it."""
    def slow_bridge(closes_in):
        env = group_bridge(api=None)

        def run():  # a session that takes its time to say goodbye, and still has things to tell
            env.bridge._stop.wait(5)
            time.sleep(closes_in)
            env.bridge._status("connected", channel="old", group="Old")
            env.bridge._publish_participants(time.monotonic())

        env.bridge._run = run
        env.bridge.start()
        return env

    env = slow_bridge(1.0)
    thread, before = env.bridge._thread, len(env.statuses)
    began = time.monotonic()
    env.bridge.stop()
    took = time.monotonic() - began
    check("switching the group off, or changing it, does not wait for the old session to close",
          took < 0.5 and thread.is_alive(), (round(took, 2), thread.is_alive()))
    thread.join(5)
    check("... which closes on its own, and says nothing more: the next one may be on already",
          not thread.is_alive() and len(env.statuses) == before, env.statuses[before:])

    env = slow_bridge(1.0)
    thread = env.bridge._thread
    env.bridge.stop(leave_group=True)
    check("quitting does wait: the process ends right after", not thread.is_alive())

    env = slow_bridge(0.0)
    thread = env.bridge._thread
    env.bridge.stop()
    check("a session that closes at once is gone when stop returns", not thread.is_alive())


stop_checks()
logging.getLogger().removeHandler(group_log_handler)
check("no group password or owner token in any log line",
      not any(GROUP_PASSWORD in m or GROUP_TOKEN in m for m in group_logs), group_logs[-5:])

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")