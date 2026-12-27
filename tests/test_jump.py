r"""Tests for the jump that is drawn while it lasts: what the tracker knows of it
(helpers.overlay.state.Jump), the planet's disc (helpers.overlay.globe), the painter's
pictures (helpers.overlay.canvas) and the strip (helpers.overlay.jump).

Run from the project root:  .venv\Scripts\python.exe tests\test_jump.py

The canvas is the real one with every stroke written down (tests/drawn.py). The maps are made
here, the pilots are invented and nothing is shown on the screen.
"""

import copy
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]".replace("\n", " ") if detail != "" else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


from drawn import Drawn  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay.canvas import GdipCanvas  # noqa: E402
from helpers.overlay.panel import CW, CYAN, DIM, TEXT, W, Changes, compact_panel, panel  # noqa: E402
from helpers.overlay.state import Tracker  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
GATE = [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, {"id": "NyxStar", "display_name": "Nyx"}, {"id": "RR_JP_NyxPyro", "display_name": "Pyro Gateway"}]
SPACE = GATE[:1]
FAR = 30_743_793_009.0
TRAVELING, IDLE, COOLDOWN, ALIGNING = ("QUANTUM_TRAVEL_STATE_" + word for word in ("TRAVELING", "IDLE", "COOLDOWN", "ALIGNING"))
TO_NYX = {"id": "Nyx1", "display_name": "Nyx I"}


