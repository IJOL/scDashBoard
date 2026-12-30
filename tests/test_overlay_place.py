r"""Tests for where the overlay goes: held by the corner of the screen it is nearest to.

Run from the project root:  .venv\Scripts\python.exe tests\test_overlay_place.py

At a large zoom a panel that keeps its top left corner, with room under it for eight
pilots, floats in the middle of the screen (2026-12-25). Held by its corner it grows
away from it, and going to 3 and back leaves it where it was. No window is shown.
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402

_OWN = tempfile.TemporaryDirectory(prefix="scdash-settings-")
config_utils.CONFIG_PATH = Path(_OWN.name) / "config.json"  # never the player's own settings

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(ascii(f"FAILURES: {len(failures)}: " + ", ".join(failures)).strip("'\""))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

import helpers.overlay.overlay as module  # noqa: E402
from overlay_fakes import BIG, FRAME, SMALL, Config, Mouse, Window, fresh, overlay, pilot  # noqa: E402

from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.overlay import layered_window as lw  # noqa: E402
from helpers.overlay.panel import CW, HMAX, W, compact_height, height  # noqa: E402

try:
    from helpers.overlay.panel import settled_height  # noqa: E402
    from helpers.overlay.place import Hold, nearest, parse, top_left  # noqa: E402
except ImportError as exc:
    check("the overlay knows of corners", False, f"{type(exc).__name__}: {exc}")
    finish()

app = wx.App(False)  # the overlay asks wx for the primary display
wx.Log.SetActiveTarget(wx.LogStderr())


# 1. the pure rules ----------------------------------------------------------------------------

def words():
    for text, hold in (("10,20", Hold(10, 20, "")), ("10,20,br", Hold(10, 20, "br")), ("-1900,300,tr", Hold(-1900, 300, "tr")), ("0,0,tl", Hold(0, 0, "tl")),
                       ("7,8,bl", Hold(7, 8, "bl"))):
        check(f"{text!r} goes and comes back", parse(text) == hold and hold.text() == text, (parse(text), hold.text()))
    check("spaces and capitals do not matter", parse(" 10 , 20 , BR ") == Hold(10, 20, "br"), parse(" 10 , 20 , BR "))
    odd = ("auto", "", "x", "1", "1,2,zz", "1,2,br,4", "1.5,2", None, 5)
    check("anything else is no place: auto", [parse(value) for value in odd] == [None] * len(odd), [parse(value) for value in odd])


def corners():
    w, h = 400, 200
    got = {name: nearest((x, y, w, h), monitor) for name, x, y, monitor in (
        ("top left", 100, 50, BIG), ("top right", 2000, 50, BIG), ("bottom left", 100, 1200, BIG), ("bottom right", 2000, 1200, BIG),
        ("second, top left", 2600, 250, SMALL), ("second, bottom right", 4000, 1000, SMALL))}
    check("the corner of the panel that is nearest to its screen's", got == {
        "top left": Hold(100, 50, "tl"), "top right": Hold(2400, 50, "tr"), "bottom left": Hold(100, 1400, "bl"), "bottom right": Hold(2400, 1400, "br"),
        "second, top left": Hold(2600, 250, "tl"), "second, bottom right": Hold(4400, 1200, "br")}, got)
    wide = (1960, 640, 2520, 543)  # wider than the second screen, and most of it on that one
    check("a corner is never on another screen than the overlay's middle", nearest(wide, SMALL) == Hold(2560, 1183, "bl"), nearest(wide, SMALL))
    for corner, at in (("tl", (100, 60)), ("tr", (2400, 60)), ("bl", (100, 1400)), ("br", (2400, 1400)), ("", (100, 60))):
        held = []
        for width, tall in ((400, 200), (840, 520)):
            x, y = top_left(Hold(*at, corner), (width, tall), tall, BIG)
            held.append((x + (width if corner.endswith("r") else 0), y + (tall if corner.startswith("b") else 0)))
        check(f"whatever its size, it keeps its corner ({corner or 'as saved before'})", held == [at, at], held)
    check("less drawn than what it holds moves nothing: an event's line comes and goes under it",
          top_left(Hold(2400, 1400, "br"), (400, 200), 185, BIG) == top_left(Hold(2400, 1400, "br"), (400, 200), 200, BIG) == (2000, 1200))
    check("more drawn grows down while it fits, and then up", [top_left(Hold(2400, 1380, "br"), (400, 200), drawn, BIG)[1] for drawn in (200, 250, 300)] == [1180, 1180, 1140],
          [top_left(Hold(2400, 1380, "br"), (400, 200), drawn, BIG)[1] for drawn in (200, 250, 300)])
    outside = [top_left(hold, (400, 200), 200, BIG) for hold in (Hold(-50, -50, "tl"), Hold(9000, 9000, "br"), Hold(100, 1400, "tl"), Hold(300, 100, "tr"))]
    check("what would leave the screen is pushed in", outside == [(0, 0), (2160, 1240), (100, 1240), (0, 100)], outside)
    check("larger than the screen, its top left shows", top_left(Hold(2500, 1400, "br"), (3000, 1600), 1600, BIG) == (0, 0))
    inside = [Hold(100, 60, corner).inside((840, 307)) for corner in ("tl", "tr", "bl", "br", "")]
    check("its screen is the one that has the pixel beside its corner, or, for a place saved before, the middle of the room it took up",
          inside == [(100, 60), (99, 60), (100, 59), (99, 59), (520, 214)], inside)


def settled():
    made, _config, _mouse = overlay(pilots=2)
    bare = height(made._state), compact_height(made._state)
    check("what the corner holds counts the event's line, there or not", (settled_height(made._state), settled_height(made._state, True)) == (bare[0] + 15, bare[1] + 15),
          (bare, settled_height(made._state)))
    made.add_event("kill", "Buccaneer")
    made._on_frame(fresh())
    check("... and with it, it is the whole panel", settled_height(made._state) == height(made._state) == bare[0] + 15, (settled_height(made._state), height(made._state)))


# 2. the overlay ----------------------------------------------------------------------------------

def edges(made):
    """(left, top, right, bottom of what the corner holds) of the window on the screen."""
    x, y, width, _tall = made._window.rect()
    return x, y, x + width, y + round(settled_height(made._state, made._compact) * made._scale)


def later(made, pilots=None):
    if pilots is not None:
        made.set_participants([pilot(number) for number in range(pilots)])
    made._on_frame(fresh())
    made._on_tick()


class Screen:
    """The primary display as wx tells it: 2560 x 1440 with a taskbar. Only with names
    that wx has: one that it did not have hid that Windows' scale was never read."""

    scale = 1.0

    def __init__(self, _index=0):
        pass

    GetCount = staticmethod(lambda: 1)

    def IsPrimary(self):  # noqa: N802 - wx's names
        return True

    def GetClientArea(self):  # noqa: N802
        return wx.Rect(0, 0, 2560, 1392)

    def GetScaleFactor(self):  # noqa: N802
        return self.scale


