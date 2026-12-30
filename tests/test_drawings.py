r"""The game's drawings for the web panel (helpers.atlas.drawings) and who keeps them.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_drawings.py

Plan 2026-12-28-web-panel-2, Task 2. The game is the tiny one of tests/game_files.py, with
drawings of our own: the player's game is never opened.
"""

import logging
import struct
import sys
import tempfile
import types
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import game_files as game  # noqa: E402

from helpers.atlas import build, drawings  # noqa: E402
from helpers.atlas.atlas import Atlas  # noqa: E402
from helpers.atlas.picture import decode, decode_alpha, read_picture  # noqa: E402

failures, said = [], []
_TEMPORARY = tempfile.TemporaryDirectory(prefix="scdash-drawings-")
FOLDER = Path(_TEMPORARY.name)


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:600])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class Listener(logging.Handler):
    def emit(self, record):
        said.append(record.getMessage())


logging.getLogger("helpers.atlas").addHandler(Listener())
logging.getLogger("helpers.atlas").propagate = False


def made(name, extra=None):
    install = game.install(FOLDER / name, {**game.game_files(), **game.drawings(), **(extra or {})})
    return install, Atlas(build.gather(install))


def pixels(png):
    """(width, height, rows of alpha) of a PNG of grey and alpha with no filters."""
    width, height, depth, colour = struct.unpack_from(">IIBB", png, 16)
    data, at = b"", 8
    while at < len(png):
        size, kind = struct.unpack_from(">I4s", png, at)
        data += png[at + 8:at + 8 + size] if kind == b"IDAT" else b""
        at += 12 + size
    lines = zlib.decompress(data)
    rows = [lines[1 + n * (2 * width + 1):(n + 1) * (2 * width + 1)] for n in range(height)]
    assert (depth, colour) == (8, 4) and all(set(row[::2]) == {255} for row in rows)
    return width, height, [row[1::2] for row in rows]


def a_planet():
    """The flat map: colours, longitude 0 at its left, and a dot at each place of that body."""
    install, atlas = made("planet")
    png = drawings.planet(install, atlas, "Nyx1")
    width, height, depth, colour = struct.unpack_from(">IIBB", png, 16)
    check("a planet: its picture, with colours", png[:8] == b"\x89PNG\r\n\x1a\n" and (width, height, depth, colour) == (16, 8, 8, 2), (width, height, depth, colour))
    blue, green, red = read_picture(install, atlas, "Nyx1", drawings.MAP_WIDTH)[2][:3]
    without = types.SimpleNamespace(places=[], bodies=atlas.bodies, fits=atlas.fits)
    lines = lambda data: zlib.decompress(data[data.index(b"IDAT") + 4:-16])  # noqa: E731
    check("... red first, which Windows gives last", tuple(lines(drawings.planet(install, without, "Nyx1"))[1:4]) == (red, green, blue))
    place = types.SimpleNamespace(body="Nyx1", km=(0.0, 5.0, 0.0))  # longitude 90, on the equator: a quarter across, half way down
    dotted = lines(drawings.planet(install, types.SimpleNamespace(places=[place, types.SimpleNamespace(body="Nyx1", km=(0.0, 0.0, 0.0))], bodies=atlas.bodies, fits=atlas.fits), "Nyx1"))
    row = dotted[4 * (1 + 16 * 3) + 1:][:16 * 3]
    check("... a dot at each place, and none for one that is nowhere", [n for n in range(16) if row[3 * n:3 * n + 3] == b"\x35\xe0\xff"] == [3, 4, 5], row)
    check("no such body: none", drawings.planet(install, atlas, "Mars") is None)


