"""The in-game overlay: the approved compact panel in a native layered window.

Win32 layered window (per-pixel alpha, click-through, never takes focus,
no taskbar entry) drawn with GDI+ called directly, inside the wx main
loop — the cheapest technology x window combination measured in the
November spike (3.1 % of one core in combat, 0 % own GPU).

Threading and rates, after review items 10-12:

- the tracker runs for **every** frame, on the wx main thread: frames
  carry the discrete events since the previous frame and the shield
  deltas the tracker derives, so sampling at the redraw rate would lose
  or repeat them. A frame whose header.sequence repeats the previous one
  is skipped (duplicate delivery).
- drawing runs on a fixed-rate timer (overlay.refresh_hz, default 10)
  and only when the drawn values changed (panel.Changes); the tick's own
  time goes on the state so blink and pulse keep running between frames.
- the timer is ownerless: a hidden host frame would keep the wx main
  loop alive after the main window is closed, and the app would never
  exit.
- without live data — before the first frame, or once frames are older
  than STALE_AFTER_S — the overlay shows the telemetry status from the
  STATUS_CHANNEL (connecting, or the last error with its hint) instead of
  the last frame as if it were live. 2026-12-19 (user): it used to hide or
  stay empty, so with the game closed the connection error only reached
  the log ("no se ve el error de conexión"; "me refiero al overlay").
- 2026-12-19 (user): Alt+Shift held with the cursor over the overlay grabs
  it (polled on the tick, nothing hooked): it takes the mouse without ever
  taking focus, a drag moves it and saves its top-left, and a button on it
  switches between the full panel and the 420 px compact layout.
- 2026-12-25 (user): a second mode, PVP, leaves the missions out and shows how
  the group's ships and people are holding up (helpers.overlay.pvp). Another
  button on the grabbed overlay changes it, and so does SETTINGS: both only save
  it, and each tick reads it, as it does with the layout. One press does one thing,
  whether the poll or the window's message sees it first.
- 2026-12-25 (user): a zoom for the whole overlay, by steps (helpers.overlay.place).
  Each tick reads it too: it multiplies Windows' own scale as far as it fits the
  monitor, and the window changes its bitmap and nothing else. The overlay is held
  by its corner nearest to one of the screen, and grows away from it. A button
  that was clicked stays under the mouse while Alt+Shift is down, so it can be
  clicked again; let go, the overlay is back at its corner.
- 2026-12-25 (user): the group's chat: its last messages show under the pilots for
  a while. Only when they do not fit on the screen does the window go up. Alt+Shift and
  a key (`overlay.chat_key`), or the CHAT button, open a line to answer there, the only
  moment in which the app has the keyboard (helpers.overlay.chat_box). The key is looked
  at in the poll, for the game lets nobody else's hotkey through.
- 2026-12-27 (user): a map of the planet, "part of the overlay", under the pilots.
  Alt+Shift and a key (`overlay.map_key`), or the MAP button, open and close it, and it
  is open the next time if it was. It asks for a larger bitmap, and for a smaller zoom
  where it does not fit; the corner decides at once where it grows, also while the
  overlay is held. What it shows is helpers.overlay.map_view's; its picture is made
  aside (flat_map), and until it is there the map stays as it was, marks and all.
  While the overlay is held the map takes the mouse too: its buttons, a drag of its own,
  a click on a place (map_hand). After a `/showlocation` I am where it says
  (whereabouts), which goes on this state and never to the group.
- 2026-12-21 (user): the move arrows showed but the overlay did not move.
  While grabbed the poll runs every 15 ms and drives the drag itself (press,
  follow the cursor, release), so it no longer needs the window's mouse
  messages, which the game in front may keep; the messages still work.
- 2026-12-19 (user): a capture played in the app shows a REPLAY tag (with
  the speed, and the pause); its frame stays on screen while the capture
  plays or is paused, and Stop takes it off at once.
- 2026-12-21 (user): at the main menu and on the loading screen the panel
  leaves its own block out and shows `<install> · MENU` / `· LOADING` where
  the shard goes; the overlay puts the install in use (SETTINGS > GAME, the
  name the window's title shows) on the state, looked up every 5 s.

Configuration (src/config.json.template):

    overlay.enabled     create the overlay at startup (default true)
    overlay.position    "auto" (bottom right of the primary display), or where one
                        of its corners is, in physical pixels: "x,y,br" (tl, tr,
                        bl); a drag writes it. "x,y" is the top left one, as saved
                        before the zoom
    overlay.compact     the compact layout (default false); the button writes it
    overlay.mode        "pve" (default) or "pvp"; the button writes it
    overlay.zoom        1 (default) to 4, by the steps of helpers.overlay.place
    overlay.orders_key  with Alt+Shift, stops the orders of the group: "delete" (the desk
                        of the orders looks at it, with the overlay off too)
    overlay.chat_key    with Alt+Shift, opens the line to write to the group: "insert"
                        (default), "end", "insert", "pageup", "pagedown" or "off"
    overlay.map_key     with Alt+Shift, opens and closes the map: "pagedown" (default)
    overlay.map         whether it is open; the key and the button write it
    overlay.refresh_hz  redraw rate cap, 1..30 (default 10)
"""

import logging
import math
import time
from time import time as unix_time  # the PC's clock, whatever the overlay's own is

import wx

