r"""Tests for the map in the overlay's own hands (helpers.overlay.overlay): the key and the button
that open it, the room that it asks for, the corner that decides where it grows, and the
picture that comes some redraws after it is asked.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_map.py

The window is a made-up one that is only its memory (tests/overlay_fakes.py).
"""

import copy
import sys
import tempfile
import time
import types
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


import overlay_fakes  # noqa: E402
from helpers.atlas.atlas import VERSION, Atlas  # noqa: E402
from helpers.atlas.spots import Finder, Spot  # noqa: E402
from helpers.overlay.grab import CHAT_KEYS  # noqa: E402
from helpers.overlay.panel import BITMAP_H, CW, HMAX, W, settled_height  # noqa: E402
from small_atlas import the_atlas  # noqa: E402

FINDER = Finder(the_atlas())
PAGE_DOWN = CHAT_KEYS["pagedown"]
FRAME = copy.deepcopy(overlay_fakes.FRAME)
FRAME["actor"]["state"].update(location={"hierarchy": [{"id": "Nyx1", "display_name": "Nyx I"}]})
FRAME["actor"]["state"]["tracked_contract"]["details"]["current_objective"]["text"] = "Go to Padre's Storage"


def flat(_body, _width=None):
    return 64, 32, bytes((60, 60, 60)) * 64 * 32


def overlay(maps=flat, places=lambda: FINDER, frame=FRAME, **more):
    made, config, mouse = overlay_fakes.overlay(places=places, maps=maps, **more)
    made._on_frame(overlay_fakes.fresh(frame))
    made._on_tick()
    return made, config, mouse


def press(made, mouse, vk=PAGE_DOWN, held=True):
    """That key goes down and up, with Alt+Shift or without."""
    mouse.held = held
    made._on_tick()
    mouse.down.add(vk)
    made._on_tick()
    mouse.down.discard(vk)
    made._on_tick()
    mouse.held = False
    made._on_tick()


def until(what, made):
    end = time.monotonic() + 5
    while not what() and time.monotonic() < end:
        made._on_tick()
        time.sleep(0.01)
    return what()


def settled(made):
    """The picture of what the map has to show is there, and not only the one of before."""
    return until(lambda: made._state.map.picture is not None and made._state.map.frame == made._hand._asked[1], made)


# 1. The key ----------------------------------------------------------------------------------------------------

def key_checks():
    made, config, mouse = overlay()
    check("at first there is no map", made._state.map is None)
    press(made, mouse)
    check("Alt+Shift+Page Down opens it", made._state.map is not None and made._state.map.body == "Nyx1" and config.get("overlay.map") is True, made._state.map)
    press(made, mouse)
    check("... and closes it", made._state.map is None and config.get("overlay.map") is False)
    press(made, mouse, held=False)
    check("the key alone is the game's", made._state.map is None)
    mouse.held = True
    mouse.down.add(PAGE_DOWN)
    for _ in range(6):
        made._on_tick()
    check("held down it does it once", config.saved.count(("overlay.map", True)) == 2 and made._state.map is not None, config.saved)
    mouse.down.clear()
    mouse.held = False

    made, config, mouse = overlay(overlay_map=True)
    check("one that was open is open the next time", made._state.map is not None)
    made, config, mouse = overlay(overlay_map_key="end")
    press(made, mouse)
    check("another key is another key", made._state.map is None)
    press(made, mouse, CHAT_KEYS["end"])
    check("... of SETTINGS", made._state.map is not None)
    for what, more in (("off", dict(overlay_map_key="off")), ("the chat's too", dict(overlay_chat_key="pagedown")), ("the orders' too", dict(overlay_orders_key="PageDown"))):
        made, config, mouse = overlay(**more)
        press(made, mouse)
        check(f"a key that is {what} opens nothing", made._state.map is None)
    both, config, mouse = overlay(overlay_map=True)
    mouse.held = True
    both._on_tick()
    check("while Alt+Shift is down it looks quickly: a key is down for less than a redraw", both._fast)


# 2. The button ----------------------------------------------------------------------------------------------------

def click(made, mouse, name):
    x, y, w, h = made._buttons()[name]
    left, top = made._window.rect()[:2]
    s = made._scale
    mouse.at = round(left + (x + w / 2) * s), round(top + (y + h / 2) * s)
    mouse.pressed = True
    made._on_tick()
    mouse.pressed = False
    made._on_tick()


def button_checks():
    for compact in (False, True):
        name = "compact" if compact else "full"
        made, config, mouse = overlay(overlay_compact=compact)
        mouse.at, mouse.held = (150, 150), True
        made._on_tick()
        buttons = made._buttons()
        rects = sorted(buttons.values())
        check(f"held, the overlay has a MAP button beside the others, over none of them ({name})", "map" in buttons and all(a[0] + a[2] <= b[0] for a, b in zip(rects, rects[1:])) and
              rects[0][0] >= 4 and rects[-1][0] + rects[-1][2] <= (CW if compact else W), rects)
        click(made, mouse, "map")
        check(f"... that opens the map ({name})", made._state.map is not None and config.get("overlay.map") is True)
        click(made, mouse, "map")
        check(f"... and closes it ({name})", made._state.map is None)
    quiet, _config, mouse = overlay_fakes.overlay(live=False)
    mouse.at, mouse.held = (150, 110), True
    quiet._on_tick()
    check("with no game to show there is none", "map" not in quiet._buttons(), sorted(quiet._buttons()))


