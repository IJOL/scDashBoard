r"""Serves the web panel with invented figures, to look at it without the game.

usage: web_panel.py [--state <one of STATES>] [--port 8766]

It prints the address of this PC that is already in. Buttons are taken and printed, and
nothing is pressed anywhere. With no --state it goes through all of them, 5 s each.

The states, the answers and the drawings are web_shots.py's too, that takes pictures of them all.
"""

import argparse
import copy
import json
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

BUILD = "5.0.205"  # the game's version that the invented drawings are of


def _drawn(ship=""):
    """`art` of a state: which drawings of the game there are; `ship` is the one of the ship that is flown."""
    return {"build": BUILD, "ship": ship}


# --- the ship, and all that a big screen says of it ------------------------------------------------

def _ship(**changes):
    ship = {"name": "Cutlass Black", "class": "DRAK_Cutlass_Black", "hull": 86, "altitude": 240.0, "sea": False, "climb": -6.0, "landed": False,
            "mode": "SCM", "spooling": False, "h2": 71, "quantum": 64, "decoys": 24, "noise": 8,
            "on": {"power": True, "engines": True, "shields": True, "weapons": True, "lights": True, "gear": False, "vtol": False,
                   "quantum": False, "decoupled": False, "gsafe": True, "limiter": False, "doors": False, "locks": True},
            "moving": [], "jump": None}
    ship.update(changes)
    return ship


def _on(**changes):
    return {**_ship()["on"], **changes}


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
AFOOT = {"flight": None, "shields": None, "systems": [], "lights": [], "aids": [], "guns": [], "drive": None}  # what there is not, out of a ship
NOBODY = {**AFOOT, "whereabouts": None, "body": None, "server": None}
SHIELDS_OFF = [[name, on and name not in ("shields", "weapons")] for name, on in MORE["systems"]]


# --- the map, the saved spots and what is said -----------------------------------------------------

MAP = {"body": "Stanton1", "title": "Hurston", "frame": [130.0, 5.0, 2.2], "elsewhere": 2, "note": "", "rows": [
    {"kind": "contract", "name": "Padre's Storage", "note": "your contract", "at": [0.31, 0.38], "far": "214 km"}, {"kind": "pilot", "name": "Kestrel", "note": "Lorville", "at": [0.62, 0.55], "far": "86 km"},
    {"kind": "pilot", "name": "Nox", "note": "somewhere on Hurston", "at": None, "far": ""},
    {"kind": "saved", "name": "Good cave", "note": "you go back here", "at": [0.42, 0.7], "far": "61 km", "back": True}, {"kind": "saved", "name": "Water", "note": "shared by Vexa_Nova", "at": [0.74, 0.3], "far": "120 km", "back": False},
    {"kind": "saved", "name": "Wreck", "note": "saved spot", "at": [0.76, 0.33], "far": "124 km", "back": False}, {"kind": "saved", "name": "Far camp", "note": "saved spot", "at": None, "far": "900 km", "back": False},
    {"kind": "me", "name": "HDMS-Edmond", "note": "you", "at": [0.5, 0.46], "far": ""}]}
MAP_LATER = {"body": "Stanton2b", "title": "Daymar", "frame": [12.0, -31.0, 1.0], "elsewhere": 0, "note": "", "rows": [
    {"kind": "me", "name": "Shubin SCD-1", "note": "you", "at": [0.9, 0.9], "far": ""}, {"kind": "contract", "name": "The wreck", "note": "your contract", "at": [0.7, 0.2], "far": ""},
    {"kind": "pilot", "name": "Mirlo", "note": "Bountiful Harvest", "at": [0.3, 0.3], "far": "12 km"}, {"kind": "pilot", "name": "Lince", "note": "Bountiful Harvest", "at": [0.31, 0.31], "far": "12 km"}, {"kind": "pilot", "name": "Garza", "note": "Bountiful Harvest", "at": [0.33, 0.36], "far": "13 km"}]}


def _spot(ident, name, planet="Daymar", far="", **changes):
    return {"id": ident, "name": name, "planet": planet, "body": "Stanton2b", "game": False, "by": "", "group": None, "far": far, "chosen": False, **changes}


