r"""Serves the web panel with invented figures, to look at it without the game.

usage: web_panel.py [--state ship|foot|jump|targeted|locked|missile|mission|waiting] [--port 8766]

It prints the address of this PC that is already in. Buttons are taken and printed, and
nothing is pressed anywhere. With no --state it goes through all of them, 5 s each.
"""

import argparse
import copy
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _ship(**changes):
    ship = {"name": "Cutlass Black", "class": "DRAK_Cutlass_Black", "hull": 86, "altitude": 240.0, "climb": -6.0, "landed": False,
            "mode": "SCM", "spooling": False, "h2": 71, "quantum": 64, "decoys": 24, "noise": 8,
            "on": {"power": True, "engines": True, "shields": True, "weapons": True, "lights": True, "gear": False, "vtol": False,
                   "quantum": False, "decoupled": False, "gsafe": True, "limiter": False, "doors": False, "locks": True},
            "moving": [], "jump": None}
    ship.update(changes)
    return ship


def _state(**changes):
    state = {"link": "live", "replay": False, "buttons": True, "where": "ship", "place": "Everus Harbor", "ship": _ship(), "foot": None,
             "warning": {"name": "", "full": False}, "mission": None, "art": None}
    state.update(changes)
    return state


MISSION = {"title": "Bounty Hunt: Medium Threat", "giver": "Bounty Guild", "objective": "Neutralize the target ship", "done": 1, "total": 3, "ends": None}
FOOT = {"eva": False, "seated": False, "health": 41, "ceiling": 95, "oxygen": 72, "breathable": False, "armistice": False, "crimes": 0, "food": 64, "drink": 12,
        "heart": 122, "outside": -38}
STATES = {
    "ship": _state(),
    "foot": _state(where="foot", place="New Babbage", ship=None, foot=FOOT),
    "jump": _state(place="Hurston", ship=_ship(mode="NAV", altitude=None, climb=None, jump={"state": "travelling", "to": "Port Tressler", "eta": 95.0, "left": 1.2e9, "ready": None},
                                              on={**_ship()["on"], "quantum": True})),
    "targeted": _state(warning={"name": "targeted", "full": True}),
    "locked": _state(warning={"name": "locked", "full": True}),
    "missile": _state(warning={"name": "missile", "full": True}),
    "mission": _state(mission=MISSION),
    "waiting": _state(link="no_game", buttons=False, where="", place="", ship=None),
}


def state(name):
    """One of STATES, its mission ending within an hour of now."""
    one = copy.deepcopy(STATES[name])
    if one["mission"]:
        one["mission"]["ends"] = time.time() + 2530
    return one


def main():
    from helpers.web.door import Door, new_code, new_secret
    from helpers.web.server import WebServer

    parser = argparse.ArgumentParser()
    parser.add_argument("--state", choices=list(STATES))
    parser.add_argument("--port", type=int, default=8766)
    asked = parser.parse_args()
    names, code, now = [asked.state] if asked.state else list(STATES), new_code(), {}

    def press(name):
        print("pressed", name, flush=True)
        return {"status": "OK", "message": ""}

    now["text"] = json.dumps(state(names[0]))
    server = WebServer(ROOT / "src" / "web", asked.port, Door(new_secret(), code), look=lambda: now["text"], press=press)
    server.start()
    print(f"http://127.0.0.1:{server.port}/{code}", flush=True)
    try:
        while True:
            for name in names:
                now["text"] = json.dumps(state(name))
                server.tell(now["text"])
                time.sleep(5)
    except KeyboardInterrupt:
        server.stop()


if __name__ == "__main__":
    main()