def which_ship():
    atlas = types.SimpleNamespace(ships=dict.fromkeys(("drak_cutlass", "rsi_aurora", "anvl_hornet", "anvl_hornet_f7a"), (0, 0, 0, 0)))
    for name, wanted in (("DRAK_Cutlass_Black", "drak_cutlass"), ("DRAK_Cutlass", "drak_cutlass"), ("DRAK_Cutlass_Steel_PU_AI_CRIM", "drak_cutlass"),
                         ("RSI_AuroraX", ""), ("RSI_Aurora_MR", "rsi_aurora"), ("ANVL_Hornet_F7A_Mk2", "anvl_hornet_f7a"), ("ANVL_Hornet_F7C", "anvl_hornet"),
                         ("DRAK", ""), ("", ""), (None, ""), ("XIAN_Scout", "")):
        got = drawings.ship_of(atlas, name)
        check(f"the silhouette of {name!r} is {wanted!r}", got == wanted, got)
    # the names that the game's classes and drawings have in LIVE 5.0.205
    game_has = types.SimpleNamespace(ships=dict.fromkeys(("orig_890j", "orig_100i", "orig_300i", "orig_x1", "anvl_pisces", "krig_merlin", "prowler", "rsi_ursa_rover", "ursa"), (0, 0, 0, 0)))
    for name, wanted in (("ORIG_890Jump", "orig_890j"), ("ORIG_100i", "orig_100i"), ("ORIG_125a", "orig_100i"), ("ORIG_135c", "orig_100i"), ("ORIG_315p", "orig_300i"),
                         ("ORIG_325a", "orig_300i"), ("ORIG_350r", "orig_300i"), ("ANVL_C8_Pisces", "anvl_pisces"), ("ANVL_C8R_Pisces", "anvl_pisces"),
                         ("ANVL_C8X_Pisces_Expedition", "anvl_pisces"), ("KRIG_P52_Merlin", "krig_merlin"), ("KRIG_P72_Archimedes_Emerald", "krig_merlin"),
                         ("ESPR_Prowler_Utility", "prowler"), ("RSI_Ursa_Rover", "rsi_ursa_rover"), ("RSI_Ursa_Medivac_Stealth", "rsi_ursa_rover"),
                         ("DRAK_Command_Module", "")):
        got = drawings.ship_of(game_has, name)
        check(f"... whose name begins in another way: {name} is {wanted!r}", got == wanted, got)
    check("a game without that drawing: none", drawings.ship_of(atlas, "ORIG_890Jump") == "")
    for name, wanted in (("ORIG_m80", "orig_m80"), ("KRIG_L22_AlphaWolf", "krig_l22_alphawolf"), ("RSI_Zeus_CL", "rsi_zeus_cl"), ("RSI_Zeus_CL_PU_AI_CIV", "rsi_zeus_cl"), ("DRAK_Golem_OX", "drak_golem_ox"),
                         ("DRAK_Golem_Teach", "drak_golem"), ("KRIG_S65_Stingray_BALLISTIC", "krig_s65_stingray")):
        got = drawings.ship_of(game_has, name)
        check(f"one that the game does not draw has ours: {name}", got == wanted, got)


def ours():
    install, atlas = made("ours")
    check("there are sixty, each with a name that a class can have", len(drawings.OUR_NAMES) == 60 and all(name == name.lower() and len(name) <= 64 for name in drawings.OUR_NAMES), len(drawings.OUR_NAMES))
    wrong = []
    for name in sorted(drawings.OUR_NAMES):
        width, height, rows = pixels(drawings.silhouette(install, atlas, name))
        full = sum(sum(map(bool, row)) for row in rows) / (width * height)
        if not 400 < max(width, height) <= drawings.CELL or not .15 < full < .99:
            wrong.append((name, width, height, full))
    check("each is cut out of the one picture, with a shape in it", not wrong, wrong)
    real, drawings.OURS = drawings.OURS, FOLDER / "none.png"
    said.clear()
    check("the picture is not there: none, and said", drawings.silhouette(install, atlas, "rsi_zeus_cl") is None and len(said) == 1, said)
    drawings.OURS.write_bytes(real.read_bytes()[:5000])
    check("nor when it is broken", drawings.silhouette(install, atlas, "rsi_zeus_cl") is None)
    drawings.OURS = real
    check("one that is in neither", drawings.silhouette(install, atlas, "../panel") is None)


def a_silhouette():
    install, atlas = made("one")
    png = drawings.silhouette(install, atlas, "drak_cutlass")
    width, height, rows = pixels(png)
    # In the file: the left upper quarter (8 x 8), and the whole of the rows 8 to 11.
    check("cut to what can be seen, on its side", (width, height) == (12, 16), (width, height))
    # A ship's nose is at the right of the file: it is above now, and what was above is at the left.
    check("its nose, at the right of the file, looks up", not any(any(row[:8]) for row in rows[:8]) and all(all(row[:8]) for row in rows[8:]), rows)
    check("... and what went from end to end does it from top to bottom", all(all(row[8:]) for row in rows), rows)
    width, height, rows = pixels(drawings.silhouette(install, atlas, "tmbl_nova"))
    check("what goes on the ground stays on its wheels", (width, height) == (16, 12) and all(all(row[:8]) and not any(row[8:]) for row in rows[:8]) and all(all(row) for row in rows[8:]),
          (width, height, rows))
    check("Windows reads it", decode(png)[:2] == (12, 16))
    check("one that the atlas does not have", drawings.silhouette(install, atlas, "drak_nothing") is None)
    big = game.silhouette(1024)
    width, height, alpha = decode_alpha(big, 640)
    check("a large one comes out smaller", (width, height, len(alpha)) == (640, 640, 640 * 640), (width, height))
    check("... with its shape", alpha[0] == 255 and alpha[640 * 640 - 1] == 0)