def _way(**changes):
    return {"id": 2, "name": "Good cave", "planet": "Daymar", "tone": "way", "turn": 24, "far": "~12 km", "since": "", "heading": "", "old": False, "lost": False, "elsewhere": False, "route": None, **changes}


def _spots(**changes):
    return {"note": "", "busy": False, "ask": None, "on": "Stanton2b", "way": _way(),
            "list": [_spot(2, "Good cave", far="12 km", chosen=True), _spot(1, "2.3 km from Nam's Hub", "Nyx I", body="Nyx1")], **changes}


MANY_SPOTS = [_spot(9, "Vexa's mine", far="3.4 km", by="Vexa_Nova"), _spot(8, "Cave", far="1,204 km", by="Power"), _spot(7, "Loot", far="88 km", group=""), _spot(6, "Old wreck", far="146 km", group="Night Ops"),
              _spot(5, "Shubin SCD-1", far="312 km", game=True), _spot(4, "Spot 4", "Hurston", body="Stanton1"), _spot(3, "near Lorville", "Hurston", body="Stanton1"), _spot(2, "Good cave", far="12 km", chosen=True), _spot(1, "2.3 km from Nam's Hub", "Nyx I", body="Nyx1")]
UNCHOSEN = [{**one, "chosen": False} for one in MANY_SPOTS]
ASK = {"planet": "Daymar", "places": [[11, "Bountiful Harvest Hydroponics"], [12, "Shubin Mining Facility SCD-1"]], "known": False}
TALK = [{"at": 1798540000, "who": "Mirlo", "text": "Two contacts to the north", "own": False, "lost": False}, {"at": 1798540060, "who": "Kestrel", "text": "On my way", "own": True, "lost": False}]
MUCH_TALK = [*({"at": 1798530000 + 61 * n, "who": ("Mirlo", "Yunque", "Kestrel", "Ship")[n % 4], "text": f"Line {n}" + " of what one says when there is a lot to say" * (n % 3), "own": n % 4 == 2, "lost": n == 34} for n in range(36)),
             {"at": 1798540000, "group": "Night Ops"}, {"at": 1798540020, "group": ""}, {"at": 1798540040, "who": "", "text": "Power", "own": True, "lost": True}, {"at": 1798540060, "who": "Mirlo", "text": "Down", "own": False, "lost": False}]


# --- the group -------------------------------------------------------------------------------------

OUT = {"state": "off", "name": "", "me": "", "wing": 0, "leads": False, "demo": False, "shard": "euw1b-230", "wings": [], "pilots": []}
WINGS = ["Fighters", "FPS", "Casa Pepe", "", "", ""]


def _group(*pilots, **changes):
    return {"state": "connected", "name": "Night Ops", "me": "Kestrel", "wing": 1, "leads": True, "demo": False, "shard": "euw1b-230", "wings": WINGS, "pilots": list(pilots), **changes}


def _pilot(name, ship, state, hull, **changes):
    return {"name": name, "wing": 1, "shields": [100, 80, 40, 0] if ship else [], "speed": 212, "boost": 80, "decoys": 24, "noise": 8, "lights": [], "ship": ship, "state": state, "hull": hull, "health": 100, "trouble": "", "place": "Port Tressler", "here": True, "mode": "SCM", "role": "",
            "eva": False, "air": True, "oxygen": None, "ceiling": None, "art": "", "hit": None, "aimed": False, "around": "Hurston", "far": "70 km", "there": True, "mission": ["Bounty Hunt: High Threat", "Neutralize the target"], "crimes": 0, "shard": "euw1b-230", "game": "PU", "heard": 1, **changes}


def _walker(name, state, health, **changes):
    """Somebody who is in no ship."""
    return _pilot(name, "", state, None, **{"health": health, "speed": None, "boost": None, "decoys": None, "noise": None, "mode": "", "mission": None, "there": False, "far": "", **changes})


FEW = [_pilot("Mirlo", "Hornet F7A Mk II", "missile", 62, trouble="missile"), _pilot("Yunque", "Star Runner", "disabled", 7, trouble="critical"),
       _pilot("Marmota", "", "foot", None, health=42, trouble="low", place="Checkmate", mode="", air=False), _pilot("Tuerca", "Corsair", "flying", 100),
       _pilot("Lince", "Polaris", "landed", 100, here=False)]
