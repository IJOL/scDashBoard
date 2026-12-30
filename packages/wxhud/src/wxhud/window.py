"""The window adapter: a wx.Window that hosts a Surface.

SurfaceWindow is the only wx window of the toolkit: it paints the surface
through a buffered DC with the chosen renderer scaled by `scale`, turns wx
mouse and key events into surface events in logical coordinates, and
refreshes the physical rects the surface invalidates, rounded outward.
Nothing here ever shows a window by itself; the gallery and the app show
one.
"""

import math

import wx

from .events import KeyEvent, MouseEvent
from .painter import Painter
from .surface import Surface
from .theme import DEFAULT_THEME

# The named keys a surface event understands, by wx code. The numpad's
# navigation keys (with NumLock off) carry the same names as the main keys.
NAMED_KEYS = {
    wx.WXK_TAB: "tab",
    wx.WXK_RETURN: "enter",
    wx.WXK_NUMPAD_ENTER: "enter",
    wx.WXK_SPACE: "space",
    wx.WXK_ESCAPE: "escape",
    wx.WXK_LEFT: "left",
    wx.WXK_RIGHT: "right",
    wx.WXK_UP: "up",
    wx.WXK_DOWN: "down",
    wx.WXK_HOME: "home",
    wx.WXK_END: "end",
    wx.WXK_PAGEUP: "pageup",
    wx.WXK_PAGEDOWN: "pagedown",
    wx.WXK_BACK: "backspace",
    wx.WXK_DELETE: "delete",
    wx.WXK_NUMPAD_LEFT: "left",
    wx.WXK_NUMPAD_RIGHT: "right",
    wx.WXK_NUMPAD_UP: "up",
    wx.WXK_NUMPAD_DOWN: "down",
    wx.WXK_NUMPAD_HOME: "home",
    wx.WXK_NUMPAD_END: "end",
    wx.WXK_NUMPAD_PAGEUP: "pageup",
    wx.WXK_NUMPAD_PAGEDOWN: "pagedown",
    wx.WXK_NUMPAD_DELETE: "delete",
}


def _mods(event):
    """The modifier names a surface event carries."""
    mods = set()
    if event.ControlDown():
        mods.add("ctrl")
    if event.ShiftDown():
        mods.add("shift")
    if event.AltDown():
        mods.add("alt")
    return frozenset(mods)


def client_areas():
    """The displays' client areas, the primary one first: Windows lists them in an
    order of its own, and the first one is where a window with no place goes."""
    displays = [wx.Display(i) for i in range(wx.Display.GetCount())]
    displays.sort(key=lambda display: not display.IsPrimary())
    return [tuple(display.GetClientArea()) for display in displays]


def fill_with(top, window):
    """Keep `window` as large as the client area of `top`, its frame or dialog. Not with
    a sizer: wx takes a window with a sizer and no native resize border for one of a
    fixed size, and on a monitor of another scale it shrinks it to its sizer's
    smallest, 2 x 2 here, instead of taking the size that Windows gives (2026-12-30)."""
    def fill(event=None):
        if not top.IsIconized():  # its client area is none then
            window.SetSize(top.GetClientSize())
        if event is not None:
            event.Skip()

    top.Bind(wx.EVT_SIZE, fill)
    fill()


