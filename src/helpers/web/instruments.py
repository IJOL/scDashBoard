"""What a big screen has room for, out of one telemetry frame (helpers.web.instruments).

A monitor shows everything at once, and these are the figures that a phone's page leaves out: how the
ship flies, its shields side by side, its systems, its warning lights, its aids and its guns, the
quantum drive, where one is and whose law it is, the body, and how the game and its server are doing.

The rules are those of helpers.web.state: None is "not known"; a message that is there says its zeros
and its falses, which proto3 leaves out. Never the balance nor the player's name.
"""

import re

from ..overlay.state import ANNUNCIATORS, MENU_SHARD, short_shard
from .state import ANN, _active, _count, _gauge, _hundred, _reading, _round_in, _whole_in, figure

# What the page calls it, and the game's own name.
SYSTEMS = (("plant", "powerplants"), ("engines", "engines"), ("weapons", "weapons"), ("shields", "shield_generators"),
           ("coolers", "coolers"), ("sensors", "sensors"), ("life", "life_support"))
AIDS = (("coupled", "ifcs_coupled"), ("gsafe", "ifcs_g_safe"), ("esp", "ifcs_esp"), ("gravity", "ifcs_gravity_compensation"),
        ("wind", "ifcs_wind_compensation"), ("stability", "ifcs_stability"), ("proximity", "ifcs_proximity_assist"),
        ("landing", "ifcs_proximity_assist_landing"), ("limiter", "ifcs_speed_limiter"))
MAKER, NUMBER, SIZE = re.compile(r"^[A-Z0-9]{3,4}_"), re.compile(r"_\d{6,}$"), re.compile(r"_S(\d+)(?:_.*)?$")


def _part(message, key):
    """A message inside another, or None."""
    one = message.get(key) if isinstance(message, dict) else None
    return one if isinstance(one, dict) else None


def _read(message, key, places=0):
    """A figure of a message that is there, rounded; None when it is not known."""
    value = None if message is None else _reading(message, key)
    return None if value is None else round(value, places) if places else round(value)


def _words(name, prefix) -> str:
    """ACTOR_OPERATOR_MODE_QUANTUM_NAVIGATION: Quantum navigation."""
    return name[len(prefix):].replace("_", " ").capitalize() if isinstance(name, str) and name.startswith(prefix) else ""


def gun_name(raw) -> str:
    """BEHR_LaserCannon_S5_902294899035: Laser Cannon S5."""
    name = NUMBER.sub("", MAKER.sub("", raw if isinstance(raw, str) else ""))
    size = SIZE.search(name)
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", SIZE.sub("", name).replace("_", " "))
    return f"{name} S{size[1]}" if size else name


def _flight(ship, actor):
    dials = _part(_part(ship, "flight"), "instruments")
    boost, heading = _part(dials, "boost"), _read(dials, "heading")
    jumping = (_part(ship, "quantum_travel") or {}).get("state") == "QUANTUM_TRAVEL_STATE_TRAVELING"  # then the game says none, or some metres a second
    return {"speed": None if jumping else _read(dials, "speed"), "heading": None if heading is None else heading % 360, "g": _read(_part(dials, "g_meter"), "current", 1),
            "boost": None if boost is None else _hundred(_reading(boost, "reserves")), "boosting": bool(boost and boost.get("engaged")),
            "air": _read(dials, "atmospheric_density", 2), "doing": _words((_part(actor, "state") or {}).get("operator_mode"), "ACTOR_OPERATOR_MODE_")}


def _shields(ship):
    """The faces, front, rear, left and right, or the one that there is for all."""
    shields = _part(ship, "shields")
    faces = shields.get("faces") if shields is not None else None
    faces = [_hundred(figure(one)) or 0 for one in faces] if isinstance(faces, list) else []
    return {"faces": faces[:4 if len(faces) >= 4 else 1], "level": None if shields is None else _hundred(_reading(shields, "level"))}


def _lights(ship):
    lights = _part(ship, "annunciators")
    if lights is None:
        return []
    out = []
    for name in ANNUNCIATORS:
        level, _, how = str(lights.get(name) or "").removeprefix(ANN).partition("_")
        out.append([name, {"NOMINAL": "ok", "MINOR": "minor", "MAJOR": "major"}.get(level, "off"), how == "FLASHING"])
    return out