FLEET = [
    _pilot("Mirlo", "Hornet F7A Mk II", "missile", 62, trouble="missile", art="anvl_hornet_f7a", lights=[["misl", True], ["shld", False]], hit=0, boost=20, decoys=0, noise=1),
    _pilot("Yunque", "Star Runner", "disabled", 7, trouble="critical", art="crus_starrunner", shields=[0, 0, 0, 0], lights=[["pwr", True], ["thr", True], ["cool", False], ["qdrv", True]], health=38, speed=0, boost=None, decoys=None, noise=None),
    _pilot("Tuerca", "Corsair", "flying", 100, aimed=True, art="drak_corsair", shields=[72], hit=2, crimes=3),
    _pilot("Halcon", "Gladius", "flying", 44, trouble="low", art="aegs_gladius", decoys=6, noise=4, boost=34, place="", far="", there=False, mission=["Escort", ""]),
    _pilot("On", "Cutter", "flying", 91, wing=2, mode="NAV", shields=[0, 0, 0, 0], art="", mission=None),
    _pilot("Lince", "Polaris", "landed", 100, wing=2, here=False, shard="use1b-110", heard=31, art="rsi_polaris", speed=0),
    _pilot("Cometa", "Carrack", "quantum", 88, wing=2, mode="QT", shields=[0], place="", around="", far="", there=False, art="anvl_carrack"),
    _pilot("Tortuga", "Terrapin", "tunnel", 97, wing=3, here=None, shard="", heard=None, art="anvl_terrapin", game=""),
    _walker("Marmota", "foot", 42, wing=3, trouble="low", place="Checkmate", air=False, oxygen=61, ceiling=88),
    _walker("Nutria", "foot", 100, wing=3, place="Lorville", eva=True, air=False, oxygen=44, there=True, far="1,204 km", trouble="low", mission=["Salvage", "Reach the wreck"]),
    _walker("Garza", "seated", 96, wing=0, role="Gunner", place="Everus Harbor", crimes=1),
    _walker("Tejon", "seated", 100, wing=0, place="Everus Harbor", oxygen=100, ceiling=100),
    _walker("Down", "down", 0, wing=0, trouble="critical", place="Daymar"),
    _walker("Alondra", "menu", None, wing=0, place="", heard=4, game="", shard="", here=None),
    _walker("Zorro", "loading", None, wing=1, place="", heard=26, game="AC", here=False, shard="use1b-110"),
    _pilot("Vexa_Nova", "Constellation Andromeda", "flying", 23, wing=0, trouble="critical", art="rsi_constellation", place="A place with quite a long name, over there", lights=[["wpn", True]], far="12,040 km"),
]
FLEET_LATER = [{**one, **({"hull": 61, "hit": None, "decoys": 23} if one["name"] == "Mirlo" else {"wing": 1} if one["name"] == "Garza" else {})} for one in FLEET if one["name"] != "Yunque"] + [_pilot("Abeja", "Avenger Titan", "flying", 100, wing=4)]
LOOSE = [{**one, "wing": 0} for one in FLEET[:9]]


# --- the contracts, and somebody on foot -------------------------------------------------------------

MISSION = {"title": "Bounty Hunt: Medium Threat", "giver": "Bounty Guild", "objective": "Neutralize the target ship", "done": 1, "total": 3, "ends": None,
           "objectives": [{"text": "Go to Padre's Storage", "state": "done", "optional": False}, {"text": "Scan the wreck", "state": "passed", "optional": False},
                          {"text": "Neutralize the target ship", "state": "pending", "optional": False}, {"text": "Recover the cargo 0/4", "state": "pending", "optional": True}]}
LONG_MISSION = {**MISSION, "title": "Locations: a contract with quite a lot to do and a title that takes more than one line", "objective": "Deliver 3/9 SCU of Stims to the Power station", "done": 9, "total": 22, "ends": None,
                "objectives": [{"text": f"Deliver {n}/9 SCU of Stims to the Power station" if n == 9 else f"Take box {n} to Everus Harbor", "state": ("done", "passed", "pending", "failed")[0 if n < 8 else 1 if n == 8 else 2], "optional": n % 5 == 0} for n in range(1, 23)]}