# 3. The room it asks for, and the corner -----------------------------------------------------------------------------

def room_checks():
    made, config, mouse = overlay()
    small = made._window.sizes[-1][1]
    config["overlay.map"] = True
    made._on_tick()
    check("open, the window has a bitmap with room for it", made._window.sizes[-1] == (W, BITMAP_H + 262) and small == BITMAP_H, made._window.sizes)
    drawn = made._window.drawn()
    check("... and it is drawn whole", drawn[1] >= settled_height(made._state) - 20 and made._window.presented[-1][1] > 300, (drawn, made._window.presented[-1]))
    config["overlay.map"] = False
    made._on_tick()
    check("closed, the bitmap is as it was", made._window.sizes[-1] == (W, BITMAP_H), made._window.sizes)
    many = len(made._window.sizes)
    for _ in range(5):
        made._on_tick()
    check("... and it is made once", len(made._window.sizes) == many)

    made, config, mouse = overlay(overlay_zoom=4, monitors=((0, 0, 3840, 1440),))
    before = made._zoom
    config["overlay.map"] = True
    made._on_tick()
    check("where it does not fit, all of it is as large as fits", before == 4 and made._zoom == 2.5 and (HMAX + 252) * 2.5 <= 1440 and config.get("overlay.zoom") == 4, (before, made._zoom))
    config["overlay.map"] = False
    made._on_tick()
    check("... and goes back when it closes", made._zoom == 4)

    # from the bottom of the screen it grows upwards
    made, config, mouse = overlay(overlay_position="2536,1416,br")
    from helpers.overlay.place import parse
    made._hold = parse("2536,1416,br")
    made._drawn = None
    made._on_tick()
    bottom = made._window.y + settled_height(made._state)
    mouse.at, mouse.held = (made._window.x + 100, made._window.y + 40), True
    made._on_tick()
    press_at = made._window.y
    mouse.down.add(PAGE_DOWN)
    made._on_tick()
    mouse.down.clear()
    made._on_tick()
    x, y, w, h = made._window.rect()
    check("held at the bottom of the screen it grows upwards, also with Alt+Shift down", made._state.map is not None and y == press_at - 252 and abs(y + settled_height(made._state) - bottom) <= 1 and y + h <= 1440, (y, press_at, y + h))

    refused, config, mouse = overlay()
    refused._window.refuses = True
    config["overlay.map"] = True
    import logging
    logging.disable(logging.CRITICAL)
    refused._on_tick()
    refused._on_tick()
    logging.disable(logging.NOTSET)
    check("a bitmap that Windows does not give leaves the map closed, and the overlay as it was", refused._state.map is None and config.get("overlay.map") is False and refused._zoom == 1, (refused._state.map, config.get("overlay.map")))


# 4. The picture --------------------------------------------------------------------------------------------------------

def picture_checks():
    asked = []

    def maps(body, width=None):
        asked.append((body, width))
        return flat(body)
    made, config, _mouse = overlay(maps=maps, windows=1.5, overlay_map=True)
    check("the picture comes some redraws after the map", settled(made) and asked == [("Nyx1", None)], asked)
    check("... in the pixels of the screen", (made._state.map.picture.width, made._state.map.picture.height) == (720, 360), (made._state.map.picture.width, made._state.map.picture.height))
    first, framed = made._state.map.picture, made._state.map.frame
    real, made._maps.of = made._maps.of, lambda *_args: None  # the next one takes its time
    made.set_participants([dict(overlay_fakes.pilot(1), spot=Spot("Nyx1", "The Yard", (0.0, 0.0, 1000.0)), goal=None)])
    made._on_frame(overlay_fakes.fresh(FRAME))
    made._on_tick()
    now = made._state.map
    check("while the picture of a new frame is made the map stays in the one before, marks and all", now.picture is first and now.frame == framed and len(now.rows) == 3, (now.frame, framed, now.rows))
    made._hand._body = "Stanton1"
    made._on_tick()
    check("... but not on another planet", made._state.map.body == "Stanton1" and made._state.map.picture is None, made._state.map)
    made._hand.let_go()
    made._maps.of = real
    check("... and then both change", settled(made) and made._state.map.picture is not first and made._state.map.frame != framed, made._state.map.frame)
    config["overlay.compact"] = True
    real, made._maps.of = made._maps.of, lambda *_args: None
    made._on_tick()
    check("in another layout, the picture that there was, until there is one of its size", made._state.map.picture is not None and made._state.map.picture.width == 720, made._state.map.picture)
    made._maps.of = real
    until(lambda: made._state.map.picture is not None and made._state.map.picture.width == 600, made)
    check("the compact layout has its own size", (made._state.map.picture.width, made._state.map.picture.height) == (600, 300))
    config["overlay.map"] = False
    made._on_tick()
    check("closed, nothing of the pictures is kept", made._maps._flat is None and not made._maps._made)

    # another planet, by itself
    made, config, _mouse = overlay(overlay_map=True)
    settled(made)
    away = copy.deepcopy(FRAME)
    away["actor"]["state"].pop("tracked_contract")
    away["actor"]["state"]["location"] = {"hierarchy": [{"id": "NyxStar", "display_name": "Nyx"}]}
    made._on_frame(overlay_fakes.fresh(away))
    made._on_tick()
    check("in space, with no contract, it goes on with the last planet", made._state.map.body == "Nyx1", made._state.map.body)
    away["actor"]["state"]["location"] = {"hierarchy": [{"id": "Stanton1", "display_name": "Hurston"}]}
    made._on_frame(overlay_fakes.fresh(away))
    made._on_tick()
    check("... until I am on another, whose map is not the one before", made._state.map.body == "Stanton1" and (made._state.map.picture is None or until(lambda: made._state.map.picture is not None, made)))