def an_icon():
    install, atlas = made("icons")
    check("an icon is the game's file", drawings.drawing(install, atlas, "vtol") == game.SVG)
    check("... and so is a piece of the body", drawings.drawing(install, atlas, "body/left_arm") == game.SVG)
    check("one that the game does not have", drawings.drawing(install, atlas, "power") is None)


def bad_files():
    icons = "Data\\UI\\Textures\\Vector\\General\\CommonIcons\\icon_common_"
    ships = "Data\\UI\\Textures\\EA\\VehicleIcons\\VehicleIcon_"
    install, atlas = made("bad", {
        ships + "A_Cut.dds": (game.silhouette()[:150], game.STORED), ships + "A_Empty.dds": (b"", game.STORED),
        ships + "A_Text.dds": (b"no picture at all", game.STORED), ships + "A_Nothing.dds": (game.silhouette()[:128] + bytes(16 * 16), game.STORED),
        icons + "quantum.svg": (game.SVG + b" " * 70000, game.ZSTD), icons + "doors.svg": (b"\0\1\2", game.STORED)})
    for ship in ("a_cut", "a_empty", "a_text", "a_nothing"):
        said.clear()
        got = drawings.silhouette(install, atlas, ship)
        check(f"a silhouette that is no good: {ship}", got is None and len(said) == 1, (got and got[:20], said))
    for name in ("quantum", "doors"):
        said.clear()
        check(f"an icon that is no good: {name}", drawings.drawing(install, atlas, name) is None and len(said) == 1, said)
    opened, real = [], drawings.open_shared
    drawings.open_shared = lambda path: (opened.append(real(path)), opened[-1])[1]
    try:
        for ship in ("drak_cutlass", "a_cut", "a_empty"):
            drawings.silhouette(install, atlas, ship)
    finally:
        drawings.open_shared = real
    check("the archive is let go each time, also after a bad file", len(opened) == 3 and all(file.closed for file in opened))
    (install / "Data.p4k").rename(install / "x.p4k")
    check("a game that is not there", drawings.silhouette(install, atlas, "drak_cutlass") is None and drawings.drawing(install, atlas, "vtol") is None)
    game.install(install)  # the launcher has put another
    check("a game that was patched since: nothing is read with old places", drawings.silhouette(install, atlas, "drak_cutlass") is None)


def the_keeper():
    from helpers.services.atlas_keeper import AtlasKeeper
    config = types.SimpleNamespace(get=lambda key, default=None: default)
    keeper = AtlasKeeper(types.SimpleNamespace(publish=lambda *_a: None), config, FOLDER)
    check("with no atlas there is none", keeper.drawing("ship", "drak_cutlass") is None and keeper.drawing("icon", "vtol") is None)
    keeper.install, keeper.atlas = made("kept")
    png, kind = keeper.drawing("ship", "drak_cutlass")
    check("a ship", kind == "image/png" and png.startswith(b"\x89PNG"), kind)
    check("an icon", keeper.drawing("icon", "vtol") == (game.SVG, "image/svg+xml"))
    check("no other kind", keeper.drawing("file", "vtol") is None)
    reads, real = [], drawings._read
    drawings._read = lambda *asked: (reads.append(1), real(*asked))[1]
    try:
        for _ in range(3):
            keeper.drawing("ship", "drak_cutlass")
            keeper.drawing("ship", "drak_nothing")
        check("asked again, it is not read again", reads == [], reads)
        keeper.drawing("ship", "rsi_aurora")
        keeper.drawing("ship", "rsi_aurora")
        check("... each one once", len(reads) == 1, reads)
        keeper.install, keeper.atlas = made("another")
        keeper.drawing("ship", "rsi_aurora")
        check("another game: read again", len(reads) == 2, reads)
        for number in range(200):
            keeper.drawing("icon", f"nothing {number}")
        check("what is kept has an end", len(keeper._drawings) <= 64, len(keeper._drawings))
    finally:
        drawings._read = real


for title, body in (("a planet", a_planet), ("which ship", which_ship), ("a silhouette", a_silhouette), ("ours", ours), ("an icon", an_icon), ("bad files", bad_files), ("the keeper", the_keeper)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