OTHERS = [{"title": "Courier: Medical Supplies", "objective": "Pick up the box at Everus Harbor", "done": 0, "total": 2},
          {"title": "Hauling: Quantanium", "objective": "Deliver 12/46 SCU to Port Tressler", "done": 1, "total": 3}]
FOOT = {"eva": False, "seated": False, "health": 41, "ceiling": 95, "oxygen": 72, "breathable": False, "armistice": False, "crimes": 0, "food": 64, "drink": 12,
        "heart": 122, "outside": -38, "helmet": {"on": True, "where": ""}}


def _state(**changes):
    state = {"link": "live", "replay": False, "buttons": True, "where": "ship", "place": "Everus Harbor", "ship": _ship(), "foot": None, "more": MORE, "map": MAP,
             "warning": {"name": "", "full": False}, "mission": None, "others": [], "ended": None, "art": _drawn("drak_cutlass_black"), "mode": "pve", "meet": "",
             "spots": _spots(), "talk": TALK, "group": OUT}
    state.update(changes)
    return state


def _afoot(body=None, **changes):
    """On foot: `changes` are the pilot's figures, `body` what a big screen says besides."""
    foot = {**FOOT, **changes}
    return _state(where="foot", place="New Babbage", ship=None, foot=foot, art=_drawn(), more={**MORE, **AFOOT, "body": {**MORE["body"], **{key: foot[key] for key in ("health", "oxygen", "food", "drink", "heart", "outside", "breathable")}, **(body or {})}})


def _nobody(link, **changes):
    return _state(link=link, buttons=False, where="", place="", ship=None, map=None, art=_drawn(), more=NOBODY, **changes)


