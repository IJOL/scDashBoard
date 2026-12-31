"""The page of the saved spots, LOCATIONS (helpers.services.saved_spots), told to the web panel.

The user of the panel, 2026-12-31: "necesito la interfaz para verlo en la edge y un sistema de guardado y
seguimiento". The service does it all; here it is put as the page wants it, and the page's touches are
taken to it. `MadeUp` is the same for the made-up group (helpers.web.demo).
"""

import math
import time

from ..atlas.spots import far

NOTHING = {"note": "", "busy": False, "way": None, "list": [], "ask": None, "on": ""}
NO_SUCH = "that is not there any more"
NOT_YOURS = "it is a place of the game: its name stays"
OF_ANOTHER = "it is of another player: its name stays"
NOBODY = "there is nobody to share it with"
NAME_MAX = 60
NEAR_KM = 20.0  # so near nobody jumps


def _way(line, spot) -> "dict | None":
    """The overlay's line (saved_spots.Line) in parts. `tone` is "way", "here" or "wait"; `turn` the degrees to
    the right, or None with no arrow; `heading` for the compass, on foot; `old` that it asks for a reading."""
    if line is None:
        return None
    parts = line.right.split(" \u00b7 ") if line.tone == "way" else [""]
    since = parts[1] if len(parts) > 1 and (parts[1] == "now" or parts[1].endswith(" ago")) else ""
    heading = line.middle.removeprefix("HEADING ") if line.middle.startswith("HEADING ") else ""
    # Out of the ship the game says nothing of where one goes: after a minute the figure is that of where one was.
    lost = bool(since) and not heading and since.endswith((" min ago", " h ago"))
    return {"id": spot.ident, "name": spot.name, "planet": spot.planet, "tone": line.tone, "turn": line.turn, "far": parts[0], "since": since,
            "heading": heading, "old": len(parts) > 1 and not since, "lost": lost,
            "elsewhere": line.tone == "wait" and line.right.startswith("is ")}


def _route(spots) -> "dict | None":
    """From where to fly to the chosen spot, for whoever is further from it than that."""
    route, spot = spots.route(), spots.chosen
    if route is None or spot is None:
        return None
    away = spots.far_chosen()
    if away is not None and away <= max(route.km, NEAR_KM):
        return None
    return {"name": route.name, "far": far(route.km), "heading": "" if route.heading is None else f"{route.heading:03d}\u00b0", "direct": route.direct}


def told(spots, here=None, shared=None) -> dict:
    """What the page shows. `shared` is who shares them (helpers.services.locations), or None; `here` is where the telemetry has the player (helpers.atlas.spots.Spot), or None."""
    chosen, away = spots.chosen, spots.distances()
    way = _way(spots.way(here.body if here is not None else ""), chosen) if chosen is not None else None
    ask = spots.untold(here.name if here is not None else "")
    if way is not None:
        way["route"] = _route(spots)
    return {"note": (shared.said if shared is not None else "") or spots.note, "busy": spots.busy, "way": way,
            "on": here.body if here is not None else "",
            "list": [{"id": spot.ident, "name": spot.name, "planet": spot.planet, "body": spot.body, "game": not spot.by and spots.of_the_game(spot), "by": spot.by, "group": spot.group, "far": far(away[spot.ident]) if spot.ident in away else "", "chosen": chosen is not None and spot.ident == chosen.ident}
                     for spot in spots.all],
            "ask": None if ask is None else {"planet": ask[0], "places": [list(one) for one in ask[1]], "known": ask[2]}}


