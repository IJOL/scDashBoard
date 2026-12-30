"""The game's drawings that the web panel shows, read out of the player's own Data.p4k when they
are asked for: the silhouette of a ship, the icons of the buttons, the pieces of the body; and the flat map
of a planet, the only one with colours of its own.

Nothing is copied to the disk. Each one comes out as a mask: only its shape counts, and the page
gives it its colour. The ships are seen from above in the game's files, with their nose at the
right, and come out with it up; what goes on the ground is seen from its side, and stays so.
Whatever cannot be read is None: the page keeps its own icon, and shows no ship.

The ships that the game does not draw are all in one picture, web/ships.png, which comes with the
app: a square for each, in rows of COLUMNS, white on black, and their names in its own text. Made by
tools/dev/ship_shapes.py out of the views of FleetYards (https://fleetyards.net).
"""

import logging
import math
import struct
import zlib
from pathlib import Path

from ..core.paths import resource_dir
from .archive import FormatError, open_shared, read_entry
from .build import ARCHIVE, stamp
from .picture import BGR, decode_alpha, read_picture

log = logging.getLogger(__name__)

SIDE = 640            # pixels of a silhouette's longest side
MAP_WIDTH = 1536      # of a planet: some 2 MB, in 80 ms
DOT = b"\x35\xe0\xff" * 3  # a line of a place's dot, as the overlay's
LARGEST_SVG = 64 << 10
SEEN = 8              # an alpha under this is the dirt of the compression
FROM_THE_SIDE = {"anvl_ballista", "cnou_hoverquad", "drak_dragonfly", "grin_cav", "grin_cydnus", "grin_ptv", "grin_roc", "grin_stv",
                 "orig_x1", "rsi_lynx", "rsi_ursa_rover", "tmbl_nova", "tmbl_storm", "xian_nox"}  # LIVE 5.0.205, looked at one by one


OURS = resource_dir() / "web" / "ships.png"
CELL, COLUMNS, NAMES = 480, 8, b"Ships\0"


def _chunks(png):
    """(kind, data) of each part of a PNG."""
    at = 8
    while at + 8 <= len(png):
        size, kind = struct.unpack_from(">I4s", png, at)
        yield kind, png[at + 8:at + 8 + size]
        at += 12 + size


def our_names(png) -> dict:
    """{ship: the number of its square} of our picture."""
    text = next((data for kind, data in _chunks(png) if kind == b"tEXt" and data.startswith(NAMES)), NAMES)
    return {name: number for number, name in enumerate(text[len(NAMES):].decode("ascii").split())}


def our_square(png, number) -> bytes:
    """The CELL x CELL alphas of a square of our picture, whose lines have no filter."""
    lines, wide = zlib.decompress(b"".join(data for kind, data in _chunks(png) if kind == b"IDAT")), CELL * COLUMNS + 1
    row, column = divmod(number, COLUMNS)
    left = 1 + column * CELL
    return b"".join(lines[at + left:at + left + CELL] for at in range(row * CELL * wide, (row + 1) * CELL * wide, wide))


try:
    OUR_NAMES = our_names(OURS.read_bytes())
except OSError:
    OUR_NAMES = {}

# The ships whose class begins in another way than the name of their silhouette, and those that share the
# hull of another. With them 186 of the 250 ships of LIVE 5.0.205 have one; of the others the game has none,
# and all but one (the command module of the Caterpillar) are in OURS.
DRAWN_AS = {"orig_890jump": "orig_890j", "anvl_c8": "anvl_pisces", "anvl_c8r": "anvl_pisces", "anvl_c8x": "anvl_pisces", "espr_prowler": "prowler",
            "krig_p52": "krig_merlin", "krig_p72": "krig_merlin", "orig_125a": "orig_100i", "orig_135c": "orig_100i", "orig_315p": "orig_300i",
            "orig_325a": "orig_300i", "orig_350r": "orig_300i", "rsi_ursa": "rsi_ursa_rover"}


def ship_of(atlas, class_name) -> str:
    """The silhouette for a ship of the telemetry: the longest name of the atlas that its class
    begins with, whole words only (drak_cutlass for DRAK_Cutlass_Black), or the one of DRAWN_AS,
    or one of ours; "" when none is."""
    words = str(class_name or "").lower().split("_")
    for many in range(len(words), 0, -1):
        name = "_".join(words[:many])
        for one in (name, DRAWN_AS.get(name)):
            if one in atlas.ships:
                return one
        if name in OUR_NAMES:
            return name
    return ""