class NoTimer:
    def __init__(self, _callback):
        pass

    def Start(self, _ms):  # noqa: N802
        pass

    def Stop(self):  # noqa: N802
        pass


class Memory(Window):
    def destroy(self):
        pass


def born(monitors=(BIG, SMALL), windows=1.0, **values):
    """An overlay that show() has placed; `windows` is Windows' own scale."""
    real = module.LayeredWindow, module._Tick, wx.Display
    module.LayeredWindow, module._Tick, wx.Display = Memory, NoTimer, type("Display", (Screen,), {"scale": windows})
    try:
        config = Config({key.replace("_", ".", 1): value for key, value in values.items()})
        made = module.Overlay(MessageBus(), config, inputs=Mouse(monitors))
        made.show()
        return made, config
    finally:
        module.LayeredWindow, module._Tick, wx.Display = real


def auto():
    for zoom, compact in ((1, False), (3, False), (2, True)):
        made, config = born(overlay_zoom=zoom, overlay_compact=compact)
        seen = []
        for pilots in (0, 2, 8):
            later(made, pilots)
            seen.append(edges(made)[2:])
        check(f"auto: 24 px from the bottom right of the work area, with nobody, two and eight pilots ({zoom}\u00d7{', compact' if compact else ''})",
              seen == [(2535, 1367)] * 3, seen)
        check("... and nothing is saved", config.saved == [], config.saved)


