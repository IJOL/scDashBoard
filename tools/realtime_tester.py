r"""Fake pilots on the group's real server, on a private test channel.

Keeps the illusion of other pilots for the app without involving anyone
else (user, 2026-12-19): any number of pilots join a channel of their own,
each with presence, pings and a player_state every second whose status,
shields, hull, mission, location, CrimeStat and armistice keep changing,
and — for the overlay's PVP mode — a combat part saying how the ship and its
pilot are holding up, on the app's shard or on others. What the app broadcasts
is printed, combat and all, so both directions of the realtime path are proven.

Start the app on the same channel:
    .venv\Scripts\python.exe src\gui.py --realtime-channel scdashboard-test
and, with the game closed, give it frames to broadcast with the replay:
    .venv\Scripts\python.exe tools\replay_server.py --capture captures\session-02.jsonl

usage:
    python tools\realtime_tester.py                         2 pilots, mixed shards
    python tools\realtime_tester.py --pilots 5 --shards different
    python tools\realtime_tester.py --malformed             also send broken broadcasts
    python tools\realtime_tester.py --talk                  the pilots also talk in the chat
    python tools\realtime_tester.py --group "Night Ops"     the pilots join your group, and follow its orders
    python tools\realtime_tester.py --places                the pilots are somewhere on a planet

With --pilots 5 the five profiles each show one case the overlay's PVP mode
draws: a ship under fire, a ship in NAV on the move, somebody on foot without
air, a gunner seated in somebody else's turret, and an app older than the PVP
mode that says nothing of combat.

With --talk each pilot says something every 30 seconds. What the app's player
says is always printed, whole.

With --places they are somewhere on a planet of the atlas (src\atlas\LIVE.json by default,
or --planet ID): each at a place of its own, its contract at another, and from the twentieth
second one calls a meeting at another place each minute — the map can be tried alone.

With --group the pilots join a private group made for orders, with its password
(--password, or it is asked for), and follow whoever directs it, each with the
app's own desk of the orders and a made-up game: for each order they say what they
pressed and how far from its moment. Any other group is refused, Everyone too.
Create it in the app's GROUPS with the ORDERS switch on, and give the orders from
ACTIONS; the app must not be on a test channel.

Server, key, event and rates come from the app's own configuration and the
group's shared settings, so the pilots talk exactly like the app, no more often
than it (helpers.realtime.pace); the tester never writes the configuration. The
shared channel is refused: nobody else must see test pilots. Ctrl+C stops it with
a summary.
"""

import argparse
import asyncio
import datetime
import getpass
import json
import math
import re
import sys
import time
import types
import uuid
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_CHANNEL = "scdashboard-test"
GROUP_DEFAULT_CHANNEL = "scdashboard"   # the group channel of the configuration template
LIVE_SHARD = "pub_euw1b_13459838_230"   # a LIVE shard id as the Game.log writes it
MAX_PILOTS = 20                          # one realtime connection each
STEP_S = 6.0                             # a pilot changes status every few seconds
PHASE_S = 7.0                            # pilots are out of step with each other
PILOT_PREFIX = "TestPilot_"
TALK_EVERY_S = 30                        # more than MAX_PILOTS: each has a second of its own
LOOK_S = 0.1                             # how often the tester looks at what there is to send
MEET_FROM_S = 20.0                       # from the twentieth second, one of them calls a meeting
MEET_EVERY_S = 60.0                      # ... and another one a minute later, at another place


# --- what the pilots send -------------------------------------------------------

FIGHTER_STATUSES = ("FLYING", "QUANTUM", "FLYING", "UNDER FIRE", "MISSILE", "FLYING", "LANDED")