STATES = {
    # in a ship
    "ship": _state(),
    "ship-later": _state(ship=_ship(hull=85)),
    "undrawn": _state(art=None),
    "unknown": _state(place="", ship=_ship(hull=None, altitude=None, climb=None, mode=None, h2=None, quantum=None, decoys=None, noise=None, on=dict.fromkeys(_ship()["on"])), map=None, mode=None, spots=None, talk=[],
                      more={**MORE, "flight": {"speed": None, "heading": None, "g": None, "boost": None, "boosting": None, "air": None, "doing": None}, "shields": None, "drive": None, "whereabouts": None, "body": {key: None for key in MORE["body"]}, "server": {key: None for key in MORE["server"]}}),
    "whole": _state(ship=_ship(hull=100, altitude=2.0, climb=0.0, landed=True, h2=100, quantum=100, on=_on(gear=True, doors=True, locks=False, lights=None, vtol=True)), place="Lorville",
                    more={**MORE, "shields": {"faces": [100], "level": 100}, "flight": {**MORE["flight"], "speed": 0, "g": 1.0, "boost": 100, "doing": "Quantum navigation"}, "whereabouts": {**MORE["whereabouts"], "path": ["Lorville"], "armistice": True}}),
    "broken": _state(ship=_ship(hull=12, altitude=84.0, climb=-42.0, h2=3, quantum=4, decoys=0, noise=0, on=_on(lights=False, decoupled=True, limiter=True)),
                     more={**MORE, "systems": [["plant", True], ["engines", False]] + SHIELDS_OFF[2:], "shields": {"faces": [0, 0, 0, 0], "level": 0}, "flight": {**MORE["flight"], "g": -9.8, "heading": 0}, "guns": [{"name": "Laser Cannon S5", "count": 1, "ready": 0}], "body": {**MORE["body"], "health": 11, "oxygen": 20, "heart": 171, "heat": 41.2, "radiation": 63, "outside": -112, "breathable": False}, "server": {**MORE["server"], "ping": 420, "server_fps": 6, "fps": 19, "vram": [14.8, 14.9]}}),
    "nav": _state(ship=_ship(mode="NAV", spooling=True, moving=["gear"], on=_on(gear=None, shields=False, weapons=False)), more={**MORE, "systems": SHIELDS_OFF, "drive": {"state": "cooldown", "to": "", "eta": None, "left": None, "spool": 40, "ready": None}}),
    "jump": _state(place="Hurston", ship=_ship(mode="NAV", altitude=None, climb=None, jump={"state": "travelling", "to": "Port Tressler", "eta": 95.0, "left": 1.2e9, "ready": None},
                                              on={**_ship()["on"], "quantum": True}),
                   more={**MORE, "drive": {"state": "traveling", "to": "Port Tressler", "eta": 95, "left": 1.2e9, "spool": 100, "ready": 100}}),
    "aligning": _state(ship=_ship(mode="NAV", jump={"state": "aligning", "to": "", "eta": None, "left": None, "ready": 42}), more={**MORE, "drive": {"state": "aligning", "to": "Hurston", "eta": None, "left": None, "spool": 100, "ready": 42}}),
    "missile": _state(warning={"name": "missile", "full": True}),
    "buttons-off": _state(buttons=False),
    # on foot
    "foot": _afoot({"gravity": 0.42}),
    "fit": _afoot({"heat": 35.1}, health=100, ceiling=100, oxygen=100, breathable=True, armistice=True, crimes=2, food=4, drink=15, heart=70, outside=21, helmet={"on": False, "where": "belt"}),
    "eva": _afoot({"pressure": None, "gravity": None, "heat": None}, eva=True, health=20, ceiling=62, oxygen=44, helmet=None, armistice=None, crimes=None, food=None, drink=None, heart=None, outside=None),
    # with nobody in the game
    "waiting": _nobody("no_game"), "menu": _nobody("live"),
    # contracts
    "mission": _state(mission=MISSION, others=OTHERS, ended={"title": "Bounty Hunt: Low Threat", "how": "completed"}),
    "mission-plain": _state(mission={**MISSION, "giver": "", "objective": "", "done": 0, "total": 0, "objectives": []}, ended={"title": "Bounty Hunt: Low Threat", "how": "failed"}),
    "mission-others": _state(others=OTHERS),
    # the group
    "group": _state(group={**_group(*FEW), "wings": ["Fighters", "FPS", "", "", "", ""]}),
    "fleet": _state(group=_group(*FLEET), mission=MISSION),
    "fleet-later": _state(group=_group(*FLEET_LATER), mission=MISSION, talk=[*TALK, {"at": 1798540100, "who": "Abeja", "text": "Hello", "own": False, "lost": False}]),
    "fleet-pvp": _state(group=_group(*FLEET), mode="pvp"),
    "loose": _state(group=_group(*LOOSE, wing=0, leads=False, wings=["", "", "", "", "", ""])),
    "alone": _state(group=_group(wing=0, leads=False, wings=[])),
    "unreached": _state(group={**OUT, "state": "error"}),
    "talked": _state(group=_group(*FEW[:2]), talk=MUCH_TALK),
    # the saved spots
    "spots-many": _state(spots=_spots(list=MANY_SPOTS, ask=ASK, note="Shared with everybody", way=_way(turn=-131, far="12 km"))),
    "spots-route": _state(spots=_spots(list=UNCHOSEN, busy=True, ask={**ASK, "known": "taught"}, way=_way(id=0, name="Jumptown", turn=None, far="8,412 km", heading="319\u00b0", since="now", route={"name": "ArcCorp Mining Area 141", "far": "146 km", "heading": "319\u00b0", "direct": False}))),
    "spots-here": _state(spots=_spots(way=_way(tone="here", turn=None, far=""))),
    "spots-free": _state(spots=_spots(list=UNCHOSEN, way=None)),
    "spots-none": _state(spots=_spots(list=[], way=None, on="", note="Off in SETTINGS: Find me with /showlocation")),
    "spots-lost": _state(spots=_spots(way=_way(turn=None, far="4.1 km", since="7 min ago", lost=True))),
}


def state(name, now=None):
    """One of STATES, its mission ending within an hour of `now`."""
    one = copy.deepcopy(STATES[name])
    if one["mission"] and name != "mission-plain":
        one["mission"]["ends"] = (time.time() if now is None else now) + 2530
    return one


# --- what the PC answers -----------------------------------------------------------------------------

def _place(number, name, kind, area="", also=""):
    return [number, name, kind, area, f"{name} {also}".strip()]


def _planet(ident, name, *bodies):
    return {"id": ident, "name": name, "bodies": [{"id": ident, "name": name, "places": bodies[0]}, *({"id": ident + letter, "name": moon, "places": places} for letter, moon, places in bodies[1:])]}


