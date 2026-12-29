r"""Render the README pictures offscreen from the app's own drawing code.

    .venv\Scripts\python.exe -B tools\dev\render_shots.py <repo root> <out dir>

Nothing is shown on screen: the overlay draws into a GDI+ memory buffer (as
tests/test_overlay.py does) and the main window's widget tree is painted
into a wx.Bitmap (as wxhud.testing does), never in a wx.Frame. Every pilot,
handle, mission and shard is invented. PNGs are written by hand (zlib), not
through wx, so a wx file error can never become a message box.
"""

import ctypes
import random
import struct
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
OUT.mkdir(parents=True, exist_ok=True)
WORK = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.append(str(ROOT / "tests"))  # small_atlas: a few places, their spots invented

import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import CW, W, compact_height, compact_panel, height, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402

SCALE = 2
PAD = 28  # logical px of backdrop around a shot
RADIUS = 14


# -- PNG ------------------------------------------------------------------------------------

def write_png(path, width, height_px, rgba):
    """RGBA rows, filter Up on every row (the backdrop is a vertical gradient)."""
    stride = width * 4
    raw = bytearray()
    prev = bytes(stride)
    for y in range(height_px):
        row = rgba[y * stride:(y + 1) * stride]
        raw.append(2)
        raw.extend(bytes((a - b) & 0xFF for a, b in zip(row, prev)))
        prev = row

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height_px, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    path.write_bytes(png)
    print(f"wrote {path} ({width}x{height_px}, {len(png) // 1024} KiB)")


# -- backdrop -------------------------------------------------------------------------------

def backdrop(width, height_px, seed=7):
    """A dark space card: vertical gradient, a faint cyan glow top-left, a
    few stars, rounded corners (transparent outside)."""
    top, bottom = (14, 22, 34), (5, 8, 13)
    rng = random.Random(seed)
    pixels = bytearray(width * height_px * 4)
    gx, gy, gr = width * 0.18, height_px * 0.1, max(width, height_px) * 0.7
    for y in range(height_px):
        f = y / max(1, height_px - 1)
        base = [top[i] + (bottom[i] - top[i]) * f for i in range(3)]
        for x in range(width):
            d = ((x - gx) ** 2 + (y - gy) ** 2) ** 0.5 / gr
            glow = max(0.0, 1.0 - d) ** 2 * 0.22
            o = (y * width + x) * 4
            pixels[o] = int(base[0] + (53 - base[0]) * glow * 0.35)
            pixels[o + 1] = int(base[1] + (224 - base[1]) * glow * 0.35)
            pixels[o + 2] = int(base[2] + (255 - base[2]) * glow * 0.35)
            pixels[o + 3] = 255
    for _ in range(int(width * height_px / 2600)):
        x, y = rng.randrange(width), rng.randrange(height_px)
        b = rng.choice((70, 90, 120, 160, 210))
        o = (y * width + x) * 4
        pixels[o:o + 3] = bytes((b, b, min(255, b + 20)))
    r = RADIUS * SCALE
    for y in range(r):
        for x in range(r):
            d = ((r - x - 0.5) ** 2 + (r - y - 0.5) ** 2) ** 0.5
            alpha = max(0.0, min(1.0, r - d + 0.5))
            for cx, cy in ((x, y), (width - 1 - x, y), (x, height_px - 1 - y), (width - 1 - x, height_px - 1 - y)):
                o = (cy * width + cx) * 4
                pixels[o + 3] = int(pixels[o + 3] * alpha)
    return pixels