def _fighter(u: float) -> dict:
    """A fighter in a fight: it moves, jumps to quantum and lands, and while it
    is under fire or a missile is coming one side is hit — a different one in
    each fight — with a major and a minor alarm. Its boost comes and goes; its
    countermeasures are spent for a minute and come back all at once, restocked.
    Somebody has it targeted while the shots come, and in the flight right
    before them; never in quantum, landed, nor in its other flights."""
    step = int(u // STEP_S)
    wave = 0.5 + 0.5 * math.sin(u / 3.0)
    status = FIGHTER_STATUSES[step % len(FIGHTER_STATUSES)]
    hit = status in ("UNDER FIRE", "MISSILE")
    targeted = hit or (status == "FLYING"
                       and FIGHTER_STATUSES[(step + 1) % len(FIGHTER_STATUSES)] == "UNDER FIRE")
    quantum = status == "QUANTUM"
    speed = 0 if (quantum or status == "LANDED") else int(150 + 100 * wave)
    spent = int(u % 60) // 4
    if hit:
        alarms = [["shld", "major"], ["thr", "minor"]]
        side = (step // len(FIGHTER_STATUSES)) % 4  # another side in each fight
    else:
        alarms = []
        side = None
    return {
        "cls": "AEGS_Gladius",
        "faces": [0.0] * 4 if quantum else [round(wave * (0.3 if hit else 1.0), 4), round(1.0 - wave / 2, 4), 1.0,
                                            round(0.4 + wave / 2, 4)],
        "hull": round(max(0.2, 1.0 - (u % 180) / 300), 4),
        "health": 100.0,
        "status": status,
        "mission": ["Bounty Hunt", "Eliminate the target near Hurston"],
        "location": "Stanton › Hurston",
        "crime_stat": 0,
        "armistice": False,
        "combat": {"mode": "QT" if quantum else "SCM", "speed": speed,
                   "boost": round(0.5 + 0.5 * math.sin(u / 5.0), 2),
                   "cm": [18 - spent, 10 - spent // 2], "alarms": alarms, "hit": side,
                   "lock": targeted},
    }


def _on_foot(u: float) -> dict:
    """Somebody on foot: it breathes for a while, then the air is gone, then it
    floats outside with no air, and back."""
    step = int(u // STEP_S)
    phase = int((u % 30) // 10)  # breathe, run out of air, float outside
    return {
        "cls": "",
        "faces": [],
        "hull": 0.0,
        "health": round(55 + 45 * (0.5 + 0.5 * math.sin(u / 5.0)), 2),
        "status": "ON FOOT",
        "mission": None,
        "location": "Pyro › Ruin Station",
        "crime_stat": 1 + step % 5,
        "armistice": True,
        "combat": {"eva": phase == 2, "air": phase == 0, "crew": ""},
    }


def _hauler(u: float) -> dict:
    """A cargo hauler: NAV at speed when it flies, quantum when it jumps, with the
    shields down in both, as the game has them; SCM and still when it lands; and an
    occasional minor alarm in its quantum drive."""
    step = int(u // STEP_S)
    status = ("LANDED", "QUANTUM", "FLYING")[step % 3]
    quantum = status == "QUANTUM"
    speed = 0 if (quantum or status == "LANDED") else int(800 + 300 * (0.5 + 0.5 * math.sin(u / 7.0)))
    return {
        "cls": "RSI_Constellation_Taurus",
        "faces": [round(0.6 + 0.4 * math.sin(u / 4.0), 4) if status == "LANDED" else 0.0],  # one bubble face
        "hull": 0.92,
        "health": 100.0,
        "status": status,
        "mission": ["A very long cargo contract title that will not fit its column",
                    "Deliver the cargo to People's Service Station Alpha"],
        "location": "Nyx › People's Service Station Alpha",
        "crime_stat": 0,
        "armistice": step % 3 == 0,
        "combat": {"mode": {"LANDED": "SCM", "QUANTUM": "QT", "FLYING": "NAV"}[status], "speed": speed,
                   "boost": round(0.5 + 0.5 * math.sin(u / 9.0), 2), "cm": [24, 8],
                   "alarms": [["qdrv", "minor"]] if step % 4 == 0 else [], "hit": None,
                   "lock": False},  # nobody has the hauler targeted
    }


def _gunner(u: float) -> dict:
    """A gunner in somebody else's turret: seated, no ship of their own, crew
    Gunner, breathing."""
    return {
        "cls": "",
        "faces": [],
        "hull": 0.0,
        "health": round(80 + 20 * (0.5 + 0.5 * math.sin(u / 6.0)), 2),
        "status": "SEATED",
        "mission": None,
        "location": "Stanton › Hurston",
        "crime_stat": 0,
        "armistice": False,
        "combat": {"eva": False, "air": True, "crew": "Gunner"},
    }


def _escort(u: float) -> dict:
    """An escort from an app older than the PVP mode: it knows nothing of combat
    and sends none, so the overlay sees a pilot like any other."""
    step = int(u // STEP_S)
    status = ("FLYING", "UNDER FIRE", "FLYING", "QUANTUM")[step % 4]
    level = round(0.35 if status == "UNDER FIRE" else 0.85, 4)
    return {
        "cls": "DRAK_Cutlass_Black",
        "faces": [0.0] * 4 if status == "QUANTUM" else [level, 0.9, level, 0.9],
        "hull": round(0.7 + 0.25 * math.cos(u / 7.0), 4),
        "health": 100.0,
        "status": status,
        "mission": ["Escort", "Protect the convoy to Area18"],
        "location": "ArcCorp › Area18",
        "crime_stat": 2 if status == "UNDER FIRE" else 0,
        "armistice": False,
    }


PROFILES = (_fighter, _on_foot, _hauler, _gunner, _escort)

CONTRACT_TITLES = ("Salvage", "Courier", "Delivery")  # a contract for the pilots whose profile has none
SYSTEM_LEADS = re.compile(r"([A-Za-z]+)\d")           # the system a body id leads with: "Stanton" of "Stanton2b"


def _system_of(body: str) -> str:
    """The system a body belongs to, as its id leads with it; "" when the id says none."""
    found = SYSTEM_LEADS.match(body or "")
    return found[1] if found else ""


def pilot_shard(index: int, shard_mode: str, app_shard: str) -> str:
    """The shard pilot `index` claims: the app's (or a LIVE one before the app
    is heard), one of its own, or alternating for "mixed"."""
    home = app_shard or LIVE_SHARD
    elsewhere = f"pub_euw1b_13459838_{301 + index}"
    if shard_mode == "same":
        return home
    if shard_mode == "different":
        return elsewhere
    return home if index % 2 == 0 else elsewhere


def planet_places(file, planet=""):
    """The places of the atlas on `file`, as Spots with their km, of `planet` or of the one
    that has most of them; only the ones whose name the atlas has only once, in an order
    that spreads them over the planet. [] when the atlas cannot be read, or has none."""
    from helpers.atlas.atlas import Atlas  # local import: keeps the tester light

    atlas = Atlas.load(file)
    return [] if atlas is None else _places_of(atlas, planet)


def _places_of(atlas, planet=""):
    """planet_places over an atlas already read. A name the atlas repeats is a kind or a
    twin, not a place of its own; the km are as spot_payload sends them, so that what the
    app reads is what the tester picked."""
    wanted = (planet or "").strip().casefold()
    if wanted:
        chosen = next((ident for ident in atlas.bodies if ident.casefold() == wanted), None)
        if chosen is None:
            return []
    elif not atlas.places:
        return []
    else:
        raw = {}
        for place in atlas.places:
            raw[place.body] = raw.get(place.body, 0) + 1
        chosen = max(atlas.bodies, key=lambda ident: raw.get(ident, 0))  # the first that has most
    times = {}
    for place in atlas.places:
        times[place.name] = times.get(place.name, 0) + 1
    from helpers.atlas.spots import Spot  # local import: keeps the tester light

    spots = []
    for place in atlas.places:
        km = tuple(round(float(km), 2) for km in place.km)
        if place.body == chosen and times[place.name] == 1 and any(km):  # none at the centre of the body
            spots.append(Spot(place.body, place.name, km))
    return _spread(spots)


def _spread(spots):
    """The spots in an order that spreads them over the planet: the one farthest from the
    centre of all first, and each one next the one farthest from those already taken. The
    squared distances: the order is all that is asked of them."""
    if len(spots) < 3:
        return list(spots)
    centre = tuple(sum(spot.km[axis] for spot in spots) / len(spots) for axis in range(3))

    def away(one, other):
        return sum((a - b) ** 2 for a, b in zip(one, other))

    left = list(range(len(spots)))
    start = max(left, key=lambda i: away(spots[i].km, centre))
    order, left = [start], [i for i in left if i != start]
    nearest = {i: away(spots[i].km, spots[start].km) for i in left}
    while left:
        pick = max(left, key=nearest.get)
        order.append(pick)
        left.remove(pick)
        for i in left:
            nearer = away(spots[i].km, spots[pick].km)
            if nearer < nearest[i]:
                nearest[i] = nearer
    return [spots[i] for i in order]


def _where_it_is(state, index, places, t, began):
    """Where this pilot is, with the places of a planet: at one of them (`spot`, none while
    in quantum travel), its contract at another (`goal`, its objective saying where), and its
    location the system and the planet. One of them calls a meeting from the twentieth
    second, at another place each minute, the first with the moment `began` + 20. The pilot
    whose app is older than the PVP mode says nothing of any of it."""
    if PROFILES[index % len(PROFILES)] is _escort:  # an app older than the PVP mode
        return
    from helpers.realtime.payload import Meet, meet_payload, spot_payload  # local import

    place = places[index % len(places)]
    system = _system_of(place.body)
    state["location"] = f"{system} › {place.body}" if system else place.body
    spot = spot_payload(None if state["status"] == "QUANTUM" else place)
    if spot is not None:
        state["spot"] = spot
    if len(places) > 1:  # a contract at another of the places
        goal = places[(index + 1) % len(places)]
        title = state["mission"][0] if state["mission"] else CONTRACT_TITLES[index % len(CONTRACT_TITLES)]
        state["mission"] = [title, f"Go to {goal.name}"]
        state["goal"] = spot_payload(goal)
    if index == 0 and t >= MEET_FROM_S:  # one of them calls a meeting, another place each minute
        turn = int((t - MEET_FROM_S) // MEET_EVERY_S)
        state["meet"] = meet_payload(Meet(places[turn % len(places)], began + MEET_FROM_S + turn * MEET_EVERY_S))


def pilot_states(count: int, t: float, shard_mode: str = "mixed", app_shard: str = "", places: tuple = (), began: float = 0.0) -> list:
    """[(handle, player_state)] for `count` pilots at `t` seconds into the run.

    With `places` — the places of a planet, as planet_places gives them — each pilot is at
    one of theirs, its contract takes it to another, and from the twentieth second one of
    them calls a meeting; the pilot whose app is older than the PVP mode says nothing of
    any of it."""
    states = []
    for index in range(count):
        handle = f"{PILOT_PREFIX}{index + 1}"
        fields = PROFILES[index % len(PROFILES)](t + index * PHASE_S)
        state = {"type": "player_state", "handle": handle,
                 "shard": pilot_shard(index, shard_mode, app_shard), **fields}
        if places:
            _where_it_is(state, index, places, t, began)
        states.append((handle, state))
    return states


_LONG = ("this one is as long as a message can be, so that the overlay cuts it at the end of its line and the GROUPS tab shows it whole, on as many "
         "lines as it needs, however narrow the window is made by whoever reads it")
WORDS = ("two on me at Everus Harbor, need help", "on my way, 30 s", "landed, refuelling, 2 min", "\u00bfqui\u00e9n viene a Ruin Station? ma\u00f1ana no puedo",
         "does anybody have a tractor beam?", _LONG[:200].rstrip(), "shields are gone, I am leaving", "good fight, thanks all")


def pilot_words(index: int, second: int) -> str:
    """What pilot `index` says at that whole second of the run, "" for nothing."""
    turn, moment = divmod(second - 3 - index, TALK_EVERY_S)
    if moment or turn < 0:
        return ""
    return WORDS[(index * 3 + turn) % len(WORDS)]


def malformed_payloads(handle: str) -> list:
    """Broadcasts a broken client could send; the app must drop or clean them."""
    return [
        {"username": handle, "event_data": ["not", "an", "object"]},
        {"username": ["not", "text"], "event_data": {"type": "ping"}},
        {"username": handle, "event_data": {"type": "player_state", "cls": "AEGS_Gladius",
                                            "hull": "x", "faces": "abc", "health": [1],
                                            "combat": {"mode": ["SCM"], "speed": "fast", "boost": None,
                                                       "cm": 5, "alarms": {"wpn": "major"}, "hit": 99}}},
    ]


def envelope(handle: str, event_data: dict) -> dict:
    return {"username": handle, "timestamp": datetime.datetime.now().isoformat(), "event_data": event_data}


# --- following the orders of a group ---------------------------------------------

def find_group(groups, name: str):
    """The group of that name, whatever the letter case, or None."""
    wanted = (name or "").strip().casefold()
    return next((group for group in groups if group.name.casefold() == wanted), None)


def refuse_group(group, name: str) -> str:
    """Why the pilots must not join it, or "" when it is a private one made for orders."""
    if group is None:
        return f"there is no group called {name!r}"
    if group.permanent:
        return "Everyone is for everybody: the test pilots would show up for all of them"
    if not group.private:
        return f"{group.name!r} is a public group: the test pilots would show up for whoever joins it"
    if not group.orders:
        return f"{group.name!r} takes no orders: create one in GROUPS with the ORDERS switch on"
    return ""


class _Bus:
    """The app's bus, as far as the desk of the orders needs it: whoever listens is told at once."""

    def __init__(self):
        self._listeners = {}

    def subscribe(self, channel, callback):
        subscription = object()
        self._listeners[subscription] = (channel, callback)
        return subscription

    def unsubscribe(self, subscription):
        self._listeners.pop(subscription, None)

    def publish(self, channel, content):
        for wanted, callback in list(self._listeners.values()):
            if wanted == channel:
                callback(types.SimpleNamespace(content=content))


class _NoKeys:
    """The player's own keys stop nobody here."""

    def keys(self):
        return False, False

    def key(self, _vk):
        return False


class Follower:
    """One pilot that follows the orders of a group: the app's own desk (helpers.services.
    orders_desk), with a made-up game that writes down when it was asked for each thing."""

    captures = types.SimpleNamespace(playing=False)  # what the desk asks of the app's services

    def __init__(self, handle, member, group, orders_key, api, in_ship=True, clock=None, threads=True):
        from helpers.core.channels import FRAME_CHANNEL
        from helpers.realtime.clock import ServerClock
        from helpers.services.orders_desk import OrdersDesk

        self.handle, self._in_ship = handle, in_ship
        self._orders = {}  # order id -> [title, number, its moments, how far from them each press was, when it is over]
        bus = _Bus()
        self.desk = OrdersDesk(bus, {"realtime.member_id": member, "overlay.orders_key": "off"}, self, api_factory=lambda _config: api,
                               keys=_NoKeys(), clock=clock or ServerClock, threads=threads)
        self.desk.accept(group.id)
        self.desk.entered(group.id, group.name, orders_key)
        bus.publish(FRAME_CHANNEL, {"game": {"state": "GAME_STATE_IN_GAME"}, "actor": {"state": {"player_name": handle}},
                                    **({"vehicle": {"state": {"class_name": "AEGS_Gladius"}}} if in_ship else {})})

    def hear(self, event_data):
        """A broadcast of kind `order`: the desk says whether it is good, and this keeps its moments."""
        from helpers.realtime.orders import Order, moments
        from helpers.services.orders_desk import title

        before = self.desk.state.order_id
        self.desk.hear(event_data)
        state = self.desk.state
        if state.order_id == before:
            return
        order = Order(**{**json.loads(event_data["body"]), "line": tuple(json.loads(event_data["body"])["line"])})
        self._orders[order.id] = [title(order), state.place, moments(order, state.place, self._in_ship), [], state.ends_ms]

    def trigger_action(self, name, hold_ms=None):
        """The made-up game, asked by the desk's thread."""
        now = self.desk.state.now()
        away = [(abs(now - at), now - at, late) for _title, _number, plan, late, _ends in self._orders.values()
                for at, action, _hold in plan if action == name]
        if away:
            _distance, difference, late = min(away, key=lambda one: one[0])
            late.append(difference)
        return "OK", ""

    def report(self) -> list:
        """A line for each order that is over since the last time."""
        lines = []
        for order_id, (what, number, _plan, late, ends) in list(self._orders.items()):
            if self.desk.state.now() < ends + 300:
                continue
            del self._orders[order_id]
            who = f"{self.handle} (number {number + 1}): {what}"
            if not late:
                lines.append(f"{who}, nothing to press")
            elif len(late) == 1:
                lines.append(f"{who}, {late[0]:.0f} ms from its moment")
            else:
                lines.append(f"{who}, {len(late)} presses, {max(late, key=abs):.0f} ms from their moment at most")
        return lines

    def told(self) -> dict:
        return self.desk.told()

    def close(self):
        self.desk.close()


class Joined:
    """The pilots in a group of the app's: each joins it with the password, says that it is
    still there as often as the app, follows its orders, and leaves it at the end. `new_api()` is a
    client of the groups' server: each pilot asks for its time on its own."""

    def __init__(self, new_api, group, password, handles, in_ship):
        self._api = api = new_api()
        self.group = group
        self.members = {handle: uuid.uuid4().hex for handle in handles}
        self.followers, self._beat = {}, time.monotonic()
        try:
            for handle, member in self.members.items():
                self.channel = api.join(group.id, password, member, handle)
            key = api.orders_key(group.id)
            for handle, member in self.members.items():
                self.followers[handle] = Follower(handle, member, group, key, new_api(), in_ship[handle])
        except BaseException:
            self.leave()
            raise

    def beat(self) -> bool:
        """Still there; False when the group is gone."""
        from helpers.realtime.groups import HEARTBEAT_S

        if time.monotonic() - self._beat < HEARTBEAT_S:
            return True
        self._beat = time.monotonic()
        return all([self._api.heartbeat(self.group.id, member, handle) is not False for handle, member in self.members.items()])

    def leave(self):
        from helpers.realtime.groups import GroupsError

        for follower in self.followers.values():
            follower.close()
        for member in self.members.values():
            try:
                self._api.leave(self.group.id, member)
            except GroupsError as exc:
                print(f"warning: could not leave the group: {exc}", flush=True)


# --- what the tester reads -------------------------------------------------------

def refuse_channel(channel: str, group_channel: str) -> str:
    """Why the tester must not use `channel`, or "" when it is a private one."""
    name = (channel or "").strip()
    if not name:
        return "the channel name is empty"
    if name in {(group_channel or "").strip(), GROUP_DEFAULT_CHANNEL}:
        return f"{name!r} is the group's channel: the test pilots would show up for everyone"
    return ""


def parse_broadcast(payload):
    """What a received broadcast says, or None when it is not a readable one."""
    try:
        data = payload.get("payload") or payload
        sender = data.get("username")
        event_data = data.get("event_data") or {}
    except AttributeError:
        return None
    if not isinstance(sender, str) or not isinstance(event_data, dict):
        return None
    return {"sender": sender, "type": event_data.get("type"), "status": event_data.get("status"),
            "location": event_data.get("location"), "shard": event_data.get("shard"),
            "hull": event_data.get("hull"), "combat": event_data.get("combat"), "text": event_data.get("text")}


def order_in(payload):
    """The order that a broadcast brings, as the desk hears it, or None."""
    data = payload.get("payload") or payload if isinstance(payload, dict) else None
    event_data = data.get("event_data") if isinstance(data, dict) else None
    return event_data if isinstance(event_data, dict) and event_data.get("type") == "order" else None


def printed(heard: dict) -> str:
    """The line that tells what the app sent."""
    if heard["type"] == "chat":
        return f"<- {heard['sender']} says: {heard['text']}"
    combat = f" combat={json.dumps(heard['combat'])}" if heard["combat"] is not None else ""
    return (f"<- {heard['sender']}: {heard['type']} status={heard['status']} "
            f"location={heard['location']!r} shard={heard['shard']} hull={heard['hull']}{combat}")


def load_settings() -> dict:
    """Server, key, event, rates and the group's channel, as the app reads them.
    The shared values are fetched but never written to the configuration."""
    from helpers.core.config_utils import TEMPLATE_PATH, ConfigManager
    from helpers.core.shared_config import SharedConfigError, fetch_shared, shared_defaults, validate_shared
    from helpers.realtime.connection import server

    config = ConfigManager.get_instance()
    url, key = server(config)
    shared = {}
    if url:
        try:
            template = json.loads(Path(TEMPLATE_PATH).read_text(encoding="utf-8"))
            shared = validate_shared(fetch_shared(url, key), shared_defaults(template))
        except SharedConfigError as exc:
            print(f"warning: group settings not read ({exc}); using the configured ones", flush=True)

    def setting(path, default):
        return shared.get(path, config.get(path, default))

    return {
        "url": url, "key": key,
        "event": (setting("realtime.event", "") or "").strip() or "scdashboard-event",
        "group_channel": (setting("realtime.channel", "") or "").strip() or GROUP_DEFAULT_CHANNEL,
        "interval": float(setting("realtime.broadcast_interval_s", 1.0)),
        "heartbeat": float(setting("realtime.heartbeat_interval_s", 30)),
    }


# --- the run -----------------------------------------------------------------------

async def _subscribe(channel, timeout: float = 15.0):
    done = asyncio.Event()
    failed = []

    def on_subscribe(status, err=None):
        if status != "SUBSCRIBED":
            failed.append((status, err))
        done.set()

    await channel.subscribe(on_subscribe)
    await asyncio.wait_for(done.wait(), timeout)
    if failed:
        raise RuntimeError(f"subscribe failed: {failed[0][0]} {failed[0][1]}")


async def run(args, settings, stats):
    from helpers.realtime.connection import open_channels
    from helpers.realtime.pace import Pace

    first = pilot_states(args.pilots, 0.0)
    handles = [handle for handle, _ in first]
    joined, channel_name, shown_as = None, args.channel, repr(args.channel)
    if args.group:
        joined = await asyncio.to_thread(Joined, settings["new_api"], settings["group"], settings["password"], handles,
                                         {handle: bool(state["cls"]) for handle, state in first})
        channel_name, shown_as = joined.channel, repr(settings["group"].name)  # the channel is as secret as the password
    paces = {handle: Pace(settings["interval"]) for handle in handles}
    app_shard = {"value": ""}
    last_printed = {}

    def on_broadcast(payload):
        # Never let a message end the tester's own receive loop.
        try:
            order = order_in(payload)
            if order is not None:
                stats["orders"] += 1
                for follower in joined.followers.values() if joined is not None else ():
                    follower.hear(order)
                return
            heard = parse_broadcast(payload)
            if heard is None:
                stats["odd"] += 1
                return
            sender = heard["sender"]
            if sender.startswith(PILOT_PREFIX):
                return
            stats["received"] += 1
            stats["senders"][sender] = stats["senders"].get(sender, 0) + 1
            if heard["type"] == "player_state" and isinstance(heard["shard"], str) and heard["shard"]:
                app_shard["value"] = heard["shard"]
            now = time.monotonic()
            if heard["type"] == "chat":
                print(printed(heard), flush=True)  # every one of them
            elif now - last_printed.get(sender, -1e9) >= args.print_every:
                last_printed[sender] = now
                print(printed(heard), flush=True)
        except Exception as exc:
            print(f"warning: could not read a broadcast: {exc!r}", flush=True)

    def on_presence(channel):
        try:
            online = set(channel.presence.state.keys())
        except Exception:
            return
        if online != stats["online"]:
            stats["online"] = online
            others = sorted(key for key in online if not key.startswith(PILOT_PREFIX))
            print(f"presence: {len(online)} online; besides the pilots: {others or 'nobody yet'}", flush=True)
            for pace in paces.values():
                pace.hurry(time.monotonic())

    clients = []
    try:
        for index, handle in enumerate(handles):
            client = await open_channels(settings["url"], settings["key"])
            await client.realtime.connect()
            channel = client.realtime.channel(
                channel_name, {"config": {"presence": {"key": handle}, "broadcast": {"self": False}}})
            clients.append((handle, client, channel))
            if index == 0:
                channel.on_broadcast(event=settings["event"], callback=on_broadcast)
                channel.on_presence_sync(lambda channel=channel: on_presence(channel))
            await _subscribe(channel)
            await channel.track({"handle": handle, "status": "online"})
            print(f"joined {shown_as} as {handle}", flush=True)

        start = time.monotonic()
        began = time.time()  # the run's moment: the meetings' moments are counted from it
        last_ping = last_malformed = -1e9
        talked_until = -1  # the last whole second whose words are out
        while args.seconds <= 0 or time.monotonic() - start < args.seconds:
            t = time.monotonic() - start
            states = dict(pilot_states(args.pilots, t, args.shards, app_shard["value"], settings["places"], began))
            for handle, _client, channel in clients:
                state = {**states[handle], **(joined.followers[handle].told() if joined is not None else {})}
                if paces[handle].due(state, time.monotonic()):
                    paces[handle].sent(state, time.monotonic())
                    await channel.send_broadcast(settings["event"], envelope(handle, state))
                    stats["sent"] += 1
            if joined is not None:
                for follower in joined.followers.values():
                    for line in follower.report():
                        print(line, flush=True)
                if not await asyncio.to_thread(joined.beat):
                    print("the group is gone", flush=True)
                    break
            if t - last_ping >= settings["heartbeat"]:
                last_ping = t
                for handle, _client, channel in clients:
                    await channel.send_broadcast(settings["event"], envelope(handle, {"type": "ping"}))
            if args.talk:
                for second in range(talked_until + 1, int(t) + 1):
                    for index, (handle, _client, channel) in enumerate(clients):
                        words = pilot_words(index, second)
                        if words:
                            await channel.send_broadcast(settings["event"], envelope(
                                handle, {"type": "chat", "id": f"{index:02x}{second:06x}", "text": words}))
                            print(f"-> {handle} says: {words}", flush=True)
                talked_until = int(t)
            if args.malformed and t - last_malformed >= 10.0:
                last_malformed = t
                for bad in malformed_payloads(handles[0]):
                    await clients[0][2].send_broadcast(settings["event"], bad)
                stats["malformed"] += 3
                print("-> sent 3 malformed broadcasts; the app must drop them and keep receiving", flush=True)
            await asyncio.sleep(LOOK_S)
    finally:
        if joined is not None:
            await asyncio.to_thread(joined.leave)
        for _handle, client, channel in clients:
            try:
                await channel.unsubscribe()
            except Exception:
                pass
            try:
                await client.realtime.close()
            except Exception:
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pilots", type=int, default=2, help=f"how many fake pilots, 1..{MAX_PILOTS} (default 2)")
    parser.add_argument("--shards", choices=("same", "different", "mixed"), default="mixed",
                        help="the pilots' shards: the app's, their own, or alternating (default mixed)")
    parser.add_argument("--channel", default=DEFAULT_CHANNEL,
                        help=f"private test channel (default {DEFAULT_CHANNEL}); the group's is refused")
    parser.add_argument("--seconds", type=float, default=0.0, help="stop after N seconds (default: Ctrl+C)")
    parser.add_argument("--malformed", action="store_true", help="every 10 s also send 3 broken broadcasts")
    parser.add_argument("--talk", action="store_true", help="the pilots also talk in the group's chat, each every 30 s")
    parser.add_argument("--places", nargs="?", const="", default=None, metavar="FILE",
                        help="the pilots are somewhere on a planet of this atlas (default src\\atlas\\LIVE.json), each at a place of its own, its contract at another, and one calling a meeting from the twentieth second")
    parser.add_argument("--planet", default="", help="of which planet (its id) they are somewhere on; by default, the one that has most places")
    parser.add_argument("--group", help="join this private group made for orders, and follow who directs it")
    parser.add_argument("--password", help="of that group; without it, it is asked for")
    parser.add_argument("--print-every", type=float, default=5.0,
                        help="print what each other client sends at most every N seconds (default 5)")
    args = parser.parse_args()
    if not 1 <= args.pilots <= MAX_PILOTS:
        parser.error(f"--pilots must be between 1 and {MAX_PILOTS}")

    places = ()
    if args.places is not None:  # the atlas, read before anything is joined
        from helpers.atlas.atlas import Atlas  # local import: keeps the tester light

        file = Path(args.places) if args.places else SRC / "atlas" / "LIVE.json"
        atlas = Atlas.load(file)
        if atlas is None:
            print(f"error: the atlas on {file} could not be read; the pilots cannot be placed on a planet", file=sys.stderr)
            sys.exit(1)
        places = _places_of(atlas, args.planet)
        if not places:
            print(f"warning: the atlas has no place of its own on {args.planet or 'the planet that has most'}; the pilots will say nothing of where they are", flush=True)
    elif args.planet:
        print("warning: --planet is for --places; it is ignored here", flush=True)

    settings = load_settings()
    if not settings["url"]:
        print("error: there is no server yet: PASTE CONNECTION in the app's SETTINGS", file=sys.stderr)
        sys.exit(1)
    settings["places"] = places
    if args.group:
        from helpers.realtime.groups import GroupsApi, GroupsError

        settings["new_api"] = lambda: GroupsApi(settings["url"], settings["key"])
        try:
            settings["group"] = find_group(settings["new_api"]().list(), args.group)
        except GroupsError as exc:
            print(f"error: the groups could not be read: {exc}", file=sys.stderr)
            sys.exit(1)
        reason = refuse_group(settings["group"], args.group)
        if reason:
            print(f"error: {reason}", file=sys.stderr)
            sys.exit(1)
        settings["password"] = args.password or getpass.getpass("password of the group: ")
        print(f"{args.pilots} pilot(s) in {settings['group'].name!r}, that follow its orders. Give them from the app's ACTIONS.", flush=True)
    else:
        reason = refuse_channel(args.channel, settings["group_channel"])
        if reason:
            print(f"error: {reason}; pick another --channel", file=sys.stderr)
            sys.exit(1)
        print(f"{args.pilots} pilot(s) on {args.channel!r}, shards {args.shards}. Start the app with:\n"
              f"    .venv\\Scripts\\python.exe src\\gui.py --realtime-channel {args.channel}", flush=True)

    stats = {"sent": 0, "received": 0, "odd": 0, "malformed": 0, "orders": 0, "senders": {}, "online": set()}
    try:
        asyncio.run(run(args, settings, stats))
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        from helpers.realtime.groups import GroupsError

        if not isinstance(exc, GroupsError):
            raise
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"\nsent {stats['sent']} player states and {stats['malformed']} malformed broadcasts; "
          f"received {stats['received']} broadcasts from {dict(stats['senders']) or 'nobody'}; "
          f"{stats['odd']} unreadable" + (f"; {stats['orders']} orders and numbers" if args.group else ""), flush=True)


if __name__ == "__main__":
    main()
