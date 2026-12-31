r"""What the overlay's tests share: a window that is only its memory, a mouse, two
monitors, and an overlay made with them. Nothing here is shown nor touches the desktop.

Not a test file: tests/test_overlay_zoom.py, tests/test_overlay_place.py and others import it.
"""

import copy
import ctypes

from helpers.core.message_bus import MessageBus
from helpers.overlay.canvas import GdipCanvas
from helpers.overlay.overlay import Overlay
from helpers.overlay.panel import BITMAP_H, W
from helpers.overlay.place import Hold

BIG, SMALL = (0, 0, 2560, 1440), (2560, 200, 1920, 1080)


class Config(dict):
    def __init__(self, values=None):
        super().__init__(values or {})
        self.saved = []

    def __bool__(self):
        return True

    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value, save=True):
        self[key] = value
        self.saved.append((key, value))


class Mouse:
    """The keys, the button, the cursor and two monitors of different sizes."""

    def __init__(self, monitors=(BIG, SMALL)):
        self.held, self.pressed, self.at = False, False, (-9999, -9999)
        self.down = set()  # the other keys that are down
        self.monitors = list(monitors)

    def keys(self):
        return self.held, self.held

    def button(self):
        return self.pressed

    def key(self, vk):
        return vk in self.down

    def cursor(self):
        return self.at

    def bounds(self):
        left, top = min(m[0] for m in self.monitors), min(m[1] for m in self.monitors)
        return left, top, max(m[0] + m[2] for m in self.monitors) - left, max(m[1] + m[3] for m in self.monitors) - top

    def monitor(self, point):
        """The one that has the point, else the nearest."""
        def away(m):
            return max(m[0] - point[0], 0, point[0] - m[0] - m[2] + 1) ** 2 + max(m[1] - point[1], 0, point[1] - m[1] - m[3] + 1) ** 2
        return min(self.monitors, key=away)


class Window:
    """A window that is only its memory."""

    refuses = False

    def __init__(self, x=0, y=0, width=W, height=BITMAP_H):
        self.x, self.y = x, y
        self.sizes, self.presented = [], []
        self._make(width, height)
        self.size = (width, height)
        self.on_mouse, self.grab_cursor, self.shown = None, False, True

    def _make(self, width, height):
        self.width, self.height, self.stride = width, height, width * 4
        self.bits = (ctypes.c_ubyte * (width * height * 4))()
        self.sizes.append((width, height))

    def resize(self, width, height):
        if self.refuses:
            raise OSError("no memory for the overlay's bitmap")
        self._make(width, height)

    def present(self, height=None, width=None, at=None):
        self.size = (min(self.width, width or self.width), min(self.height, height or self.height))
        if at is not None:
            self.x, self.y = at
        self.presented.append(self.size)

    def move(self, x, y):
        self.x, self.y = x, y

    def rect(self):
        return (self.x, self.y) + self.size

    def show(self):
        self.shown = True

    def set_click_through(self, _on):
        pass

    def capture(self, _on):
        pass

    def destroy(self):
        self.shown = False

    def drawn(self):
        """(width, height) of what is not empty in its memory."""
        data, wide, tall = bytes(self.bits), 0, 0
        for row in range(self.height):
            line = data[row * self.stride:(row + 1) * self.stride].rstrip(b"\0")
            if line:
                wide, tall = max(wide, -(-len(line) // 4)), row + 1
        return wide, tall


FRAME = {
    "header": {"sequence": "1"}, "game": {"state": "GAME_STATE_IN_GAME"},
    "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": "Me", "tracked_contract": {
        "revision": 1, "details": {"title": "MY MISSION", "current_objective": {"text": "GO"}, "objectives_total": 1}}}},
    "vehicle": {"state": {"class_name": "A_B", "name": "B", "health": 1.0, "shields": {"faces": [1.0] * 4},
                          "master_mode": {"mode": "VEHICLE_MASTER_MODE_SCM"}}},
}


def pilot(number):
    return {"handle": f"Pilot_{number}", "ship": "GLADIUS", "status": "FLYING", "faces": [1.0] * 4, "hull": 1.0, "health": 100.0,
            "mission": None, "location": "Pyro", "shard": "", "crime_stat": 0, "armistice": False, "game_mode": "",
            "combat": {"mode": "SCM", "speed": 200, "boost": 1.0, "cm": (9, 9), "alarms": [], "hit": None}}


numbers = iter(range(2, 10 ** 6))


def fresh(frame=FRAME):
    """The same moment, one frame later."""
    frame = copy.deepcopy(frame)
    frame["header"]["sequence"] = str(next(numbers))
    return frame


def overlay(live=True, pilots=2, monitors=(BIG, SMALL), windows=1.0, at=(100, 100), orders=None, places=None, maps=None, turns=None, meeting=None, spots=None, shared=None, **values):
    """An overlay on a made-up window, held by its top left corner; `windows` is
    Windows' own scale, and `orders()` the state of the desk of the orders, `places()` the
    finder of the game's places and `maps` who reads its maps."""
    config, mouse = Config({key.replace("_", ".", 1): value for key, value in values.items()}), Mouse(monitors)
    more = {name: what for name, what in (("orders", orders), ("places", places), ("maps", maps), ("turns", turns), ("meeting", meeting), ("spots", spots), ("shared", shared)) if what is not None}
    made = Overlay(MessageBus(), config, inputs=mouse, **more)
    made._dpi = made._scale = windows
    made._window = Window(*at, round(W * windows), round(BITMAP_H * windows))
    made._hold = Hold(*at, "tl")
    made._window.on_mouse = made._on_mouse
    made._canvas = GdipCanvas(W, BITMAP_H, windows, buffer=made._window.bits, stride=made._window.stride)
    made.set_participants([pilot(number) for number in range(pilots)])
    if live:
        made._on_frame(fresh())
    else:
        made._status = {"state": "connecting", "target": "127.0.0.1:2942"}
    made._on_tick()
    return made, config, mouse
