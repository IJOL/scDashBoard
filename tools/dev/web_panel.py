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
    ship = {"name": "Cutlass Black", "class": "DRAK_Cutlass_Black", "hull": 86, "altitude": 240.0, "sea": False, "climb": -6.0, "landed": False,
            "mode": "SCM", "spooling": False, "h2": 71, "quantum": 64, "decoys": 24, "noise": 8,
            "on": {"power": True, "engines": True, "shields": True, "weapons": True, "lights": True, "gear": False, "vtol": False,
                   "quantum": False, "decoupled": False, "gsafe": True, "limiter": False, "doors": False, "locks": True},
            "moving": [], "jump": None}
    ship.update(changes)
    return ship


MORE = {
    "flight": {"speed": 212, "heading": 174, "g": 2.3, "boost": 62, "boosting": False, "air": 1.2, "doing": "Combat"}, "shields": {"faces": [100, 86, 41, 0], "level": 57},
    "systems": [["plant", True], ["engines", True], ["weapons", True], ["shields", True], ["coolers", True], ["sensors", True], ["life", True]],
    "lights": [["pwr", "ok", False], ["wpn", "ok", False], ["thr", "minor", False], ["shld", "major", False], ["cool", "off", False], ["qdrv", "ok", False], ["radr", "ok", False], ["prox", "minor", False], ["hit", "major", True], ["misl", "ok", False]],
    "aids": [["coupled", True], ["gsafe", True], ["esp", True], ["gravity", True], ["wind", True], ["stability", True], ["proximity", False], ["landing", False], ["limiter", False]],
    "guns": [{"name": "Laser Cannon S5", "count": 2, "ready": 2}, {"name": "Ballistic Gatling S4", "count": 2, "ready": 1}],
    "drive": {"state": "idle", "to": "", "eta": None, "left": None, "spool": 100, "ready": 0},
    "whereabouts": {"path": ["Stanton System", "Hurston", "Everus Harbor"], "law": "Hurston Dynamics", "armistice": False, "crimes": 0},
    "body": {"health": 100, "oxygen": 100, "food": 64, "drink": 51, "heart": 88, "heat": 36.5, "pressure": 1.0, "gravity": 1.0, "radiation": 0, "outside": 21, "breathable": True},
    "server": {"name": "euw1b-230", "fps": 60, "frame": 16.7, "gpu": 8.9, "cpu": 11.9, "vram": [11.6, 14.9], "ping": 113, "server_fps": 30, "down": 191, "up": 100}}


MAP = {"body": "Stanton1", "title": "Hurston", "frame": [130.0, 5.0, 2.2], "elsewhere": 2, "note": "", "rows": [
    {"kind": "contract", "name": "Padre's Storage", "note": "your contract", "at": [0.31, 0.38], "far": "214 km"}, {"kind": "pilot", "name": "Kestrel", "note": "Lorville", "at": [0.62, 0.55], "far": "86 km"},
    {"kind": "pilot", "name": "Nox", "note": "somewhere on Hurston", "at": None, "far": ""},
    {"kind": "saved", "name": "Good cave", "note": "you go back here", "at": [0.42, 0.7], "far": "61 km", "back": True}, {"kind": "saved", "name": "Water", "note": "shared by Vexa_Nova", "at": [0.74, 0.3], "far": "120 km", "back": False},
    {"kind": "saved", "name": "Wreck", "note": "saved spot", "at": [0.76, 0.33], "far": "124 km", "back": False}, {"kind": "saved", "name": "Far camp", "note": "saved spot", "at": None, "far": "900 km", "back": False},
    {"kind": "me", "name": "HDMS-Edmond", "note": "you", "at": [0.5, 0.46], "far": ""}]}


def _state(**changes):
    state = {"link": "live", "replay": False, "buttons": True, "where": "ship", "place": "Everus Harbor", "ship": _ship(), "foot": None, "more": MORE, "map": MAP,
             "warning": {"name": "", "full": False}, "mission": None, "others": [], "ended": None, "art": None, "mode": "pve", "meet": "",
             "spots": {"note": "", "busy": False, "ask": None, "way": {"id": 2, "name": "Good cave", "planet": "Daymar", "tone": "way", "turn": 24, "far": "~12 km", "since": "", "heading": "", "old": False, "lost": False, "elsewhere": False},
                       "list": [{"id": 2, "name": "Good cave", "planet": "Daymar", "far": "12 km", "chosen": True}, {"id": 1, "name": "2.3 km from Nam's Hub", "planet": "Nyx I", "far": "", "chosen": False}]},
             "talk": [{"at": 1798540000, "who": "Mirlo", "text": "Two contacts to the north", "own": False, "lost": False}, {"at": 1798540060, "who": "Kestrel", "text": "On my way", "own": True, "lost": False}],
             "group": {"state": "off", "name": "", "me": "", "wing": 0, "leads": False, "demo": False, "shard": "euw1b-230", "wings": [], "pilots": []}}
    state.update(changes)
    return state