# 5. When there is no atlas -------------------------------------------------------------------------------------------------

def without_checks():
    made, config, _mouse = overlay(places=lambda: None, overlay_map=True)
    check("without an atlas the map says why", made._state.map is not None and made._state.map.body == "" and "game" in made._state.map.note.lower(), made._state.map)
    said = {}
    for state in ({"state": "making", "build": "5.0", "reason": ""}, {"state": "failed", "build": "5.0", "reason": "the tables are of another version"}, {"state": "none", "build": "", "reason": ""}):
        made._on_atlas(state)
        made._on_tick()
        said[state["state"]] = made._state.map.note
    check("... that it is being read", "reading" in said["making"].lower(), said)
    check("... that it could not be, and why", "the tables are of another version" in said["failed"], said)
    check("... or that no game is known", "SETTINGS" in said["none"] and len(set(said.values())) == 3, said)

    # an atlas with places of an older build
    data = {"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "5.1.0", "language": "english"},
            "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "5.0.205", None]], "places": [["", "Padre's Storage", "Site", "", "Nyx1", -600.0, 0.0, -800.0, ""]]}
    old = Finder(Atlas(data))
    made, config, _mouse = overlay(places=lambda: old, overlay_map=True)
    check("places of an older game say of which", made._state.map.title == "Nyx I - places of 5.0.205", made._state.map.title)
    made, config, _mouse = overlay(overlay_map=True)
    check("... and the others nothing", made._state.map.title == "Nyx I", made._state.map.title)
    made, config, _mouse = overlay(maps=lambda *_a: None, overlay_map=True)
    for _ in range(5):
        made._on_tick()
        time.sleep(0.02)
    check("a planet without a picture has its map all the same", made._state.map.picture is None and made._state.map.body == "Nyx1" and len(made._state.map.rows) == 2)


# 6. The hand on the map -----------------------------------------------------------------------------------------------------

def held(**more):
    """An overlay with its map open, held with the mouse over the map."""
    made, config, mouse = overlay(overlay_map=True, **more)
    settled(made)
    mouse.at, mouse.held = on_the_map(made, 0.5, 0.5), True
    made._on_tick()
    made._on_tick()
    return made, config, mouse


def on_the_map(made, across, down):
    from helpers.overlay.map_panel import DOWN, LEFT, MAP_SIZE
    from helpers.overlay.panel import map_top
    wide, tall = MAP_SIZE[CW if made._compact else W]
    left, top = made._window.rect()[:2]
    s = made._scale
    return round(left + (LEFT + across * wide) * s), round(top + (map_top(made._state, made._compact) + DOWN + down * tall) * s)


def hand_checks():
    from helpers.overlay.map_view import place_in
    for more in ({}, dict(overlay_compact=True), dict(overlay_zoom=1.5)):
        name = ", ".join(more) or "full"
        made, _config, mouse = held(**more)
        rects = made._buttons()
        mine = {key: rect for key, rect in rects.items() if key.startswith("map_")}
        check(f"held, the map has its buttons, inside it and over none of the others ({name})", set(mine) == {"map_prev", "map_auto", "map_next", "map_plus"} | ({"map_minus"} if made._state.map.frame.zoom > 1 else set()) and
              not [1 for n, a in enumerate(rects.values()) for b in list(rects.values())[n + 1:] if a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]], rects)
        frame, planet, where = made._state.map.frame, made._state.map.body, made._window.rect()[:2]
        click(made, mouse, "map_plus")
        check(f"+ is nearer, and the overlay stays where it is ({name})", until(lambda: made._state.map.frame.zoom > frame.zoom, made) and made._window.rect()[:2] == where, (frame, made._state.map.frame))
        click(made, mouse, "map_next")
        check(f"another planet ({name})", made._state.map.body != planet and made._window.rect()[:2] == where, made._state.map.body)
        click(made, mouse, "map_auto")
        check(f"... and the one of its own choice, by its name ({name})", made._state.map.body == planet and until(lambda: made._state.map.frame == frame, made), (made._state.map.body, made._state.map.frame))

        # a drag of the map
        until(lambda: made._maps._busy is False, made)
        start, end = on_the_map(made, 0.5, 0.5), on_the_map(made, 0.6, 0.5)
        mouse.at, mouse.pressed = start, True
        made._on_tick()
        mouse.at = end
        made._on_tick()
        moved = made._hand._framed[1]
        check(f"a drag on the map moves the map and not the overlay ({name})", made._window.rect()[:2] == where and not made._dragging and abs((frame.longitude - moved.longitude) % 360 - 36 / frame.zoom) < 1.0, (frame, moved))
        mouse.pressed = False
        made._on_tick()
        until(lambda: made._state.map.frame == moved, made)
        check(f"... which stays there ({name})", made._state.map.frame == moved and made._hand.picked is None)
        mouse.held = False
        made._on_tick()
        check(f"let go, its buttons are gone and what was chosen stays ({name})", not [key for key in made._buttons() if key.startswith("map_")] and made._state.map.frame == moved and made._state.map.buttons == ())

    # a click on a place
    made, _config, mouse = held()
    at = place_in(made._state.map.frame, (-600.0, 0.0, -800.0))
    mouse.at, mouse.pressed = on_the_map(made, at[0] + 0.01, at[1]), True
    made._on_tick()
    mouse.pressed = False
    made._on_tick()
    made._on_tick()
    check("a click picks the place that is there, which heads the list", made._state.map.ring == (-600.0, 0.0, -800.0) and made._state.map.rows[0].mark.name == "Padre's Storage", made._state.map.rows[:1])
    check("... and moves nothing", made._window.x == 100 and not made._dragging)
    mouse.at, mouse.pressed = on_the_map(made, 0.02, 0.98), True
    made._on_tick()
    mouse.pressed = False
    made._on_tick()
    made._on_tick()
    check("a click where there is nothing lets it go", made._state.map.ring is None, made._state.map.rows[:1])

    # the rest of the overlay is dragged as always
    x, y = made._window.rect()[:2]
    mouse.at, mouse.pressed = (x + 30, y + 30), True
    made._on_tick()
    mouse.at = (x + 90, y + 70)
    made._on_tick()
    check("anywhere else a drag moves the overlay", made._window.rect()[:2] == (x + 60, y + 40), made._window.rect())
    mouse.pressed = False
    made._on_tick()

    made, _config, mouse = held()
    frame = made._state.map.frame
    left, top = made._window.rect()[:2]
    made._on_mouse("nearer", mouse.at[0] - left, mouse.at[1] - top)
    made._on_tick()
    check("the wheel brings the map nearer", made._hand._framed[1].zoom > frame.zoom)
    made._on_mouse("farther", 5, 5)
    check("... and does nothing out of it", made._hand._framed[1].zoom > frame.zoom)


