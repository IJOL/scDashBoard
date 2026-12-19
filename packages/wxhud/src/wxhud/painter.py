"""The overlay's drawing vocabulary on a wx.GraphicsContext.

A Painter wraps a graphics context and the fonts made from it, and exposes
the shapes the theme draws with: rectangles, cut-corner frames, circles,
lines, polygons, baseline text, and clip / translate as context managers.

Shutdown: a wx graphics context — or a font made from it — that is still
alive when Python finalizes segfaults the interpreter after everything
printed fine. Painters register themselves and release their context and
font cache from an atexit handler; offscreen rendering also releases both
in a `finally`.
"""

import atexit
import contextlib

import wx

from .theme import DEFAULT_THEME

# Painters holding a graphics context, released at shutdown.
_LIVE = []


def _release_live_painters():
    while _LIVE:
        _LIVE.pop().release()


atexit.register(_release_live_painters)


def context_for(dc, renderer="default"):
    """A graphics context for `dc` on the named renderer.

    "direct2d" when the monitor and wx have it, "default" otherwise; any
    other name is a ValueError.
    """
    if renderer == "direct2d":
        native = wx.GraphicsRenderer.GetDirect2DRenderer()
    elif renderer == "default":
        native = wx.GraphicsRenderer.GetDefaultRenderer()
    else:
        raise ValueError(f"unknown renderer {renderer!r}")
    return native.CreateContext(dc)


class Painter:
    """The drawing vocabulary; one instance per graphics context."""

    def __init__(self, gc, theme=None):
        self._gc = gc
        self._theme = theme or DEFAULT_THEME
        self._fonts = {}
        _LIVE.append(self)

    def release(self):
        """Drop the context and the fonts made from it (shutdown safety)."""
        self._fonts.clear()
        self._gc = None
        try:
            _LIVE.remove(self)
        except ValueError:
            pass

    # -- fonts and measuring ----------------------------------------------------

    def _font(self, size, weight, colour):
        key = (size, weight, colour)
        native = self._fonts.get(key)
        if native is None:
            info = wx.FontInfo(wx.Size(0, round(size))).FaceName(self._theme.font_face)
            if weight >= 600:
                info = info.Bold()
            native = self._gc.CreateFont(wx.Font(info), wx.Colour(*colour))
            self._fonts[key] = native
        return native

    def text_width(self, s, size, weight=400):
        self._gc.SetFont(self._font(size, weight, self._theme.text))
        return self._gc.GetFullTextExtent(s)[0]

    def fit(self, s, size, width, weight=400):
        """`s` cut with an ellipsis inside `width`, or "" when not even the
        ellipsis fits."""
        ellipsis = "…"
        if self.text_width(s, size, weight) <= width:
            return s
        while s and self.text_width(s + ellipsis, size, weight) > width:
            s = s[:-1]
        return s.rstrip() + ellipsis if s else ""

    # -- shapes -------------------------------------------------------------------

    def _brush(self, colour):
        colour = colour if len(colour) == 4 else (*colour, 255)
        return wx.Brush(wx.Colour(*colour))

    def _pen(self, colour, width=1):
        colour = colour if len(colour) == 4 else (*colour, 255)
        # wx.Pen refuses a float width; the graphics pen takes one.
        return self._gc.CreatePen(wx.GraphicsPenInfo(wx.Colour(*colour)).Width(float(width)))

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1):
        if fill is not None:
            self._gc.SetBrush(self._brush(fill))
            self._gc.SetPen(wx.TRANSPARENT_PEN)
            self._gc.DrawRectangle(x, y, w, h)
        if stroke is not None:
            self._gc.SetBrush(wx.Brush(wx.TRANSPARENT_COLOUR))
            self._gc.SetPen(self._pen(stroke, sw))
            self._gc.DrawRectangle(x, y, w, h)

    def cut_frame(self, x, y, w, h, cut, fill=None, stroke=None, sw=1):
        """The overlay's plate: top-right and bottom-left corners cut."""
        points = [(x, y), (x + w - cut, y), (x + w, y + cut),
                  (x + w, y + h), (x + cut, y + h), (x, y + h - cut)]
        self._path(points, fill=fill, stroke=stroke, sw=sw)

    def poly(self, points, fill=None, stroke=None, sw=1, closed=True):
        self._path(points, fill=fill, stroke=stroke, sw=sw, closed=closed)

    def _path(self, points, fill=None, stroke=None, sw=1, closed=True):
        path = self._gc.CreatePath()
        path.MoveToPoint(*points[0])
        for point in points[1:]:
            path.AddLineToPoint(*point)
        if closed:
            path.CloseSubpath()
        if fill is not None:
            self._gc.SetBrush(self._brush(fill))
            self._gc.FillPath(path)
        if stroke is not None:
            self._gc.SetPen(self._pen(stroke, sw))
            self._gc.StrokePath(path)

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1):
        if fill is not None:
            self._gc.SetBrush(self._brush(fill))
            self._gc.SetPen(wx.TRANSPARENT_PEN)
            self._gc.DrawEllipse(cx - r, cy - r, 2 * r, 2 * r)
        if stroke is not None:
            self._gc.SetBrush(wx.Brush(wx.TRANSPARENT_COLOUR))
            self._gc.SetPen(self._pen(stroke, sw))
            self._gc.DrawEllipse(cx - r, cy - r, 2 * r, 2 * r)

    def line(self, x1, y1, x2, y2, colour, width=1):
        self._gc.SetPen(self._pen(colour, width))
        self._gc.StrokeLine(x1, y1, x2, y2)

    def text(self, x, y, s, size, colour, weight=400, align="l"):
        """`y` is the baseline; align is l, c or r."""
        if not s:
            return
        self._gc.SetFont(self._font(size, weight, colour))
        width, height, descent, _leading = self._gc.GetFullTextExtent(s)
        if align == "r":
            x -= width
        elif align == "c":
            x -= width / 2
        self._gc.DrawText(s, x, y - (height - descent))

    # -- context managers -----------------------------------------------------------

    @contextlib.contextmanager
    def clip(self, x, y, w, h):
        self._gc.PushState()
        self._gc.Clip(x, y, w, h)
        try:
            yield
        finally:
            self._gc.PopState()

    @contextlib.contextmanager
    def translate(self, dx, dy):
        self._gc.PushState()
        self._gc.Translate(dx, dy)
        try:
            yield
        finally:
            self._gc.PopState()


_MEASURING = None


def measuring_painter():
    """A cached painter on a measuring context: no DC, no bitmap."""
    global _MEASURING
    if _MEASURING is None:
        renderer = wx.GraphicsRenderer.GetDefaultRenderer()
        _MEASURING = Painter(renderer.CreateMeasuringContext())
    return _MEASURING