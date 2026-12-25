"""The overlay's drawing vocabulary on a wx.GraphicsContext.

A Painter wraps a graphics context and the fonts made from it, and exposes
the shapes the theme draws with: rectangles (optionally rounded), cut-corner
frames, circles, lines, polygons, baseline text, and clip / translate as
context managers.

The toolkit keeps no strong reference to a painter: the atexit registry is
a weak set, so a painter a paint handler made and dropped is freed with it.
Painters still held at shutdown release their context and font cache,
because a wx graphics context alive at Python finalization segfaults the
interpreter after everything printed fine.
"""

import atexit
import contextlib
import weakref

import wx

from .theme import DEFAULT_THEME

# Painters still held somewhere, released at shutdown. Weak: the toolkit
# must not keep a paint handler's painter (and its context) alive (item 74).
_LIVE = weakref.WeakSet()


def _release_live_painters():
    for painter in list(_LIVE):
        painter.release()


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

    def __init__(self, gc, theme=None, renderer="default"):
        self._gc = gc
        self._theme = theme or DEFAULT_THEME
        # the renderer this painter draws with: widgets that cache measured
        # geometry per renderer (the icon glyph's box) need to know it
        self.renderer = renderer
        self._fonts = {}
        _LIVE.add(self)

    def release(self):
        """Drop the context and the fonts made from it (shutdown safety)."""
        self._fonts.clear()
        self._gc = None
        _LIVE.discard(self)

    @property
    def theme(self):
        """The theme the painter draws with."""
        return self._theme

    # -- fonts and measuring ----------------------------------------------------

    def _font(self, size, weight, colour, face=None):
        # the face is part of the cache key: the icon font is a face like
        # any other, and a cached Segoe UI font must not serve Consolas
        face = face or self._theme.font_face
        key = (face, size, weight, colour)
        native = self._fonts.get(key)
        if native is None:
            info = wx.FontInfo(wx.Size(0, round(size))).FaceName(face)
            if weight >= 600:
                info = info.Bold()
            native = self._gc.CreateFont(wx.Font(info), wx.Colour(*colour))
            self._fonts[key] = native
        return native

    def text_width(self, s, size, weight=400, face=None):
        self._gc.SetFont(self._font(size, weight, self._theme.text, face))
        return self._gc.GetFullTextExtent(s)[0]

    def fit(self, s, size, width, weight=400, face=None):
        """`s` cut with an ellipsis inside `width`, or "" when not even the
        ellipsis fits. `face` measures in that face (None: the theme's)."""
        ellipsis = "…"
        # `face` is passed only when it is not None, so a counter stub that
        # replaces text_width with the old (s, size, weight) signature keeps
        # working for the common no-face case.
        if face is None:
            def measure(text):
                return self.text_width(text, size, weight)
        else:
            def measure(text):
                return self.text_width(text, size, weight, face=face)
        if measure(s) <= width:
            return s
        if measure(ellipsis) > width:
            return ""
        # The longest prefix that fits with the ellipsis, by binary search:
        # about log2 of the length in measurements. Dropping one character
        # per measurement cost a 2000-character string 1971 of them.
        low, high = 0, len(s)  # the prefix of length low fits, high does not
        while high - low > 1:
            mid = (low + high) // 2
            if measure(s[:mid] + ellipsis) <= width:
                low = mid
            else:
                high = mid
        return s[:low].rstrip() + ellipsis if low else ""

    def wrap(self, text, size, width, weight=400):
        """`text` cut in as many lines as it needs: greedy at the words — a
        line takes every word it can hold, measured whole — and a word wider
        than the room is cut inside it, chunk by chunk; the words after a cut
        word go on in its last line. A room narrower than a letter ends too,
        one letter a line. "" is one empty line; the lines joined with a
        space are the text (a cut word's pieces join without one)."""
        words = text.split()
        if not words:
            return [""]
        lines, current = [], ""
        for word in words:
            if current:
                candidate = current + " " + word
                if self.text_width(candidate, size, weight) <= width:
                    current = candidate
                    continue
                lines.append(current)
                current = ""
            # an empty line now: the word whole, or cut inside it
            if self.text_width(word, size, weight) <= width:
                current = word
                continue
            if self.text_width(word[:1], size, weight) > width:
                lines.extend(word)  # not even a letter fits: one letter a line
                continue
            # cut chunk by chunk, each the longest prefix that fits. The word
            # can be huge, so the bracket is found by doubling (geometric, so
            # the measurements stay small) and only then bisected inside it —
            # never over the whole word, and never re-measuring the rest.
            while True:
                if self.text_width(word[:1], size, weight) > width:
                    lines.append(word[0])  # not even a letter of what is left
                    word = word[1:]
                    continue
                k = 1
                while k < len(word) and self.text_width(word[:k], size, weight) <= width:
                    k *= 2
                if k >= len(word):
                    # the doubling ran past the word: every prefix below it
                    # fits — the word itself decides, once, in one measure
                    if self.text_width(word, size, weight) <= width:
                        break  # what is left fits: it goes on in this line
                    high = len(word)
                else:
                    high = k  # word[:k] was measured too wide
                low = k // 2
                while high - low > 1:
                    mid = (low + high) // 2
                    if self.text_width(word[:mid], size, weight) <= width:
                        low = mid
                    else:
                        high = mid
                lines.append(word[:low])
                word = word[low:]
            current = word
        if current:
            lines.append(current)
        return lines

    # -- shapes -------------------------------------------------------------------

    def _brush(self, colour):
        colour = colour if len(colour) == 4 else (*colour, 255)
        return wx.Brush(wx.Colour(*colour))

    def _pen(self, colour, sw=1.0):
        colour = colour if len(colour) == 4 else (*colour, 255)
        # wx.Pen refuses a float width; the graphics pen takes one.
        return self._gc.CreatePen(wx.GraphicsPenInfo(wx.Colour(*colour)).Width(float(sw)))

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1.0, radius=0.0):
        if fill is not None:
            self._gc.SetBrush(self._brush(fill))
            self._gc.SetPen(wx.TRANSPARENT_PEN)
            self._rectangle(x, y, w, h, radius)
        if stroke is not None:
            # wx.TRANSPARENT_COLOUR does not exist in wxPython 4.4; the
            # brush constant does (review item 88).
            self._gc.SetBrush(wx.TRANSPARENT_BRUSH)
            self._gc.SetPen(self._pen(stroke, sw))
            self._rectangle(x, y, w, h, radius)

    def _rectangle(self, x, y, w, h, radius):
        if radius:
            self._gc.DrawRoundedRectangle(x, y, w, h, radius)
        else:
            self._gc.DrawRectangle(x, y, w, h)

    def cut_frame(self, x, y, w, h, cut, fill=None, stroke=None, sw=1.0):
        """The overlay's plate: top-right and bottom-left corners cut."""
        points = [(x, y), (x + w - cut, y), (x + w, y + cut),
                  (x + w, y + h), (x + cut, y + h), (x, y + h - cut)]
        self._path(points, fill=fill, stroke=stroke, sw=sw)

    def poly(self, points, fill=None, stroke=None, sw=1.0, closed=True):
        self._path(points, fill=fill, stroke=stroke, sw=sw, closed=closed)

    def _path(self, points, fill=None, stroke=None, sw=1.0, closed=True):
        path = self._gc.CreatePath()
        try:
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
        finally:
            # Drop the path whatever happens: a paint that raises keeps its
            # frame — and every local — alive in the traceback wx prints,
            # and a GraphicsPath still alive at interpreter shutdown crashes
            # the GDI+ renderer (the process exits 139 after the last line).
            del path

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1.0):
        if fill is not None:
            self._gc.SetBrush(self._brush(fill))
            self._gc.SetPen(wx.TRANSPARENT_PEN)
            self._gc.DrawEllipse(cx - r, cy - r, 2 * r, 2 * r)
        if stroke is not None:
            self._gc.SetBrush(wx.TRANSPARENT_BRUSH)
            self._gc.SetPen(self._pen(stroke, sw))
            self._gc.DrawEllipse(cx - r, cy - r, 2 * r, 2 * r)

    def line(self, x1, y1, x2, y2, color, sw=1.0):
        self._gc.SetPen(self._pen(color, sw))
        self._gc.StrokeLine(x1, y1, x2, y2)

    def text(self, x, y, s, size, color, weight=400, align="l", face=None):
        """`y` is the baseline; align is l, c or r; `face` draws in that
        face (None: the theme's)."""
        if not s:
            return
        self._gc.SetFont(self._font(size, weight, color, face))
        width, height, descent, _leading = self._gc.GetFullTextExtent(s)
        if align == "r":
            x -= width
        elif align == "c":
            x -= width / 2
        self._gc.DrawText(s, x, y - (height - descent))

    def icon(self, cx, cy, name, size, color):
        """Draw the named glyph of the icon font (icons.ICONS) centred on
        (cx, cy); an unknown name raises KeyError."""
        from .icons import ICONS  # local: icons has no imports of its own
        glyph = ICONS[name]  # KeyError for an unknown name
        self._gc.SetFont(self._font(size, 400, color, self._theme.font_icons))
        width, height, _descent, _leading = self._gc.GetFullTextExtent(glyph)
        # centre the glyph's own extent box on the point: half its width and
        # half its height back from it
        self._gc.DrawText(glyph, cx - width / 2, cy - height / 2)

    def glyph_box(self, s, size, color, face=None):
        """The measured extent (width, height) of a glyph in the font it
        would be drawn with — the same numbers Painter.icon centres on its
        point. A widget clips a glyph only when its rect is smaller than
        this box."""
        self._gc.SetFont(self._font(size, 400, color, face))
        width, height, _descent, _leading = self._gc.GetFullTextExtent(s)
        return width, height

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