# 7. Between one redraw and the next -----------------------------------------------------------------------------------------

PADRE = (-600.0, 0.0, -800.0)


def orders():
    """The desk of the orders, for a member who has none to do now."""
    return types.SimpleNamespace(role="member", order="", did="", following=True, group="Parade", by="", place=None, count=0, followers=[], others=0, in_s=lambda: -99, past_s=lambda: 99)


def middle(made, name):
    """The middle of that button, on the screen."""
    from helpers.overlay.map_panel import button_rects
    from helpers.overlay.panel import map_top
    x, y, w, h = made._buttons()[name] if not name.startswith("map_") else button_rects(made._state.map, CW if made._compact else W)[name]
    left, top = made._window.rect()[:2]
    y += map_top(made._state, made._compact) if name.startswith("map_") else 0
    return round(left + (x + w / 2) * made._scale), round(top + (y + h / 2) * made._scale)


def press_at(made, mouse, at, between=False):
    """The mouse is pressed there and let go; with `between`, a frame of the game comes just before each of the two."""
    mouse.at = at
    for pressed in (True, False):
        if between:
            made._on_frame(overlay_fakes.fresh(FRAME))
        mouse.pressed = pressed
        made._on_tick()
    made._on_tick()


def between_checks():
    from helpers.overlay.map_view import place_in
    for name, more in (("in a group with orders", dict(orders=orders)), ("the same, compact", dict(orders=orders, overlay_compact=True)), ("in PVP with nobody else", dict(overlay_mode="pvp", pilots=0))):
        made, _config, mouse = held(**more)
        press_at(made, mouse, on_the_map(made, *place_in(made._state.map.frame, PADRE)), between=True)
        check(f"a click takes the place that was drawn there, though the game says something new in between ({name})", made._hand.picked is not None and made._hand.picked.name == "Padre's Storage", made._hand.picked)
        zoom = made._state.map.frame.zoom
        press_at(made, mouse, middle(made, "map_plus"), between=True)
        check(f"... and a button that was drawn there ({name})", made._hand._framed is not None and made._hand._framed[1].zoom > zoom, made._hand._framed)

    box = [FINDER]
    made, _config, mouse = held(places=lambda: box[0])
    there = middle(made, "map_next")
    box[0] = None
    press_at(made, mouse, there, between=True)
    check("an atlas that goes away in between breaks nothing", made._state.map.body == "" and made._state.map.note != "")


def stop_checks():
    from helpers.services.capture import REPLAY_KEY
    made, _config, mouse = held()
    made._on_playback({"state": "playing", "speed": 1.0})
    made._on_frame({**overlay_fakes.fresh(FRAME), REPLAY_KEY: True})
    made._on_tick()
    settled(made)
    mouse.at, mouse.pressed = on_the_map(made, 0.5, 0.5), True
    made._on_tick()
    made._on_playback({"state": "stopped"})
    mouse.pressed = False
    made._on_tick()
    check("a capture that stops while the map is held breaks nothing", made._state is None and made._map_held is None)
    made._hand.let_go()
    press_at(made, mouse, mouse.at)
    check("... nor does a click where it was", made._hand.picked is None and made._state is None)