def windows_scale():
    names = [name for name in vars(Screen) if name[0].isupper()]
    check("the made-up display has no name that wx lacks", len(names) == 4 and all(hasattr(wx.Display, name) for name in names), names)
    for windows, zoom, scale in ((1.5, 1, 1.5), (1.25, 2, 2.5), (1.5, 4, 3)):
        made, config = born(windows=windows, overlay_zoom=zoom)
        later(made, 2)
        left, _top, right, bottom = edges(made)
        check(f"Windows at {windows:.0%} and {zoom}\u00d7: both count, as far as they fit, from the same corner",
              (made._scale, right - left, right, bottom) == (scale, W * scale, 2535, 1367) and config.saved == [], (made._scale, edges(made), config.saved))


def there_and_back():
    for compact in (False, True):
        made, config = born(overlay_compact=compact)
        later(made, 3)
        before = edges(made)
        for zoom in (3, 1.25, 1):
            config["overlay.zoom"] = zoom
            later(made)
        check(f"1\u00d7, 3\u00d7 and back leave it where it was ({'compact' if compact else 'full'})", edges(made) == before and config.saved == [], (before, edges(made), config.saved))
        made._toggle_compact()
        later(made)
        other = edges(made)
        made._toggle_compact()
        later(made)
        check("the other layout keeps the corner, and the first one its place", other[2:] == before[2:] and edges(made) == before, (before, other, edges(made)))
        check("... and only the layout is saved", {key for key, _value in config.saved} == {"overlay.compact"}, config.saved)


def saved_before():
    """A position as older versions saved it: `x,y`, the top left corner."""
    made, config = born(overlay_position="300,900")
    seen = []
    for pilots in (0, 2, 8):
        later(made, pilots)
        seen.append(edges(made)[:2])
    check("it stays where the player put it, with any number of pilots", seen == [(300, 900)] * 3 and config.saved == [], (seen, config.saved))
    later(made, 2)
    before = edges(made)
    config["overlay.zoom"] = 2
    later(made)
    after = edges(made)
    check("the first zoom holds it by its nearest corner, the bottom left here", (after[0], after[3]) == (before[0], before[3]) and after[2] - after[0] == W * 2, (before, after))
    check("... and that is what is saved, for the next start", config.saved == [("overlay.position", f"{before[0]},{before[3]},bl")], config.saved)
    again, _config = born(overlay_position=config["overlay.position"], overlay_zoom=2)
    later(again, 2)
    check("the next start has it in the same place", edges(again) == after, (after, edges(again)))
    made, config = born(overlay_position="1500,900", overlay_compact=True)
    later(made, 2)
    before = edges(made)
    made._toggle_compact()
    later(made)
    check("the first change of layout too: this one by the right", edges(made)[2:] == before[2:] and ("overlay.position", f"{before[2]},{before[3]},br") in config.saved,
          (before, edges(made), config.saved))
    odd, _config = born(overlay_position="nonsense")
    later(odd, 2)
    check("a position that says nothing is auto", edges(odd)[2:] == (2535, 1367), edges(odd))


AT_MENU = {"header": {"sequence": "1"}, "game": {"state": "GAME_STATE_FRONT_END"}}
MOMENTS = (("in the game", FRAME), ("at the main menu", AT_MENU), ("with the game closed", None))


