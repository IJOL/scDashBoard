"""The picture of the map: the game's flat map of a planet, cut to what the frame shows, in the
pixels of the screen, a little darker so that the marks stand out, and with a dot for every
place of the atlas.

`FlatMaps` makes them aside, one at a time: reading a map out of the game's files takes some
50 ms and cutting it as much again, and the overlay draws in the window's thread. The map that
was read last is kept, 25 MB of it, while the map is open.

A frame is (longitude, latitude, zoom): what is in the middle, and how many times nearer than
the whole planet (helpers.overlay.map_view.Frame).
"""

import logging
import math
import threading

from .canvas import GdipCanvas, Picture

log = logging.getLogger(__name__)

BGR = 3
MARGIN = 2            # pixels of the map around the cut, for its edges to be as sharp as the rest
SHADE = (0, 0, 0, 0.18)
DOT = (53, 224, 255, 0.8)
DOT_R, DOT_GROWS, DOT_SCREEN = 0.9, 0.1, 480  # its radius on a map that wide, and how much it grows with each time nearer
KEPT = 6


def _cut(flat, left, top, wide, tall) -> Picture:
    """That part of the map, which goes round its back and ends at its poles."""
    width, height, pixels = flat
    row, first = width * BGR, left % width * BGR
    many = first + wide * BGR
    lines = []
    for y in range(top, top + tall):
        at = max(0, min(height - 1, y)) * row
        line = pixels[at:at + row]
        lines.append((line * (many // row + 1))[first:many] + b"\0" * (-wide * BGR % 4))
    return Picture(wide, tall, b"".join(lines), BGR)


def picture_of(flat, frame, size, spots) -> Picture:
    """What `frame` shows of the flat map (width, height, pixels) in `size` pixels, with a dot
    at each of `spots`, km from the centre of the body."""
    width, height, _pixels = flat
    longitude, latitude, zoom = frame
    wide, tall = size
    across, down = width / zoom, height / zoom  # of the map's pixels, what shows
    left, top = longitude / 360 * width - across / 2, (0.5 - latitude / 180) * height - down / 2
    x, y = math.floor(left) - MARGIN, math.floor(top) - MARGIN
    part = _cut(flat, x, y, math.ceil(across) + 2 * MARGIN + 1, math.ceil(down) + 2 * MARGIN + 1)
    by_x, by_y = wide / across, tall / down
    canvas = GdipCanvas(wide, tall)
    canvas.begin()
    canvas.image(part, (x - left) * by_x, (y - top) * by_y, part.width * by_x, part.height * by_y)
    canvas.rect(0, 0, wide, tall, SHADE)
    radius = (DOT_R + DOT_GROWS * (zoom - 1)) * wide / DOT_SCREEN
    for east, north, up in spots:
        off = (math.degrees(math.atan2(north, east)) - longitude + 180) % 360 - 180
        high = math.degrees(math.asin(max(-1.0, min(1.0, up / (math.hypot(east, north, up) or 1.0))))) - latitude
        if abs(off) * zoom <= 180 and abs(high) * zoom <= 90:
            canvas.circle(wide * (0.5 + off / 360 * zoom), tall * (0.5 - high / 180 * zoom), radius, DOT)
    made = Picture(wide, tall, bytes(canvas.end()))
    canvas.close()
    return made


class FlatMaps:
    """The pictures that the overlay asks for. `read(body)` gives a planet's flat map
    (AtlasKeeper.picture), or None; without it there are none."""

    def __init__(self, read):
        self._read = read
        self._places = None   # the atlas they are of
        self._flat = None     # (body, its map), the last one that was read
        self._made = {}       # (body, frame, size): its Picture
        self._last = None     # (that key, its Picture) of the last one that was made or shown
        self._none = set()    # the bodies whose map cannot be read
        self._busy = False

    def nearest(self, places, body, frame, size):
        """(frame, picture): the one that is asked for or, until it is made, the last one there
        is of that planet in that size, with the frame that it has. (frame, None) without any.
        In a drag each look asks for another frame, and none of them would ever be there."""
        picture = self.of(places, body, frame, size)
        if picture is not None:
            self._last = (body, frame, tuple(size)), picture
        elif self._last is not None and (self._last[0][0], self._last[0][2]) == (body, tuple(size)):
            return self._last[0][1], self._last[1]
        return frame, picture

    def of(self, places, body, frame, size):
        """The picture, or None: there is none, or not yet. While one is being made nothing
        else is begun, so a frame that changes all the time makes no queue."""
        if places is not self._places:
            self._places = places
            self.close()
        if not body or places is None or self._read is None or body in self._none:
            return None
        key = body, frame, tuple(size)
        made = self._made.get(key)
        if made is None and not self._busy:
            self._busy = True
            threading.Thread(target=self._make, args=(places, key), name="flat-map", daemon=True).start()
        return made

    def close(self):
        """Let go of all of it: the map is closed, or the atlas is another."""
        self._flat, self._made, self._last, self._none = None, {}, None, set()

    def _make(self, places, key):
        """In the thread. What it makes for an atlas that is no longer there nobody asks for."""
        body, frame, size = key
        made, none = self._made, self._none
        try:
            flat = self._flat
            if flat is None or flat[0] != body:
                pixels = self._read(body)
                if pixels is None:
                    none.add(body)
                    return
                flat = body, pixels
                if made is self._made:
                    self._flat = flat
            picture = picture_of(flat[1], frame, size, [place.km for place in places.atlas.places if place.body == body])
            while len(made) >= KEPT:
                del made[next(iter(made))]
            made[key] = picture
            if made is self._made:
                self._last = key, picture
        except Exception:
            none.add(body)
            log.exception("the map of a planet could not be drawn")
        finally:
            self._busy = False