def slow_checks():
    from helpers.overlay.map_hand import STEPS
    made, _config, mouse = held()
    zoom = made._state.map.frame.zoom
    quick, made._maps.of = made._maps.of, lambda *_args: None  # its pictures take their time
    for _ in range(3):
        press_at(made, mouse, middle(made, "map_plus"))
    check("three quick presses of + are three steps, though the picture is still the one of before", made._hand._framed[1].zoom == STEPS[STEPS.index(zoom) + 3], (zoom, made._hand._framed))
    mouse.at, mouse.pressed = on_the_map(made, 0.5, 0.5), True
    made._on_tick()
    mouse.at = on_the_map(made, 0.6, 0.5)
    made._on_tick()
    check("... and a drag just after goes on from there", made._hand._framed[1].zoom == STEPS[STEPS.index(zoom) + 3], made._hand._framed)
    mouse.pressed = False
    made._on_tick()
    made._maps.of = quick

    made, _config, mouse = held()
    mouse.at, mouse.pressed = on_the_map(made, 0.3, 0.5), True
    made._on_tick()
    drawn = [made._state.map.frame]
    for _ in range(40):
        mouse.at = mouse.at[0] + 4, mouse.at[1]
        made._on_tick()
        if made._state.map.frame != drawn[-1]:
            drawn.append(made._state.map.frame)
        time.sleep(0.01)
    check("a map that is dragged goes with the mouse, and does not wait until it stops", len(drawn) > 10 and all(before.longitude > after.longitude for before, after in zip(drawn, drawn[1:])) and
          made._state.map.picture is not None, (len(drawn), drawn[:3]))
    mouse.pressed = False
    made._on_tick()


def dim_checks():
    from helpers.overlay.map_view import place_in
    from helpers.services.meeting import Meeting
    made, _config, mouse = held(meeting=Meeting())
    press_at(made, mouse, on_the_map(made, *place_in(made._state.map.frame, PADRE)))
    press_at(made, mouse, middle(made, "map_meet"))
    check("a button that does nothing now does nothing, and nor does the map under it", made._hand.picked is not None and [button.works for button in made._state.map.buttons if button.name == "map_meet"] == [False], made._hand.picked)


def closing_checks():
    from helpers.overlay.grab import hit
    from helpers.overlay.place import parse
    def at_the_bottom(opened=True):
        made, config, mouse = overlay(overlay_map=opened)
        made._hold, made._drawn = parse("2536,1416,br"), None
        made._on_tick()
        mouse.at, mouse.held = (made._window.x + 100, made._window.y + 40), True
        made._on_tick()
        made._on_tick()
        return made, config, mouse
    made, config, mouse = at_the_bottom()
    press_at(made, mouse, middle(made, "map"))
    x, y, w, h = made._buttons()["map"]
    left, top = made._window.rect()[:2]
    check("closed with its button, the button stays under the mouse", made._state.map is None and hit((left + x, top + y, w, h), *mouse.at), ((left + x, top + y, w, h), mouse.at))
    press_at(made, mouse, mouse.at)
    check("... and a second click opens it again, and does not go to the game", made._state.map is not None and config.get("overlay.map") is True)
    mouse.held = False
    made._on_tick()
    check("let go, the overlay is at its corner", abs(made._window.y + settled_height(made._state) - 1416) <= 1, made._window.rect())

    made, config, mouse = at_the_bottom(opened=False)
    press_at(made, mouse, middle(made, "map"))
    check("opened with its button it goes at once where all of it is on the screen: the button does not hold it", made._state.map is not None and abs(made._window.y + settled_height(made._state) - 1416) <= 1, made._window.rect())

    # where the zoom had given way, it is all of it larger when the map closes
    made, config, mouse = overlay(overlay_zoom=4, overlay_map=True, monitors=((0, 0, 3840, 1440),))
    mouse.at, mouse.held = (made._window.x + 100, made._window.y + 40), True
    made._on_tick()
    made._on_tick()
    press_at(made, mouse, middle(made, "map"))
    (x, y, w, h), (left, top) = made._buttons()["map"], made._window.rect()[:2]
    check("also when the overlay is larger once the map is closed", made._zoom == 4 and hit((left + x * 4, top + y * 4, w * 4, h * 4), *mouse.at), (made._zoom, (left + x * 4, top + y * 4, w * 4, h * 4), mouse.at))

    made, config, mouse = at_the_bottom()
    top = made._window.y
    mouse.down.add(PAGE_DOWN)
    made._on_tick()
    mouse.down.clear()
    made._on_tick()
    check("closed with the key while it is held, it stays where it is", made._state.map is None and made._window.y == top, (made._window.y, top))
    mouse.held = False
    made._on_tick()
    check("... until it is let go", abs(made._window.y + settled_height(made._state) - 1416) <= 1, made._window.rect())


def gone_checks():
    made, _config, _mouse = overlay(overlay_map=True)
    settled(made)
    made._last_frame_at -= 60
    made._on_tick()
    check("with the game gone nothing of the pictures is kept", made._maps._flat is None and not made._maps._made)
    made._on_frame(overlay_fakes.fresh(FRAME))
    made._on_tick()
    check("... and they are back when it is", until(lambda: made._state.map is not None and made._state.map.picture is not None, made))


# 8. Exactly where I am ----------------------------------------------------------------------------------------------------------

