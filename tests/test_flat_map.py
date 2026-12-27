r"""Tests for the picture of the map (helpers.overlay.flat_map): the game's flat map cut to what
the frame shows, in the pixels of the screen, with a dot for every place; and who makes it.

Run from the project root:  .venv\Scripts\python.exe tests\test_flat_map.py

The maps are made here and nothing is shown on the screen.
"""

import math
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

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


from helpers.atlas.spots import Finder  # noqa: E402
from helpers.overlay.map_view import Frame  # noqa: E402
from small_atlas import R, the_atlas  # noqa: E402

try:
    from helpers.overlay.flat_map import FlatMaps, picture_of
except ImportError as error:
    check("helpers.overlay.flat_map is there", False, error)
    finish()

RED, GREEN, BLUE, WHITE = (0, 0, 200), (0, 200, 0), (200, 0, 0), (200, 200, 200)  # blue, green, red
WHOLE = (180.0, 0.0, 1.0)


def flat(colors, width=512, rows=None):
    """(width, height, pixels) of a map with those colours from left to right; `rows` gives other ones for its lines."""
    height = width // 2
    def line(some):
        return b"".join(bytes(some[x * len(some) // width]) for x in range(width))
    lines = [line(colors)] if rows is None else [line(some) for some in rows]
    return width, height, b"".join(lines[y * len(lines) // height] for y in range(height))


def pixel(picture, x, y):
    """(blue, green, red, alpha) at that part of a picture, 0 to 1 across and down."""
    at = (min(picture.height - 1, int(y * picture.height)) * picture.width + min(picture.width - 1, int(x * picture.width))) * 4
    return tuple(picture._pixels[at:at + 4])


def like(got, color, room=12):
    """The colour as it is on the map: a little darker, for the marks to stand out."""
    return got[3] == 255 and all(abs(a - b * 0.82) <= room for a, b in zip(got, color))


# 1. The cut -----------------------------------------------------------------------------------------------

def cut_checks():
    colors = flat([RED, GREEN, BLUE, WHITE])
    for size in ((480, 240), (400, 200), (1920, 960), (750, 375)):
        made = picture_of(colors, WHOLE, size, ())
        check(f"the whole planet, longitude 0 at the left ({size[0]} px)", (made.width, made.height) == size and [like(pixel(made, x, 0.5), c) for x, c in ((0.12, RED), (0.37, GREEN), (0.62, BLUE), (0.87, WHITE))] == [True] * 4,
              [pixel(made, x, 0.5) for x in (0.12, 0.37, 0.62, 0.87)])
        edge = [pixel(made, x, y) for x in (0, 0.5, 1) for y in (0, 0.5, 1)] + [pixel(made, x, 0.3) for x in (0.0, 1.0)]
        check(f"... to its very edges ({size[0]} px)", all(p[3] == 255 and max(p[:3]) > 90 for p in edge), edge)
    near = picture_of(colors, (135.0, 0.0, 8.0), (480, 240), ())
    check("eight times nearer it is what is there", all(like(pixel(near, x, y), GREEN) for x in (0.02, 0.5, 0.98) for y in (0.02, 0.5, 0.98)), pixel(near, 0.5, 0.5))
    line = picture_of(colors, (90.0, 0.0, 4.0), (480, 240), ())
    check("... with the line between two in its place", like(pixel(line, 0.47, 0.5), RED) and like(pixel(line, 0.53, 0.5), GREEN), (pixel(line, 0.47, 0.5), pixel(line, 0.53, 0.5)))
    around = picture_of(colors, (0.0, 0.0, 4.0), (480, 240), ())
    check("round the back of the map the last goes on in the first", like(pixel(around, 0.4, 0.5), WHITE) and like(pixel(around, 0.6, 0.5), RED), (pixel(around, 0.4, 0.5), pixel(around, 0.6, 0.5)))
    even = picture_of(flat([GREEN]), (0.0, 0.0, 3.0), (480, 240), ())
    seam = [pixel(even, 0.5 + n / 480, 0.5) for n in range(-4, 5)]
    check("... with no seam", len(set(seam)) == 1, seam)
    rows = flat(None, rows=([RED], [GREEN], [BLUE], [WHITE]))
    check("north is above", [like(pixel(picture_of(rows, WHOLE, (480, 240), ()), 0.5, y), c) for y, c in ((0.12, RED), (0.37, GREEN), (0.62, BLUE), (0.87, WHITE))] == [True] * 4)
    pole = picture_of(rows, (10.0, 90 - 90 / 6, 6.0), (480, 240), ())
    check("at the pole it ends where the map does", like(pixel(pole, 0.5, 0.0), RED) and like(pixel(pole, 0.5, 0.99), RED), (pixel(pole, 0.5, 0.0), pixel(pole, 0.5, 0.99)))
    south = picture_of(rows, (10.0, -90 + 90 / 6, 6.0), (480, 240), ())
    check("... and at the other", like(pixel(south, 0.5, 1.0), WHITE) and like(pixel(south, 0.5, 0.01), WHITE), pixel(south, 0.5, 1.0))
    large = flat([RED, GREEN, BLUE, WHITE], width=4096)
    began = time.perf_counter()
    picture_of(large, WHOLE, (480, 240), ())
    picture_of(large, (90.0, 0.0, 8.0), (1920, 960), ())
    check("the game's own size takes less than half a second each time", time.perf_counter() - began < 1.0, round(time.perf_counter() - began, 2))


# 2. The dots -------------------------------------------------------------------------------------------------

def at(longitude, latitude):
    a, b = math.radians(longitude), math.radians(latitude)
    return R * math.cos(b) * math.cos(a), R * math.cos(b) * math.sin(a), R * math.sin(b)


def dot_checks():
    dark = flat([(20, 20, 20)])
    def cyan(p):
        return p[0] > 120 and p[1] > 110 and p[2] < 90
    made = picture_of(dark, WHOLE, (480, 240), [at(90, 45), at(270, -45)])
    check("a place is a dot where it is", cyan(pixel(made, 0.25, 0.25)) and cyan(pixel(made, 0.75, 0.75)) and not cyan(pixel(made, 0.5, 0.5)), (pixel(made, 0.25, 0.25), pixel(made, 0.5, 0.5)))
    def dots(picture):
        return sum(cyan(tuple(picture._pixels[n:n + 4])) for n in range(0, len(picture._pixels), 4))
    check("... a small one", 1 <= dots(made) <= 12, dots(made))
    near = picture_of(dark, (90.0, 45.0, 8.0), (480, 240), [at(90, 45), at(270, -45), at(130, 45)])
    check("nearer, only the ones that are there, and a little larger", cyan(pixel(near, 0.5, 0.5)) and dots(made) / 2 < dots(near) <= 24, dots(near))
    many = picture_of(dark, WHOLE, (1920, 960), [at(n * 0.41, (n % 120) - 60) for n in range(860)])
    check("on a larger screen they are as large to the eye", dots(many) / 860 > 12, dots(many) / 860)


def canvas_checks():
    """Each picture has a canvas of its own: what Windows made for it goes back."""
    from helpers.overlay import canvas as module
    real, called = module.gp, []

    class Spy:
        def __getattr__(self, name):
            def call(*args):
                called.append(name)
                return getattr(real, name)(*args)
            return call
    module.gp = Spy()
    try:
        one = module.GdipCanvas(60, 40)
        one.begin()
        one.rect(1, 1, 30, 20, (9, 9, 9, 1), (8, 8, 8, 1), 1, 3)
        one.circle(20, 20, 5, (7, 7, 7, 1), (6, 6, 6, 1), 2)
        one.text(2, 20, "words", 12, (5, 5, 5, 1))
        one.text(2, 30, "words", 12, (5, 5, 5, 1), weight=700)
        one.end()
        one.close()
        made = {name: called.count(name) for name in ("GdipCreateBitmapFromScan0", "GdipGetImageGraphicsContext", "GdipCloneStringFormat", "GdipCreateSolidFill", "GdipCreatePen1", "GdipCreateFont",
                                                      "GdipGetCellAscent", "GdipCreatePath")}  # the ascent is asked of each family
        back = {name: called.count(name) for name in ("GdipDisposeImage", "GdipDeleteGraphics", "GdipDeleteStringFormat", "GdipDeleteBrush", "GdipDeletePen", "GdipDeleteFont", "GdipDeleteFontFamily", "GdipDeletePath")}
        check("a canvas that is closed gives back all that it had", list(made.values()) == list(back.values()) and min(made.values()) > 0, (made, back))
        called.clear()
        picture = picture_of(flat([RED]), WHOLE, (480, 240), [(1.0, 2.0, 3.0)])
        check("... and the one of each picture is closed", called.count("GdipGetImageGraphicsContext") == called.count("GdipDeleteGraphics") == 1 and picture.width == 480, called.count("GdipDeleteGraphics"))
    finally:
        module.gp = real


# 3. Who makes it ------------------------------------------------------------------------------------------------

def maker_checks():
    asked, go = [], threading.Event()
    go.set()

    def read(body, width=None):
        asked.append((body, width, threading.current_thread() is threading.main_thread()))
        go.wait(5)
        return flat([RED, GREEN]) if body != "Mars" else None

    def wait(what):
        until = time.monotonic() + 5
        while not what() and time.monotonic() < until:
            time.sleep(0.01)
        return what()
    places, size = Finder(the_atlas()), (480, 240)
    maps = FlatMaps(read)
    check("at first there is none: it is being made", maps.of(places, "Nyx1", WHOLE, size) is None and wait(lambda: maps.of(places, "Nyx1", WHOLE, size) is not None))
    check("... in a thread, from the whole map", asked == [("Nyx1", None, False)], asked)
    first = maps.of(places, "Nyx1", WHOLE, size)
    check("... with the places of that planet", any(first._pixels[n] > 120 and first._pixels[n + 2] < 60 and first._pixels[n + 1] > 120 for n in range(0, len(first._pixels), 4)))
    at_bezdek = pixel(first, 0.75, 0.5)
    check("... and not the ones of another", not (at_bezdek[0] > 120 and at_bezdek[1] > 110 and at_bezdek[2] < 90), at_bezdek)
    other = (90.0, 0.0, 4.0)
    check("another frame is another picture, and the map is not read again", wait(lambda: maps.of(places, "Nyx1", other, size) is not None) and len(asked) == 1, asked)
    check("... and the one before is still there", maps.of(places, "Nyx1", WHOLE, size) is first)
    go.clear()
    blocked = FlatMaps(read)
    for n in range(20):
        blocked.of(places, "Nyx1", (float(n), 0.0, 5.0), size)
        time.sleep(0.002)
    check("while one is made nobody begins another", len([t for t in threading.enumerate() if t.name == "flat-map"]) == 1, [t.name for t in threading.enumerate()])
    go.set()
    wait(lambda: not blocked._busy)
    asked[1:] = []
    for n in range(20):
        maps.of(places, "Nyx1", (float(n), 0.0, 5.0), size)
    check("while the frame changes all the time one is made at a time, and the last one in the end", wait(lambda: maps.of(places, "Nyx1", (19.0, 0.0, 5.0), size) is not None) and
          threading.active_count() <= 3, threading.active_count())
    check("... and few are kept", len(maps._made) <= 6, len(maps._made))
    # what there is while the one that is asked for is made
    late, now = FlatMaps(read), Frame(10.0, 0.0, 4.0)
    check("before the first one there is none, and the frame is the one that is asked for", late.nearest(places, "Nyx1", now, size) == (now, None))
    wait(lambda: not late._busy)
    frame, picture = late.nearest(places, "Nyx1", now, size)
    check("made, it is that one", frame == now and picture is late.of(places, "Nyx1", now, size) and picture is not None)
    go.clear()
    late._flat = None  # reading it takes its time
    moved = Frame(20.0, 0.0, 4.0)
    check("until the next one is made there is the last one, in its own frame", late.nearest(places, "Nyx1", moved, size) == (now, picture))
    check("... for that planet and that size alone", late.nearest(places, "Stanton1", moved, size) == (moved, None) and late.nearest(places, "Nyx1", moved, (400, 200)) == (moved, None))
    go.set()
    wait(lambda: not late._busy)
    further = Frame(30.0, 0.0, 4.0)
    check("... and the last one is the last that was made, asked for or not", late.nearest(places, "Nyx1", further, size)[0] == moved, late.nearest(places, "Nyx1", further, size)[0])
    wait(lambda: not late._busy)
    late.close()
    check("closed, there is no last one", late.nearest(places, "Nyx1", moved, size) == (moved, None))
    wait(lambda: not late._busy)

    before = len(asked)
    maps.of(places, "Mars", WHOLE, size)
    wait(lambda: len(asked) > before)
    time.sleep(0.05)
    for _ in range(5):
        maps.of(places, "Mars", WHOLE, size)
        time.sleep(0.01)
    check("a planet without a map is asked once", len(asked) == before + 1 and maps.of(places, "Mars", WHOLE, size) is None, asked[before:])
    check("another atlas, all anew", maps.of(Finder(the_atlas()), "Nyx1", WHOLE, size) is None)
    wait(lambda: not maps._busy)
    maps.close()
    check("closed, nothing of it is kept", maps._flat is None and not maps._made)
    check("... and it opens again", wait(lambda: maps.of(places, "Nyx1", WHOLE, size) is not None))
    check("nobody to read the maps, no atlas or no planet: none", FlatMaps(None).of(places, "Nyx1", WHOLE, size) is None and maps.of(None, "Nyx1", WHOLE, size) is None and maps.of(places, "", WHOLE, size) is None)

    def breaks(_body, _width=None):
        raise RuntimeError("a bug of ours")
    import logging
    logging.disable(logging.CRITICAL)
    bad = FlatMaps(breaks)
    bad.of(places, "Nyx1", WHOLE, size)
    wait(lambda: not bad._busy)
    check("an error there is no map, and no error here", bad.of(places, "Nyx1", WHOLE, size) is None)
    logging.disable(logging.NOTSET)


for title, body in (("the cut", cut_checks), ("the dots", dot_checks), ("the canvas", canvas_checks), ("who makes it", maker_checks)):
    section(title, body)
finish()
