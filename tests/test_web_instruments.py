r"""What a big screen has room for (helpers.web.instruments): the figures that a phone's page leaves out.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_instruments.py

Design 2026-12-29-big-screen. The frames are made here, with the names and the shapes of the recorded flights.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.web.instruments import gun_name, more  # noqa: E402
from helpers.web.state import PageState  # noqa: E402

failures = []
NO_DATA, ANN = 3.4028234663852886e38, "ANNUNCIATOR_STATE_"


def same(name, got, wanted):
    ok = got == wanted
    line = ("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


FRAME = {
    "game": {"state": "GAME_STATE_IN_GAME", "debug": {
        "fps": 59.98, "frame_time_ms": 16.67, "gpu_ms": 8.86, "main_thread_ms": 11.93, "render_thread_ms": 5.4, "shard_id": "pub_euw1b_13459838_230",
        "network": {"ping_ms": 112.89, "bits_per_second_in": 190967, "bits_per_second_out": 99622}, "server": {"fps": 29.99}, "vram": {"used_mb": 11867, "budget_mb": 15227}}},
    "actor": {"vitals": {"health": {"current": 99.86, "max": 100.0}, "oxygen": {"current": 1.0, "max": 1.0}, "hunger": {"current": 64.0, "max": 100.0}, "thirst": {"current": 51.0, "max": 100.0},
                         "heart_rate": 60.65, "body_temperature": {"current": 36.5, "max": 100.0}, "pressure": 1.0, "gravity": 0.42},
              "environment": {"external_temperature": 21.0, "breathable_atmosphere": True},
              "state": {"player_name": "Demo_Pilot", "uec_balance": "123456", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "operator_mode": "ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION", "crime_stat": 2,
                        "location": {"armistice_zone": True, "jurisdiction": {"id": "UEE", "display_name": "UEE"},
                                     "hierarchy": [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "Nyx1", "display_name": "Nyx I"}, {"id": "x"}, {"id": "y", "display_name": "Levski"}]}}},
    "vehicle": {"state": {
        "class_name": "RSI_Constellation_Taurus_GS", "name": "Constellation Taurus", "health": 0.96, "shields": {"faces": [1.0, 0.956, 0.39, 0.0], "level": 0.7},
        "power": {"powerplants": True, "engines": True, "weapons": True, "coolers": True, "sensors": True, "life_support": True},
        "annunciators": {"pwr": ANN + "NOMINAL", "wpn": ANN + "MINOR_ON", "thr": ANN + "MAJOR_ON", "misl": ANN + "MAJOR_FLASHING", "cool": ANN + "OFF"},
        "quantum_travel": {"state": "QUANTUM_TRAVEL_STATE_TRAVELING", "destination": {"display_name": "Nyx Gateway"}, "eta_seconds": 62.98, "remaining_distance_m": 1.2e10, "spool_ratio": 1.0, "calibration_ratio": 0.75},
        "flight": {"instruments": {"speed": 212.27, "heading": 359.7, "g_meter": {"current": 2.52, "max": 31.0}, "boost": {"reserves": 0.84, "engaged": True}, "atmospheric_density": 1.2049},
                   "settings": {"ifcs_coupled": {"enabled": True, "active": True}, "ifcs_g_safe": {"enabled": True}, "ifcs_proximity_assist_landing": {"enabled": True, "active": True}}}}},
    "weapons": {"weapons": [{"name": "BEHR_LaserCannon_S5_902294899035", "is_powered": True, "ready_to_fire": True}, {"name": "BEHR_BallisticGatling_S5_1026122723569", "is_powered": True},
                            {"name": "BEHR_LaserCannon_S5_902294899130", "is_powered": True, "ready_to_fire": True}]},
}


def seen(change=None, after=0.0):
    clock, frame = Clock(), copy.deepcopy(FRAME)
    if change:
        change(frame)
    state = PageState(clock=clock)
    state.heard(frame)
    clock.now += after
    out = more(state.parts(), state.shown(True)["where"])
    json.dumps(out, allow_nan=False)
    return out


def arrived(frame):
    frame["vehicle"]["state"]["quantum_travel"]["state"] = "QUANTUM_TRAVEL_STATE_IDLE"


one = seen()
same("in a jump there is no speed to say: the game gives none, or some metres a second", one["flight"]["speed"], None)
same("how it flies", seen(arrived)["flight"], {"speed": 212, "heading": 0, "g": 2.5, "boost": 84, "boosting": True, "air": 1.2, "doing": "Quantum navigation"})
same("the shields, side by side", one["shields"], {"faces": [100, 95, 39, 0], "level": 70})
same("its systems", one["systems"], [["plant", True], ["engines", True], ["weapons", True], ["shields", False], ["coolers", True], ["sensors", True], ["life", True]])
same("its lights, how bad and whether they blink", one["lights"], [["pwr", "ok", False], ["wpn", "minor", False], ["thr", "major", False], ["shld", "off", False], ["cool", "off", False], ["qdrv", "off", False],
                                                                   ["radr", "off", False], ["prox", "off", False], ["hit", "off", False], ["misl", "major", True]])
same("its aids, the ones that it has", one["aids"], [["coupled", True], ["gsafe", False], ["landing", True]])
same("the guns, those of a kind together", one["guns"], [{"name": "Laser Cannon S5", "count": 2, "ready": 2}, {"name": "Ballistic Gatling S5", "count": 1, "ready": 0}])
same("the drive", one["drive"], {"state": "traveling", "to": "Nyx Gateway", "eta": 63, "left": 1.2e10, "spool": 100, "ready": 75})
same("where one is, from the outside in, and whose law it is", one["whereabouts"], {"path": ["Nyx System", "Nyx I", "Levski"], "law": "UEE", "armistice": True, "crimes": 2})
same("the body", one["body"], {"health": 99, "oxygen": 100, "food": 64, "drink": 51, "heart": 61, "heat": 36.5, "pressure": 1.0, "gravity": 0.42, "radiation": 0, "outside": 21, "breathable": True})
same("the game and its server", one["server"], {"name": "euw1b-230", "fps": 60, "frame": 16.7, "gpu": 8.9, "cpu": 11.9, "vram": [11.6, 14.9], "ping": 113, "server_fps": 30, "down": 191, "up": 100})
same("nothing private", [word for word in ("Demo_Pilot", "123456") if word in json.dumps(one)], [])

for raw, wanted in (("BEHR_LaserCannon_S5_902294899035", "Laser Cannon S5"), ("KLWE_LaserRepeater_S3", "Laser Repeater S3"), ("Odd", "Odd"), ("", ""), (None, "")):
    same(f"a gun's name: {raw}", gun_name(raw), wanted)


def one_bubble(frame):
    frame["vehicle"]["state"]["shields"] = {"faces": [0.5]}


def broken(frame):
    state = frame["vehicle"]["state"]
    state["flight"]["instruments"] = {"speed": NO_DATA, "heading": float("nan"), "g_meter": {}, "atmospheric_density": "x"}
    state["shields"], state["power"], state["quantum_travel"], frame["weapons"], frame["game"]["debug"] = [], None, {}, {"weapons": ["x", {}]}, {"network": 3}
    del state["annunciators"], frame["actor"]


same("a single shield", seen(one_bubble)["shields"], {"faces": [50], "level": 0})
one = seen(broken)
same("what is no figure is not known, and a message that is there says its zeros", one["flight"], {"speed": None, "heading": None, "g": 0.0, "boost": None, "boosting": False, "air": None, "doing": ""})
same("what does not come is not known", (one["shields"], one["systems"], one["lights"], one["drive"], one["whereabouts"], one["body"]), ({"faces": [], "level": None}, [], [], None, None, None))
same("a gun with no name", one["guns"], [{"name": "", "count": 1, "ready": 0}])
same("a server that says nothing", one["server"], {"name": "", "fps": None, "frame": None, "gpu": None, "cpu": None, "vram": None, "ping": None, "server_fps": None, "down": None, "up": None})


def on_foot(frame):
    del frame["vehicle"], frame["weapons"]
    frame["actor"]["state"]["locomotion"] = "ACTOR_LOCOMOTION_STATE_ON_FOOT"


one = seen(on_foot)
same("on foot there is no ship", (one["flight"], one["shields"], one["systems"], one["guns"], one["drive"]), (None, None, [], [], None))
same("... and there are the body, the place and the server", (one["body"]["heat"], one["whereabouts"]["law"], one["server"]["ping"]), (36.5, "UEE", 113))
one = seen(after=4.0)
same("old figures are none", (one["flight"], one["body"], one["server"]), (None, None, None))
same("nothing heard", more(PageState(clock=Clock()).parts(), "")["server"], None)

clock, frame = Clock(), copy.deepcopy(FRAME)
state = PageState(clock=clock)
state.heard(frame)
for wait, wanted in ((0.4, 60), (0.7, 41)):  # the game's own figures change at each frame, and nobody reads so fast
    clock.now += wait
    frame = copy.deepcopy(frame)
    frame["game"]["debug"]["fps"] = 41.0
    state.heard(frame)
    same(f"the game's figures, {wait} s after", more(state.parts(), "ship")["server"]["fps"], wanted)

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
