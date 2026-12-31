"""A made-up group for the web panel, to see it alive with nobody there (gutiforall, 2026-12-28).

SIMULATE on the Group page switches it on, and the app started again has it off. Its pilots fly, fight,
lose their shields, are disabled, die and come back, on foot too, by chance and all the time. They are
made with what the real app sends and reads (helpers.realtime.payload), so the page shows them as it
would the real ones; but nothing goes to the group's server, and one moves and names people here
without touching the real group.

With the player in the game the ship, the warnings and the buttons are the real ones, always: only the
group is made up. With nobody in the game there is a made-up ship too, whose buttons do nothing but
change on the page, a contract, and a missile now and then.
"""

import math
import random
import threading
import time

from ..realtime.payload import participant_from_envelope
from ..realtime.wings import Wings
from .group import Group
from .locations import MadeUp
from .talk import Talk

STEP_S = 0.5       # of the pilots' lives
STEPS_MOST = 20    # at once, after nobody looked for a while
NAMES = ["Fighters", "FPS", "Capitals", "Bombers", "", ""]  # the page says them in its language
GROUND = {"Port Tressler": (.45, .46, "2 km"), "New Babbage": (.31, .5, "1,120 km"), "Frostbite": (.2, .3, "1,480 km"), "Harper's Point": (.57, .63, "310 km"), "Astor's Clearing": (.8, .5, "2,260 km")}  # on the map
PLACES = (*(f"Stanton \u203a MicroTech \u203a {name}" for name in GROUND), "Pyro \u203a Checkmate", "Pyro \u203a Ruin Station")
MISSIONS = {1: ["Bounty Hunt: High Threat", "Neutralize the target"], 2: ["Retake the outpost", "Eliminate the guards 7/12"], 3: ["Escort the convoy", "Protect the freighter"], 4: ["Strike: Idris", "Disable its turrets 2/6"]}
TALK = (("Vexa", "Two contacts to the north, 8 km"), ("Orca", "Polaris moving in, keep them off me"), ("Lince", "We are at the door, going in"), ("Kestrel", "I am almost out of hull"), ("Bruma", "Jumping to you, two minutes"),
        ("Zarpa", "I need air, who has a ship near?"), ("Yunque", "Landed at Port Tressler, repairing"), ("Nox", "Shields are gone, I am breaking off"), ("Tormenta", "Missile on me!"), ("Marmota", "Medic to the second floor"))
SAID_STEPS = 18  # between two that speak
HERE, FAR = "pub_euw1b_13486822_230", "pub_euw1b_13486822_110"  # the server where one is, and another
WARNINGS = ((90, "", False), (92, "targeted", True), (97, "targeted", False), (102, "locked", True), (107, "missile", True))  # until that second, of a round

# name, ship, wing, how they begin, their hull. A name with no ship is on foot, and "+" is somebody in a seat.
PILOTS = (
    ("Vexa", "ANVL_Hornet_F7A_Mk2", 1, "fly", 1.0), ("Tormenta", "AEGS_Gladius", 1, "missile", .8), ("Kestrel", "ANVL_Arrow", 1, "fight", .2),
    ("Nox", "KRIG_L22_AlphaWolf", 1, "bare", .7), ("Brasa", "GAMA_Hyun", 1, "down", 0.0),
    ("Lince", "", 2, "walk", 1.0), ("Marmota", "", 2, "shot", 1.0), ("Topo", "", 2, "down", 0.0), ("Zarpa", "", 2, "float", 1.0),
    ("Orca", "RSI_Polaris", 3, "fight", .9), ("Tuerca", "+", 3, "seat", 1.0), ("Mirlo", "+", 3, "seat", 1.0), ("Yunque", "RSI_Perseus", 3, "land", .6),
    ("Bruma", "CRUS_Starlifter_A2", 4, "jump", 1.0), ("Taro", "AEGS_Eclipse", 4, "disabled", .05), ("Zafiro", "AEGS_Retaliator", 0, "loading", 1.0),
)