# One measuring painter per theme: the face comes from the theme (item 75).
_MEASURING = {}


def measuring_painter(theme=DEFAULT_THEME):
    """A painter on a measuring context: no DC, no bitmap; cached per theme."""
    painter = _MEASURING.get(theme)
    if painter is None:
        renderer = wx.GraphicsRenderer.GetDefaultRenderer()
        painter = Painter(renderer.CreateMeasuringContext(), theme, "default")
        _MEASURING[theme] = painter
    return painter


# One measuring painter per theme and renderer: Direct2D measures differently.
_MEASURING_ON = {}


def measuring_painter_for(theme=DEFAULT_THEME, renderer="default"):
    """A measuring painter on the renderer that will paint: Direct2D's text
    widths differ from GDI+'s, and a widget's caret must follow the glyphs
    Direct2D draws. Cached per theme and renderer; any renderer Direct2D is
    missing for measures with the GDI+ one above."""
    if renderer != "direct2d":
        return measuring_painter(theme)
    painter = _MEASURING_ON.get((theme, renderer))
    if painter is None:
        d2d = wx.GraphicsRenderer.GetDirect2DRenderer()
        if d2d is None:
            return measuring_painter(theme)
        painter = Painter(d2d.CreateMeasuringContext(), theme, renderer)
        _MEASURING_ON[(theme, renderer)] = painter
    return painter