def spot_checks():
    import math
    from helpers.atlas.calibration import Calibration, Measure
    centre = (1.0e9, 2.0e9, 0.0)
    atlas = Finder(Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
                          "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", list(centre)]], "places": [["", "Padre's Storage", "Site", "", "Nyx1", -600.0, 0.0, -800.0, ""]]}))
    now = time.time()
    turns = Calibration()
    turns.learn(Measure("Nyx1", "a", 0.0, now, 0.1, True, "9"))
    made, _config, mouse = overlay_fakes.overlay(places=lambda: atlas, maps=flat, turns=turns, overlay_map=True)
    made._on_frame(overlay_fakes.fresh(FRAME))
    made._whereabouts.heard({"at": now, "point": (centre[0] + 0.0, centre[1] - 1.0e6, 0.0)})
    made._on_frame(overlay_fakes.fresh(FRAME))
    made._on_tick()
    me = next(row.mark for row in made._state.map.rows if row.mark.kind == "me")
    check("after a showlocation my mark is where it says", me.spot.km is not None and math.dist(me.spot.km, (0.0, -1000.0, 0.0)) < 0.001 and me.note == "you, just now", me)
    check("... and my contract is so far from there", [round(row.km) for row in made._state.map.rows if row.mark.kind == "contract"] == [1571], made._state.map.rows)
    from helpers.realtime.payload import Meet
    made.set_participants([dict(overlay_fakes.pilot(1), spot=None, goal=None, meet=Meet(Spot("Nyx1", "Padre's Storage", PADRE), now))])
    made._on_frame(overlay_fakes.fresh(FRAME))
    check("... and so far says the line of a meeting there", [line.text for line in made._state.meet_lines] == ["meet at Padre's Storage, Nyx I, 1,571 km from you"], made._state.meet_lines)
    playing = {**overlay_fakes.fresh(FRAME), "replay": True}
    from helpers.services.capture import REPLAY_KEY
    playing[REPLAY_KEY] = True
    made._on_frame(playing)
    check("in a capture that plays it is not me", getattr(made._state, "exact", None) is None)

    # 2026-12-30: what a capture says of the log and of a showlocation is in its replay, and nowhere else
    from helpers.core.channels import POINT_CHANNEL
    import wx
    later, wx.CallAfter = wx.CallAfter, lambda what, *args: what(*args)
    learn, taught = turns.learn, []
    turns.learn = lambda *turn: taught.append(turn)

    def replayed():
        made._on_frame({**overlay_fakes.fresh(FRAME), REPLAY_KEY: True})
        made._on_tick()
        return made._state

    def point(content):
        made._on_point_message(types.SimpleNamespace(channel=POINT_CHANNEL, content=content))

    made._log = lambda: {"helmet": {"on": False, "where": "belt"}, "active": [], "ended": None, "mission": None}
    point({"at": now - 60, "point": (centre[0] + 1.0e6, centre[1], 0.0), REPLAY_KEY: True})
    played = replayed()
    check("a reading of a capture puts me there while it plays", played.exact is not None and played.exact.at == now - 60, played.exact)
    check("the helmet of a capture is shown with it", played.helmet == {"on": False, "where": "belt"}, played.helmet)
    from helpers.overlay.map_hand import MapHand
    from helpers.overlay.map_view import Mark
    hand = MapHand()
    hand._picked = Mark("place", "Padre's Storage", "", Spot("Nyx1", "Padre's Storage", PADRE))
    names = [button.name for button in hand.buttons(played, played.map, None)]
    played.replay = False
    alone = [button.name for button in hand.buttons(played, played.map, None)]
    played.replay = True
    check("I AM HERE is not offered in a capture: it is of another moment", "map_here" in alone and "map_here" not in names, (alone, names))
    mine = types.SimpleNamespace(meet=None, allowed=True)
    offers = []
    for kind, playing_now in (("me", True), ("place", True), ("me", False)):
        hand._picked = Mark(kind, "x", "", played.here)
        played.replay = playing_now
        offers.append("map_meet" in [button.name for button in hand.buttons(played, played.map, mine)])
    played.replay = True
    check("the group is not told to meet where a capture has me", offers == [False, True, True], offers)
    point({"point": None, REPLAY_KEY: True})
    check("a jump along the capture takes the reading away", replayed().exact is None, made._state.exact)
    point({"at": now - 60, "point": (centre[0] + 1.0e6, centre[1], 0.0), REPLAY_KEY: True})
    from helpers.services.capture import CapturePlayer

    class Straight:
        """A bus that hands each thing to the overlay there and then."""

        def publish(self, channel, content):
            message = types.SimpleNamespace(channel=channel, content=content)
            if channel == POINT_CHANNEL:
                made._on_point_message(message)
            elif channel == "telemetry.frame":
                made._on_frame(content)

    tape = [(t, overlay_fakes.fresh(FRAME)) for t in (now - 100, now - 50, now - 10)]
    player = CapturePlayer(Straight(), tape, "tape.jsonl", [(now - 60, "point", (centre[0] + 1.0e6, centre[1], 0.0))])
    player._publish(seed=True)
    player._advance()
    player._advance()
    after = made._state.exact
    player._index = 0
    player._publish(seed=True)
    check("a jump back while it is paused, with one frame alone, takes a later reading off", after is not None and made._state.exact is None, (after, made._state.exact))
    point({"at": now - 60, "point": (centre[0] + 1.0e6, centre[1], 0.0), REPLAY_KEY: True})
    made.add_event("kill", "Played", replay=True)
    made.add_event("kill", "Live")
    check("an event of a capture is in its replay, and a live one is not", [event[2] for event in replayed().events] == ["Played"], made._state.events)
    made._on_playback({"state": "stopped"})
    made._on_frame(overlay_fakes.fresh(FRAME))
    made._on_tick()
    check("after Stop my own reading is back", made._state.exact is not None and made._state.exact.at == now, made._state.exact)
    check("... and the live event, without the played one", [event[2] for event in made._state.events] == ["Live"], made._state.events)
    check("a capture teaches no planet's turn", taught == [], taught)
    turns.learn, wx.CallAfter = learn, later

    # a planet whose turn nobody knows
    unknown = Calibration()
    unknown._learnt, known = {}, None
    data = Finder(Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
                         "bodies": [["Pyro9", "Pyro IX", "elsewhere", 1000.0, 2.48, None, "", list(centre)]], "places": [["", "Padre's Storage", "Site", "", "Pyro9", -600.0, 0.0, -800.0, ""]]}))
    there = copy.deepcopy(FRAME)
    there["actor"]["state"]["location"] = {"hierarchy": [{"id": "Pyro9", "display_name": "Pyro IX"}]}
    made, _config, mouse = overlay_fakes.overlay(places=lambda: data, maps=flat, turns=unknown, overlay_map=True)
    made._whereabouts.heard({"at": now, "point": (centre[0] - 6.0e5, centre[1], -8.0e5)})
    made._on_frame(overlay_fakes.fresh(there))
    made._on_tick()
    settled(made)
    check("where the turn is not known the map says so, and what to do", "Pyro IX" in made._state.map.hint and "I AM HERE" in made._state.map.hint, made._state.map.hint)
    from helpers.overlay.map_view import place_in
    at = place_in(made._state.map.frame, (-600.0, 0.0, -800.0))
    mouse.at, mouse.held = on_the_map(made, *at), True
    made._on_tick()
    made._on_tick()
    mouse.pressed = True
    made._on_tick()
    mouse.pressed = False
    made._on_tick()
    made._on_tick()
    check("with the place picked there is a button for it", "map_here" in made._buttons(), sorted(made._buttons()))
    press_at(made, mouse, on_the_map(made, *place_in(made._state.map.frame, (-600.0, 0.0, -800.0))))
    made._whereabouts.heard({"at": now, "point": (centre[0] - 6.0e5, centre[1], 8.0e5)})
    made._on_frame(overlay_fakes.fresh(there))
    made._on_tick()
    press_at(made, mouse, middle(made, "map_here"))
    check("... that on a wrong place teaches nothing, and the map says why", unknown.of("Pyro9") is None and made._state.map.hint.startswith("Not there"), made._state.map.hint)
    later, wx.CallAfter = wx.CallAfter, lambda what, *args: what(*args)
    made._on_point_message(types.SimpleNamespace(channel=POINT_CHANNEL, content={"at": now, "point": (centre[0] - 6.0e5, centre[1], -8.0e5)}))
    wx.CallAfter = later
    made._on_frame(overlay_fakes.fresh(there))
    made._on_tick()
    check("... until another /showlocation", "I AM HERE" in made._state.map.hint, made._state.map.hint)
    press_at(made, mouse, middle(made, "map_here"))
    made._on_frame(overlay_fakes.fresh(there))
    made._on_tick()
    me = next(row.mark for row in made._state.map.rows if row.mark.kind == "me")
    check("... and one press teaches it for good", unknown.of("Pyro9") is not None and me.name == "Padre's Storage" and made._state.map.hint == "Now it is known how Pyro IX turns, from Padre's Storage", (me, made._state.map.hint))