def place_bgra_premultiplied(card, card_w, src, src_w, src_h, stride, ox, oy):
    """Composite a premultiplied BGRA buffer (the GDI+ canvas) over the card."""
    for y in range(src_h):
        row = y * stride
        for x in range(src_w):
            o = row + x * 4
            a = src[o + 3]
            if not a:
                continue
            k = ((oy + y) * card_w + ox + x) * 4
            inv = 255 - a
            card[k] = min(255, src[o + 2] + card[k] * inv // 255)
            card[k + 1] = min(255, src[o + 1] + card[k + 1] * inv // 255)
            card[k + 2] = min(255, src[o] + card[k + 2] * inv // 255)


def place_rgb(card, card_w, rgb, src_w, src_h, ox, oy):
    """Copy an opaque RGB image (a wx.Image's data) onto the card."""
    for y in range(src_h):
        for x in range(src_w):
            o = (y * src_w + x) * 3
            k = ((oy + y) * card_w + ox + x) * 4
            card[k:k + 3] = rgb[o:o + 3]


# -- the invented session ---------------------------------------------------------------------

SHARD = "pub_euw1b_13459838_230"
OTHER_SHARD = "pub_euw1b_13459838_118"


def own_frame(seq, faces, hit=False, missile=False, speed=212.0):
    annunciators = {"pwr": "ANNUNCIATOR_STATE_NOMINAL"}
    if hit:
        annunciators["hit"] = "ANNUNCIATOR_STATE_MAJOR_FLASHING"
    if missile:
        annunciators["misl"] = "ANNUNCIATOR_STATE_MAJOR_FLASHING"
    return {
        "header": {"sequence": str(seq)},
        "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default", "debug": {"shard_id": SHARD}},
        "actor": {
            "vitals": {"health": {"current": 100.0, "max": 100.0}},
            "state": {
                "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "player_name": "Demo_Pilot",
                "location": {"hierarchy": [{"display_name": "Stanton"}, {"display_name": "Hurston"},
                                           {"display_name": "Everus Harbor"}]},
                "tracked_contract": {"revision": 1, "details": {
                    "title": "Bounty Hunt: Medium Threat",
                    "current_objective": {"text": "Neutralize the target ship"},
                    "objectives_completed": 1, "objectives_total": 3}},
            },
        },
        "vehicle": {"state": {
            "name": "Drake Cutlass Black", "class_name": "DRAK_Cutlass_Black",
            "health": 0.86,
            "shields": {"level": 0.84, "faces": faces},
            "power": {"powerplants": True, "engines": True, "weapons": True, "coolers": True,
                      "life_support": True, "sensors": True, "shield_generators": True},
            "annunciators": annunciators,
            "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM", "spooled": True},
            "flight": {"state": {"is_landed": False}, "instruments": {
                "speed": speed, "hydrogen_fuel": 0.71,
                "boost": {"engaged": False, "reserves": 0.62}, "g_meter": {"current": 2.3}}},
        }},
        "weapons": {"countermeasures": [{"type": "COUNTERMEASURE_TYPE_DECOY", "amount": 6},
                                        {"type": "COUNTERMEASURE_TYPE_NOISE", "amount": 4}]},
    }


def foot_frame(seq):
    return {
        "header": {"sequence": str(seq)},
        "game": {"state": "GAME_STATE_IN_GAME", "game_mode": "SC_Default", "debug": {"shard_id": SHARD}},
        "actor": {
            "vitals": {"health": {"current": 78.0, "max": 88.0}, "hunger": {"current": 64.0},
                       "thirst": {"current": 24.0}, "oxygen": {"current": 1.0, "max": 1.0}, "body_temperature": {"current": 36.5},
                       "heart_rate": 128.0, "gravity": 0.42, "pressure": 0.31},
            "environment": {"breathable_atmosphere": False, "external_temperature": -12.0},
            "state": {
                "locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT", "player_name": "Demo_Pilot",
                "location": {"hierarchy": [{"display_name": "Pyro"}, {"display_name": "Pyro I"},
                                           {"display_name": "Stanhope's Claim"}],
                             "jurisdiction": {"id": "UnclaimedSpace", "display_name": "Ungoverned"}},
                "crime_stat": 2, "uec_balance": "1204500",
                "tracked_contract": {"revision": 1, "details": {
                    "title": "Recover the Lost Cargo", "current_objective": {"text": "Go to Stanhope's Claim"},
                    "objectives_total": 2, "ends_at_unix_ms": "1800002530000"}},
            },
        },
    }


def pilot(handle, ship, status, mission=None, location="", shard=SHARD, crime_stat=0, armistice=False,
          faces=(0.9, 0.8, 1.0, 0.75), hull=0.9, health=100.0):
    return {"handle": handle, "ship": ship, "faces": list(faces), "hull": hull, "health": health,
            "status": status, "mission": mission, "location": location, "shard": shard,
            "crime_stat": crime_stat, "armistice": armistice}


GROUP = [
    pilot("Vexa_Nova", "TITAN", "UNDER FIRE", ("Bounty Hunt: Medium Threat", "Neutralize the target ship"),
          "Hurston › Everus Harbor", faces=(0.35, 0.7, 0.2, 0.6), hull=0.58),
    pilot("IronKestrel", "HERCULES", "QUANTUM", ("Cargo Haul: Crusader", "Deliver 46 SCU to Seraphim"),
          "Crusader › Seraphim Station"),
    pilot("Tamsin_Rook", "PROSPECTOR", "LANDED", ("Mining: Quantanium", "Refine the ore"),
          "MicroTech › New Babbage", armistice=True, faces=(1.0, 1.0, 1.0, 1.0), hull=1.0),
    pilot("OldManOrca", "", "ON FOOT", None, "Pyro › Ruin Station", shard=OTHER_SHARD, crime_stat=2,
          health=64.0),
    pilot("Juno_Drift", "", "MENU", None, "", shard=""),
]


def fight(mode, speed, boost, cm, alarms=(), hit=None):
    return {"mode": mode, "speed": speed, "boost": boost, "cm": cm, "alarms": list(alarms), "hit": hit}


RUIN = "Pyro › Ruin Station"
FIGHT = [
    {**pilot("Vexa_Nova", "GLADIUS", "UNDER FIRE", None, RUIN, faces=(0.35, 0.0, 0.7, 0.6), hull=0.58),
     "combat": fight("SCM", 214, 0.31, (6, 2), [("thr", "major"), ("wpn", "major")], 0)},
    {**pilot("IronKestrel", "VANGUARD", "MISSILE", None, RUIN, faces=(0.9, 0.85, 1.0, 0.95), hull=1.0),
     "combat": fight("SCM", 388, 0.84, (18, 8))},
    {**pilot("Tamsin_Rook", "HERCULES", "FLYING", None, "Pyro › Pyro II", faces=(0.0, 0.0, 0.0, 0.0), hull=0.92),
     "combat": fight("NAV", 1012, 1.0, (40, 12), [("cool", "minor")])},
    {**pilot("OldManOrca", "", "ON FOOT", None, RUIN, crime_stat=3, health=41),
     "combat": {"eva": True, "air": False, "crew": ""}},
    {**pilot("Juno_Drift", "", "SEATED", None, RUIN, health=100.0),
     "combat": {"eva": False, "air": True, "crew": "Gunner"}},
]


def pvp_state():
    S = combat_state(missile=False)
    S.participants, S.view = FIGHT, "pvp"
    return S


def combat_state(missile=True):
    """Final tick at t = 100.6: blink(100.6, 2 Hz) is in its lit phase."""
    tracker = Tracker()
    tracker.set_participants(GROUP)
    faces = [0.95, 0.9, 0.78, 0.92]
    t = 98.0
    for i in range(52):
        tracker.update(own_frame(i, faces), t + i * 0.05)
    tracker.add_event("kill", "Drake Buccaneer", 98.6)
    return tracker.update(own_frame(60, faces, missile=missile), 100.6)


def foot_state():
    tracker = Tracker()
    tracker.set_participants(GROUP[:3])
    tracker.add_event("contract_accepted", "Recover the Lost Cargo", 48.6)
    tracker.update(foot_frame(1), 48.0)
    S = tracker.update(foot_frame(2), 50.6)
    S.helmet = {"on": True, "where": ""}
    S.wall = 1_800_000_000.0  # 42:10 before the contract ends
    return S


def invented_planet(width=256, height=128, seed=11):
    """(width, height, pixels) of a flat map of nowhere: seas, land, mountains and ice, made of
    noise that goes round the back of the map without a seam."""
    import math
    rng = random.Random(seed)
    layers = []
    for many, weight in ((4, 1.0), (8, 0.55), (16, 0.3), (32, 0.16), (64, 0.08)):
        layers.append((many, weight, [[rng.random() for _ in range(many)] for _ in range(many // 2 + 2)]))

    def smooth(value):
        return value * value * (3 - 2 * value)
    out = bytearray()
    for row in range(height):
        north, rows = abs(0.5 - (row + 0.5) / height) * 2, []
        for many, weight, grid in layers:  # each layer's line at this latitude, once for the whole row
            at = row / height * (many // 2)
            up, share = grid[int(at)], smooth(at % 1)
            down = grid[int(at) + 1]
            rows.append((many / width, weight, [x + (y - x) * share for x, y in zip(up, down)]))
        for column in range(width):
            high = 0.0
            for step, weight, line in rows:
                at = column * step
                left = int(at)
                share = smooth(at - left)
                first = line[left]
                high += weight * (first + (line[(left + 1) % len(line)] - first) * share)
            high = high / 2.09 - 0.04 * north
            if high + 0.55 * north ** 6 > 0.78:
                red, green, blue = 214, 222, 230
            elif high > 0.6:
                red, green, blue = 196, 128, 84
            elif high > 0.5:
                red, green, blue = 124, 116, 92
            else:
                red, green, blue = 52, 78, 108
            shade = 0.72 + 0.5 * high
            out += bytes((min(255, int(blue * shade)), min(255, int(green * shade)), min(255, int(red * shade))))
    return width, height, bytes(out)


def jump_state():
    """Two thirds of a jump, with the places of everybody's contracts."""
    from small_atlas import the_atlas

    from helpers.atlas.spots import Finder, Spot
    from helpers.overlay.canvas import Picture
    from helpers.overlay.globe import disc
    from helpers.overlay.jump import DISC_SIZE
    finder, group = Finder(the_atlas()), [dict(p) for p in GROUP[:3]]
    for row, mission, name, status, location in zip(
            group, (("Put a Stop to Tango Oram", "Neutralize Tango Oram"), ("Cargo Haul: Levski", "Deliver 46 SCU"), ("Mining: Quantanium", "Refine the ore")),
            ("Padre's Storage", "Covalex Hub G7DD04", None), ("LANDED", "QUANTUM", "FLYING"), ("Nyx › Nyx I", "Nyx", "Pyro › Pyro I")):
        row.update(mission=mission, status=status, location=location, armistice=False, faces=[1.0] * 4, hull=1.0, goal=Spot("Nyx1", name, None) if name else None)
    tracker = Tracker(places=lambda: finder)
    tracker.set_participants(group)
    whole = 30.7e9
    for n in range(30):
        frame = own_frame(n, [1.0] * 4, speed=0.0)
        actor, ship = frame["actor"]["state"], frame["vehicle"]["state"]
        ship.update(name="RSI Constellation Taurus", health=1.0, master_mode={"mode": "VEHICLE_MASTER_MODE_NAV"}, quantum_travel={
            "state": "QUANTUM_TRAVEL_STATE_TRAVELING", "destination": {"id": "Nyx1", "display_name": "Nyx I"}, "eta_seconds": 48.0, "remaining_distance_m": whole * (1 - n / 44)})
        ship["flight"]["instruments"]["g_meter"]["current"] = 1.0
        actor["location"]["hierarchy"] = [{"id": "NyxStar", "display_name": "Nyx"}] + ([{"id": "RR_JP_NyxPyro", "display_name": "Pyro Gateway"}] if n < 3 else [])
        actor["tracked_contract"]["details"].update(title="Put a Stop to Tango Oram", current_objective={"text": "Go to Padre's Storage"}, objectives_completed=0,
                                                    objectives_total=2, ends_at_unix_ms="1800002530000")
        for one in frame["weapons"]["countermeasures"]:
            one["amount"] = 24
        S = tracker.update(frame, 98.0 + n * 0.09)
    S.wall, size = 1_800_000_000.0, DISC_SIZE * SCALE
    S.disc = Picture(size, size, disc(*invented_planet(), size))
    return S


def map_state(compact=False):
    """The map of an invented planet, with a contract, two pilots, a meeting and me on it."""
    import math

    from small_atlas import the_atlas

    from helpers.atlas.spots import Finder, Spot
    from helpers.overlay.flat_map import picture_of
    from helpers.overlay.map_panel import MAP_SIZE
    from helpers.overlay.map_view import look
    from helpers.realtime.payload import Meet

    def km(longitude, latitude):
        a, b = math.radians(longitude), math.radians(latitude)
        return 1000 * math.cos(b) * math.cos(a), 1000 * math.cos(b) * math.sin(a), 1000 * math.sin(b)
    rng = random.Random(5)
    towns = [(rng.uniform(0, 360), rng.uniform(-60, 60)) for _ in range(24)]
    places = [(f"Site {n}", km(east + rng.gauss(0, 3), max(-80, min(80, north + rng.gauss(0, 2))))) for n, (east, north) in enumerate(towns * 9)]
    named = {"Padre's Storage": km(236, 4), "Covalex Hub G7DD04": km(199, -43), "Liberated Stronghold Illyana": km(170, 40), "Drury's Capital": km(120, -30), "Covalex Town W1ZW93": km(292, 32)}
    finder = Finder(the_atlas(named=[("", name, "Nyx1", spot) for name, spot in [*places, *named.items()]]))

    def at(name):
        return Spot("Nyx1", name, named[name])
    group = [dict(p) for p in GROUP[:3]]
    for row, mission, spot, goal, status, location, meet in zip(
            group, (("Put a Stop to Tango Oram", "Neutralize Tango Oram"), ("Cargo Haul: Levski", "Deliver 46 SCU"), ("Mining: Quantanium", "Refine the ore")),
            ("Liberated Stronghold Illyana", "Covalex Town W1ZW93", None), ("Padre's Storage", "Covalex Hub G7DD04", None), ("LANDED", "FLYING", "QUANTUM"),
            ("Nyx I › Liberated Stronghold Illyana", "Nyx I › Covalex Town W1ZW93", "Nyx"), ("Drury's Capital", None, None)):
        row.update(mission=mission, status=status, location=location, armistice=False, faces=[1.0] * 4, hull=1.0, spot=at(spot) if spot else None, goal=at(goal) if goal else None,
                   meet=Meet(at(meet), 1_800_000_000.0) if meet else None)
    tracker = Tracker(places=lambda: finder)
    frame = foot_frame(1)
    actor = frame["actor"]["state"]
    actor.update(crime_stat=0, location={"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}, {"id": "x", "display_name": "Covalex Hub G7DD04"}], "jurisdiction": actor["location"]["jurisdiction"]})
    actor["tracked_contract"]["details"].update(title="Put a Stop to Tango Oram", current_objective={"text": "Go to Padre's Storage"})
    tracker.update(frame, 98.0)
    tracker.set_participants(group)
    S = tracker.update(frame, 100.6)
    S.wall, S.view = 1_800_000_000.0, "pve"
    shown = look(S, "")
    size = tuple(side * SCALE for side in MAP_SIZE[CW if compact else W])
    S.map = shown._replace(picture=picture_of(invented_planet(1024, 512), shown.frame, size, [place.km for place in finder.atlas.places if place.body == shown.body]))
    return S


# -- overlay shots ------------------------------------------------------------------------------

def overlay_shot(name, S, compact=False):
    width = CW if compact else W
    h = compact_height(S) if compact else height(S)
    stride = width * SCALE * 4
    buffer = (ctypes.c_ubyte * (stride * h * SCALE))()
    canvas = GdipCanvas(width, h, scale=SCALE, buffer=buffer, stride=stride)
    canvas.begin()
    (compact_panel if compact else panel)(canvas, S)
    src = bytes(canvas.end())
    card_w, card_h = (width + 2 * PAD) * SCALE, (h + 2 * PAD) * SCALE
    card = backdrop(card_w, card_h)
    place_bgra_premultiplied(card, card_w, src, width * SCALE, h * SCALE, stride, PAD * SCALE, PAD * SCALE)
    write_png(OUT / name, card_w, card_h, card)


def logo_shot(name, size=128):
    """The app icon's design (tools/make_icon.py: cyan ring, amber dot, dark
    background) as a transparent PNG with a rounded tile and a soft glow."""
    stride = size * SCALE * 4
    buffer = (ctypes.c_ubyte * (stride * size * SCALE))()
    c = GdipCanvas(size, size, scale=SCALE, buffer=buffer, stride=stride)
    c.begin()
    c.rect(4, 4, size - 8, size - 8, fill=(7, 11, 17, 1.0), stroke=(53, 224, 255, 0.35), sw=1.5, r=26)
    ring = size * 0.09
    margin = size * 0.2
    radius = (size - 2 * margin) / 2
    c.circle(size / 2, size / 2, radius, stroke=(53, 224, 255, 1.0), sw=ring, glow=(10, (53, 224, 255, 0.45)))
    c.circle(size / 2, size / 2, size * 0.11, fill=(255, 176, 0, 1.0), glow=(10, (255, 176, 0, 0.5)))
    src = bytes(c.end())
    px = size * SCALE
    out = bytearray(px * px * 4)
    for i in range(px * px):
        b, g, r, a = src[i * 4:i * 4 + 4]
        if a:
            out[i * 4:i * 4 + 4] = bytes((min(255, r * 255 // a), min(255, g * 255 // a), min(255, b * 255 // a), a))
    write_png(OUT / name, px, px, out)


# -- main window shot ---------------------------------------------------------------------------

class DummyBus:
    def __init__(self):
        self._n = 0

    def subscribe(self, channel, callback):
        self._n += 1
        return self._n

    def unsubscribe(self, subscription_id):
        return True

    def publish(self, channel, content):
        pass


TALK = [("Tamsin_Rook", "landed at New Babbage, refuelling, 2 min", False, False),
        ("Vexa_Nova", "two on me at Everus Harbor and a third one coming from the south, I need help before they get to the station, bring the big ship",
         False, False),
        ("Demo_Pilot", "on my way, 30 s", True, False), ("IronKestrel", "me too, jumping now", False, False),
        ("Vexa_Nova", "north side, behind the ring", False, False)]


class TalkingBus(DummyBus):
    """The bus of the GROUPS tab: say() calls its listeners at once."""

    def __init__(self):
        super().__init__()
        self.listeners = []

    def subscribe(self, channel, callback):
        self.listeners.append((channel, callback))
        return super().subscribe(channel, callback)

    def say(self, channel, content):
        import types
        real, wx.CallAfter = wx.CallAfter, lambda call, *args: call(*args)
        try:
            for name, callback in self.listeners:
                if name == channel:
                    callback(types.SimpleNamespace(content=content))
        finally:
            wx.CallAfter = real


class Config:
    def __init__(self, values):
        self.values = values

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        pass

    def all(self):
        return self.values

    def shared_values(self):
        return {}


class Services:
    def __init__(self, config):
        from helpers.realtime.wings import Wings
        self.config = config
        self.wings = Wings(config, lambda _group: True)  # the group is one's own: its pilots can be moved
        self.wings.entered("g2")
        for wing, squad in enumerate(("Fighters", "Cargo", "Ground"), 1):
            self.wings.name(wing, squad)
        for wing, pilots in ((1, ["Vexa_Nova", "Tamsin_Rook", "Demo_Pilot"]), (2, ["IronKestrel"]), (3, ["OldManOrca"])):
            self.wings.put(pilots, wing)

    def running(self, part):
        return True

    def last_error(self, part):
        return ""

    def set_enabled(self, part, on):
        pass


class Captures:
    recording = playing = False
    player = None


def window_shot(name, tab=0):
    import json

    from wxhud import Tabs
    from wxhud.chrome import Chrome
    from wxhud.painter import Painter
    from wxhud.surface import Surface

    import datetime
    import types

    from helpers.realtime.groups import GroupInfo
    from helpers.ui.actions_page import ActionsPage
    from helpers.ui.captures_page import CapturesPage
    from helpers.ui.groups_page import GroupsPage
    from helpers.ui.settings_page import SettingsPage
    from helpers.ui.status_page import StatusPage

    install = WORK / "fake-install"
    install.mkdir(exist_ok=True)
    (install / "Game.log").write_text("", encoding="utf-8")
    captures_dir = WORK / "fake-captures"
    captures_dir.mkdir(exist_ok=True)

    values = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
    values["telemetry"]["auto_connect"] = True
    values["realtime"]["enabled"] = True
    values["gamelog"]["enabled"] = True
    values["overlay"]["enabled"] = True
    values["realtime"]["server_url"] = "https://your-server.example.dev"
    values["realtime"]["server_key"] = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"
    values["realtime"]["group"] = {"id": "g2", "name": "Night Ops", "private": True, "password": "x"}
    values["realtime"]["owned"] = {"g2": "token"}
    values["actions"] = {"favourites": ["v_flightready", "v_toggle_landing_system", "v_invoke_ping"], "hold_ms": {"v_invoke_ping": 2000}}
    shown = Config(json.loads(json.dumps(values)))  # SETTINGS shows what zero setup finds
    shown.values["game"]["installs"].update({name: "D:\\Games\\StarCitizen\\" + name for name in ("LIVE", "PTU")})
    shown.values["telemetry"]["passphrase"] = "made-up-for-the-picture"
    values["game"]["installs"] = {"LIVE": str(install), "PTU": "", "EPTU": "", "TECH-PREVIEW": "", "HOTFIX": ""}
    config = Config(values)  # STATUS needs a LIVE folder that holds a Game.log
    services = Services(config)
    bus = DummyBus()
    now = [1000.0]

    status = StatusPage(bus, config, services, Captures(), clock=lambda: now[0])
    import inspect
    more = {}
    if "autostart" in inspect.signature(SettingsPage).parameters:  # as the packaged exe shows it
        more["autostart"] = types.SimpleNamespace(available=True, on=lambda: True, set=lambda on: None)
    settings = SettingsPage(shown, Services(shown), "v0.1.4-1a2b3c4-quartz", **more)
    captures = CapturesPage(bus, Captures(), folder=captures_dir, confirm=lambda *a, **k: False)
    def now_here(work, done):
        done(work())

    listed = [GroupInfo("e", "Everyone", False, True, 9), GroupInfo("g2", "Night Ops", True, False, 5),
              GroupInfo("g3", "Mining Pyro", False, False, 3), GroupInfo("g4", "Cargo Convoy", False, False, 2),
              GroupInfo("g5", "Bounty Crew", True, False, 4)]
    talking = TalkingBus()
    chat = "bus" in inspect.signature(GroupsPage).parameters
    groups = GroupsPage(*([talking] if chat else []), config, services, api_factory=lambda _config: types.SimpleNamespace(list=lambda: listed), runner=now_here)
    if chat:
        times = iter(datetime.datetime(2026, 12, 25, 21, 4) + datetime.timedelta(seconds=25 * n) for n in range(99))
        groups.chat._now = lambda: next(times)
    answers = [("RATE_LIMITED", ""), ("FILTERED", "a menu is open"), ("OK", "")]
    services.list_actions = lambda: [
        {"name": e["action_name"], "category": e["category"], "holdable": e["holdable"]}
        for e in json.loads((ROOT / "tools" / "actions-example.json").read_text(encoding="utf-8"))]
    services.trigger_action = lambda name, hold_ms=None: answers.pop(0)
    clock = iter(datetime.datetime(2026, 12, 25, 12, 31, 5) + datetime.timedelta(seconds=11 * i) for i in range(9))
    actions = ActionsPage(bus, config, services, Captures(), runner=now_here, clock=lambda: 0.0, now=lambda: next(clock))
    tabs = Tabs([("Status", status.widget), ("Groups", groups.widget), ("Actions", actions.widget),
                 ("Settings", settings.widget), ("Captures", captures.widget)])
    chrome = Chrome("SCDASHBOARD", tabs, subtitle="v0.1.4-1a2b3c4-quartz \u00b7 LIVE \u00b7 PU")
    chrome.set_status("ok")

    status._on_status({"state": "connected", "target": "127.0.0.1:2942"})
    status._on_realtime({"state": "connected", "channel": "scdashboard", "group": "Night Ops"})
    status._on_participants(GROUP)
    status._on_gamelog_mission({"title": "Bounty Hunt: Medium Threat", "objectives": [
        ("Travel to the target's last known position", True),
        ("Neutralize the target ship", False),
        ("Return to Everus Harbor", False)]})
    calm = [0.95, 0.9, 1.0, 0.92]
    for i in range(20):
        now[0] = 1000.0 + i * 0.05
        status._on_frame(own_frame(i, calm))
    status._on_gamelog_event({"text": "Hangar request completed at Everus Harbor"})
    status._on_gamelog_event({"text": "Contract accepted: Bounty Hunt: Medium Threat"})
    status._on_gamelog_event({"text": "Destroyed Drake Buccaneer (Vexa_Nova)"})
    status.refresh()
    if tab:
        tabs.select(tab)

    size = (820, 640)
    surface = Surface(chrome)
    surface.resize(*size)
    if tab == 1:
        talking.say("realtime.status", {"state": "connected", "handle": "Demo_Pilot", "group": "Night Ops"})
        talking.say("realtime.participants", GROUP)
        groups._shard = groups.pilots._shard = lambda: SHARD
        groups.show()
        for handle, said, own, lost in TALK if chat else ():
            talking.say("realtime.chat", {"handle": handle, "text": said, "own": own, "lost": lost})
    if tab == 2:
        from wxhud.testing import click

        def middle(widget):
            x, y, w, h = widget.rect
            return x + w / 2, y + h / 2
        actions._on_status({"state": "connected"})
        group = actions.groups["SPACESHIP GENERAL"]
        click(surface, group.rect[0] + 60, group.rect[1] + 11)
        surface.focus(None)
        click(surface, *middle(actions.rows["v_lock_all_doors"][0].press))
        click(surface, *middle(actions.rows["v_invoke_ping"][0].hold))
        click(surface, *middle(actions.rows["v_toggle_landing_system"][0].press))
    bitmap = wx.Bitmap(size[0] * SCALE, size[1] * SCALE, 32)
    dc = wx.MemoryDC(bitmap)
    gc = wx.GraphicsRenderer.GetDefaultRenderer().CreateContext(dc)
    painter = Painter(gc, surface.theme, "default")
    try:
        gc.Scale(SCALE, SCALE)
        surface.paint(painter)
    finally:
        painter.release()
        del gc
        dc.SelectObject(wx.NullBitmap)
    image = bitmap.ConvertToImage()
    rgb = bytes(image.GetData())
    w, h = image.GetWidth(), image.GetHeight()
    card_w, card_h = w + 2 * PAD * SCALE, h + 2 * PAD * SCALE
    card = backdrop(card_w, card_h, seed=11 + tab)
    place_rgb(card, card_w, rgb, w, h, PAD * SCALE, PAD * SCALE)
    write_png(OUT / name, card_w, card_h, card)
    for page in (status, captures, groups, actions):
        page.close()
    settings_close = getattr(settings, "close", None)
    if settings_close:
        settings_close()


started = time.monotonic()
which = set(sys.argv[3:]) or {"logo", "overlay", "compact", "foot", "status", "settings"}
if "logo" in which:
    logo_shot("logo.png")
if "overlay" in which:
    overlay_shot("overlay.png", combat_state())
if "jump" in which:
    overlay_shot("overlay-jump.png", jump_state())
if "map" in which:
    overlay_shot("overlay-map.png", map_state())
if "pvp" in which:
    overlay_shot("overlay-pvp.png", pvp_state())
if "compact" in which:
    overlay_shot("overlay-compact.png", combat_state(missile=False), compact=True)
if "foot" in which:
    overlay_shot("overlay-on-foot.png", foot_state())
if "status" in which:
    window_shot("window-status.png", tab=0)
if "groups" in which:
    window_shot("window-groups.png", tab=1)
if "actions" in which:
    window_shot("window-actions.png", tab=2)
if "settings" in which:
    window_shot("window-settings.png", tab=3)
print(f"done in {time.monotonic() - started:.1f} s")