def placed(place, frame=FRAME, **how):
    """An overlay at a saved place, at that moment of the game (None: it is closed)."""
    made, config, mouse = overlay(live=frame is not None, overlay_position=place, **how)
    made._hold, made._drawn = parse(place), None
    if frame is not None:
        made._on_frame(fresh(frame))
    made._on_tick()
    return made, config, mouse


def whenever():
    """What shows with the game closed, or at the main menu, is lower than the game's own
    panel: taking its bottom for the corner, the overlay was then too high in the game."""
    for compact, place in ((False, "2240,1081,br"), (True, "1820,1045,br")):
        for when, frame in MOMENTS:
            name = f"{'compact' if compact else 'full'}, {when}"
            for zoom in (1.25, 3):
                made, config, _mouse = placed("1400,900", frame, overlay_compact=compact)
                config["overlay.zoom"] = zoom
                made._on_tick()
                check(f"the first zoom, to {zoom:g}\u00d7, holds an old place by the corner of the game's panel ({name})", config.saved == [("overlay.position", place)], config.saved)
                config["overlay.zoom"] = 1
                later(made, 2)
                check("... so back at 1\u00d7, in the game, it is where the player had it", edges(made)[:2] == (1400, 900) and len(config.saved) == 1, (edges(made), config.saved))
            for how in ("its button", "SETTINGS"):
                made, config, _mouse = placed("1400,900", frame, overlay_compact=compact)
                window = made._window
                if how == "SETTINGS":  # it only saves it
                    config["overlay.compact"] = not compact
                else:
                    made._toggle_compact()
                made._on_tick()
                check(f"... the first change of layout too, by {how}", config["overlay.position"] == place and made._compact is not compact and made._window is window
                      and made._window.presented[-1][0] == (W if compact else CW), (config["overlay.position"], made._compact, made._window.presented[-1]))
                config["overlay.compact"] = compact
                later(made, 2)
                check("... and back", edges(made)[:2] == (1400, 900), edges(made))


def old_on_two_screens():
    for place, there in (("2559,300", (2560, 300)), ("2300,300", (2560, 300)), ("2100,300", (1720, 300)), ("2560,150", (2560, 200))):
        for zoom in (1, 2):
            made, config = born(overlay_position=place, overlay_zoom=zoom)
            check(f"an old place some pixels over the edge between two screens ({place}): on the one that has its middle, at {zoom}\u00d7",
                  made._monitor() == (SMALL if there[0] == 2560 else BIG), made._monitor())
            if zoom == 1:
                later(made, 2)
                check("... whole", edges(made)[:2] == there and config.saved == [], (edges(made), config.saved))
    for when, frame in MOMENTS:
        for how in ("its button", "SETTINGS"):
            made, config, _mouse = placed("2140,600", frame, overlay_compact=True)
            if how == "SETTINGS":
                config["overlay.compact"] = False
            else:
                made._toggle_compact()
            made._on_tick()
            check(f"compact against the right edge of its screen, the full layout does not go to the next one ({how}, {when})",
                  (made._window.x, made._window.y, made._window.size[0]) == (1720, 600, W), made._window.rect())