def saved_checks():
    from helpers.atlas.spots import Spot
    from helpers.overlay.map_view import place_in
    from helpers.services.saved_spots import Saved
    cave, done = Spot("Nyx1", "Good cave", (0.0, 1000.0, 0.0)), []

    class Spots:
        chosen = None

        def __init__(self):
            self.kept = [(Saved(4, "Good cave", "Nyx1", "Nyx I", 0.0, (0.0, 0.0, 0.0)), cave)]

        def line(self, _body, _jump):
            return None

        def marks(self, _atlas):
            return tuple(self.kept)

        def in_space(self, _system):
            return ()

        def go(self, ident):
            done.append(("go", ident))
            self.chosen = self.kept[0][0]

        def halt(self):
            done.append("halt")
            self.chosen = None

        def ask(self, patient=False):
            done.append(("ask", patient))

        def save(self, patient=False):
            done.append(("save", patient))

        def forget(self, ident):
            done.append(("forget", ident))
            self.kept = []

        def find(self, ident):
            return next((saved for saved, _where in self.kept if saved.ident == ident), None)

    class Shared:
        said = ""

        def toggle(self, ident):
            done.append(("toggle", ident))
            self.said = "Shared with everybody"

        def forgotten(self, saved):
            done.append(("forgotten", saved.name))

    bare, _config, held = overlay()
    held.at, held.held = middle(bare, "layout"), True
    bare._on_tick()
    bare._on_tick()
    check("an overlay with no spots has no LOCATE", bare._grabbing and "locate" not in bare._buttons(), bare._buttons())
    spots = Spots()
    shared = Shared()
    made, _config, mouse = overlay(spots=spots, shared=shared, overlay_map=True)
    settled(made)
    check("a saved spot is on the map", [row.mark.name for row in made._state.map.rows if row.mark.kind == "saved"] == ["Good cave"], made._state.map.rows)
    mouse.at, mouse.held = middle(made, "map_auto") if made._state.map.buttons else on_the_map(made, 0.5, 0.5), True
    made._on_tick()
    made._on_tick()
    while place_in(made._state.map.frame, cave.km) is None:
        press_at(made, mouse, middle(made, "map_minus"))
        settled(made)
    press_at(made, mouse, on_the_map(made, *place_in(made._state.map.frame, cave.km)))
    settled(made)
    check("LOCATE is one of the overlay's buttons, beside MAP", "locate" in made._buttons() and made._buttons()["locate"][0] + made._buttons()["locate"][2] < made._buttons()["map"][0], made._buttons())
    press_at(made, mouse, middle(made, "locate"))
    check("... and asks where I am, with time to let go of the keys", done == [("ask", True)], done)
    done.clear()
    check("... and SAVE beside it", made._buttons()["save"][0] + made._buttons()["save"][2] < made._buttons()["locate"][0], made._buttons())
    press_at(made, mouse, middle(made, "save"))
    check("... that saves where I am", done == [("save", True)], done)
    done.clear()
    press_at(made, mouse, middle(made, "map_back"))
    check("GO BACK goes back to it", done == [("go", 4)], done)
    press_at(made, mouse, middle(made, "map_back"))
    check("... and STOP stops", done == [("go", 4), "halt"], done)
    press_at(made, mouse, middle(made, "map_share"))
    settled(made)
    check("SHARE shares it, and the map says what came of it", done[-1] == ("toggle", 4) and made._state.map.hint == "Shared with everybody", (done, made._state.map.hint))
    shared.said = ""
    made._on_tick()
    settled(made)
    check("... for a moment", made._state.map.hint != "Shared with everybody", made._state.map.hint)
    press_at(made, mouse, middle(made, "map_forget"))
    check("FORGET forgets it, for the others too, and nothing is picked any more", done[-2:] == [("forget", 4), ("forgotten", "Good cave")] and made._hand.picked is None and not any(row.mark.kind == "saved" for row in made._state.map.rows), (done, made._hand.picked))