class SurfaceWindow(wx.Window):
    """A wx.Window child hosting one Surface, painted in the overlay's look."""

    def __init__(self, parent, root, theme=DEFAULT_THEME, renderer="auto"):
        # WANTS_CHARS: a frame's keyboard navigation would otherwise take
        # Tab, Enter and the arrows before the surface sees them
        super().__init__(parent, style=wx.WANTS_CHARS)
        # the paint background style is a separate setter
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.surface = Surface(root, theme=theme, on_invalidate=self._refresh_rect)
        # the plan's Interfaces fix the initial scale: the monitor's
        # (settable for tests); 1.0 when the factor is missing
        self._scale = float(self.GetDPIScaleFactor() or 1.0)
        self._wheel_remain = 0.0
        if renderer == "auto":
            renderer = ("direct2d" if wx.GraphicsRenderer.GetDirect2DRenderer() is not None
                        else "default")
        self.renderer = renderer
        self.surface.renderer = renderer  # the tree measures with the renderer
        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_SIZE, self._on_size)
        self.Bind(wx.EVT_MOTION, self._on_motion)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_left_down)
        self.Bind(wx.EVT_LEFT_DCLICK, self._on_left_down)  # a press too
        self.Bind(wx.EVT_LEFT_UP, self._on_left_up)
        self.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave)
        self.Bind(wx.EVT_MOUSEWHEEL, self._on_wheel)
        self.Bind(wx.EVT_MOUSE_CAPTURE_LOST, self._on_capture_lost)
        self.Bind(wx.EVT_DPI_CHANGED, self._on_dpi_changed)
        self.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self.Bind(wx.EVT_CHAR, self._on_char)

    # -- size and scale -----------------------------------------------------------

    @property
    def scale(self):
        """Physical pixels per logical pixel; settable, and a resize re-lays
        the surface out at the client size divided by it."""
        return self._scale

    @scale.setter
    def scale(self, value):
        # like Bar._clamp: anything that is not a finite positive number
        # (None from a missing factor, inf, "") falls back to 1.0
        try:
            scale = float(value)
        except (TypeError, ValueError):
            scale = 1.0
        if not math.isfinite(scale) or scale <= 0:
            scale = 1.0
        self._scale = scale
        self._relayout()

    def _relayout(self):
        client_w, client_h = self.GetClientSize()
        self.surface.resize(client_w / self._scale, client_h / self._scale)

    def _on_size(self, event):
        self._relayout()
        event.Skip()

    # -- invalidation ----------------------------------------------------------------

    def _refresh_rect(self, rect):
        """A logical rect becomes the physical rect covering it, rounded
        outward, without erasing the background (the paint redraws it)."""
        # the window may already be destroyed (a late update from a
        # scheduled call at quit): a deleted C++ object raises on every
        # wx call, and there is nothing left to refresh
        if not self:
            return
        x, y, w, h = rect
        scale = self._scale
        left = math.floor(x * scale)
        top = math.floor(y * scale)
        right = math.ceil((x + w) * scale)
        bottom = math.ceil((y + h) * scale)
        self.RefreshRect(wx.Rect(left, top, right - left, bottom - top), False)

    # -- painting ----------------------------------------------------------------------

    def _on_paint(self, event):
        dc = wx.AutoBufferedPaintDC(self)
        # the update region belongs to the window, not to the DC; an empty
        # box means the whole client area
        box = self.GetUpdateRegion().GetBox()
        if box.IsEmpty() or box.width <= 0 or box.height <= 0:
            client_w, client_h = self.GetClientSize()
            box = wx.Rect(0, 0, client_w, client_h)
        # never make a graphics context on the paint DC: wx's paint DCs match
        # none of CreateContext's overloads, and the real window raised a
        # TypeError on every paint. Render the box offscreen, in a bitmap of
        # the box's own size, and hand the finished bitmap to the DC.
        dc.DrawBitmap(self._render_box(box), box.x, box.y)

    def _render_box(self, box):
        """Render the physical update `box` offscreen, into a bitmap of the
        box's size, through a memory DC with the window's renderer. The
        context is translated by the box's origin and then scaled, so the
        surface's logical content lands on the right physical pixels. A
        bitmap of the box's size needs no clip — the surface's background
        fill stops at the bitmap's edge — and clipping a larger bitmap would
        make Direct2D antialias text in grayscale instead of ClearType."""
        scale = self._scale
        bitmap = wx.Bitmap(box.width, box.height, 32)
        dc = wx.MemoryDC(bitmap)
        gc = self._renderer().CreateContext(dc)
        painter = Painter(gc, self.surface.theme, self.renderer)
        try:
            gc.Translate(-box.x, -box.y)
            gc.Scale(scale, scale)
            region = (box.x / scale, box.y / scale, box.width / scale, box.height / scale)
            self.surface.paint(painter, region=region)
        finally:
            # nothing may hold a context at exit (review item 74)
            painter.release()
            del gc
            dc.SelectObject(wx.NullBitmap)
        return bitmap

    def _renderer(self):
        """The window's graphics renderer, by name."""
        return (wx.GraphicsRenderer.GetDirect2DRenderer()
                if self.renderer == "direct2d"
                else wx.GraphicsRenderer.GetDefaultRenderer())

    def render_to_bitmap(self):
        """The same paint path, offscreen: a bitmap of the client size."""
        client_w, client_h = self.GetClientSize()
        bitmap = wx.Bitmap(client_w, client_h, 32)
        dc = wx.MemoryDC(bitmap)
        try:
            self._paint(dc, None)
        finally:
            dc.SelectObject(wx.NullBitmap)
        return bitmap

    def _paint(self, dc, region):
        gc = self._renderer().CreateContext(dc)
        painter = Painter(gc, self.surface.theme, self.renderer)
        try:
            gc.Scale(self._scale, self._scale)
            self.surface.paint(painter, region=region)
        finally:
            # nothing may hold a context at exit (review item 74)
            painter.release()
            del gc

    # -- mouse -----------------------------------------------------------------------------

    def _logical(self, event):
        position = event.GetPosition()
        return position.x / self._scale, position.y / self._scale

    def _on_motion(self, event):
        x, y = self._logical(event)
        self.surface.dispatch_mouse(MouseEvent("move", x, y))

    def _on_left_down(self, event):
        self.SetFocus()  # the keyboard follows the click
        # without the capture, a drag that leaves the window never brings
        # the "up" back: the surface would stay captured and pressed;
        # capture only what is not captured yet (a double click's second
        # press arrives while the first still holds it)
        if not self.HasCapture():
            self.CaptureMouse()
        x, y = self._logical(event)
        self.surface.dispatch_mouse(MouseEvent("down", x, y, button=1, double=event.LeftDClick()))

    def _on_left_up(self, event):
        if self.HasCapture():
            self.ReleaseMouse()
        x, y = self._logical(event)
        self.surface.dispatch_mouse(MouseEvent("up", x, y, button=1))

    def _on_capture_lost(self, event):
        # Alt+Tab or a dialog mid-press: the surface must not stay captured
        # and pressed; an "up" outside never clicks. Only when something is
        # captured: with nothing captured an "up" would clear a hover that
        # the pointer never lost.
        if self.surface.captured is not None:
            self.surface.dispatch_mouse(MouseEvent("up", -1.0, -1.0))

    def _on_dpi_changed(self, event):
        self.scale = self.GetDPIScaleFactor()

    def _on_leave(self, event):
        if self.surface.captured is None:
            # nothing owns the pointer: a move outside clears the hover
            self.surface.dispatch_mouse(MouseEvent("move", -1.0, -1.0))

    def _on_wheel(self, event):
        if event.GetWheelAxis() != wx.MOUSE_WHEEL_VERTICAL:
            return  # a tilt or a sideways swipe is not a vertical scroll
        # a touchpad sends fractions of a notch: keep the remainder between
        # events and dispatch whole notches only
        self._wheel_remain += event.GetWheelRotation()
        delta = event.GetWheelDelta() or 120
        notches = int(self._wheel_remain / delta)
        self._wheel_remain -= notches * delta
        if notches:
            x, y = self._logical(event)
            self.surface.dispatch_mouse(MouseEvent("wheel", x, y, wheel=notches))

    # -- keys ------------------------------------------------------------------------------

    def _on_key_down(self, event):
        code = event.GetKeyCode()
        mods = _mods(event)
        # Alt+Space opens the frame's system menu: the window command wins
        # over the surface's "space"
        if code == wx.WXK_SPACE and "alt" in mods:
            event.Skip()
            return
        if code in NAMED_KEYS:
            self.surface.dispatch_key(KeyEvent(NAMED_KEYS[code], mods))
            return
        # AltGr is Ctrl+Alt on Windows: the combination commits a character
        # (the euro sign, the @ of some layouts) that arrives from EVT_CHAR;
        # the key down is skipped so the letter is not sent out twice
        if "ctrl" in mods and "alt" in mods:
            event.Skip()
            return
        if (65 <= code <= 90 or 97 <= code <= 122) and ("ctrl" in mods or "alt" in mods):
            # Windows turns Ctrl+A into a control character: the letter goes
            # out from the key down, in lower case
            self.surface.dispatch_key(KeyEvent("char", mods, chr(code).lower()))
            return
        event.Skip()  # anything else: EVT_CHAR follows

    def _on_char(self, event):
        code = event.GetUnicodeKey()
        if code >= 32:
            mods = _mods(event)
            if {"ctrl", "alt"} <= mods:
                # AltGr made it, and it is no shortcut. wx takes both off only from the
                # characters that have a byte in the C locale: the euro sign has none
                mods -= {"ctrl", "alt"}
            self.surface.dispatch_key(KeyEvent("char", mods, chr(code)))
