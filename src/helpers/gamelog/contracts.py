"""Every accepted contract with its objectives, which only the Game.log says: the telemetry has
the tracked one and its current objective. After gutiforall's reader.

It hears the events of events.py. The notices of the HUD carry the mission and the objective they
are about, and how a contract ends comes by itself too. In the logs of LIVE 5.0, 2026-12-18 to 27, there
is one contract, and one of its objectives was done without the game saying so: an objective
that is still open when a later one is done is `passed`, for it may not be there any more.
"""

import re
from collections import OrderedDict

MARKS = re.compile(r"<[^<>]*>")
IN_THE_GAME = "SC_Default"      # the mode in which contracts are; the menu and Arena Commander have none
CONTRACTS, OBJECTIVES = 8, 14   # the last ones, that are shown
TOLD_S = 120.0                  # how long the end of one is told

HOW = {"COMPLETED": "completed", "COMPLETE": "completed", "FAILED": "failed", "FAIL": "failed"}
STATES = {"COMPLETED": "done", "FAILED": "failed", "WITHDRAWN": "withdrawn"}


def _plain(text) -> str:
    """A text of the game without its marks, in one line, and without the colon at its end."""
    return " ".join(MARKS.sub("", text).split()).rstrip(":").strip()


class Contracts:
    def __init__(self):
        self.reset()

    def reset(self):
        self._active = OrderedDict()  # mission -> {"title", "objectives": {id: {"text", "state", "optional"}}}
        self._contract_of = {}        # mission -> the contract's own id
        self._ended = None            # (title, how, when)
        self._me = None

    # -- hearing ------------------------------------------------------------------------

    def hear(self, name, data):
        handler = getattr(self, f"_on_{name}", None)
        if handler is not None:
            handler(data)

    def _on_player(self, data):
        self._me = self._me or data["player_id"]

    def _on_mode_start(self, data):
        if data["gamerules"] != IN_THE_GAME:
            self._active.clear()

    def _on_mission_contract(self, data):
        self._contract_of[data["mission_id"]] = data["contract_id"]

    def _on_objective_state(self, data):
        if data["state"] in STATES:
            self._mark(data["mission_id"], data["objective_id"], STATES[data["state"]])

    def _on_mission_ended(self, data):
        self._end(data["mission_id"], HOW.get(data["state"].upper()), data["at"])

    def _on_mission_closed(self, data):
        if self._me in (None, data["player_id"]):
            self._on_mission_ended(data)

    def _on_player_left(self, data):
        if data["player_id"] == self._me:
            self._end(data["mission_id"], None, data["at"])

    def _on_notification(self, data):
        mission, objective = data["mission_id"], data["objective_id"]
        kind, _, rest = _plain(data["message"]).partition(":")
        rest = rest.strip()
        if kind == "Contract Accepted":
            if mission not in self._active:  # the game tells again of the ones that there are
                self._active[mission] = {"title": rest, "objectives": OrderedDict()}
        elif kind == "New Objective" and objective and mission in self._active:
            optional = rest.upper().startswith("OPTIONAL:")
            before = self._active[mission]["objectives"].get(objective)
            self._active[mission]["objectives"][objective] = {
                "text": rest[len("OPTIONAL:"):].strip() if optional else rest, "optional": optional, "state": before["state"] if before else "pending"}
        elif kind in ("Objective Complete", "Objective Failed", "Objective Withdrawn"):
            self._mark(mission, objective, {"Complete": "done", "Failed": "failed", "Withdrawn": "withdrawn"}[kind.split()[1]])
        elif kind in ("Contract Complete", "Contract Failed", "Contract Withdrawn"):
            self._end(mission, HOW.get(kind.split()[1].upper()), data["at"])

    def _mark(self, mission, objective, state):
        objectives = self._active.get(mission, {}).get("objectives", {})
        if objective not in objectives:
            return  # the game's own hidden ones have no text
        if state == "withdrawn":
            del objectives[objective]
        else:
            objectives[objective]["state"] = state

    def _end(self, mission, how, when):
        contract = self._active.pop(mission, None)
        self._contract_of.pop(mission, None)
        if contract and how:
            self._ended = contract["title"], how, when

    # -- what it knows ----------------------------------------------------------------

    def look(self, now) -> dict:
        ended = self._ended if self._ended and now - self._ended[2] <= TOLD_S else None
        return {"active": [{"id": mission, "contract": self._contract_of.get(mission, ""), "title": one["title"], "objectives": _told(one["objectives"].values())}
                           for mission, one in list(self._active.items())[-CONTRACTS:]],
                "ended": {"title": ended[0], "how": ended[1]} if ended else None}


def _told(objectives) -> list:
    """The last objectives, and which of the open ones are behind."""
    out, later = [], False
    for one in reversed(list(objectives)):
        state = "passed" if later and one["state"] == "pending" and not one["optional"] else one["state"]
        later = later or (state == "done" and not one["optional"])
        out.append({"text": one["text"], "state": state, "optional": one["optional"]})
    return out[::-1][-OBJECTIVES:]