def frame(state=TRAVELING, to=TO_NYX, left=FAR, eta=145.0, at=GATE, vehicle=True, actor=True, name="Drake Cutlass", **travel):
    quantum = {"state": state, **travel}
    if to is not None and state in (TRAVELING, ALIGNING):
        quantum["destination"] = to
    if left is not None and state == TRAVELING:
        quantum.update(remaining_distance_m=left, eta_seconds=eta)
    out = {"game": {"state": "GAME_STATE_IN_GAME", "debug": {"shard_id": "pub_euw1b_13486822_230"}}}
    if actor:
        out["actor"] = {"vitals": {"health": {"current": 100.0, "max": 100.0}}, "state": {
            "player_name": "Demo_Pilot", "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "location": {"hierarchy": at}}}
    if vehicle:
        out["vehicle"] = {"state": {"class_name": "DRAK_Cutlass", "name": name, "health": 0.86, "shields": {"level": 0.9, "faces": [0.9] * 4},
                                    "power": {"powerplants": True, "shield_generators": True}, "master_mode": {"mode": "VEHICLE_MASTER_MODE_NAV"},
                                    "flight": {"state": {}, "instruments": {"speed": 0.0}}, "quantum_travel": quantum}}
    return copy.deepcopy(out)


def seen(*frames, places=lambda: FINDER, every=0.1):
    tracker = Tracker(places=places)
    for n, one in enumerate(frames):
        S = tracker.update(one, 40.0 + n * every)
    S.wall, S.view, S.disc = 1_800_000_000.0, "pve", None
    return S


# 1. What the tracker knows ----------------------------------------------------------------------------

def tracker_checks():
    S = seen(frame())
    check("a jump begins at the place where the ship is", (S.jump.origin, S.jump.to, S.jump.gone) == ("Pyro Gateway", "Nyx I", 0.0), S.jump)
    check("... to a spot of the atlas", S.jump.spot == Spot("Nyx1", "Nyx I", None), S.jump.spot)
    S = seen(frame(), frame(left=FAR * 0.75, at=SPACE), frame(left=FAR * 0.25, at=SPACE))
    check("it goes on from there, though the ship is nowhere now", (S.jump.origin, round(S.jump.gone, 6)) == ("Pyro Gateway", 0.75), S.jump)
    check("the greatest distance is what counts: the first one may come late", round(seen(frame(left=FAR * 0.9), frame(), frame(left=FAR / 2)).jump.gone, 6) == 0.5)
    check("at the end it is all gone, and no more than all", seen(frame(), frame(left=0.0)).jump.gone == 1.0 and 0 <= seen(frame(left=-5.0)).jump.gone <= 1)
    for what, odd in (("none", None), ("no number", "NaN"), ("without end", 3.4e38)):
        got = seen(frame(), frame(left=FAR / 4), frame(left=odd)).jump
        check(f"with a distance that is {what} it stays where it was", round(got.gone, 6) == 0.75, got)
        S = seen(frame(), frame(left=odd, eta=odd))
        check(f"... and it is drawn all the same ({what})", [Changes().visible(S), Drawn(panel, S).words, Drawn(compact_panel, S).words] != [])
    for state in (IDLE, COOLDOWN, ALIGNING):
        check(f"{state[22:].lower()}: no jump", seen(frame(), frame(state=state)).jump is None, seen(frame(), frame(state=state)).jump)
    check("without a ship none", seen(frame(), frame(vehicle=False)).jump is None)
    back = seen(frame(), frame(left=FAR * 0.6, at=SPACE), frame(vehicle=False, at=SPACE), frame(vehicle=False, at=SPACE), frame(left=FAR * 0.3, at=SPACE)).jump
    check("... but who gets up and sits down again finds it where it is", (back.origin, round(back.gone, 6)) == ("Pyro Gateway", 0.7), back)
    gone = seen(frame(), frame(vehicle=False), {"game": {"state": "GAME_STATE_LOADING"}}, frame(left=FAR / 2, at=SPACE)).jump
    check("... unless the game has gone elsewhere meanwhile", (gone.origin, gone.gone) == ("", 0.0), gone)
    again = seen(frame(), frame(left=10.0), frame(state=IDLE, at=SPACE), frame(left=FAR / 10, to={"id": "Stanton1_Lorville", "display_name": "Villa Lor"}, at=SPACE))
    check("the next one is another: from nowhere with a name, and from its beginning", (again.jump.origin, again.jump.to, again.jump.gone) == ("", "Villa Lor", 0.0), again.jump)
    check("... to a place, which knows its planet", again.jump.spot.body == "Stanton1", again.jump.spot)
    turned = seen(frame(), frame(left=FAR / 2, at=SPACE), frame(left=FAR * 2, at=SPACE, to={"id": "Pyro5e", "display_name": "Fuego"}))
    check("another destination on the way is another jump", (turned.jump.origin, turned.jump.to, turned.jump.gone) == ("", "Fuego", 0.0), turned.jump)
    unknown = seen(frame(to=None))
    check("one to a point without a name is one too", (unknown.jump.origin, unknown.jump.to, unknown.jump.spot) == ("Pyro Gateway", "", None), unknown.jump)
    check("a gate or a station is no spot of the atlas", seen(frame(to={"id": "RR_JP_PyroNyx", "display_name": "Nyx Gateway"})).jump.spot is None)
    check("without an atlas there is the jump all the same", seen(frame(), places=None).jump[:3] == ("Pyro Gateway", "Nyx I", 0.0) and seen(frame(), places=None).jump.spot is None)
    for what, at in (("a system", SPACE), ("its star", GATE[:2]), ("nothing", []), ("nonsense", [None, {"id": None}])):
        check(f"{what} is no place to come from", seen(frame(at=at)).jump.origin == "", seen(frame(at=at)).jump)
    check("a frame without the pilot forgets nothing", seen(frame(state=IDLE), frame(actor=False)).jump.origin == "Pyro Gateway", seen(frame(state=IDLE), frame(actor=False)).jump)
    tracker = Tracker()
    tracker.update(frame(), 100.0)
    tracker.update(frame(left=FAR / 4), 101.0)
    check("a capture that goes back begins it again", tracker.update(frame(left=FAR / 2), 90.0).jump.gone == 0.0)


# 2. The planet's disc -----------------------------------------------------------------------------------

def flat(columns, rows=((1.0,) * 3,), height=32, each=16):
    """(width, height, pixels) of a map with those columns of (red, green, blue), dimmed by rows."""
    line = b"".join(bytes(reversed(color)) * each for color in columns)
    out = b""
    for y in range(height):
        dim = rows[y * len(rows) // height]
        out += bytes(int(value * dim[n % 3]) for n, value in enumerate(line)) if dim != (1.0,) * 3 else line
    return each * len(columns), height, out


def globe_checks():
    from helpers.overlay.globe import disc
    size = 40
    white = disc(*flat([(255, 255, 255)] * 4), size)
    at = lambda data, x, y, wide=size: tuple(data[(y * wide + x) * 4:(y * wide + x) * 4 + 4])  # noqa: E731
    check("a disc is as large as it is asked, four bytes a pixel", len(white) == size * size * 4)
    check("nothing outside of it, whole inside", at(white, 0, 0) == at(white, size - 1, size - 1) == (0, 0, 0, 0) and at(white, 20, 20)[3] == 255, at(white, 20, 20))
    rim = [at(white, x, 20)[3] for x in range(3)] + [at(white, 6, 6)[3], at(white, 5, 6)[3]]
    check("its rim is soft", any(0 < alpha < 255 for alpha in rim), rim)
    check("no colour is above its alpha: that is how the painter takes them", all(max(white[n:n + 3]) <= white[n + 3] for n in range(0, len(white), 4)))
    check("it is lit from above and the left", at(white, 12, 10)[0] > at(white, 28, 30)[0] + 60, (at(white, 12, 10), at(white, 28, 30)))
    check("... and is not dark anywhere one would look", min(at(white, 28, 30)[:3]) > 12, at(white, 28, 30))
    north = disc(*flat([(255, 255, 255)] * 4, rows=((1.0,) * 3, (0.1,) * 3)), size)
    check("north is up", at(north, 20, 5)[0] > 3 * at(north, 20, 34)[0], (at(north, 20, 5), at(north, 20, 34)))
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]  # a quarter of the way round each
    middle = disc(*flat(colors), size, longitude=135.0, latitude=0.0)
    west, east = at(disc(*flat(colors), size, longitude=180.0, latitude=0.0), 8, 20), at(disc(*flat(colors), size, longitude=180.0, latitude=0.0), 32, 20)
    check("the middle is the longitude that is asked", at(middle, 20, 20)[1] > 100 and max(at(middle, 20, 20)[0], at(middle, 20, 20)[2]) == 0, at(middle, 20, 20))
    check("... with the west at its left and the east at its right", west[1] > 60 and west[0] == 0 and east[0] > 30 and east[1] == 0, (west, east))
    began = time.perf_counter()
    disc(*flat(colors, height=320, each=160), 204)
    check("the largest there is takes less than a second", time.perf_counter() - began < 1.0, round(time.perf_counter() - began, 2))


# 3. The painter's pictures --------------------------------------------------------------------------------

def picture_checks():
    from helpers.overlay.canvas import Picture
    red, clear, half = bytes((0, 0, 255, 255)), bytes(4), bytes((0, 100, 0, 128))
    picture = Picture(2, 2, red + clear + half + red)
    for scale in (1.0, 2.0):
        canvas = GdipCanvas(10, 8, scale)
        canvas.begin()
        canvas.image(picture, 3, 2, 2 / scale, 2 / scale)
        data = bytes(canvas.end())
        wide, left, top = round(10 * scale), round(3 * scale), round(2 * scale)
        at = lambda x, y: data[(y * wide + x) * 4:(y * wide + x) * 4 + 4]  # noqa: E731
        check(f"a picture as large as its pixels is drawn pixel by pixel (at {scale:g}x)", (at(left, top), at(left + 1, top), at(left, top + 1), at(left + 1, top + 1)) ==
              (red, clear, half, red), [tuple(at(left + n % 2, top + n // 2)) for n in range(4)])
        check(f"... and nowhere else (at {scale:g}x)", sum(data[n + 3] > 0 for n in range(0, len(data), 4)) == 3)
    canvas = GdipCanvas(10, 8)
    canvas.begin()
    canvas.image(picture, 3.5, 2.5, 2, 2)
    data = bytes(canvas.end())
    check("... also between two pixels: smoothing a whole map would cost ten times as much", {data[n:n + 4] for n in range(0, len(data), 4)} <= {red, clear, half}, sorted({data[n:n + 4] for n in range(0, len(data), 4)}))
    canvas = GdipCanvas(40, 40)
    canvas.begin()
    canvas.image(Picture(2, 2, red * 4), 0, 0, 40, 40)
    data = bytes(canvas.end())
    check("a larger one is stretched", data[(20 * 40 + 20) * 4:(20 * 40 + 20) * 4 + 4] == red)
    for what, args in (("pixels that are missing", (2, 2, red)), ("no size", (0, 2, b""))):
        try:
            Picture(*args)
            check(f"a picture with {what} is refused", False)
        except ValueError:
            check(f"a picture with {what} is refused", True)


# 4. Who makes them ---------------------------------------------------------------------------------------------

def globes_checks():
    from helpers.overlay.canvas import Picture
    from helpers.overlay.globe import Globes
    asked, go = [], threading.Event()

    def read(body, width):
        asked.append((body, width, threading.current_thread() is threading.main_thread()))
        go.wait(5)
        return flat([(200, 100, 50)] * 4) if body == "Nyx1" else None

    def wait(what):
        until = time.monotonic() + 5
        while not what() and time.monotonic() < until:
            time.sleep(0.01)
        return what()

    globes, places = Globes(read), object()
    check("no body, no disc", globes.of(places, "", 34) is None and asked == [])
    check("at first there is none: it is being made", globes.of(places, "Nyx1", 34) is None and wait(lambda: asked))
    check("... in a thread of its own, from a map as small as will do", asked[0][2] is False and 34 * 2 <= asked[0][1] <= 34 * 5 and asked[0][1] % 4 == 0, asked)
    for _ in range(5):
        globes.of(places, "Nyx1", 34)
    check("... and once, however many times it is asked", len(asked) == 1, asked)
    go.set()
    check("then there it is", wait(lambda: globes.of(places, "Nyx1", 34) is not None) and isinstance(globes.of(places, "Nyx1", 34), Picture))
    same = globes.of(places, "Nyx1", 34)
    check("... the same one every time", globes.of(places, "Nyx1", 34) is same and same.width == same.height == 34)
    check("another zoom is another disc", globes.of(places, "Nyx1", 51) is None and wait(lambda: globes.of(places, "Nyx1", 51) is not None) and globes.of(places, "Nyx1", 51).width == 51)
    globes.of(places, "Mars", 34)
    wait(lambda: len(asked) == 3)
    time.sleep(0.05)
    for _ in range(5):
        globes.of(places, "Mars", 34)
    time.sleep(0.05)
    check("one whose map cannot be read is asked once", len(asked) == 3 and globes.of(places, "Mars", 34) is None, asked)
    other = object()
    check("another atlas, all anew", globes.of(other, "Nyx1", 34) is None and wait(lambda: globes.of(other, "Nyx1", 34) is not None))
    check("without anybody to read the maps there are none", Globes(None).of(places, "Nyx1", 34) is None)

    def breaks(_body, _width):
        raise RuntimeError("a bug of ours")
    bad = Globes(breaks)
    bad.of(places, "Nyx1", 34)
    time.sleep(0.05)
    check("an error there is no disc, and no error here", bad.of(places, "Nyx1", 34) is None)


# 5. The strip -----------------------------------------------------------------------------------------------------

LAYOUTS = (("full", panel, W), ("compact", compact_panel, CW))


def strip_of(drawn, y):
    """(the line that has gone, the dashes that are left, the arrow) on the strip at that height."""
    lines = [s for s in drawn.strokes if s[0] == "line" and s[2] == s[4] == y]
    solid = [s for s in lines if s[3] - s[1] > 5 or s[6] > 2]
    arrows = [s[1] for s in drawn.strokes if s[0] == "poly" and len(s[1]) == 4 and all(abs(py - y) < 7 for _px, py in s[1]) and s[2] and tuple(s[2][:3]) == TEXT]
    return solid, [s for s in lines if s not in solid], arrows


def strip_checks():
    half = seen(frame(), frame(left=FAR / 2, at=SPACE))
    drawn = Drawn(panel, half)
    solid, dashes, arrows = strip_of(drawn, 44)
    check("the strip: what has gone, the ship, and what is left", len(solid) == 1 and len(arrows) == 1 and len(dashes) > 5, (solid, arrows, len(dashes)))
    middle = (400 + 676) / 2
    check("... with the ship half way when it is", abs(sum(px for px, _py in arrows[0]) / 4 - middle) < 4 and abs(solid[0][3] - middle) < 10, (arrows, solid))
    check("... and nothing of the way beyond its ends", min(s[1] for s in solid + dashes) >= 400 and max(s[3] for s in solid + dashes) <= 676)
    place = drawn.place
    check("from where, dim, and to where", place("Pyro Gateway")[4] == DIM and place("Nyx I")[4] == TEXT, drawn.words)
    check("... over its two ends", abs(place("Pyro Gateway")[0] - 396) < 1 and abs(place("Nyx I")[1] - 680) < 1 and place("Nyx I")[2] == place("Pyro Gateway")[2] == 35)
    for gone, share in ((0.0, "at the start"), (1.0, "at the end")):
        solid, dashes, arrows = strip_of(Drawn(panel, seen(frame(), frame(left=FAR * (1 - gone)))), 44)
        xs = [px for px, _py in arrows[0]]
        check(f"{share} the ship is still between the two", 395 <= min(xs) and max(xs) <= 690 and all(s[1] <= s[3] for s in solid + dashes), (xs, solid[:1]))

    long = [*GATE[:2], {"id": "x", "display_name": "People's Service Station Alpha and all of its Docks"}]
    for at, to in ((long, "Shubin Mining Facility SCD-1 of the North"), (long, "Nyx I"), (GATE, "Shubin Mining Facility SCD-1 of the North"), (SPACE, "Shubin Mining Facility SCD-1 of the North"), (GATE, ""),
                   (long, "Shubin Mining Facility SCD-1 of the North, by the Lake of the Old Lighthouse")):
        S = seen(frame(at=at, to={"id": "y", "display_name": to} if to else None))
        drawn = Drawn(panel, S)
        line = sorted(t for t in drawn.texts if t[2] == 35 and t[0] > 390)
        check(f"the names never touch ({len(at)} levels, to {to[:9] or 'nowhere'})", all(a[1] + 8 <= b[0] for a, b in zip(line, line[1:])) and all(395 <= t[0] and t[1] <= 681 for t in line), [(round(t[0]), round(t[1]), t[3]) for t in line])
        if at is long and len(to) > 20:
            check(f"... and each has half of the way when both are long ({len(to)} letters)", len(line) == 2 and all(t[1] - t[0] > 110 for t in line), [(round(t[0]), round(t[1]), t[3]) for t in line])
        if to == "Nyx I":
            check("... and the one that is short stays whole", "Nyx I" in [t[3] for t in line])

    # the disc
    from helpers.overlay.canvas import Picture
    half.disc = Picture(34, 34, bytes((9, 9, 9, 255)) * 34 * 34)
    with_disc = Drawn(panel, half)
    check("the planet's disc is at its end, as large as its place", with_disc.images == [(half.disc, 689, 27, 34, 34)], with_disc.images)
    check("... and the rest is the same", [s for s in with_disc.strokes if s[0] != "image"] == Drawn(panel, seen(frame(), frame(left=FAR / 2, at=SPACE))).strokes)

    # the compact one
    for to, at in (("Nyx I", GATE), ("Pyro Gateway", GATE), ("Shubin Mining Facility SCD-1", GATE), ("Shubin Mining Facility SCD-1 of the North, by the Lake", GATE)):
        S = seen(frame(at=at, to={"id": "y", "display_name": to}), frame(at=at, to={"id": "y", "display_name": to}, left=FAR / 2))
        S.disc = half.disc
        drawn = Drawn(compact_panel, S)
        solid, dashes, arrows = strip_of(drawn, 37)
        status = next(t for t in drawn.texts if t[3].startswith("QT - "))
        check(f"compact: the line alone, after the words, or none when they leave no room ({to[:12]})", not drawn.images and to not in [t[3] for t in drawn.texts] and
              (not solid and not arrows if status[1] > 330 else len(arrows) == 1 and min(s[1] for s in solid) >= status[1] + 6 and max(s[3] for s in dashes) <= 402), (round(status[1]), solid, arrows))
        check(f"... which are whole ({to[:12]})", status[3].endswith("2:25") or status[1] >= CW - 40, status[3])

    # and nothing of it when there is no jump
    for name, draw, _width in LAYOUTS:
        for what, one in (("flying", seen(frame(state=IDLE))), ("in the cooldown", seen(frame(), frame(state=COOLDOWN)))):
            solid, _dashes, arrows = strip_of(Drawn(draw, one), 44 if draw is panel else 37)
            check(f"{what} there is no strip ({name})", not solid and not arrows, (solid, arrows))
    pvp = seen(frame(), frame(left=FAR / 2))
    pvp.view = "pvp"
    check("in PVP it is there too: it is one's own ship", strip_of(Drawn(panel, pvp), 44)[2] != [])
    solid = strip_of(Drawn(panel, half), 44)[0]
    check("the line is in the colour of the jump", solid and all(tuple(s[5][:3]) == CYAN for s in solid), solid)


def redraw_checks():
    tracker, changes = Tracker(places=lambda: FINDER), Changes()

    def draws(t, left, **more):
        S = tracker.update(frame(left=left, eta=60.0, **more), t)
        S.disc = more.get("disc")
        return changes.visible(S)
    changes.visible(tracker.update(frame(eta=60.0), 10.0))
    drawn = sum(draws(10.0 + n / 30, FAR * (1 - n / 3000)) for n in range(1, 300))
    check("ten seconds of a jump of a hundred are not redrawn at every frame, and the ship moves", 8 <= drawn <= 60, drawn)
    from helpers.overlay.jump import steps
    along = [steps(seen(frame(), frame(left=FAR * (1 - gone)))) for gone in (0.5, 0.502, 0.52)]
    check("... a step at a time: two pixels are the same to the eye", along[0] == along[1] != along[2], along)
    S = tracker.update(frame(left=FAR * 0.9), 21.0)
    changes.visible(S)
    S.disc, S.t = object(), 21.1
    check("the disc that comes is drawn", changes.visible(S))


# 6. The overlay asks for the disc --------------------------------------------------------------------------------------

def overlay_checks():
    import overlay_fakes
    from helpers.overlay import overlay as overlay_module
    asked = []

    def maps(body, width):
        asked.append((body, width))
        return flat([(90, 90, 90)] * 4)
    made, config, _mouse = overlay_fakes.overlay(windows=1.5, places=lambda: FINDER, maps=maps)
    jump = dict(frame(), header={"sequence": "77"})
    made._on_frame(jump)
    until = time.monotonic() + 5
    while made._state.__dict__.get("disc") is None and time.monotonic() < until:
        made._on_tick()
        time.sleep(0.01)
    check("the overlay has the destination's disc made, in the pixels of its screen", made._state.disc is not None and made._state.disc.width == 51 and asked[0][0] == "Nyx1", (asked, made._state.__dict__.get("disc")))
    config["overlay.compact"] = True
    made._on_tick()
    check("... and none for the compact layout, which shows none", made._state.disc is None)
    config["overlay.compact"] = False
    made._on_frame(dict(frame(state=IDLE), header={"sequence": "78"}))
    made._on_tick()
    check("... nor without a jump", made._state.disc is None and len(asked) == 1, asked)
    check("an overlay without maps draws as well", overlay_fakes.overlay()[0]._state.disc is None)
    check("the app gives them", "maps" in overlay_module.Overlay.__init__.__kwdefaults__ if overlay_module.Overlay.__init__.__kwdefaults__ else
          "maps" in overlay_module.Overlay.__init__.__code__.co_varnames)


for title, body in (("the tracker", tracker_checks), ("the disc", globe_checks), ("the painter", picture_checks), ("who makes them", globes_checks),
                    ("the strip", strip_checks), ("the redraws", redraw_checks), ("the overlay", overlay_checks)):
    section(title, body)
finish()
