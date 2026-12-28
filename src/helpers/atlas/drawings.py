"""The game's drawings that the web panel shows, read out of the player's own Data.p4k when they
are asked for: the silhouette of a ship, the icons of the buttons, the pieces of the body.

Nothing is copied to the disk. Each one comes out as a mask: only its shape counts, and the page
gives it its colour. The ships are seen from above in the game's files, with their nose at the
right, and come out with it up; what goes on the ground is seen from its side, and stays so.
Whatever cannot be read is None, and the page keeps the drawing that it has of its own.
"""

import logging
import struct
import zlib
from pathlib import Path

from .archive import FormatError, open_shared, read_entry
from .build import ARCHIVE, stamp
from .picture import decode_alpha

log = logging.getLogger(__name__)

SIDE = 640            # pixels of a silhouette's longest side
LARGEST_SVG = 64 << 10
SEEN = 8              # an alpha under this is the dirt of the compression
FROM_THE_SIDE = {"anvl_ballista", "cnou_hoverquad", "drak_dragonfly", "grin_cav", "grin_cydnus", "grin_ptv", "grin_roc", "grin_stv",
                 "orig_x1", "rsi_lynx", "rsi_ursa_rover", "tmbl_nova", "tmbl_storm", "xian_nox"}  # LIVE 5.0.205, looked at one by one


def ship_of(atlas, class_name) -> str:
    """The silhouette for a ship of the telemetry: the longest name of the atlas that its class
    begins with, whole words only (drak_cutlass for DRAK_Cutlass_Black); "" when none is."""
    words = str(class_name or "").lower().split("_")
    for many in range(len(words), 0, -1):
        name = "_".join(words[:many])
        if name in atlas.ships:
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


def _png(width, height, alpha) -> bytes:
    """A white picture with that alpha."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    lines = bytearray()
    for at in range(0, width * height, width):
        line = bytearray(b"\xff" * (2 * width))
        line[1::2] = alpha[at:at + width]
        lines += b"\0" + line
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 4, 0, 0, 0))
            + part(b"IDAT", zlib.compress(bytes(lines), 6)) + part(b"IEND", b""))


def _or_none(what, make):
    try:
        return make()
    except (FormatError, OSError, struct.error) as exc:
        log.warning("the game's drawing of %s could not be read: %s", what, exc if isinstance(exc, FormatError) else type(exc).__name__)
        return None


def silhouette(install, atlas, ship) -> bytes | None:
    """The PNG of a ship of the atlas, SIDE pixels at its longest side at most."""
    entry = atlas.ships.get(ship)
    if entry is None:
        return None
    return _or_none(ship, lambda: _png(*_cut(*decode_alpha(_read(install, atlas, entry), SIDE), turn=ship not in FROM_THE_SIDE)))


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