class _Pilot:
    def __init__(self, rnd, name, ship, begins, hull, mission=None):
        self.rnd, self.name, self.cls, self.mission = rnd, name, ship if ship != "+" else "", mission
        self.side = None  # where they are being hit
        self.seat = ship == "+"
        self.hull, self.health = hull, 0.0 if begins == "down" else 100.0
        self.faces = [1.0] * 4 if begins in ("fly", "land") else [0.0] * 4 if begins in ("bare", "disabled", "jump", "down") else [.6, .1, .8, 0.0]
        self.decoys, self.noise, self.boost, self.speed = 24, 8, 1.0, 200.0
        self.place, self.far, self.air = rnd.choice(PLACES), False, True
        self.oxygen, self.ceiling, self.leaks = 100.0, 100.0, False
        self.begin("fight" if begins == "bare" else begins)

    def begin(self, doing):
        self.doing, self.side = doing, None
        low, high = {"fly": (6, 18), "fight": (14, 30), "missile": (3, 5), "disabled": (6, 10), "down": (6, 11), "loading": (3, 6), "land": (6, 10),
                     "jump": (8, 14), "walk": (6, 16), "shot": (5, 12), "float": (8, 14), "seat": (8, 20)}[doing]
        self.left = self.rnd.uniform(low, high)
        self.leaks = doing == "float" and self.rnd.random() < .5

    def step(self):
        rnd = self.rnd
        self.left -= STEP_S
        getattr(self, "_" + self.doing)(rnd, self.left <= 0)

    def _drift(self, fastest):
        self.speed = min(fastest, max(20.0, self.speed + self.rnd.uniform(-90, 90)))

    def _fly(self, rnd, over):
        self._drift(420)
        self.faces = [min(1.0, face + .05) for face in self.faces]
        self.boost = min(1.0, self.boost + .06)
        if over:
            self.begin("land" if self.hull < .5 and rnd.random() < .6 else rnd.choice(("fight", "fight", "fight", "jump", "land", "fly")))

    def _fight(self, rnd, over):
        self._drift(620)
        self.boost = min(1.0, max(0.0, self.boost + rnd.uniform(-.16, .12)))
        if rnd.random() < .5:
            side, blow = rnd.randrange(4), rnd.uniform(.1, .45)
            through = blow - self.faces[side]
            self.faces[side], self.side = max(0.0, self.faces[side] - blow), side
            if through > 0:
                self.hull = max(0.0, self.hull - through * .2)
        else:
            self.faces, self.side = [min(1.0, face + .025) if face > 0 or rnd.random() < .05 else 0.0 for face in self.faces], None
        if self.hull < .06:
            self.hull = .04
            self.begin("disabled")
        elif rnd.random() < .035:
            self.begin("missile")
        elif over:
            self.begin("fly")

    def _missile(self, rnd, over):
        self._drift(900)
        self.decoys = max(0, self.decoys - rnd.randrange(3))
        self.boost = max(0.0, self.boost - .1)
        if over:
            if rnd.random() < .4:
                self.faces = [0.0] * 4
                self.hull = max(.04, self.hull - rnd.uniform(.2, .45))
            self.begin("disabled" if self.hull < .06 else "fight")

    def _disabled(self, rnd, over):
        self.faces, self.boost, self.speed = [0.0] * 4, 0.0, max(0.0, self.speed - 15)
        if over:
            self.health = 0.0
            self.begin("down")

    def _down(self, rnd, over):
        if over:
            self.begin("loading")

    def _loading(self, rnd, over):
        if over:
            self.health, self.hull, self.faces, self.decoys, self.boost = 100.0, 1.0, [1.0] * 4, 24, 1.0
            self.oxygen, self.ceiling, self.air = 100.0, 100.0, True
            self.far = rnd.random() < .12  # now and then the game puts one on another server
            self.place = rnd.choice(PLACES)
            self.begin("seat" if self.seat else "land" if self.cls else "walk")

    def _land(self, rnd, over):
        self.speed, self.hull, self.decoys = 0.0, min(1.0, self.hull + .06), min(24, self.decoys + 2)
        self.faces = [min(1.0, face + .1) for face in self.faces]
        if over:
            self.begin("fly")

    def _jump(self, rnd, over):
        self.faces, self.speed = [0.0] * 4, 0.0
        if over:
            self.place = rnd.choice(PLACES)
            self.begin("fly")

    def _walk(self, rnd, over):
        self.health, self.air, self.oxygen = min(self.ceiling, self.health + 3), True, min(100.0, self.oxygen + 12)
        if over:
            self.begin(rnd.choice(("shot", "shot", "float", "walk")))

    def _shot(self, rnd, over):
        if rnd.random() < .45:
            self.health = max(0.0, self.health - rnd.uniform(4, 26))
            self.ceiling = max(60.0, self.ceiling - rnd.choice((0, 0, 0, 10)))
        if self.health <= 0:
            self.begin("down")
        elif over:
            self.begin("walk")

    def _float(self, rnd, over):
        self.air = False
        if self.leaks:  # the helmet is off, or the suit is empty: most have it on, and nothing happens to them
            self.oxygen = max(20.0, self.oxygen - rnd.uniform(3, 9))
            self.health = max(5.0, self.health - rnd.uniform(0, 2))
        if over:
            self.begin("walk")

    def _seat(self, rnd, over):
        self.health = min(100.0, max(15.0, self.health + rnd.choice((-14, -5, 0, 2, 6, 6))))
        if over:
            self.begin("seat")

    def said(self) -> dict:
        """What this pilot's app would send."""
        ship = self.cls if self.doing not in ("down", "loading") else ""
        status = {"fly": "FLYING", "fight": "UNDER FIRE", "missile": "MISSILE", "disabled": "DISABLED", "down": "DOWN", "loading": "LOADING", "land": "LANDED",
                  "jump": "QUANTUM", "seat": "SEATED"}.get(self.doing, "ON FOOT")
        combat = None
        if ship:
            lights = [["pwr", "major"], ["thr", "major"]] if self.hull < .25 else [["thr", "minor"]] if self.hull < .5 else []
            if self.doing not in ("jump", "land") and not any(self.faces):
                lights = [["shld", "major"], *lights]
            combat = {"mode": "QT" if self.doing == "jump" else "NAV" if self.doing == "fly" and self.speed > 330 else "SCM", "speed": int(self.speed), "boost": self.boost,
                      "cm": [self.decoys, self.noise], "alarms": lights, "hit": self.side, "lock": self.doing in ("fight", "missile") and self.hull > .5}
        elif self.doing not in ("down", "loading"):
            combat = {"eva": self.doing == "float", "air": self.air, "crew": "Gunner" if self.seat else "", "oxygen": round(self.oxygen), "ceiling": round(self.ceiling)}
        there = "" if self.doing in ("jump", "loading") else self.place.split(" \u203a ")[-1]
        return {"mission": self.mission, "crime_stat": 2 if self.name == "Nox" else 0, **({"spot": {"body": "Stanton4", "name": there, "km": [1000.0, 0.0, 0.0]}} if there in GROUND else {}), "status": status, "cls": ship, "shard": "" if self.doing == "loading" else FAR if self.far or self.name == "Yunque" else HERE, "game_mode": "" if self.doing == "loading" else "SC_Default", "faces": self.faces if ship else [],
                "hull": self.hull if ship else 1.0, "health": self.health, "location": "" if self.doing in ("jump", "loading") else self.place, "combat": combat}