from ..atlas.calibration import Calibration
from ..core.channels import ATLAS_CHANNEL, FRAME_CHANNEL, PLAYBACK_CHANNEL, POINT_CHANNEL, STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.game_env import GameEnvironment
from ..realtime.groups import DEFAULT_GROUP_NAME, current_group
from ..services.capture import REPLAY_KEY
from .canvas import GdipCanvas
from .flat_map import FlatMaps
from .globe import Globes
from .grab import CHAT_KEYS, Win32Input, combination, drag_position, hit, is_drag, map_key, orders_key, wants_grab
from .jump import DISC_SIZE
from .layered_window import LayeredWindow
from .map_hand import MapHand
from .map_panel import DOWN, LEFT, MAP_SIZE, button_rects
from .panel import (
    BITMAP_H,
    CHMAX,
    CW,
    HMAX,
    MAP_H,
    ORDERS_H,
    WAY_H,
    way_height,
    PVE,
    PVP,
    W,
    Changes,
    Grab,
    box_rect,
    chat_button_rect,
    compact_height,
    compact_panel,
    height,
    locate_button_rect,
    save_button_rect,
    map_button_rect,
    in_game,
    map_top,
    mode_button_rect,
    orders_height,
    panel,
    settled_height,
    status_height,
    status_panel,
    telemetry_status_lines,
    view_button_rect,
    zoom_button_rects,
)
from .place import STEPS, Hold, fitting, nearest, parse, step, top_left, zoom_of
from .state import PanelState, Tracker
from .system_view import SystemHand, SystemShown, has
from .whereabouts import Known, Whereabouts

log = logging.getLogger(__name__)

DEFAULT_MARGIN_PX = 24

# A frame older than this is stale: show the telemetry status until one arrives.
STALE_AFTER_S = 4.0

# The install in use (LIVE, PTU...) is looked up again this often; with AUTO it
# follows the newest Game.log, a couple of stat calls (helpers.core.game_env).
INSTALL_EVERY_S = 5.0

# While grabbed the overlay polls the mouse this often (ms), and the poll drives
# the drag: the window's mouse messages may never come with the game in front
# (2026-12-21, user: the move arrows showed but the overlay did not move).
FAST_POLL_MS = 15


class _Tick(wx.Timer):
    """An ownerless timer.

    The timer must not be owned by a wx window: wx leaves MainLoop only
    when the last top-level window is destroyed, so a hidden host frame
    would keep the app alive after the main window is closed (review
    item 10). An ownerless timer does not.
    """

    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def Notify(self):
        self._callback()


