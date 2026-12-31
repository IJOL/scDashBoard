"""What the web panel shows of the group: each pilot, whoever is in trouble first (helpers.web.group).

It works from what the group part already publishes (PARTICIPANTS_CHANNEL and
REALTIME_STATUS_CHANNEL): nothing more is asked of the others and nothing more is sent.

Decided by gutiforall, 2026-12-28: that somebody is being shot at is not said, for the game does not
tell who shoots nor whether it is worth going; that a missile is coming at them is.
"""

import time

from ..core.channels import PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..overlay.state import mode_short, short_shard
from ..realtime import payload as p
from ..realtime.payload import peer_handle

PILOTS_MAX = 40
LOW, CRITICAL = 50, 25  # of the hull and of the health, as in the rest of the page

STATES = {
    p.STATUS_FLYING: "flying", p.STATUS_UNDER_FIRE: "flying", p.STATUS_MISSILE: "missile", p.STATUS_DISABLED: "disabled", p.STATUS_DOWN: "down",
    p.STATUS_LANDED: "landed", p.STATUS_QUANTUM: "quantum", p.STATUS_TUNNEL: "tunnel", p.STATUS_SEATED: "seated", p.STATUS_ON_FOOT: "foot",
    p.STATUS_MENU: "menu", p.STATUS_LOADING: "loading",
}
AWAY = ("menu", "loading")


def _trouble(state, *figures) -> str:
    """How bad it is: "missile", "critical", "low" or ""."""
    if state == "missile":
        return state
    least = min((figure for figure in figures if figure is not None), default=100)
    if state in ("down", "disabled") or least < CRITICAL:
        return "critical"
    return "low" if least < LOW else ""


def pilot(row, shard="", wing=0, far=lambda spot: "", now=None) -> dict:
    """One participant row (payload.participant_from_envelope) as the page shows it. `here` is
    False on another server, and None when one of the two is not known; `wing` is 0 in none.
    `far(spot)` says how far from oneself that is; `now` is the bridge's clock, for how long ago each was heard."""
    state = STATES.get(row["status"], "flying" if row["ship"] else "foot")
    away, combat = state in AWAY, row["combat"] or {}
    in_ship = bool(row["ship"]) and not away and state != "down"  # who has died has no ship to show
    health = None if away else 0 if state == "down" else round(row["health"])
    hull = round(row["hull"] * 100) if in_ship else None
    alone = not in_ship and not away
    oxygen = combat.get("oxygen") if alone else None
    spot, mission, around = row.get("spot"), row.get("mission"), [part.strip() for part in row["location"].split("\u203a")][:-1]
    return {
        "name": row["handle"], "wing": wing, "ship": row["ship"], "state": state, "hull": hull, "health": health,
        "trouble": _trouble(state, hull if in_ship else health, oxygen),
        "place": row["location"].split("\u203a")[-1].strip(), "here": row["shard"] == shard if row["shard"] and shard else None,
        "mode": combat.get("mode", "") if in_ship else "", "role": combat.get("crew", "") if alone else "",
        "shields": [round(face * 100) for face in row["faces"]] if in_ship else [],  # front, rear, left, right; or one for all
        "speed": combat.get("speed") if in_ship else None, "boost": round(combat["boost"] * 100) if in_ship and "boost" in combat else None,
        "decoys": combat["cm"][0] if in_ship and "cm" in combat else None, "noise": combat["cm"][1] if in_ship and "cm" in combat else None,
        # The ship's warning lights, [name, whether it is red]. Not what is broken: with the hull whole, thr is red with
        # the engines off and shld while the shields come up (gutiforall's recordings of 5.0, 2026-11 and 12).
        "lights": [[name, level == "major"] for name, level in combat.get("alarms", ())] if in_ship else [],
        "eva": alone and bool(combat.get("eva")), "air": not (alone and combat.get("air") is False),
        # Of the blood, so with a helmet on it is whole where there is no air. And the most health that they can have: less than 100 once hurt. None: not known.
        "oxygen": oxygen, "ceiling": combat.get("ceiling") if alone else None,
        # What only a big screen has room for (pages/board.js).
        "cls": row.get("cls", "") if in_ship else "", "hit": combat.get("hit") if in_ship else None, "aimed": in_ship and combat.get("lock") is True,
        "around": "" if away or not around else around[-1], "far": "" if away or spot is None else far(spot), "there": not away and spot is not None and spot.km is not None,
        "mission": list(mission) if mission and not away else None, "crimes": 0 if away else row["crime_stat"],
        "shard": short_shard(row["shard"]), "game": mode_short(row["game_mode"]), "heard": None if now is None or "heard" not in row else max(0, int(now - row["heard"])),
    }


