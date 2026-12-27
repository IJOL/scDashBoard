"""A planet as a disc: its flat map wrapped once on a sphere, lit from one side, and kept as a
picture. Flat, small and still: the overlay draws nothing in three dimensions.

`Globes` makes them aside: reading a map out of the game's files takes some 50 ms, and the
overlay draws in the window's thread.
"""

import logging
import math
import threading

from .canvas import Picture

log = logging.getLogger(__name__)

LONGITUDE, LATITUDE = 215.0, 5.0        # what faces the eye when nobody says
LIGHT = (-0.55, 0.35, 0.76)             # where it comes from: right, up, towards the eye
SHADE, BRIGHT = 0.10, 1.65              # the side in the shadow is not black; and it is a small picture
KEPT = 8                                # discs: a jump, another, and some changes of the zoom


def disc(width, height, pixels, size, longitude=LONGITUDE, latitude=LATITUDE) -> bytes:
    """The planet of a flat map (three bytes a pixel: blue, green, red; longitude 0 at the
    left, north above) as a disc of `size` pixels: blue, green, red and alpha, each colour
    already multiplied by its alpha, as the painter takes them."""
    out = bytearray(size * size * 4)
    half, turn, tilt = size / 2, longitude / 360, math.radians(latitude)
    sin_tilt, cos_tilt, (right, up, near) = math.sin(tilt), math.cos(tilt), LIGHT
    for row in range(size):
        y = 1 - (row + 0.5) / half
        for column in range(size):
            x = (column + 0.5) / half - 1
            off = x * x + y * y
            alpha = min(1.0, (1 - math.sqrt(off)) * half + 0.5)  # how much of the pixel is inside
            if alpha <= 0:
                continue
            z = math.sqrt(max(0.0, 1 - off))
            north = max(-1.0, min(1.0, y * cos_tilt + z * sin_tilt))
            east = math.atan2(x, z * cos_tilt - y * sin_tilt) / math.tau + turn
            line = min(height - 1, int((0.5 - math.asin(north) / math.pi) * height))
            there = (line * width + int(east % 1 * width) % width) * 3
            light = alpha * (SHADE + BRIGHT * max(0.0, x * right + y * up + z * near) ** 0.8)
            top, at = int(255 * alpha), (row * size + column) * 4
            out[at] = min(top, int(pixels[there] * light))
            out[at + 1] = min(top, int(pixels[there + 1] * light))
            out[at + 2] = min(top, int(pixels[there + 2] * light))
            out[at + 3] = top
    return bytes(out)


class Globes:
    """The discs that the overlay asks for, each made once and in a thread. `read(body, width)`
    gives a planet's flat map (AtlasKeeper.picture), or None; without it there are no discs."""

    def __init__(self, read):
        self._read = read
        self._places = None  # the atlas that they are of
        self._made = {}      # (body, size): its Picture, None while it is made and when there is none

    def of(self, places, body, size):
        """The disc of that body, `size` pixels wide, or None: there is none, or not yet."""
        if places is not self._places:
            self._places, self._made = places, {}
        if not body or self._read is None or places is None:
            return None
        key = body, size
        if key not in self._made:
            while len(self._made) >= KEPT:
                del self._made[next(iter(self._made))]
            self._made[key] = None
            threading.Thread(target=self._make, args=(self._made, key), name="globe", daemon=True).start()
        return self._made[key]

    def _make(self, made, key):
        """In the thread. `made` is the table of the atlas that it was asked for: when there is
        another by the end, nobody looks at this one."""
        body, size = key
        try:
            flat = self._read(body, max(64, 4 * round(size * math.pi / 4)))
            if flat is not None:
                made[key] = Picture(size, size, disc(*flat, size))
        except Exception:
            log.exception("the disc of a planet could not be made")