PLACES = {"made": f"{BUILD} 180", "systems": [
    {"id": "PYRO", "name": "Pyro", "planets": [_planet("Pyro1", "Pyro I", [_place(170, "Checkmate Depot", "Depot")]), _planet("Pyro5", "Pyro V", [], ("a", "Ignis", [_place(171, "Ashland", "Camp", "The Ashland region")]), ("b", "Vatra", []))]},
    {"id": "STANTON", "name": "Stanton", "planets": [
        _planet("Stanton1", "Hurston", [_place(1, "Lorville", "Landing zone"), *(_place(n, f"Outpost {n}", "Outpost", "", "HDMS") for n in range(2, 156))], ("a", "Arial", [_place(156, "HDMS-Bezdek", "Mine")])),
        _planet("Stanton2", "Crusader", [], ("a", "Cellin", [_place(160, "Security Post Kareah", "Security post")]),
                ("b", "Daymar", [_place(161, "Bountiful Harvest Hydroponics", "Farm"), _place(162, "Jump Town", "Drug lab", "The Wolf Point aid shelter", "Jumptown"), _place(163, "Shubin Mining Facility SCD-1", "Mine", "Shubin"), _place(164, "Power", "Site")]))]},
    {"id": "NYX", "name": "Nyx", "planets": [_planet("Nyx1", "Nyx I", [_place(175, "Nam's Hub", "Homes")])]}]}
FAR = {"far": {"161": "46 km", "162": "8.4 km", "163": "312 km", "2": "900 m", "3": "1,204 km"}}
GROUPS = [{"id": "a", "name": "Night Ops", "private": True, "everyone": False, "pilots": 6, "orders": False, "mine": True, "owned": True}, {"id": "b", "name": "Everyone", "private": False, "everyone": True, "pilots": 14, "orders": False, "mine": False, "owned": False},
          {"id": "c", "name": "Commanders", "private": True, "everyone": False, "pilots": 1, "orders": True, "mine": False, "owned": False}, {"id": "d", "name": "Open skies", "private": False, "everyone": False, "pilots": 0, "orders": False, "mine": False, "owned": False},
          {"id": "e", "name": "Private", "private": True, "everyone": False, "pilots": 2, "orders": True, "mine": False, "owned": True}]
ANOTHER_GROUP = [{**one, "mine": one["everyone"], "owned": False} for one in GROUPS]  # one is in the one of everybody
# On MY PANEL, what the first layouts have not.
ARRANGED = {"page": "own",
            "desk-ship": "ship,0,0,4,4;hydrogen,4,0,1,1;quantum,5,0,1,1;decoys,6,0,1,1;noise,7,0,1,1;place,4,1,2,1;mission,6,1,3,2;way,9,0,3,2;squad,4,3,4,2;squadmore,0,5,6,5;vitals,6,5,6,2;contract,12,0,4,10;server,6,7,6,3",
            "desk-foot": "food,0,0,1,1;drink,1,0,1,1;outside,2,0,1,1;air,3,0,1,1;zone,0,1,1,1;crimes,1,1,1,1;place,2,1,2,1;figure,4,0,2,4;mission,6,0,3,2;way,9,0,4,2;squadmore,0,4,6,4;squad,6,2,4,3;contract,10,2,4,6;hull,14,0,2,2;foot0,14,2,1,1;nothing,14,3,1,1",
            "bar-ship": "hydrogen,0,0,1,1;quantum,1,0,1,1;place,0,1,2,1;mission,0,2,3,2;way,2,0,3,2;squad,5,0,3,4;contract,8,0,4,4;guns,3,2,2,2", "bar-foot": "figure,0,0,2,4;vitals,2,0,6,2;map,2,2,4,2;where,6,2,3,2;squadmore,9,0,3,4",
            "wide-ship": "flight,0,0,8,2;signals,0,2,4,2;systems,4,2,2,2;aids,6,2,2,2", "wide-foot": "figure,0,0,2,4;contract,2,0,3,4;squadmore,5,0,3,4",
            "tall-ship": "shields,0,0,4,3;drive,0,3,4,2;server,0,5,4,3", "tall-foot": "figure,0,0,2,4;way,2,0,2,2;mission,2,2,2,2;map,0,4,4,4"}