class Overlay:
    """Owns the overlay window; one instance per application. `say(text, group)` is the
    group's door (AppServices.say); without one there is nothing to write in. `orders()`
    is how the group's orders are (helpers.services.orders_desk), read as it draws;
    `places()` gives the finder of the game's places and `maps(body, width)` a planet's map
    (helpers.services.atlas_keeper): both None while there is no atlas."""

    def __init__(self, bus, config: ConfigManager | None = None, inputs=None, say=None, orders=lambda: None,
                 places=lambda: None, maps=None, turns=None, meeting=None, log=lambda: None, spots=None, shared=None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._input = inputs or Win32Input()  # modifier keys, cursor, virtual screen
        self._orders = orders
        self._log = log  # what only the Game.log says (GameLogService.seen), or None
        self._places = places  # gives the finder of the game's places that there is, or None
        self._globes = Globes(maps)
        self._maps = FlatMaps(maps)
        self._map = None              # what the map showed last, or None: it is closed
        self._planet = ""             # ... and the last planet that it showed
        self._atlas_says = {}         # the last word of the keeper of the atlas
        self._bitmap_rows = BITMAP_H  # the height of the window's bitmap, in logical pixels
        self._map_key_was = False     # the map's key was down at the last look
        self._hand = MapHand()        # what the player has chosen on the map
        self._space = SystemHand()    # ... and on the one of the system
        self._in_space = None         # which of the two was asked for; None: by where one is
        self._was_on = None           # the planet, or the system, that the telemetry said last
        self._map_held = None         # where the mouse holds the map, in screen pixels
        self._shared = shared         # who shares them with the others (Locations), or None
        self._spots = spots           # the spots that the player saved (SavedSpots), or None
        self._meeting = meeting       # my own place to meet, or None: no group part
        self._turns = turns if turns is not None else Calibration()
        self._whereabouts = Whereabouts(self._turns)
        self._compact = bool(self._config.get("overlay.compact", False))
        self._grabbing = False
        self._stay = False           # held by Alt+Shift and not dropped: it stays where it is
        self._dragging = False
        self._drag_offset = (0, 0)    # cursor offset from the window's top-left at the click
        self._drag_from = (0, 0)      # where the mouse was pressed
        self._moved = False           # it has gone further than in a click: only then the overlay moves
        self._hold = None             # the corner that stays, and where it is (helpers.overlay.place)
        self._screen = None           # the monitor it was last shown on
        self._size = (W, HMAX)        # what the corner holds, in real pixels
        self._pressed = False         # the primary mouse button at the last poll
        self._used = False            # the press under way has clicked a button already
        self._pin = None              # (button, where in it, the mouse) of the last click, till Alt+Shift goes up
        self._drawn = None            # what the bitmap holds: ("live"|"status", ...), None = redraw
        self._rows = HMAX             # the height of what is drawn, in logical pixels
        self._tracker = Tracker(places=places, meeting=self._my_meeting, exact=self._whereabouts.place)
        # A capture played in the app gets its own tracker, so a replay never
        # leaves its mission, shard or location in the live caches.
        self._replay_tracker = None
        self._replay_whereabouts = None  # ... and its own readings, with it
        self._participants = []
        self._changes = Changes(self._compact)
        self._state = None            # latest PanelState, main thread only
        self._seen = None             # the one that was drawn last: it is what the player clicks on
        self._last_sequence = None    # duplicate-delivery key (header.sequence)
        self._started_at = None       # perf_counter of the first frame
        self._last_frame_at = None    # perf_counter of the last frame
        self._window = None
        self._canvas = None
        self._dpi = 1.0               # Windows' own scale
        self._zoom = 1                # the zoom it has: the one of the config, as far as it fits
        self._scale = 1.0             # those two together: real pixels for each logical one
        self._refused = None          # a zoom whose bitmap Windows did not give
        self._box = None              # the line to write to the group from the game
        if say is not None:
            from .chat_box import ChatBox  # it needs wxhud, and an overlay that only shows does not
            self._box = ChatBox(say)
        self._key_was = False         # the chat's key was down at the last look
        self._asked = False           # the player has asked for the line
        self._chat_marked = False     # CHAT is among the buttons that are drawn
        self._map_marked = False      # ... and MAP
        self._fast = False            # the poll runs every FAST_POLL_MS
        self._timer = None
        self._window_shown = False
        self._status = None           # latest telemetry status (a retry keeps the last error)
        self._playback = None         # the capture player's latest state while one plays
        self._environment = GameEnvironment(self._config)
        self._install = ""            # the install in use, e.g. LIVE ("" when none is set)
        self._install_at = None       # perf_counter of the last lookup
        hz = int(self._config.get("overlay.refresh_hz", 10))
        self._interval_ms = max(10, int(1000 / max(1, min(30, hz))) - 4)
        self._subscription = bus.subscribe(FRAME_CHANNEL, self._on_frame_message)
        self._status_subscription = bus.subscribe(STATUS_CHANNEL, self._on_status_message)
        self._playback_subscription = bus.subscribe(PLAYBACK_CHANNEL, self._on_playback_message)
        self._atlas_subscription = bus.subscribe(ATLAS_CHANNEL, self._on_atlas_message)
        self._point_subscription = bus.subscribe(POINT_CHANNEL, self._on_point_message)

    # -- lifecycle -----------------------------------------------------------

    def show(self):
        """Create and show the window. Safe to call once per instance.

        2026-12-26 (review item 329.3): Windows may refuse the bitmap of the chosen
        zoom while the app starts. The overlay then starts at 1x, as it goes on at
        the size it had when a zoom is refused later (`_refit`): the player's choice
        stays in the config, `_refused` keeps `_refit` from asking for that zoom
        again at each tick, and the log says so once. When 1x is refused too, this
        raises as it used to (POWER tells it), after unsubscribing what `__init__`
        subscribed."""
        if self._window is not None:
            return
        self._hold, self._dpi = self._placement()
        self._zoom = self._fitting(zoom_of(self._config.get("overlay.zoom", 1)))
        x, y = self._hold.x, self._hold.y  # until the first tick, which knows its size
        scale = self._dpi * self._zoom
        try:
            self._bitmap_rows = self._tall()
            self._window = LayeredWindow(
                x, y, int(round(W * scale)), int(round(self._bitmap_rows * scale))
            )
        except OSError as exc:
            if self._zoom == 1:
                self._drop_listeners()
                raise
            self._refused = self._zoom
            try:
                self._window = LayeredWindow(
                    x, y, int(round(W * self._dpi)), int(round(self._bitmap_rows * self._dpi))
                )
            except OSError:
                self._drop_listeners()
                raise
            log.warning("overlay: no zoom of %g: %s", self._refused, exc)
            self._zoom = 1
        self._scale = scale = self._dpi * self._zoom
        self._canvas = GdipCanvas(
            W, self._bitmap_rows, scale, buffer=self._window.bits, stride=self._window.stride
        )
        self._window.on_mouse = self._on_mouse
        self._timer = _Tick(self._on_tick)
        self._window.show()
        self._window_shown = True
        self._timer.Start(self._interval_ms)
        log.info("overlay shown at (%d, %d) scale %.2f", x, y, scale)

    def set_participants(self, participants):
        """Replace the participant rows (realtime layer feeds this)."""
        self._participants = list(participants)
        for tracker in (self._tracker, self._replay_tracker):
            if tracker is not None:
                tracker.set_participants(self._participants)

    def add_event(self, kind: str, text: str, replay: bool = False):
        """Append a Game.log event (helpers.gamelog) to the event line; one of a capture
        (`replay`) to its own, while it plays."""
        t = time.perf_counter() - self._started_at if self._started_at is not None else 0.0
        tracker = self._replay_tracker if replay else self._tracker
        if tracker is not None:
            tracker.add_event(kind, text, t)

    def add_chat(self, message: dict):
        """A message of the group, or one of mine: {"handle", "text", "own", "lost"}.
        One that comes before the game's first frame is as old then as it is."""
        now = time.perf_counter()
        if self._started_at is None:
            self._started_at = now
        for tracker in (self._tracker, self._replay_tracker):
            if tracker is not None:
                tracker.add_chat(message["handle"], message["text"], now - self._started_at, message["own"], message["lost"])

    def stop(self):
        if self._box is not None:
            self._box.close()
        if self._timer is not None:
            self._timer.Stop()
            self._timer = None
        if self._window is not None:
            self._canvas.close()
            self._window.destroy()
            self._window = None
            self._canvas = None
        self._drop_listeners()

    def _drop_listeners(self):
        """Unsubscribe what `__init__` subscribed. `stop()` does it when the overlay
        goes away; a `show()` that could not begin (2026-12-26, review item 329.3)
        does it too, so the bus delivers to nobody."""
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None
        if self._status_subscription is not None:
            self._bus.unsubscribe(self._status_subscription)
            self._status_subscription = None
        if self._playback_subscription is not None:
            self._bus.unsubscribe(self._playback_subscription)
            self._playback_subscription = None
        if self._atlas_subscription is not None:
            self._bus.unsubscribe(self._atlas_subscription)
            self._atlas_subscription = None
        if self._point_subscription is not None:
            self._bus.unsubscribe(self._point_subscription)
            self._point_subscription = None

    # -- placement -----------------------------------------------------------

    def _placement(self):
        """(hold, Windows' own scale): the corner of `overlay.position`, or the
        bottom right of the primary display's work area."""
        display = None
        for index in range(wx.Display.GetCount()):
            candidate = wx.Display(index)
            if candidate.IsPrimary():
                display = candidate
                break
        if display is None:
            display = wx.Display(0)
        client = display.GetClientArea()
        scale = float(display.GetScaleFactor() or 1)
        position = str(self._config.get("overlay.position", "auto")).strip()
        hold = parse(position)
        if hold is None:
            if position not in ("auto", ""):
                log.warning("invalid overlay.position %r, using auto", position)
            hold = Hold(client.GetRight() - DEFAULT_MARGIN_PX, client.GetBottom() - DEFAULT_MARGIN_PX, "br")
        return hold, scale

    def _room(self):
        """What the layout takes up at most, at 1x."""
        width, rows = (CW, CHMAX) if self._compact else (W, HMAX)
        if getattr(self._orders(), "role", ""):
            rows += ORDERS_H
        if self._spots is not None and (self._spots.chosen is not None or (self._seen is not None and way_height(self._seen))):
            rows += WAY_H
        if self._map_open():
            rows += MAP_H[width]
        return width * self._dpi, rows * self._dpi

    def _map_open(self) -> bool:
        return bool(self._config.get("overlay.map", False))

    def _tall(self) -> int:
        """The height of the bitmap that is needed: the map's is taken only while it is open."""
        return BITMAP_H + (max(MAP_H.values()) if self._map_open() else 0)

    def _monitor(self):
        """The monitor where the overlay is held; the nearest one when that is gone."""
        if self._hold is None:  # placed by nobody: where its window is
            self._hold = Hold(*self._window.rect()[:2])
        return self._input.monitor(self._hold.inside(self._room()))

    def _fitting(self, zoom) -> float:
        """The largest zoom up to that one with which the layout's tallest panel fits
        the monitor."""
        return fitting(zoom, self._room(), self._monitor())

    def _hold_corner(self):
        """A place saved as `x,y` is where an older version had the top left of its
        panel. From the first zoom or change of layout the nearest corner of that panel
        holds it, and is saved: in the game it does not move now, and grows from there.
        The panel is the game's, with the pilots there are, also while what shows is the
        telemetry's state or the main menu, which are lower. A place whose monitor is
        away is left as it is, for when it is back."""
        if self._hold is None or self._hold.corner:
            return
        monitor, room = self._monitor(), self._room()
        if not hit(monitor, *self._hold.inside(room)):
            return
        game = PanelState()
        game.view, game.participants, game.events = self._view(), self._participants, ()
        game.orders = self._orders()
        tall = settled_height(game, self._compact) * self._dpi
        self._hold = nearest((self._hold.x, self._hold.y, round(room[0]), round(tall)), monitor)
        self._config.set("overlay.position", self._hold.text())
        self._drawn = None

    def _present(self, rows, settled, width):
        """Show `rows` of the bitmap where the corner says. While Alt+Shift holds it
        (`_stay`) it is where it was, whatever its panel, so that no button goes from
        under the mouse before the click; during a drag the cursor says, and after a
        click on a button the button. Dropped, or let go, the corner says again."""
        scale = self._scale
        self._rows = rows
        self._size = int(round(width * scale)), int(round(settled * scale))
        monitor = self._monitor()
        if self._dragging:
            at = None
        elif self._pin is not None and self._pin[0] in self._buttons():
            at = self._under_the_mouse()  # the telemetry's panel has no CHAT
        elif self._stay:
            at = None  # held and not dropped yet: it stays where it is, whatever its panel
        else:
            at = top_left(self._hold, self._size, int(round(rows * scale)), monitor)
        self._screen = monitor
        self._window.present(int(rows * scale) + 1, self._size[0], at=at)

    def _buttons(self) -> dict:
        """{name: (x, y, w, h)} of the grabbed overlay's buttons, in logical pixels."""
        width = CW if self._compact else W
        minus, number, plus = zoom_button_rects(width, self._rows)
        chat = {"chat": chat_button_rect(width, self._rows)} if self._chat_marked else {}
        planet = {"map": map_button_rect(width, self._rows, self._chat_marked)} if self._map_marked else {}
        locate = {"locate": locate_button_rect(width, self._rows, self._chat_marked), "save": save_button_rect(width, self._rows, self._chat_marked)} if self._map_marked and self._spots is not None else {}
        return {"minus": minus, "number": number, "plus": plus, "view": view_button_rect(width, self._rows),
                "layout": mode_button_rect(width, self._rows), **chat, **planet, **locate, **self._map_buttons(width)}

    def _map_buttons(self, width) -> dict:
        if self._map is None or not self._map_marked or not self._map.buttons:
            return {}
        top = map_top(self._seen, self._compact)
        return {name: (x, top + y, w, h) for name, (x, y, w, h) in button_rects(self._map, width).items()}

    def _on_the_map(self, x, y):
        """Where on the map a point of the window is, from 0 to 1 across and down, or None."""
        if self._map is None or not self._map.body or not self._map_marked:
            return None
        wide, tall = MAP_SIZE[CW if self._compact else W]
        across = (x / self._scale - LEFT) / wide
        down = (y / self._scale - map_top(self._seen, self._compact) - DOWN) / tall
        return (across, down) if 0 <= across < 1 and 0 <= down < 1 else None

    def _under_the_mouse(self):
        """Where the window goes for the button that was clicked to stay under the
        mouse, whatever the size it has now: clicked again it does the same, and no
        click lands on another button, nor in the game."""
        name, (across, down), (x, y) = self._pin
        bx, by, bw, bh = self._buttons()[name]
        s = self._scale
        left = int(round(x - (bx + across * bw) * s))
        top = int(round(y - (by + down * bh) * s))
        # The rounding of the button's rect and of the point inside it do not agree
        # at 1.25x, 1.5x and so on: the point stays inside the pixels that `hit`
        # counts as the button's, from ceil(start * scale) to ceil((start + size) *
        # scale) - 1, so the next click still lands on it (review item 312).
        cx = min(max(x - left, math.ceil(bx * s)), math.ceil((bx + bw) * s) - 1)
        cy = min(max(y - top, math.ceil(by * s)), math.ceil((by + bh) * s) - 1)
        return x - cx, y - cy

    def _marks(self, live: bool):
        """What the buttons say of the zoom, and whether CHAT and MAP are two of them, or
        None when the overlay is not grabbed. Both are of the game's own panel only."""
        self._chat_marked, self._map_marked = live and self._box is not None, live
        return Grab(self._zoom, self._fitting(STEPS[-1]), self._chat_marked, self._map_marked, self._map_marked and self._spots is not None) if self._grabbing else None

    def _refit(self):
        """Take the layout, the zoom and the map of the config, where SETTINGS and the
        overlay's buttons only save them, and look at the monitor again, which may have
        gone or changed under a panel that is still. The window stays, with all that the
        overlay knows: only its bitmap is another one. If Windows does not give it, the
        size does not change, and the map does not open."""
        compact, asked = bool(self._config.get("overlay.compact", False)), zoom_of(self._config.get("overlay.zoom", 1))
        if compact != self._compact:
            self._change_layout(compact)
        if asked != 1:
            self._hold_corner()
        if self._monitor() != self._screen:
            self._drawn = None
        zoom, rows = self._fitting(asked), self._tall()
        if zoom == self._zoom and rows == self._bitmap_rows:
            self._refused = None
            return
        if zoom == self._refused and rows == self._bitmap_rows:
            return  # said already
        scale = self._dpi * zoom
        try:
            self._window.resize(int(round(W * scale)), int(round(rows * scale)))
        except OSError as exc:
            if rows > self._bitmap_rows:
                log.warning("overlay: no room for the map: %s", exc)
                self._config.set("overlay.map", False)
                return
            self._refused = zoom
            log.warning("overlay: no zoom of %g: %s", zoom, exc)
            return
        self._canvas.resize(scale, self._window.bits, self._window.stride, rows)
        self._zoom, self._scale, self._refused, self._bitmap_rows = zoom, scale, None, rows
        self._drawn = None  # the new bitmap is empty

    # -- bus callback (worker thread -> wx main thread) ------------------------

    def _on_frame_message(self, message):
        wx.CallAfter(self._on_frame, message.content)

    def _on_status_message(self, message):
        wx.CallAfter(self._on_status, message.content)

    def _on_playback_message(self, message):
        wx.CallAfter(self._on_playback, message.content)

    def _on_atlas_message(self, message):
        wx.CallAfter(self._on_atlas, message.content)

    def _my_meeting(self):
        return self._meeting.meet if self._meeting is not None else None

    def _on_point_message(self, message):
        wx.CallAfter(self._on_point, message.content)

    def _on_point(self, reading: dict):
        """A `/showlocation`: what the map said of the one before is over."""
        whereabouts = self._replay_whereabouts if reading.get(REPLAY_KEY) else self._whereabouts
        if whereabouts is None:
            return  # one of a capture that has stopped
        whereabouts.heard(reading)
        self._hand.say("")

    def _on_atlas(self, says: dict):
        """What the keeper of the atlas is at: the map says it while it has none."""
        self._atlas_says = says or {}

    def _on_playback(self, status: dict):
        """Keep the capture player's state. Stopping takes the replay off the
        screen at once; the live telemetry, or its status, follows."""
        if (status or {}).get("state") == "stopped":
            self._playback = None
            self._replay_tracker = self._replay_whereabouts = None  # the live ones were never touched
            if self._state is not None and self._state.replay:
                self._state = None
                self._last_sequence = None
            return
        self._playback = status

    def _on_status(self, status: dict):
        """Keep the latest telemetry status. A retry ("connecting" right after
        an error) keeps the error: the client retries every few seconds, and
        the error is what the player needs to read."""
        if (status or {}).get("state") == "connecting" and (self._status or {}).get("state") == "error":
            return
        self._status = status

    def _on_frame(self, frame: dict):
        """Track every frame; only drawing stays on the tick (item 11)."""
        now = time.perf_counter()
        if self._started_at is None:
            self._started_at = now
        sequence = (frame.get("header") or {}).get("sequence")
        if sequence is not None and sequence == self._last_sequence:
            return  # the same frame delivered twice
        self._last_sequence = sequence
        self._last_frame_at = now
        tracker = self._tracker
        if frame.get(REPLAY_KEY):
            if self._replay_tracker is None:
                self._replay_whereabouts = Whereabouts(Known(self._turns))
                self._replay_tracker = Tracker(places=self._places, meeting=self._my_meeting, exact=self._replay_whereabouts.place)
                self._replay_tracker.set_participants(self._participants)
                # Play makes a new tracker, which knows nothing of what was said a
                # second before: give it the messages there are, so the talk goes on
                # showing through the capture (review item 309).
                for at, handle, text, own, lost in self._tracker.chat():
                    self._replay_tracker.add_chat(handle, text, at, own, lost)
            tracker = self._replay_tracker
        self._state = tracker.update(frame, now - self._started_at)
        if self._window is not None and not self._window_shown:
            self._window.show()
            self._window_shown = True

    # -- redraw loop ------------------------------------------------------------

    def _on_tick(self, _evt=None):
        """Redraw loop tick. The event argument is optional: the ownerless
        _Tick calls the callback with no arguments (wx calls Notify with
        none too), so requiring it would raise on every tick."""
        if self._window is None:
            return
        self._poll_grab()
        if not self._dragging:
            self._refit()
        now = time.perf_counter()
        # A replay is held while its capture plays or is paused: a pause, or a
        # gap in the capture, is not the game going quiet.
        replaying = self._playback is not None and self._state is not None and self._state.replay
        # Nor does it leave a line that is being written: closed there, the rest of the
        # sentence would go to the game, each letter a key.
        box = self._box
        held = replaying or (box is not None and box.writing)
        if self._state is None or (now - self._last_frame_at > STALE_AFTER_S and not held):
            # No live data: show the telemetry status, never the last frame
            # as if it were live and never an empty window.
            self._draw_status()
            return
        if not self._window_shown:
            self._window.show()
            self._window_shown = True
        state = self._state
        # The tick's own time, so blink and pulse keep running between frames.
        state.t = now - self._started_at
        state.replay_speed = float(self._playback.get("speed") or 1.0) if replaying else 1.0
        state.replay_paused = replaying and self._playback.get("state") == "paused"
        # The messages ride on the state at each tick too, as the time, the speed and
        # the pause do: while the capture is paused no frame comes, and a message
        # that arrives would not show until Play goes on (review item 309). Each
        # shows once after Stop: the state is the one tracker's, never both.
        state.chat = (self._replay_tracker if state.replay else self._tracker).chat()
        state.install = self._install_name(now)  # LIVE in `LIVE · MENU`
        said = self._log()  # while a capture plays, what it said then (AppServices)
        state.helmet = said["helmet"] if said else None
        state.view = self._view()
        # The time of day, for the contract's time left (none in a capture
        # played days later), and the switch of the balance, which is the
        # player's own business and never leaves the PC.
        state.wall = None if replaying else unix_time()
        state.show_balance = bool(self._config.get("overlay.balance", True))
        state.disc = self._disc(state)
        state.way = self._way(state)
        state.map = self._map = self._look_at_the_map(state)
        state.orders = self._orders()
        state.orders_keys = combination(orders_key(self._config)) if orders_height(state) else ""
        opens, self._asked = self._asked and not box.writing and not self._dragging, False
        state.writing = opens or (box is not None and box.writing)
        state.chat_note = box.note if box is not None else ""
        self._seen = state
        marks = self._marks(live=True)
        drawn = ("live", self._compact, marks)
        if self._drawn != drawn:
            # Back from the status panel, or another layout or grab state:
            # the bitmap does not hold this panel, so draw it even when its
            # values did not change.
            self._drawn = drawn
            self._changes = Changes(self._compact)
        if not self._changes.visible(state):
            return
        self._canvas.begin()
        if self._compact:
            compact_panel(self._canvas, state, grab=marks)
            rows, width = compact_height(state), CW
        else:
            panel(self._canvas, state, grab=marks)
            rows, width = height(state), W
        self._canvas.end()
        # Present only the part of the bitmap in use (the panel grows with
        # participants and event lines; the compact layout is narrower).
        self._present(rows, settled_height(state, self._compact), width)
        if opens:  # its frame is drawn: the words go over it
            group = current_group(self._config)
            whose = (group.id, group.name) if group is not None else ("", DEFAULT_GROUP_NAME)
            box.open(self._words_rect(), self._scale, *whose)
        elif state.writing:
            box.place(self._words_rect(), self._scale)

    def _disc(self, state):
        """The planet of the jump's destination, in the pixels of this screen, when there is
        one to draw; it comes some redraws after it is asked."""
        spot = state.jump.spot if state.jump is not None and not self._compact else None
        return self._globes.of(state.places, spot.body, round(DISC_SIZE * self._scale)) if spot is not None else None

    def _way(self, state):
        """What there is to say of the way back to a saved spot, or None: a capture is of
        another moment, and at the menu one is nowhere."""
        if self._spots is None or state.replay or not in_game(state):
            return None
        return self._spots.line(state.here.body if state.here is not None else "", state.jump is not None)

    def _space_map(self, state) -> bool:
        """Whether the map is the system's: in space, unless the player asked for the other. Arriving
        somewhere else, it is by where one is again."""
        on = state.here.body if state.here is not None else state.system
        if on != self._was_on:
            self._was_on, self._in_space = on, None
        return self._in_space if self._in_space is not None else state.here is None and state.places is not None and has(state.places.atlas, state.system)

    def _look_at_the_map(self, state):
        """The map as it is drawn, or None while it is closed. Until the picture of what it
        has to show is there, it is drawn in the frame of the last one that is, with the marks
        where they are now: so it goes with the mouse in a drag, some hundredths behind."""
        was = self._map
        if not self._map_open():
            if was is not None:
                self._maps.close()
            return None
        if self._spots is not None and state.places is not None and not state.replay:
            back = self._spots.chosen
            state.saved, state.back = self._spots.marks(state.places.atlas), back.ident if back is not None else None
            state.space_saved = self._spots.in_space(state.system)
            state.sharing = self._shared is not None
        told = self._shared.said if self._shared is not None else ""  # what came of the last SHARE, for a moment
        told = told or ("" if state.replay else self._whereabouts.said)  # ... or what the last reading taught
        if self._space_map(state):
            if not isinstance(was, SystemShown):
                self._maps.close()
            shown = self._space.look(state)
            shown = shown._replace(hint=told) if told else shown
            return shown._replace(buttons=self._space.buttons(state, shown)) if self._grabbing else shown
        was = None if isinstance(was, SystemShown) else was
        shown = self._hand.look(state, self._planet)
        shown = shown._replace(hint=told) if told else shown
        if self._grabbing:
            shown = shown._replace(buttons=self._hand.buttons(state, shown, self._meeting))
        if not shown.body:
            return shown._replace(note=self._no_atlas() or shown.note) if state.places is None else shown
        self._planet = shown.body
        size = tuple(round(side * self._scale) for side in MAP_SIZE[CW if self._compact else W])
        frame, picture = self._maps.nearest(state.places, shown.body, shown.frame, size)
        if picture is None and was is not None and was.picture is not None and was.body == shown.body:
            frame, picture = was.frame, was.picture  # in another size, until there is one in this
        shown = shown._replace(frame=frame, picture=picture)
        atlas = state.places.atlas
        build = atlas.bodies[shown.body].build
        return shown if build == atlas.build else shown._replace(title=f"{shown.title} - places of {build}")

    def _no_atlas(self) -> str:
        """Why there is no map, from what the keeper of the atlas said last; "" when nothing."""
        says = self._atlas_says.get("state")
        if says == "making":
            return "Reading the planets of the game's files\u2026"
        if says == "failed":
            return f"The game's files could not be read: {self._atlas_says.get('reason') or 'no reason given'}"
        return "No game is known yet: SETTINGS \u203a GAME" if says == "none" else ""

    def _words_rect(self):
        """Where the words being written go, on the screen."""
        x, y, w, h = box_rect(self._state, self._compact)
        s, (left, top) = self._scale, self._window.rect()[:2]
        return round(left + x * s), round(top + y * s), round(w * s), round(h * s)

    def _install_name(self, now: float) -> str:
        """The install in use, looked up at the first call and then at most
        every INSTALL_EVERY_S; "" when no install is configured."""
        if self._install_at is None or not 0 <= now - self._install_at < INSTALL_EVERY_S:
            self._install_at = now
            active = self._environment.active()
            self._install = active[0] if active else ""
        return self._install

    def _view(self) -> str:
        """PVE or PVP, as the config says now, in any letter case, as SETTINGS
        reads it: SETTINGS and the overlay's own button only save it."""
        return PVP if str(self._config.get("overlay.mode")).lower() == PVP else PVE

    def _draw_status(self):
        """Draw the telemetry status panel, only when what it shows changed. There is
        no game to write from: a line that was open (a capture has stopped) closes. Nor is
        there a map: its pictures are 25 MB that nobody looks at."""
        self._asked = False
        if self._box is not None:
            self._box.close()
        if self._map is not None:
            self._map = None
            self._maps.close()
        view, marks = self._view(), self._marks(live=False)
        drawn = ("status", telemetry_status_lines(self._status), self._compact, marks, view)
        if drawn == self._drawn:
            return
        self._drawn = drawn
        width = CW if self._compact else W
        self._canvas.begin()
        status_panel(self._canvas, self._status, width=width, grab=marks, view=view)
        self._canvas.end()
        if not self._window_shown:
            self._window.show()
            self._window_shown = True
        rows = status_height(self._status, width)
        self._present(rows, rows, width)

    # -- grab, drag and the layout switch (wx main thread) ----------------------

    def _poll_grab(self):
        """Alt+Shift held over the window grabs it; letting go, or the cursor
        leaving, releases it, never in the middle of a drag.

        While grabbed the poll runs every FAST_POLL_MS and drives the drag
        itself, so it needs none of the window's mouse messages: a new press
        of the primary button starts it, the cursor moves it, the release
        ends it. A button already held when the grab began starts nothing."""
        pressed = self._input.button()
        if self._map_held is not None:
            self._follow_on_the_map(pressed)
        if self._dragging and not pressed:
            # The release never reached the window (another process took the
            # mouse, a desktop switch): end the drag as the release would.
            self._end_drag(release=True)
        elif self._dragging:
            self._follow_cursor()
        alt, shift = self._input.keys()
        grab = wants_grab(alt, shift, self._input.cursor(), self._window.rect(), self._dragging or self._map_held is not None)
        if grab != self._grabbing:
            self._grabbing = grab
            self._stay = grab  # held: it stays where it is until dropped or let go
            self._window.set_click_through(not grab)
            self._window.grab_cursor = grab
            self._pin = None  # let go, it is back at its corner
            self._drawn = None  # draw or remove the grab marks now
        if self._grabbing and not self._dragging and self._map_held is None and pressed and not self._pressed:
            self._start_polled_drag()
        self._pressed = pressed
        if not pressed:
            self._used = False
        self._poll_keys(alt and shift)

    def _poll_keys(self, both: bool):
        """With Alt+Shift down (`both`), the chat's key going down asks for the line to
        write in, and the map's opens or closes it; and look after the line that is open.
        While any of this may happen the poll is a fast one: a key is down for less than
        a redraw."""
        vk = None
        if self._box is not None:
            self._box.tick()
            vk = CHAT_KEYS.get(str(self._config.get("overlay.chat_key", "insert")).lower())
        down = vk is not None and self._input.key(vk)
        if down and both and not self._key_was:
            self._asked = True
        self._key_was = down
        map_vk = CHAT_KEYS.get(map_key(self._config))
        down = map_vk is not None and self._input.key(map_vk)
        if down and both and not self._map_key_was:
            self._toggle_map()
        self._map_key_was = down
        fast = self._grabbing or (both and (vk is not None or map_vk is not None)) or (self._box is not None and self._box.writing)
        if fast != self._fast:
            self._fast = fast
            if self._timer is not None:
                self._timer.Start(FAST_POLL_MS if fast else self._interval_ms)

    def _toggle_map(self):
        """Open the map, or close it. Opened, the corner decides at once where the overlay goes,
        also while it is held: with its top where it was, the map would open below the screen.
        Closed, a held overlay stays where it is, with its button under the mouse: from its
        corner it would leave the mouse outside, and the next click would be the game's."""
        opens = not self._map_open()
        self._config.set("overlay.map", opens)
        self._stay = self._grabbing and not opens
        if opens:
            self._pin = None
        self._drawn = None

    def _ask_for_the_box(self):
        self._asked = True

    def _start_polled_drag(self):
        """A press the poll saw while grabbed, and no message told of: a click
        on a button, or a drag from where the cursor holds the window. No
        capture is taken, the poll moves the window."""
        cx, cy = self._input.cursor()
        left, top, _w, _h = self._window.rect()
        offset = (cx - left, cy - top)
        if self._click_button(*offset) or self._hold_the_map(*offset):
            return
        self._drag_offset, self._drag_from = offset, (cx, cy)
        self._dragging, self._moved = True, False

    def _click_button(self, x, y) -> bool:
        """Do what the button under (x, y), in client pixels, says; False when
        there is none there. One press does it once, whoever sees it first. The
        zoom's number is there too, and does nothing."""
        s = self._scale
        for name, (bx, by, bw, bh) in self._buttons().items():
            if not hit((bx * s, by * s, bw * s, bh * s), x, y):
                continue
            if not self._used:
                self._used = True
                left, top = self._window.rect()[:2]
                self._pin = name, ((x / s - bx) / bw, (y / s - by) / bh), (left + x, top + y)
                if name.startswith("map_"):
                    self._pin = None  # the map's change with what it shows, and the window does not
                    self._press_on_the_map(name)
                else:
                    {"view": self._toggle_view, "layout": self._toggle_compact, "minus": lambda: self._step_zoom(False),
                     "plus": lambda: self._step_zoom(True), "number": lambda: None, "chat": self._ask_for_the_box,
                     "map": self._toggle_map, "locate": lambda: self._spots.ask(patient=True), "save": lambda: self._spots.save(patient=True)}[name]()
            return True
        return False

    def _press_on_the_map(self, name):
        """Do what that button of the map says. One that is dim does nothing: there is no step
        beyond the last, and the meeting refuses out of a group."""
        hand, shown, places = self._hand, self._map, self._seen.places
        if isinstance(shown, SystemShown):
            space = self._space
            {"map_auto": space.let_go, "map_minus": lambda: space.nearer(self._seen, shown, False), "map_plus": lambda: space.nearer(self._seen, shown, True),
             "map_space": self._to_the_planet, "map_back": self._go_back, "map_share": self._share, "map_forget": self._forget}[name]()
            return
        {"map_prev": lambda: hand.turn(places.atlas, shown, -1), "map_next": lambda: hand.turn(places.atlas, shown, 1), "map_auto": hand.let_go,
         "map_minus": lambda: hand.nearer(shown, False), "map_plus": lambda: hand.nearer(shown, True),
         "map_meet": lambda: self._meeting.set(hand.picked), "map_here": lambda: hand.say(self._whereabouts.i_am_at(places, hand.picked.km)),
         "map_back": self._go_back, "map_share": self._share, "map_forget": self._forget, "map_space": lambda: setattr(self, "_in_space", True)}[name]()

    def _to_the_planet(self):
        """From the system's map to the planet's: the one that is picked, else the one it chooses."""
        if self._space.body:
            self._hand.show(self._space.body)
        self._in_space = False

    def _hand_of_the_map(self):
        return self._space if isinstance(self._map, SystemShown) else self._hand

    def _go_back(self):
        """The saved spot that is picked: back to it, or no more."""
        ident, back = self._hand_of_the_map().saved(self._seen), self._spots.chosen
        if back is not None and back.ident == ident:
            self._spots.halt()
        else:
            self._spots.go(ident)

    def _share(self):
        """The saved spot that is picked: for the others too, or no more."""
        self._shared.toggle(self._hand_of_the_map().saved(self._seen))

    def _forget(self):
        hand = self._hand_of_the_map()
        ident = hand.saved(self._seen)
        saved = self._spots.find(ident) if self._shared is not None else None
        self._spots.forget(ident)
        if saved is not None:
            self._shared.forgotten(saved)
        hand.unpick()

    def _hold_the_map(self, x, y) -> bool:
        """A press on the map, in client pixels, holds it: moved, it goes with the mouse, and let
        go where it was pressed it is a click on a place. False anywhere else."""
        if self._on_the_map(x, y) is None:
            return False
        left, top = self._window.rect()[:2]
        self._map_held = left + x, top + y
        self._hand_of_the_map().hold(self._map)
        self._moved = False
        return True

    def _follow_on_the_map(self, pressed: bool):
        cursor, (x, y) = self._input.cursor(), self._map_held
        wide, tall = (side * self._scale for side in MAP_SIZE[CW if self._compact else W])
        if pressed and (self._moved or is_drag((x, y), cursor)):
            self._moved = True
            self._hand_of_the_map().drag((cursor[0] - x) / wide, (cursor[1] - y) / tall)
        if not pressed:
            self._map_held = None
            self._hand_of_the_map().drop()
            left, top = self._window.rect()[:2]
            at = self._on_the_map(x - left, y - top)
            if not self._moved and at is not None:
                self._hand_of_the_map().pick(self._seen, self._map, *at, MAP_SIZE[CW if self._compact else W])

    def _step_zoom(self, up: bool):
        """One step from the zoom that it has, not from one that did not fit."""
        zoom = step(self._zoom, up)
        if zoom != self._zoom and self._fitting(zoom) == zoom:
            self._config.set("overlay.zoom", zoom)

    def _toggle_view(self):
        self._config.set("overlay.mode", PVE if self._view() == PVP else PVP)

    def _follow_cursor(self):
        """Move the window under the cursor, keeping the grab offset, on screen. While
        the mouse is where it was pressed this is a click, which moves nothing: after a
        click on `+` the overlay may be partly outside the screen."""
        cursor = self._input.cursor()
        if not self._moved:
            if not is_drag(self._drag_from, cursor):
                return
            self._moved, self._pin = True, None
            if self._box is not None:
                self._box.close()
        self._window.move(*drag_position(cursor, self._drag_offset, self._size, self._input.bounds()))

    def _on_mouse(self, kind: str, x: int, y: int):
        """Mouse on the grabbed window, in client pixels: a click on a button
        does what it says, a click anywhere else starts a drag."""
        if kind in ("nearer", "farther"):
            if self._grabbing and self._on_the_map(x, y) is not None:
                if isinstance(self._map, SystemShown):
                    self._space.nearer(self._seen, self._map, kind == "nearer")
                else:
                    self._hand.nearer(self._map, kind == "nearer")
        elif kind == "down":
            if self._dragging:
                return  # the poll saw the press first and drags already: keep its offset
            # This press is the message's: the next poll must not start a drag for
            # it too (a mode-button click, a capture refused below).
            self._pressed = True
            alt, shift = self._input.keys()
            if not (alt and shift):
                # Alt+Shift was let go less than one tick ago and the grab
                # poll has not run yet: the window still takes the mouse.
                # This late click is dropped and the grab released, so
                # later clicks reach the game (review items 42 and 50).
                self._poll_grab()
                return
            if self._used or self._map_held is not None or self._click_button(x, y) or self._hold_the_map(x, y):
                return
            left, top = self._window.rect()[:2]
            self._drag_offset, self._drag_from = (x, y), (left + x, top + y)
            self._window.capture(True)
            self._dragging, self._moved = True, False  # only once the window holds the mouse
        elif kind == "move" and self._dragging:
            self._follow_cursor()
        elif kind in ("up", "lost") and self._dragging:
            self._end_drag(release=kind == "up")

    def _end_drag(self, release: bool):
        """Drop: stop dragging, free the mouse when asked, and hold the overlay by its
        nearest corner from there: the next tick puts it in its place, whole, at the
        size that fits that screen, also with Alt+Shift still down. A click that moved
        nothing leaves it where it is, and has no place to save (review item 45). Not
        dragging before releasing: ReleaseCapture sends "lost" at once."""
        self._dragging = False
        if release:
            self._window.capture(False)
        if self._moved:
            left, top, _w, _h = self._window.rect()
            width, tall = self._size
            self._hold = nearest((left, top, width, tall), self._input.monitor((left + width // 2, top + tall // 2)))
            self._config.set("overlay.position", self._hold.text())
            self._stay = False
        self._drawn = None

    def _toggle_compact(self):
        self._change_layout(not self._compact)
        self._config.set("overlay.compact", self._compact)

    def _change_layout(self, compact: bool):
        """Another size, held by the same corner."""
        self._hold_corner()
        self._compact = compact
        self._drawn = None  # redraw now, in the other layout