def screens_change():
    """The overlay looked for its screen only when it had something to draw: with the
    game closed, or standing still, it stayed out of them all."""
    for when, frame in MOMENTS:
        for zoom in (1, 2):
            made, config, mouse = placed("4400,1200,br", frame, overlay_zoom=zoom)
            there, count = made._window.rect(), len(made._window.presented)
            mouse.monitors = [BIG]
            for _ in range(3):
                made._on_tick()
            x, y, width, tall = made._window.rect()
            check(f"its screen is unplugged under a panel that is still: it goes to the one there is, once ({when}, {zoom}\u00d7)",
                  0 <= x and x + width <= 2560 and 0 <= y and y + tall - 1 <= 1440 and len(made._window.presented) == count + 1, (made._window.rect(), len(made._window.presented) - count))
            mouse.monitors = [BIG, SMALL]
            made._on_tick()
            check("... and comes back with it, with nothing saved", made._window.rect() == there and config.saved == [], (there, made._window.rect(), config.saved))
        made, config, mouse = placed("2535,1367,br", frame, monitors=(BIG,))
        mouse.monitors = [(0, 0, 1920, 1080)]
        made._on_tick()
        x, y, width, tall = made._window.rect()
        check(f"a screen that gets smaller under it: whole on it ({when})", x + width <= 1920 and y + tall - 1 <= 1080, made._window.rect())
    made, config, mouse = placed("1500,900", monitors=(BIG,), overlay_zoom=2)
    awake, saved = made._window.rect(), list(config.saved)
    mouse.monitors = [(0, 0, 1024, 768)]  # Windows leaves a small one while the screen sleeps
    later(made)
    small = made._scale
    mouse.monitors = [BIG]
    later(made)
    check("a screen that sleeps for a moment changes no place: awake, it is where it was", small == 1 and made._window.rect() == awake and config.saved == saved,
          (small, awake, made._window.rect(), config.saved))
    away, config, mouse = placed("3000,700", monitors=(BIG,), overlay_zoom=2)
    later(away)
    check("an old place whose screen is away stays as it was saved", config.saved == [] and edges(away)[2] <= 2560, (config.saved, edges(away)))
    mouse.monitors = [BIG, SMALL]
    later(away)
    check("... and takes its corner when the screen is back", config.saved == [("overlay.position", "3000,881,bl")] and edges(away)[0] == 2800, (config.saved, edges(away)))


def grab(made, mouse, x, y):
    """Alt+Shift and the button down at (x, y) inside the window."""
    mouse.held, mouse.at = True, (made._window.x + x, made._window.y + y)
    made._on_tick()
    mouse.pressed = True
    made._on_mouse("down", x, y)


def drop(made, mouse, at):
    mouse.at = at
    made._on_tick()
    moved = made._window.rect()[:2]
    mouse.pressed = False
    made._on_mouse("up", 0, 0)
    mouse.held = False
    made._on_tick()
    return moved


def dragged():
    made, config, mouse = overlay(pilots=2, at=(100, 100))
    grab(made, mouse, 60, 60)
    drop(made, mouse, (1500, 1435))
    x, y, right, bottom = edges(made)
    check("with two pilots it goes down to the edge of the screen", bottom == 1440 and x == 1440, edges(made))
    check("dropped, it is saved with its corner", config.saved[-1:] == [("overlay.position", f"{right},1440,br")], config.saved)
    later(made, 8)
    check("... and when the group grows, it grows upwards", edges(made)[2:] == (right, 1440) and edges(made)[1] == y - 6 * 21, (y, edges(made)))
    grab(made, mouse, 60, 60)
    mouse.at = (700, 300)
    made._on_tick()
    held = made._window.rect()[:2]
    later(made, 3)
    check("while it is dragged it follows the cursor only, though the group changes", held == made._window.rect()[:2] == (640, 240), (held, made._window.rect()))
    mouse.pressed = False
    made._on_mouse("up", 0, 0)
    made._on_tick()
    check("let go there, it does not jump", made._window.rect()[:2] == (640, 240) and config.saved[-1] == ("overlay.position", "640,240,tl"), (made._window.rect(), config.saved[-1]))
    count = len(config.saved)
    grab(made, mouse, 60, 60)
    mouse.pressed = False
    made._on_mouse("up", 0, 0)
    check("a click that moves nothing saves nothing", len(config.saved) == count, config.saved[count:])