def system_checks():
    """In space the map is the system's (2026-12-30, user)."""
    from helpers.overlay.system_view import SystemShown, place_in
    centre = (6.0e9, 0.0, 0.0)
    atlas = Finder(Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None, "", list(centre)]],
                          "places": [["", "Padre's Storage", "Site", "", "Nyx1", -600.0, 0.0, -800.0, ""]], "space": [["", "The Hub", "station", "nyx", 9.0e9, 4.0e9, 0.0, ""]], "ships": {}, "drawings": {}}))

    def there(*levels):
        frame = copy.deepcopy(FRAME)
        frame["actor"]["state"]["location"] = {"hierarchy": [{"id": "NyxSolarSystem", "display_name": "Nyx System"}, *levels]}
        return frame
    for compact in (False, True):
        made, _config, mouse = overlay(places=lambda: atlas, frame=there(), overlay_map=True, overlay_compact=compact)
        shown = made._state.map
        check(f"in space the map is the system's ({'compact' if compact else 'full'})", isinstance(shown, SystemShown) and shown.title == "NYX SYSTEM", shown)
        made._whereabouts.heard({"at": time.time(), "point": (9.0e9, 4.0e9 - 5.0e6, 0.0)})
        made._on_frame(overlay_fakes.fresh(there()))
        made._on_tick()
        me = [row.mark.name for row in made._state.map.rows if row.mark.kind == "me"]
        check("... with me on it after a showlocation, and nobody taken for being on a planet", me == ["5,000 km from The Hub"] and made._state.exact is None, me)
    for what, frame in (("at a station that the game names", there({"id": "The_Hub", "display_name": "Elsewhere"})), ("in another system", None)):
        made, _config, mouse = overlay(places=lambda: atlas, frame=there(), overlay_map=True)
        made._whereabouts.heard({"at": time.time(), "point": (9.0e9, 4.0e9 - 5.0e6, 0.0)})
        made._on_frame(overlay_fakes.fresh(there()))
        held = made._state.point is not None
        if frame is None:
            frame = there()
            frame["actor"]["state"]["location"]["hierarchy"][0] = {"id": "PyroSolarSystem", "display_name": "Pyro System"}
        made._on_frame(overlay_fakes.fresh(frame))
        check(f"a reading in space holds no more {what}", held and made._state.point is None, made._state.point)
    made, _config, mouse = overlay(places=lambda: atlas, frame=there(), overlay_map=True)
    mouse.at, mouse.held = on_the_map(made, 0.5, 0.5), True
    made._on_tick()
    made._on_tick()
    whole = made._state.map.frame
    press_at(made, mouse, middle(made, "map_plus"))
    check("nearer", made._state.map.frame.span < whole.span, (whole, made._state.map.frame))
    press_at(made, mouse, middle(made, "map_auto"))
    check("a click on its name: all of it again", made._state.map.frame == whole, made._state.map.frame)
    press_at(made, mouse, on_the_map(made, *place_in(made._state.map.frame, centre)))
    check("a click takes the planet", made._space.body == "Nyx1", made._space.picked)
    press_at(made, mouse, middle(made, "map_space"))
    check("PLANET goes to its map", made._state.map.body == "Nyx1" and not isinstance(made._state.map, SystemShown), made._state.map.body)
    press_at(made, mouse, middle(made, "map_space"))
    check("... and SYSTEM comes back", isinstance(made._state.map, SystemShown))
    made._on_frame(overlay_fakes.fresh(there({"id": "Nyx1", "display_name": "Nyx I"})))
    made._on_tick()
    check("on arriving on a planet the map is its own", made._state.map.body == "Nyx1", made._state.map.body)


for title, body in (("the system", system_checks), ("the saved spots", saved_checks), ("the key", key_checks), ("the button", button_checks), ("the room", room_checks), ("the picture", picture_checks), ("without an atlas", without_checks),
                    ("the hand", hand_checks), ("in between", between_checks), ("a capture that stops", stop_checks), ("slow pictures", slow_checks), ("a dim button", dim_checks),
                    ("closing it", closing_checks), ("the game gone", gone_checks), ("my spot", spot_checks)):
    section(title, body)
finish()