ANSWERS = {  # what the page asks for: what it is told when all goes well, and when the PC will not do it
    "press": lambda what, well: {"status": "OK" if well else "FILTERED", "message": ""},
    "groups": lambda what, well: {"why": "", "groups": GROUPS} if what.get("do") == "list" else {"why": "" if well else "wrong password"},
    "places": lambda what, well: (FAR if well else {"far": {}}) if "body" in what else PLACES if well else {"made": "", "systems": []},
    "layout": lambda what, well: {"layouts": {what["place"]: what["pieces"]} if what.get("pieces") else {}},
    "mouse": lambda what, well: {},
    **dict.fromkeys(("wing", "say", "meet", "mode", "locate", "spots"), lambda what, well: {"why": "" if well else "the group has changed"})}
MOODS = ("well", "arranged", "refuses", "off", "faulty", "out", "gone")  # how the PC answers


def answer(where, what, mood="well") -> tuple:
    """(the HTTP status, the JSON) for what the page sends; a status that is None is no answer at all, and with the others the app says nothing more."""
    if mood in ("off", "faulty", "out", "gone"):
        return {"off": 403, "faulty": 500, "out": 401, "gone": None}[mood], None
    if mood == "arranged" and where == "layout" and "place" not in what and "page" not in what:
        return 200, {"layouts": ARRANGED}
    if mood == "arranged" and where == "groups" and what.get("do") == "list":
        return 200, {"why": "", "groups": ANOTHER_GROUP}
    return 200, ANSWERS[where](what, mood != "refuses")


# --- the game's drawings -----------------------------------------------------------------------------

LIMBS = {"head": "M42 2h16v22H42z", "torso": "M32 28h36v60H32z", "left_arm": "M18 30h11v56H18z", "right_arm": "M71 30h11v56H71z", "left_leg": "M34 92h14v84H34z", "right_leg": "M52 92h14v84H52z"}


def drawing(kind, name) -> tuple:
    """(content, type) of an invented drawing: an icon is the first letters of its name; the body, its pieces; a ship, an
    arrow, wide or long; a planet, a net of its degrees."""
    odd = zlib.crc32(name.encode())
    if name.startswith("body/"):
        size, inside = (100, 180), f'<path fill="#fff" d="{LIMBS.get(name[5:], "")}"/>'
    elif kind == "icon":
        size, inside = (48, 48), f'<path d="M2 2h44v44H2z" fill="none" stroke="#fff" stroke-width="2"/><text x="24" y="30" font-size="18" font-family="Segoe UI" text-anchor="middle" fill="#fff">{name[:3]}</text>'
    elif kind == "ship":
        wide, high = 300 + odd % 340, 300 + odd // 7 % 340
        size, inside = (wide, high), f'<path fill="#fff" d="M{wide / 2} 0 {wide} {high * .8} {wide * .6} {high * .7} {wide / 2} {high} {wide * .4} {high * .7} 0 {high * .8}z"/>'
    else:
        size, inside = (720, 360), '<path fill="#2b3a44" d="M0 0h720v360H0z"/>' + "".join(f'<path stroke="#7f98a6" d="M{x} 0v360M0 {x / 2}h720"/><text x="{x + 3}" y="190" font-size="12" fill="#e0eef5">{x // 2}</text>' for x in range(0, 720, 60))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}" viewBox="0 0 {size[0]} {size[1]}">{inside}</svg>'.encode(), "image/svg+xml"


def main():
    from helpers.web.door import Door, new_code, new_secret
    from helpers.web.server import WebServer

    parser = argparse.ArgumentParser()
    parser.add_argument("--state", choices=list(STATES))
    parser.add_argument("--port", type=int, default=8766)
    asked = parser.parse_args()
    names, code, now = [asked.state] if asked.state else list(STATES), new_code(), {}

    def takes(where):
        def told(what):
            print(where, what, flush=True)
            return answer(where, what)[1]
        return told

    def why(where):
        return lambda what: takes(where)(what)["why"]

    now["text"] = json.dumps(state(names[0]))
    server = WebServer(ROOT / "src" / "web", asked.port, Door(new_secret(), code), look=lambda: now["text"], press=lambda name: takes("press")({"action": name}),
                       on_wing=why("wing"), on_say=why("say"), on_meet=why("meet"), on_mode=why("mode"), on_locate=why("locate"), on_spots=why("spots"), on_groups=takes("groups"), on_places=takes("places"), on_layout=takes("layout"))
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
