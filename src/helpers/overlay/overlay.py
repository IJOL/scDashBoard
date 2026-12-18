"""The in-game overlay: the approved compact panel in a native layered window.

Win32 layered window (per-pixel alpha, click-through, never takes focus,
no taskbar entry) drawn with GDI+ called directly, inside the wx main
loop — the cheapest technology x window combination measured in the
November spike (3.1 % of one core in combat, 0 % own GPU).

Coalescing, as revision.md requires: the panel redraws from the latest
frame at a fixed rate (overlay.refresh_hz, default 10) and only when the
drawn values changed (panel.Changes). Frames arrive on the bus worker
thread and are marshalled with wx.CallAfter like every other UI consumer.

Configuration (src/config.json.template):

    overlay.enabled     create the overlay at startup (default true)
    overlay.position    "auto" (bottom-right of the primary display) or
                        "x,y" in physical pixels
    overlay.refresh_hz  redraw rate cap, 1..30 (default 10)
"""

import logging
import time

import wx

from ..core.config_utils import ConfigManager
from ..services.telemetry_service import FRAME_CHANNEL
from .canvas import GdipCanvas
from .layered_window import LayeredWindow
from .panel import HMAX, W, Changes, height, panel
from .state import Tracker

log = logging.getLogger(__name__)

DEFAULT_MARGIN_PX = 24


class Overlay:
    """Owns the overlay window; one instance per application."""

    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._tracker = Tracker()
        self._changes = Changes()
        self._frame = None          # latest frame dict, main thread only
        self._started_at = None     # perf_counter of the first frame
        self._window = None
        self._canvas = None
        self._scale = 1.0
        self._host = None           # hidden wx frame owning the timer
        self._timer = None
        hz = int(self._config.get("overlay.refresh_hz", 10))
        self._interval_ms = max(10, int(1000 / max(1, min(30, hz))) - 4)
        self._subscription = bus.subscribe(FRAME_CHANNEL, self._on_frame_message)

    # -- lifecycle -----------------------------------------------------------

    def show(self):
        """Create and show the window. Safe to call once per instance."""
        if self._window is not None:
            return
        x, y, scale = self._placement()
        self._scale = scale
        width = int(round(W * scale))
        window_height = int(round(HMAX * scale))
        self._window = LayeredWindow(x, y, width, window_height)
        self._canvas = GdipCanvas(
            W, HMAX, scale, buffer=self._window.bits, stride=self._window.stride
        )
        self._host = wx.Frame(None, style=wx.FRAME_NO_TASKBAR)  # timer owner, never shown
        self._timer = wx.Timer(self._host)
        self._host.Bind(wx.EVT_TIMER, self._on_tick, self._timer)
        self._window.show()
        self._timer.Start(self._interval_ms)
        log.info("overlay shown at (%d, %d) scale %.2f", x, y, scale)

    def stop(self):
        if self._timer is not None:
            self._timer.Stop()
            self._timer = None
        if self._window is not None:
            self._window.destroy()
            self._window = None
            self._canvas = None
        if self._host is not None:
            self._host.Destroy()
            self._host = None
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None

    # -- placement -----------------------------------------------------------

    def _placement(self):
        """Return (x, y, scale) in physical pixels for the configured position."""
        position = str(self._config.get("overlay.position", "auto")).strip()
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

    def _on_frame(self, frame: dict):
        self._frame = frame
        if self._started_at is None:
            self._started_at = time.perf_counter()

    # -- redraw loop ------------------------------------------------------------

    def _on_tick(self, _evt):
        if self._window is None or self._canvas is None or self._frame is None:
            return
        t = time.perf_counter() - self._started_at
        state = self._tracker.update(self._frame, t)
        if not self._changes.visible(state):
            return
        self._canvas.begin()
        panel(self._canvas, state)
        self._canvas.end()
        # Present only the part of the bitmap in use (the panel grows with
        # participants and event lines).
        self._window.present(int(height(state) * self._scale) + 1)