def two_screens():
    made, config, mouse = overlay(pilots=2, at=(10, 100), overlay_zoom=3)
    grab(made, mouse, 60, 60)
    drop(made, mouse, (4000, 700))
    x, y, right, bottom = edges(made)
    check("dropped on the smaller screen it is as large as fits there, and inside it", made._scale == 2 and 2560 <= x and right <= 4480 and 200 <= y and bottom <= 1280,
          (made._scale, edges(made)))
    grab(made, mouse, 60, 60)
    drop(made, mouse, (100, 300))
    check("back on the large one, as large as was chosen", made._scale == 3 and edges(made)[0] >= 0 and edges(made)[2] <= 2560, (made._scale, edges(made)))

    between, config, mouse = overlay(pilots=2, at=(10, 100))
    grab(between, mouse, 60, 60)
    moved = drop(between, mouse, (2360, 360))
    check("dropped between two screens it goes whole to the one that has its middle", moved == (2300, 300) and edges(between)[:2] == (2560, 300), (moved, edges(between)))
    grab(between, mouse, 60, 60)
    mouse.at = (2360, 360)
    between._on_tick()
    mouse.pressed = False
    between._on_mouse("up", 0, 0)
    between._on_tick()
    check("... at once, also with Alt+Shift still held", edges(between)[:2] == (2560, 300), edges(between))

    grown, config, mouse = overlay(pilots=2, at=(3000, 600), overlay_zoom=3)
    small = grown._scale
    grab(grown, mouse, 60, 60)
    mouse.at = (1500, 1300)
    grown._on_tick()
    mouse.pressed = False
    grown._on_mouse("up", 0, 0)
    for _ in range(3):
        grown._on_tick()
    check("dropped on the large screen, where a larger size fits, with Alt+Shift still held: whole on it", (small, grown._scale) == (2, 3)
          and 0 <= edges(grown)[0] and edges(grown)[2] <= 2560 and 0 <= edges(grown)[1] and edges(grown)[3] <= 1440, (small, grown._scale, edges(grown)))

    for position in ("2560,1440,br", "2560,900,br"):
        flush, config = born(overlay_position=position, overlay_zoom=3)
        later(flush, 2)
        check(f"held at the edge that two screens share it is on its own, not on its neighbour ({position})", flush._scale == 3
              and edges(flush)[2:] == tuple(map(int, position.split(",")[:2])), (flush._scale, edges(flush)))
    for position, where in (("9000,-500", "beyond them all"), ("9000,9000,br", "beyond them all, with its corner")):
        lost, _config = born(overlay_position=position)
        later(lost, 2)
        left, top, right, bottom = edges(lost)
        check(f"a place {where} comes back to the nearest screen", 2560 <= left and right <= 4480 and 200 <= top and bottom <= 1280, edges(lost))
    gone, config = born(monitors=(BIG,), overlay_position="4400,1200,br")
    later(gone, 2)
    check("with its screen unplugged it is on the one there is, and its place is kept for when it is back", edges(gone)[2] <= 2560 and config.saved == []
          and config["overlay.position"] == "4400,1200,br", (edges(gone), config.saved))
    behind, _config = born(monitors=((-1920, 0, 1920, 1080), BIG), overlay_position="-100,1000,br")
    later(behind, 2)
    check("a screen at the left, with its negative coordinates", edges(behind)[2:] == (-100, 1000), edges(behind))


def in_one_go():
    """The place and the size reach Windows together: apart, a panel held by its
    bottom would show for an instant where it is not."""
    window = lw.LayeredWindow(-20000, -20000, 200, 100)  # a real one, never shown
    updates, real = [], lw.user32.UpdateLayeredWindow
    try:
        lw.user32.UpdateLayeredWindow = lambda *args: updates.append(window.rect()) or 1
        window.present(40, 80, at=(-19000, -18000))
        check("one call to Windows, with both", updates == [(-19000, -18000, 80, 40)], updates)
        window.present(50, 90)
        check("without a place it stays where it is", updates[1:] == [(-19000, -18000, 90, 50)], updates)
    finally:
        lw.user32.UpdateLayeredWindow = real
        window.destroy()


section("words", words)
section("corners", corners)
section("settled", settled)
section("auto", auto)
section("Windows' scale", windows_scale)
section("there and back", there_and_back)
section("saved before", saved_before)
section("whenever", whenever)
section("old, on two screens", old_on_two_screens)
section("the screens change", screens_change)
section("dragged", dragged)
section("two screens", two_screens)
section("in one go", in_one_go)
finish()