class _Kept(dict):
    """What the wings keep, for as long as the simulation lasts."""

    def set(self, key, value, save=True):
        self[key] = value


class Demo:
    """The made-up group, and the made-up ship. `me` is one's own name."""

    def __init__(self, me, clock=time.monotonic, rnd=None):
        self._clock, self._rnd = clock, rnd or random.Random()
        self._lock = threading.Lock()  # each page that opens looks from a thread of its own
        self._began = self._seen = clock()
        self._pilots = [_Pilot(self._rnd, name, ship, begins, hull, MISSIONS.get(wing)) for name, ship, wing, begins, hull in PILOTS]
        self.spots = MadeUp(clock)
        self.talk = Talk(lambda text: self.talk.heard({"handle": me, "text": text, "own": True}) or "")
        self.talk.entered("")  # it has no name
        self.meet, self.mode, self._lived = "", "pve", 0
        self.wings = Wings(_Kept(), lambda group: True)
        self.wings.entered("demo")
        for wing, name in enumerate(NAMES, 1):
            self.wings.name(wing, name)
        for name, _ship, wing, _begins, _hull in PILOTS:
            if wing:
                self.wings.put([name], wing)
        self.wings.put([me], 1)
        self._group = Group(self.wings, clock)
        self._group.status({"state": "connected", "group": "", "handle": me})
        self._own = _Pilot(self._rnd, me, "ANVL_Hornet_F7A_Mk2", "fly", 1.0)
        self._on = {"power": True, "engines": True, "shields": True, "weapons": True, "lights": True, "gear": False, "vtol": False, "quantum": False,
                    "decoupled": False, "gsafe": True, "limiter": False, "doors": False, "locks": True}
        self._mode = "SCM"

    def _live(self):
        """The time since the last look, lived by everybody."""
        with self._lock:
            steps = min(STEPS_MOST, int((self._clock() - self._seen) / STEP_S))
            if steps < 1:
                return
            self._seen = self._clock()
            self._steps(steps)

    def _steps(self, steps):
        for _ in range(steps):
            for pilot in self._pilots:
                pilot.step()
            self._lived += 1
            if self._lived % SAID_STEPS == 1:
                who, text = TALK[self._lived // SAID_STEPS % len(TALK)]
                self.talk.heard({"handle": who, "text": text})
            own = self._own
            own.step()
            if own.doing in ("jump", "disabled", "down", "loading", "land"):  # one's own ship is always there to be looked at
                own.hull = 1.0 if own.hull < .1 else own.hull
                own.begin("fly")

    def group(self) -> dict:
        self._live()
        self._group.rows([{**participant_from_envelope(pilot.name, pilot.said()), "heard": self._seen - (14 if pilot.doing == "loading" else 0)} for pilot in self._pilots])
        return {**self._group.shown(True, HERE, lambda spot: GROUND[spot.name][2]), "demo": True}

    def map(self) -> dict:
        """The planet where some of them are, as helpers.web.planet tells it."""
        rows = [{"kind": "me", "name": "Port Tressler", "note": "you", "at": list(GROUND["Port Tressler"][:2]), "far": ""}]
        if self.meet:
            rows.append({"kind": "meet", "name": self.meet, "note": "", "at": list(GROUND[self.meet][:2]), "far": GROUND[self.meet][2]})
        there = [(pilot.name, self._group.spot_of(pilot.name)) for pilot in self._pilots]
        rows += [{"kind": "pilot", "name": name, "note": spot.name, "at": [GROUND[spot.name][0] + number % 3 * .012, GROUND[spot.name][1] + number % 4 * .02], "far": GROUND[spot.name][2]}
                 for number, (name, spot) in enumerate(there) if spot is not None]
        return {"body": "Stanton4", "title": "MicroTech", "frame": [180.0, 0.0, 1.0], "rows": rows, "elsewhere": len(there) - len(rows) + 1, "note": ""}

    def meet_at(self, name) -> str:
        spot = self._group.spot_of(name) if name else None
        self.meet = "" if spot is None or spot.name == self.meet else spot.name
        return "" if spot is not None or not name else "nobody knows where that is"

    def state(self) -> dict:
        """The made-up player, as PageState.shown says the real one. The drawing is for whoever has the atlas."""
        self._live()
        own, at = self._own, self._clock() - self._began
        done = int(at / 15) % 4
        turn = at * math.tau / 60  # it comes down to the ground and goes up again, once a minute
        goals = ("Go to the comm array", "Defeat the first wave", "Defeat the leader", "Report back")
        name, full = next(((name, full) for until, name, full in WARNINGS if at % WARNINGS[-1][0] < until), ("", False))
        ship = {"name": "F7A Hornet Mk II", "class": own.cls, "hull": round(own.hull * 100), "altitude": 40 + 730 * (1 + math.cos(turn)), "sea": 730 * (1 + math.cos(turn)) > 460, "climb": -730 * math.sin(turn) * math.tau / 60, "landed": False,
                "mode": self._mode, "spooling": False, "h2": 71, "quantum": 64, "decoys": own.decoys, "noise": own.noise, "on": dict(self._on), "moving": [], "jump": None}
        on, half = self._on, own.hull < .5
        more = {"flight": {"speed": int(own.speed), "heading": int(at * 3) % 360, "g": round(1 + own.speed / 300, 1), "boost": round(own.boost * 100), "boosting": own.boost < .8, "air": 0.0, "doing": "Combat"},
                "shields": {"faces": [round(face * 100) for face in own.faces], "level": round(sum(own.faces) * 25)},
                "systems": [["plant", on["power"]], ["engines", on["engines"]], ["weapons", on["weapons"]], ["shields", on["shields"]], ["coolers", True], ["sensors", True], ["life", True]],
                "lights": [["pwr", "ok", False], ["wpn", "ok", False], ["thr", "minor" if half else "ok", False], ["shld", "ok" if any(own.faces) else "major", False], ["cool", "off", False], ["qdrv", "ok", False],
                           ["radr", "major" if name == "targeted" else "ok", False], ["prox", "ok", False], ["hit", "ok", False], ["misl", "major" if name in ("locked", "missile") else "ok", name == "missile"]],
                "aids": [["coupled", not on["decoupled"]], ["gsafe", on["gsafe"]], ["esp", True], ["gravity", True], ["wind", True], ["stability", True], ["proximity", False], ["landing", False], ["limiter", on["limiter"]]],
                "guns": [{"name": "Laser Cannon S3", "count": 4, "ready": 4 if on["weapons"] else 0}, {"name": "Ballistic Gatling S4", "count": 2, "ready": 2 if on["weapons"] else 0}],
                "drive": {"state": "idle", "to": "", "eta": None, "left": None, "spool": 100, "ready": 0},
                "whereabouts": {"path": ["Stanton System", "MicroTech", "Port Tressler"], "law": "UEE", "armistice": False, "crimes": 0},
                "body": {"health": 100, "oxygen": 100, "food": 82, "drink": 74, "heart": 88, "heat": 36.6, "pressure": 1.0, "gravity": 1.0, "radiation": 0, "outside": 21, "breathable": True},
                "server": {"name": "euw1b-230", "fps": 60, "frame": 16.7, "gpu": 9.1, "cpu": 11.2, "vram": [11.6, 14.9], "ping": 48, "server_fps": 30, "down": 190, "up": 98}}
        return {"link": "live", "replay": False, "buttons": True, "where": "ship", "place": "Port Tressler", "ship": ship, "foot": None, "more": more, "map": self.map(),
                "warning": {"name": name, "full": full}, "others": [], "ended": None, "art": None,
                "mission": {"title": "Simulated contract", "giver": "scDashBoard", "objective": goals[done], "done": done, "total": len(goals), "ends": None,
                            "objectives": [{"text": goal, "state": "done" if index < done else "pending", "optional": False} for index, goal in enumerate(goals)]}}

    def press(self, action) -> dict:
        """A button of the made-up ship: it changes on the page, and nowhere else."""
        on = self._on
        for part, word in (("power", "v_power_set_"), ("engines", "v_power_set_thrusters_"), ("shields", "v_power_set_shields_"), ("weapons", "v_power_set_weapons_"), ("lights", "v_lights_")):
            if action in (word + "on", word + "off"):
                on[part] = action.endswith("_on")
        part = {"v_toggle_landing_system": "gear", "v_vtol_toggle": "vtol", "v_toggle_qdrive_engagement": "quantum", "v_ifcs_vector_decoupling_toggle": "decoupled",
                "v_ifcs_toggle_gforce_safety": "gsafe", "v_ifcs_speed_limiter_toggle": "limiter", "v_toggle_all_doors": "doors", "v_toggle_all_doorlocks": "locks"}.get(action)
        if part:
            on[part] = not on[part]
        if action.startswith("v_master_mode_set_"):
            self._mode = action.rsplit("_", 1)[1].upper()
        return {"status": "OK", "message": ""}
