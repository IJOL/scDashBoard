"""What the web panel shows of the group: each pilot, whoever is in trouble first (helpers.web.group).

It works from what the group part already publishes (PARTICIPANTS_CHANNEL and
REALTIME_STATUS_CHANNEL): nothing more is asked of the others and nothing more is sent.

Decided by gutiforall, 2026-12-28: that somebody is being shot at is not said, for the game does not
tell who shoots nor whether it is worth going; that a missile is coming at them is.
"""

from ..core.channels import PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..realtime import payload as p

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


def pilot(row, shard="") -> dict:
    """One participant row (payload.participant_from_envelope) as the page shows it. `here` is
    False on another server, and None when one of the two is not known."""
    state = STATES.get(row["status"], "flying" if row["ship"] else "foot")
    away, combat = state in AWAY, row["combat"] or {}
    in_ship = bool(row["ship"]) and not away
    health = None if away else 0 if state == "down" else round(row["health"])
    hull = round(row["hull"] * 100) if in_ship else None
    alone = not in_ship and not away
    return {
        "name": row["handle"], "ship": row["ship"], "state": state, "hull": hull, "health": health,
        "trouble": _trouble(state, hull if in_ship else health),
        "place": row["location"].split("\u203a")[-1].strip(), "here": row["shard"] == shard if row["shard"] and shard else None,
        "mode": combat.get("mode", "") if in_ship else "", "role": combat.get("crew", "") if alone else "",
        "eva": alone and bool(combat.get("eva")), "air": not (alone and combat.get("air") is False),
    }


ORDER = {"missile": 0, "critical": 1, "low": 2, "": 3}


def pilots(rows, shard="") -> list:
    """Everybody, whoever is in trouble first, then this server's, then the others, then the menus."""
    shown = [pilot(row, shard) for row in rows]
    shown.sort(key=lambda one: (one["state"] in AWAY, one["here"] is False, ORDER[one["trouble"]], one["name"].casefold()))
    return shown[:PILOTS_MAX]


class Group:
    """The group as it is now, heard on the bus's two channels. `said` is what they last carried: the
    group says once that it is connected, and the panel may be opened later."""

    def __init__(self):
        self._rows, self._state, self._name = [], "off", ""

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
        elif state in ("connecting", "error", "stale"):
            self._state, self._rows = "connecting" if state == "connecting" else "error", []
        elif state == "disabled":
            self._state, self._rows = "off", []

    def shown(self, on, shard="") -> dict:
        """`on` is the group's switch: off, there is nobody."""
        if not on:
            return {"state": "off", "name": "", "pilots": []}
        return {"state": "connecting" if self._state == "off" else self._state, "name": self._name,
                "pilots": pilots(self._rows, shard) if self._state == "connected" else []}