def _guns(weapons):
    guns = {}
    for one in (weapons or {}).get("weapons") or []:
        if isinstance(one, dict):
            gun = guns.setdefault(gun_name(one.get("name")), {"count": 0, "ready": 0})
            gun["count"] += 1
            gun["ready"] += bool(one.get("ready_to_fire"))
    return [{"name": name, **gun} for name, gun in guns.items()]


def _drive(ship):
    drive = _part(ship, "quantum_travel")
    if not drive:
        return None
    eta = figure(drive.get("eta_seconds"))
    return {"state": _words(drive.get("state"), "QUANTUM_TRAVEL_STATE_").lower(), "to": (_part(drive, "destination") or {}).get("display_name") or "",
            "eta": None if eta is None else round(eta), "left": figure(drive.get("remaining_distance_m")),
            "spool": _hundred(_reading(drive, "spool_ratio")), "ready": _hundred(_reading(drive, "calibration_ratio"))}


def _whereabouts(actor):
    state = _part(actor, "state")
    location = _part(state, "location")
    if location is None:
        return None
    names = [(level.get("display_name") or "").strip() for level in location.get("hierarchy") or [] if isinstance(level, dict)]
    return {"path": [name for name in names if name], "law": ((_part(location, "jurisdiction") or {}).get("display_name") or "").strip(),
            "armistice": bool(location.get("armistice_zone")), "crimes": _count(state.get("crime_stat"))}


def _body(actor):
    vitals, around = _part(actor, "vitals"), _part(actor, "environment")
    if vitals is None:
        return None

    def gauge(key, whole):
        now = _gauge(vitals, key)[0]
        return None if now is None else _hundred(now / whole)
    heat = _gauge(vitals, "body_temperature")[0]
    return {"health": gauge("health", 100.0), "oxygen": gauge("oxygen", 1.0), "food": gauge("hunger", 100.0), "drink": gauge("thirst", 100.0),
            "heart": _read(vitals, "heart_rate"), "heat": None if heat is None else round(heat, 1), "pressure": _read(vitals, "pressure", 2), "gravity": _read(vitals, "gravity", 2),
            "radiation": _whole_in(around, "ambient_radiation_rate"), "outside": _round_in(around, "external_temperature"),
            "breathable": None if around is None else bool(around.get("breathable_atmosphere"))}


def _server(game):
    if game is None:
        return None
    says = _part(game, "debug") or {}
    net, far, memory = _part(says, "network"), _part(says, "server"), _part(says, "vram")

    def told(message, key, places=0, by=1.0):  # here what is left out is not known: a game with 0 frames says nothing
        value = figure(message.get(key)) if message else None
        return None if value is None else round(value / by, places) if places else round(value / by)
    shard = (says.get("shard_name") or "").strip() or (says.get("shard_id") or "").strip()
    used, budget = told(memory, "used_mb", 1, 1024.0), told(memory, "budget_mb", 1, 1024.0)
    return {"name": "" if shard == MENU_SHARD else short_shard(shard), "fps": told(says, "fps"), "frame": told(says, "frame_time_ms", 1), "gpu": told(says, "gpu_ms", 1),
            "cpu": told(says, "main_thread_ms", 1), "vram": None if used is None or budget is None else [used, budget], "ping": told(net, "ping_ms"),
            "server_fps": told(far, "fps"), "down": told(net, "bits_per_second_in", by=1000.0), "up": told(net, "bits_per_second_out", by=1000.0)}


def more(parts, where) -> dict:
    """All of it, from the parts of the frame that are fresh (PageState.parts). `where` is the page's:
    "ship" when one has a ship of one's own."""
    actor = parts.get("actor")
    ship = _part(parts.get("vehicle"), "state") if where == "ship" else None
    flight = _part(ship, "flight") or {}
    power = _part(ship, "power")
    aids = [[name, _active(flight, key)] for name, key in AIDS]
    return {"flight": None if ship is None else _flight(ship, actor), "shields": None if ship is None else _shields(ship),
            "systems": [] if power is None else [[name, bool(power.get(key))] for name, key in SYSTEMS], "lights": _lights(ship),
            "aids": [one for one in aids if one[1] is not None], "guns": _guns(parts.get("weapons")) if ship is not None else [], "drive": _drive(ship),
            "whereabouts": _whereabouts(actor), "body": _body(actor), "server": _server(parts.get("game"))}