ORDER = {"missile": 0, "critical": 1, "low": 2, "": 3}


def pilots(rows, shard="", who=None, mine=0, far=lambda spot: "", now=None) -> list:
    """Everybody: who has a missile coming; then one's own wing, the others in order and who is in
    none, whoever is in trouble first in each; then another server, and the menus."""
    shown = [pilot(row, shard, (who or {}).get(row["handle"], 0), far, now) for row in rows]
    shown.sort(key=lambda one: (one["state"] in AWAY, one["here"] is False, one["trouble"] != "missile", not mine or one["wing"] != mine,
                                one["wing"] or 99, ORDER[one["trouble"]], one["name"].casefold()))
    return shown[:PILOTS_MAX]


class Group:
    """The group as it is now, heard on the bus's two channels. `said` is what they last carried: the
    group says once that it is connected, and the panel may be opened later."""

    def __init__(self, wings=None, clock=time.monotonic):
        self._clock = clock
        self._rows, self._state, self._name, self._me = [], "off", "", ""
        self._wings = wings  # helpers.realtime.wings.Wings, or None

    def listen(self, bus, said) -> list:
        """Hears the bus from now on; the subscriptions, for whoever wants to end them."""
        self.status(said.get(REALTIME_STATUS_CHANNEL))
        self.rows(said.get(PARTICIPANTS_CHANNEL))
        return [bus.subscribe(PARTICIPANTS_CHANNEL, lambda message: self.rows(message.content)),
                bus.subscribe(REALTIME_STATUS_CHANNEL, lambda message: self.status(message.content))]

    def rows(self, content):
        self._rows = content if isinstance(content, list) else []

    def status(self, content):
        content = content if isinstance(content, dict) else {}
        state = content.get("state")
        if state == "connected":
            self._state, self._name = state, str(content.get("group") or "")
            self._me = peer_handle(content.get("handle"))
        elif state in ("connecting", "error", "stale"):
            self._state, self._rows = "connecting" if state == "connecting" else "error", []
        elif state == "disabled":
            self._state, self._rows = "off", []

    @property
    def me(self) -> str:
        """One's own name in the group, or "" while the game has not said it."""
        return "" if self._me == peer_handle(None) else self._me

    @property
    def name(self) -> str:
        """The group where one is; "" in none."""
        return self._name if self._state == "connected" else ""

    def spot_of(self, name):
        """Where that pilot is on the ground of a planet (helpers.atlas.spots.Spot), or None."""
        spot = next((row.get("spot") for row in self._rows if row["handle"] == name), None)
        return spot if spot is not None and spot.km is not None else None

    def shown(self, on, shard="", far=lambda spot: "") -> dict:
        """`on` is the group's switch: off, there is nobody."""
        if not on:
            return {"state": "off", "name": "", "me": "", "wing": 0, "leads": False, "demo": False, "shard": short_shard(shard), "wings": [], "pilots": []}
        in_it = self._state == "connected"
        who = self._wings.who if self._wings is not None and in_it else {}
        mine = who.get(self._me, 0)
        return {"state": "connecting" if self._state == "off" else self._state, "name": self._name, "me": self._me, "wing": mine,
                "demo": False, "shard": short_shard(shard), "wings": list(self._wings.names) if self._wings is not None and in_it else [],
                "leads": in_it and self._wings is not None and self._wings.leads, "pilots": pilots(self._rows, shard, who, mine, far, self._clock()) if in_it else []}
