"""How large the overlay is and where it goes: the pure rules, with no window here.

The player chooses the zoom by steps (2026-12-25, user: "escalar el overlay completo
todo, 1,5x 2x 3x"). It multiplies Windows' own scale, and on a monitor where it does
not fit the overlay is as large as it does.

It is held by one corner, the one nearest to a corner of its screen, and grows away
from it: keeping the top left one, with room for eight pilots under it, a large
overlay with two pilots floated in the middle of the screen.
"""

import math
from dataclasses import dataclass

CORNERS = ("tl", "tr", "bl", "br")
STEPS = (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4)


def zoom_of(value) -> float:
    """The step that the config says: the largest that is not above it, and 1 for
    what is no number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1
    if isinstance(value, float) and not math.isfinite(value):
        return 1
    return max((zoom for zoom in STEPS if zoom <= value), default=1)


def step(zoom, up: bool) -> float:
    """The next step up or down; the same one at the ends."""
    index = STEPS.index(zoom_of(zoom)) + (1 if up else -1)
    return STEPS[max(0, min(len(STEPS) - 1, index))]


def fitting(zoom, size, monitor) -> float:
    """The largest step up to `zoom` with which `size` (width, height), already at
    Windows' own scale, is inside `monitor` (x, y, w, h); 1 at least."""
    width, height = size
    _x, _y, room_w, room_h = monitor
    return max((one for one in STEPS if one <= zoom and width * one <= room_w and height * one <= room_h), default=1)


@dataclass(frozen=True)
class Hold:
    """The corner of the overlay that stays, and where it is on the screen. "" is
    the top left one as versions before the zoom saved it (`x,y`), with the overlay
    at 1x: it stays there until the player drags, zooms or changes the layout."""

    x: int
    y: int
    corner: str = ""

    def text(self) -> str:
        return f"{self.x},{self.y}" + (f",{self.corner}" if self.corner else "")

    @property
    def right(self) -> bool:
        return self.corner.endswith("r")

    @property
    def bottom(self) -> bool:
        return self.corner.startswith("b")

    def inside(self, room):
        """A pixel that is on the overlay's own screen: the one beside the corner, for
        the corner itself, at the right and at the bottom, is already the next one,
        which may be another screen's. A place saved before the zoom may begin some
        pixels before its screen does: its own is the one with the middle of `room`
        (width, height), what the overlay takes up at most."""
        if not self.corner:
            return round(self.x + room[0] / 2), round(self.y + room[1] / 2)
        return self.x - self.right, self.y - self.bottom


def parse(text):
    """What `overlay.position` says: a Hold, or None for `auto` and for anything else."""
    parts = str(text).split(",")
    if len(parts) not in (2, 3):
        return None
    corner = parts[2].strip().lower() if len(parts) == 3 else ""
    if len(parts) == 3 and corner not in CORNERS:
        return None
    try:
        return Hold(int(parts[0]), int(parts[1]), corner)
    except ValueError:
        return None


def nearest(rect, monitor) -> Hold:
    """Hold `rect` (x, y, w, h) by the corner in whose quarter of the monitor its
    middle is. The corner is on that monitor, also when the rect sticks out."""
    x, y, width, height = rect
    left, top, room_w, room_h = monitor
    right = x + width / 2 >= left + room_w / 2
    bottom = y + height / 2 >= top + room_h / 2
    x, y = x + width if right else x, y + height if bottom else y
    return Hold(max(left, min(x, left + room_w)), max(top, min(y, top + room_h)), ("b" if bottom else "t") + ("r" if right else "l"))


def top_left(hold, size, drawn, monitor):
    """Where the window goes. `size` (width, height) is what the corner holds, and
    `drawn` the height that shows now, which may be less or more. All of it stays
    on the monitor; what does not fit there shows its top left."""
    width, height = size
    left, top, room_w, room_h = monitor
    x = hold.x - width if hold.right else hold.x
    y = hold.y - height if hold.bottom else hold.y
    return max(left, min(x, left + room_w - width)), max(top, min(y, top + room_h - max(height, drawn)))