def _pilot(name, ship, state, hull, **changes):
    return {"name": name, "wing": 1, "shields": [100, 80, 40, 0] if ship else [], "speed": 212, "boost": 80, "decoys": 24, "noise": 8, "lights": [], "ship": ship, "state": state, "hull": hull, "health": 100, "trouble": "", "place": "Port Tressler", "here": True, "mode": "SCM", "role": "",
            "eva": False, "air": True, "oxygen": None, "ceiling": None, "art": "", "hit": None, "aimed": False, "around": "Hurston", "far": "70 km", "there": True, "mission": ["Bounty Hunt: High Threat", "Neutralize the target"], "crimes": 0, "shard": "euw1b-230", "game": "PU", "heard": 1, **changes}


MISSION = {"title": "Bounty Hunt: Medium Threat", "giver": "Bounty Guild", "objective": "Neutralize the target ship", "done": 1, "total": 3, "ends": None,
           "objectives": [{"text": "Go to Padre's Storage", "state": "done", "optional": False}, {"text": "Scan the wreck", "state": "passed", "optional": False},
                          {"text": "Neutralize the target ship", "state": "pending", "optional": False}, {"text": "Recover the cargo 0/4", "state": "pending", "optional": True}]}
OTHERS = [{"title": "Courier: Medical Supplies", "objective": "Pick up the box at Everus Harbor", "done": 0, "total": 2},
          {"title": "Hauling: Quantanium", "objective": "Deliver 12/46 SCU to Port Tressler", "done": 1, "total": 3}]
FOOT = {"eva": False, "seated": False, "health": 41, "ceiling": 95, "oxygen": 72, "breathable": False, "armistice": False, "crimes": 0, "food": 64, "drink": 12,
        "heart": 122, "outside": -38, "helmet": {"on": True, "where": ""}}
STATES = {
    "ship": _state(),
    "foot": _state(where="foot", place="New Babbage", ship=None, foot=FOOT, more={**MORE, "flight": None, "shields": None, "systems": [], "lights": [], "aids": [], "guns": [], "drive": None,
                                                                                  "body": {**MORE["body"], "health": 41, "oxygen": 72, "drink": 12, "heart": 122, "outside": -38, "gravity": 0.42, "breathable": False}}),
    "jump": _state(place="Hurston", ship=_ship(mode="NAV", altitude=None, climb=None, jump={"state": "travelling", "to": "Port Tressler", "eta": 95.0, "left": 1.2e9, "ready": None},
                                              on={**_ship()["on"], "quantum": True}),
                   more={**MORE, "drive": {"state": "traveling", "to": "Port Tressler", "eta": 95, "left": 1.2e9, "spool": 100, "ready": 100}}),
    "targeted": _state(warning={"name": "targeted", "full": True}),
    "locked": _state(warning={"name": "locked", "full": True}),
    "missile": _state(warning={"name": "missile", "full": True}),
    "mission": _state(mission=MISSION, others=OTHERS, ended={"title": "Bounty Hunt: Low Threat", "how": "completed"}),
    "group": _state(group={"state": "connected", "name": "Night Ops", "me": "Kestrel", "wing": 1, "leads": True, "demo": False, "shard": "euw1b-230", "wings": ["Fighters", "FPS", "", "", "", ""], "pilots": [
        _pilot("Mirlo", "Hornet F7A Mk II", "missile", 62, trouble="missile"), _pilot("Yunque", "Star Runner", "disabled", 7, trouble="critical"),
        _pilot("Marmota", "", "foot", None, health=42, trouble="low", place="Checkmate", mode="", air=False), _pilot("Tuerca", "Corsair", "flying", 100),
        _pilot("Lince", "Polaris", "landed", 100, here=False)]}),
    "waiting": _state(link="no_game", buttons=False, where="", place="", ship=None, map=None,
                      more={"flight": None, "shields": None, "systems": [], "lights": [], "aids": [], "guns": [], "drive": None, "whereabouts": None, "body": None, "server": None}),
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