def do(spots, data, playing, shared=None) -> str:
    """A touch: {"do": "save" | "ask" | "go" | "stop" | "rename" | "forget" | "share" | "here" | "to", "id", "name"}; "" or why not.
    `playing()` says why the game cannot be asked, or ""."""
    what, ident = data.get("do"), data.get("id")
    if what in ("save", "ask"):
        why = playing()
        if not why:
            spots.touched(what == "save")
        return why
    if what == "stop":
        spots.halt()
        return ""
    if what == "here":
        return spots.i_am_at(ident)
    if what == "to":
        return spots.go_to(ident, data.get("name"))
    saved = spots.find(ident) if type(ident) is int else None
    if saved is None:
        return NO_SUCH
    if what == "go":
        spots.go(ident)
    elif what == "forget":
        spots.forget(ident)
        if shared is not None:
            shared.forgotten(saved)
    elif what == "share" and not saved.by:
        if shared is None:
            return NOBODY
        shared.toggle(ident)
    elif what == "rename" and isinstance(data.get("name"), str):
        if saved.by:
            return OF_ANOTHER
        if spots.of_the_game(saved):
            return NOT_YOURS
        spots.rename(ident, data["name"])
        if shared is not None:
            shared.renamed(ident)
    else:
        return "no such thing"
    return ""


class MadeUp:
    """Three spots and a ship that flies to the one that is touched, for the page to be seen without the game."""

    FLIGHT_S = 80.0  # to get there

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._spots = {1: ["Shubin SCD-1", "Daymar", 312.0], 2: ["2.3 km from Bountiful Harvest", "Daymar", 46.0], 3: ["Spot 3", "Daymar", 18.4]}
        self._chosen, self._since, self._note, self._noted = 3, clock(), "", -99.0
        self._shared = set()

    def _tell(self, words):
        self._note, self._noted = words, self._clock()

    def _left(self, ident) -> float:
        """Its km, less what has been flown towards it."""
        gone = (self._clock() - self._since) / self.FLIGHT_S if ident == self._chosen else 0.0
        return self._spots[ident][2] * max(0.0, 1 - gone)

    def told(self) -> dict:
        way, note = None, self._note if self._clock() - self._noted < 4 else ""
        if self._chosen is not None:
            (name, planet, _km), left = self._spots[self._chosen], self._left(self._chosen)
            at = self._clock() - self._since
            turn = round(74 * math.exp(-at / 9) * math.cos(at / 5) / 2) * 2
            here = left < .1
            way = {"id": self._chosen, "name": name, "planet": planet, "tone": "here" if here else "way", "turn": None if left < .3 else turn if abs(turn) > 2 else 0,
                   "far": "" if here else f"~{far(left)}", "since": "", "heading": "", "old": False, "lost": False, "elsewhere": False, "route": None if self._chosen else {"name": "ArcCorp Mining Area 141", "far": "146 km", "heading": "319\u00b0", "direct": False}}
        return {"note": note, "busy": False, "way": way, "ask": None, "on": "Stanton2b",
                "list": [{"id": ident, "name": name, "planet": planet, "body": "Stanton2b", "game": name.startswith("Shubin"), "by": "Vexa_Nova" if ident == 2 else "", "group": "" if ident in self._shared else None, "far": far(self._left(ident)), "chosen": ident == self._chosen} for ident, (name, planet, _km) in sorted(self._spots.items(), reverse=True) if ident]}

    def do(self, data) -> str:
        what, ident = data.get("do"), data.get("id")
        if what == "save":
            ident = max(self._spots, default=0) + 1
            self._spots[ident], self._chosen, self._since = [f"Spot {ident}", "Daymar", 0.0], ident, self._clock()
            self._tell(f"Saved, you go back to it: Spot {ident}")
        elif what == "ask":
            self._tell("You are 4.1 km from Shubin SCD-1")
        elif what == "stop":
            self._chosen = None
        elif what == "to":
            self._spots[0], self._chosen, self._since = [str(data.get("name")), "Daymar", 128.0], 0, self._clock()
        elif type(ident) is not int or not ident or ident not in self._spots:
            return NO_SUCH
        elif what == "go":
            self._chosen, self._since = ident, self._clock()
        elif what == "forget":
            del self._spots[ident]
            self._chosen = None if self._chosen == ident else self._chosen
        elif what == "share":
            self._shared ^= {ident}
            self._tell("Shared with everybody" if ident in self._shared else "No longer shared")
        elif what == "rename":
            self._spots[ident][0] = " ".join(str(data.get("name", "")).split())[:NAME_MAX] or self._spots[ident][0]
        return ""