def _read(install, atlas, entry) -> bytes:
    if not atlas.fits(stamp(install)):
        raise FormatError("the game is not the one that the atlas was made of")
    with open_shared(Path(install) / ARCHIVE) as file:
        return read_entry(file, entry)


def _cut(width, height, alpha, turn) -> tuple:
    """(width, height, alpha) cut to what can be seen; with `turn`, what is at the right goes up."""
    rows = [alpha[at:at + width] for at in range(0, width * height, width)]
    clean = bytes(value if value >= SEEN else 0 for value in range(256))
    rows = [row.translate(clean) for row in rows]
    seen = [number for number, row in enumerate(rows) if any(row)]
    if not seen:
        raise FormatError("a silhouette with nothing in it")
    rows = rows[seen[0]:seen[-1] + 1]
    left = min(len(row) - len(row.lstrip(b"\0")) for row in rows if any(row))
    right = max(len(row.rstrip(b"\0")) for row in rows)
    if not turn:
        return right - left, len(rows), b"".join(row[left:right] for row in rows)
    turned = [bytes(row[column] for row in rows) for column in reversed(range(left, right))]
    return len(rows), right - left, b"".join(turned)


def _file(width, height, colours, lines, level) -> bytes:
    """A PNG of those lines, each with its filter's byte. `colours`: 0 is grey, 4 is grey with alpha, 2 is RGB."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colours, 0, 0, 0))
            + part(b"IDAT", zlib.compress(bytes(lines), level)) + part(b"IEND", b""))


def _png(width, height, alpha) -> bytes:
    """A white picture with that alpha."""
    lines = bytearray()
    for at in range(0, width * height, width):
        line = bytearray(b"\xff" * (2 * width))
        line[1::2] = alpha[at:at + width]
        lines += b"\0" + line
    return _file(width, height, 4, lines, 6)


def _or_none(what, make):
    try:
        return make()
    except (FormatError, OSError, struct.error, zlib.error) as exc:
        log.warning("the drawing of %s could not be read: %s", what, exc if isinstance(exc, FormatError) else type(exc).__name__)
        return None


def silhouette(install, atlas, ship) -> bytes | None:
    """The PNG of a ship of the atlas, or of ours, SIDE pixels at its longest side at most."""
    entry = atlas.ships.get(ship)
    if entry is None:
        return _or_none(ship, lambda: _png(*_cut(CELL, CELL, our_square(OURS.read_bytes(), OUR_NAMES[ship]), turn=False))) if ship in OUR_NAMES else None
    return _or_none(ship, lambda: _png(*_cut(*decode_alpha(_read(install, atlas, entry), SIDE), turn=ship not in FROM_THE_SIDE)))


def planet(install, atlas, body) -> bytes | None:
    """The PNG of a body's flat map, longitude 0 at its left and north above, with a dot at each place."""
    flat = read_picture(install, atlas, body, MAP_WIDTH)
    if flat is None:
        return None
    width, height, pixels = flat
    whole = bytearray(len(pixels))
    whole[0::BGR], whole[1::BGR], whole[2::BGR] = pixels[2::BGR], pixels[1::BGR], pixels[0::BGR]
    for place in atlas.places:
        size = math.hypot(*place.km)
        if place.body != body or not size:
            continue
        x = min(width - 2, max(1, round(math.atan2(place.km[1], place.km[0]) / math.tau % 1 * width)))
        y = min(height - 2, max(1, round((0.5 - math.asin(max(-1.0, min(1.0, place.km[2] / size))) / math.pi) * height)))
        for line in (y - 1, y, y + 1):
            at = (line * width + x - 1) * BGR
            whole[at:at + len(DOT)] = DOT
    return _file(width, height, 2, b"".join(b"\0" + whole[at:at + width * BGR] for at in range(0, len(whole), width * BGR)), 1)


def drawing(install, atlas, name) -> bytes | None:
    """The SVG of one of build.DRAWINGS, as it is in the game."""
    entry = atlas.drawings.get(name)
    if entry is None:
        return None

    def make():
        if entry[2] > LARGEST_SVG:
            raise FormatError("too large for an icon")
        data = _read(install, atlas, entry)
        if b"<svg" not in data:
            raise FormatError("no SVG")
        return data
    return _or_none(name, make)
