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

Configuration (src/config.json.template):

    overlay.enabled     create the overlay at startup (default true)
    overlay.position    "auto" (bottom-right of the primary display) or
                        "x,y" in physical pixels
    overlay.refresh_hz  redraw rate cap, 1..30 (default 10)
"""

import logging
import time

import wx

from ..core.channels import FRAME_CHANNEL, STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from .canvas import GdipCanvas
from .layered_window import LayeredWindow
from .panel import (
    HMAX,
    W,
    Changes,
    height,
    panel,
    status_height,
    status_panel,
    telemetry_status_lines,
)
from .state import Tracker

log = logging.getLogger(__name__)

DEFAULT_MARGIN_PX = 24

# A frame older than this is stale: show the telemetry status until one arrives.
STALE_AFTER_S = 4.0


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
    """Owns the overlay window; one instance per application."""

    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._tracker = Tracker()
        self._changes = Changes()
        self._state = None            # latest PanelState, main thread only
        self._last_sequence = None    # duplicate-delivery key (header.sequence)
        self._started_at = None       # perf_counter of the first frame
        self._last_frame_at = None    # perf_counter of the last frame
        self._window = None
        self._canvas = None
        self._scale = 1.0
        self._timer = None
        self._window_shown = False
        self._status = None           # latest telemetry status (a retry keeps the last error)
        self._drawn_status = None     # status lines on screen; None while the live panel is
        hz = int(self._config.get("overlay.refresh_hz", 10))
        self._interval_ms = max(10, int(1000 / max(1, min(30, hz))) - 4)
        self._subscription = bus.subscribe(FRAME_CHANNEL, self._on_frame_message)
        self._status_subscription = bus.subscribe(STATUS_CHANNEL, self._on_status_message)

    # -- lifecycle -----------------------------------------------------------

    def show(self):
        """Create and show the window. Safe to call once per instance."""
        if self._window is not None:
            return
        x, y, scale = self._placement()
        self._scale = scale
        self._window = LayeredWindow(
            x, y, int(round(W * scale)), int(round(HMAX * scale))
        )
        self._canvas = GdipCanvas(
            W, HMAX, scale, buffer=self._window.bits, stride=self._window.stride
        )
        self._timer = _Tick(self._on_tick)
        self._window.show()
        self._window_shown = True
        self._timer.Start(self._interval_ms)
        log.info("overlay shown at (%d, %d) scale %.2f", x, y, scale)

    def set_participants(self, participants):
        """Replace the participant rows (realtime layer feeds this)."""
        self._tracker.set_participants(list(participants))

    def add_event(self, kind: str, text: str):
        """Append a Game.log event (helpers.gamelog) to the event line."""
        t = time.perf_counter() - self._started_at if self._started_at is not None else 0.0
        self._tracker.add_event(kind, text, t)

    def stop(self):
        if self._timer is not None:
            self._timer.Stop()
            self._timer = None
        if self._window is not None:
            self._window.destroy()
            self._window = None
            self._canvas = None
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None
        if self._status_subscription is not None:
            self._bus.unsubscribe(self._status_subscription)
            self._status_subscription = None

    # -- placement -----------------------------------------------------------

    def _placement(self):
        """Return (x, y, scale) in physical pixels for the configured position."""
        position = str(self._config.get("overlay.position", "auto")).strip()
        display = None
        for index in range(wx.Display.GetCount()):
            candidate = wx.Display(index)
            if candidate.IsPrimary():
                display = candidate
                break
        if display is None:
            display = wx.Display(0)
        client = display.GetClientArea()
        scale = 1.0
        try:
            factor = display.GetContentScaleFactor()
            if factor:
                scale = float(factor)
        except Exception:
            pass
        width = int(round(W * scale))
        window_height = int(round(HMAX * scale))
        if position == "auto" or not position:
            x = client.GetRight() - width - DEFAULT_MARGIN_PX
            y = client.GetBottom() - window_height - DEFAULT_MARGIN_PX
        else:
            try:
                x_text, y_text = position.split(",")
                x, y = int(x_text), int(y_text)
            except ValueError:
                log.warning("invalid overlay.position %r, using auto", position)
                x = client.GetRight() - width - DEFAULT_MARGIN_PX
                y = client.GetBottom() - window_height - DEFAULT_MARGIN_PX
        return max(0, x), max(0, y), scale

    # -- bus callback (worker thread -> wx main thread) ------------------------

    def _on_frame_message(self, message):
        wx.CallAfter(self._on_frame, message.content)

    def _on_status_message(self, message):
        wx.CallAfter(self._on_status, message.content)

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
        self._state = self._tracker.update(frame, now - self._started_at)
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
        now = time.perf_counter()
        if self._state is None or now - self._last_frame_at > STALE_AFTER_S:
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
        if self._drawn_status is not None:
            # Back from the status panel: the bitmap no longer holds the live
            # panel, so draw it even when its values did not change.
            self._drawn_status = None
            self._changes = Changes()
        if not self._changes.visible(state):
            return
        self._canvas.begin()
        panel(self._canvas, state)
        self._canvas.end()
        # Present only the part of the bitmap in use (the panel grows with
        # participants and event lines).
        self._window.present(int(height(state) * self._scale) + 1)

    def _draw_status(self):
        """Draw the telemetry status panel, only when what it says changed."""
        lines = telemetry_status_lines(self._status)
        if lines == self._drawn_status:
            return
        self._drawn_status = lines
        self._canvas.begin()
        status_panel(self._canvas, self._status)
        self._canvas.end()
        if not self._window_shown:
            self._window.show()
            self._window_shown = True
        self._window.present(int(status_height(self._status) * self._scale) + 1)