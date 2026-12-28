"""What the web panel shows of the group: each pilot, whoever is in trouble first (helpers.web.group).

It works from what the group part already publishes (PARTICIPANTS_CHANNEL and
REALTIME_STATUS_CHANNEL): nothing more is asked of the others and nothing more is sent.

Decided by gutiforall, 2026-12-28: that somebody is being shot at is not said, for the game does not
tell who shoots nor whether it is worth going; that a missile is coming at them is.
"""

from ..core.channels import PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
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


def _trouble(state, figure) -> str:
    """How bad it is: "missile", "critical", "low" or ""."""
    if state == "missile":
        return state
    if state in ("down", "disabled") or figure is not None and figure < CRITICAL:
        return "critical"
    return "low" if figure is not None and figure < LOW else ""


def pilot(row, shard="", wing=0) -> dict:
    """One participant row (payload.participant_from_envelope) as the page shows it. `here` is
    False on another server, and None when one of the two is not known; `wing` is 0 in none."""
    state = STATES.get(row["status"], "flying" if row["ship"] else "foot")
    away, combat = state in AWAY, row["combat"] or {}
    in_ship = bool(row["ship"]) and not away and state != "down"  # who has died has no ship to show
    health = None if away else 0 if state == "down" else round(row["health"])
    hull = round(row["hull"] * 100) if in_ship else None
    alone = not in_ship and not away
    return {
        "name": row["handle"], "wing": wing, "ship": row["ship"], "state": state, "hull": hull, "health": health,
        "trouble": _trouble(state, hull if in_ship else health),
        "place": row["location"].split("\u203a")[-1].strip(), "here": row["shard"] == shard if row["shard"] and shard else None,
        "mode": combat.get("mode", "") if in_ship else "", "role": combat.get("crew", "") if alone else "",
        "shields": [round(face * 100) for face in row["faces"]] if in_ship else [],  # front, rear, left, right; or one for all
        "speed": combat.get("speed") if in_ship else None, "boost": round(combat["boost"] * 100) if in_ship and "boost" in combat else None,
        "decoys": combat["cm"][0] if in_ship and "cm" in combat else None, "noise": combat["cm"][1] if in_ship and "cm" in combat else None,
        # The ship's warning lights, [name, whether it is red]. Not what is broken: with the hull whole, thr is red with
        # the engines off and shld while the shields come up (gutiforall's recordings of 5.0, 2026-11 and 12).
        "lights": [[name, level == "major"] for name, level in combat.get("alarms", ())] if in_ship else [],
        "eva": alone and bool(combat.get("eva")), "air": not (alone and combat.get("air") is False),
    }


ORDER = {"missile": 0, "critical": 1, "low": 2, "": 3}


def pilots(rows, shard="", who=None, mine=0) -> list:
    """Everybody: who has a missile coming; then one's own wing, the others in order and who is in
    none, whoever is in trouble first in each; then another server, and the menus."""
    shown = [pilot(row, shard, (who or {}).get(row["handle"], 0)) for row in rows]
    shown.sort(key=lambda one: (one["state"] in AWAY, one["here"] is False, one["trouble"] != "missile", not mine or one["wing"] != mine,
                                one["wing"] or 99, ORDER[one["trouble"]], one["name"].casefold()))
    return shown[:PILOTS_MAX]


class Group:
    """The group as it is now, heard on the bus's two channels. `said` is what they last carried: the
    group says once that it is connected, and the panel may be opened later."""

    def __init__(self, wings=None):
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

    def shown(self, on, shard="") -> dict:
        """`on` is the group's switch: off, there is nobody."""
        if not on:
            return {"state": "off", "name": "", "me": "", "wing": 0, "leads": False, "demo": False, "wings": [], "pilots": []}
        in_it = self._state == "connected"
        who = self._wings.who if self._wings is not None and in_it else {}
        mine = who.get(self._me, 0)
        return {"state": "connecting" if self._state == "off" else self._state, "name": self._name, "me": self._me, "wing": mine,
                "demo": False, "wings": list(self._wings.names) if self._wings is not None and in_it else [],
                "leads": in_it and self._wings is not None and self._wings.leads, "pilots": pilots(self._rows, shard, who, mine) if in_it else []}
