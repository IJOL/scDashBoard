"""GDI+ called directly (flat API of gdiplus.dll) on a memory buffer.

Same drawing vocabulary the panel design needs — rounded rects, polygons,
lines, arcs, circles, text — with pen, brush, font and text-width caches,
so a full panel redraw stays cheap enough for the overlay's coalescing
redraw loop. No toolkit and no numpy: the buffer is a flat ctypes byte
array (BGRA, row-major) that can be the layered window's own DIB memory.

GDI+ is initialized at import time and is NOT thread-safe per graphics
context: use one instance from one thread (the wx main thread).
"""

import ctypes
from ctypes import POINTER, byref, c_float, c_int, c_uint16, c_uint32, c_void_p, c_wchar_p

gp = ctypes.WinDLL("gdiplus")

PARGB = 0x000E200B  # PixelFormat32bppPARGB
RGB24 = 0x00021808  # PixelFormat24bppRGB: blue, green and red in memory
SMOOTHING_ANTIALIAS = 4
TEXT_HINT_ANTIALIAS = 4
# Font family per weight; Bahnschrift ships with Windows 10 and later.
FAMILIES = {400: ("Bahnschrift", 0), 600: ("Bahnschrift SemiBold", 0), 700: ("Bahnschrift", 1)}
FALLBACK_FAMILY = "Segoe UI"


class _GdiplusStartupInput(ctypes.Structure):
    _fields_ = [("GdiplusVersion", c_uint32), ("DebugEventCallback", c_void_p),
                ("SuppressBackgroundThread", c_int), ("SuppressExternalCodecs", c_int)]


class _PointF(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float)]


class _RectF(ctypes.Structure):
    _fields_ = [("x", c_float), ("y", c_float), ("w", c_float), ("h", c_float)]


_token = ctypes.c_size_t()
gp.GdiplusStartup.argtypes = [POINTER(ctypes.c_size_t), POINTER(_GdiplusStartupInput), c_void_p]
gp.GdiplusStartup(byref(_token), byref(_GdiplusStartupInput(1, None, 0, 0)), None)

_F = c_float
_API = {
    "GdipCreateBitmapFromScan0": [c_int, c_int, c_int, c_int, c_void_p, POINTER(c_void_p)],
    "GdipGetImageGraphicsContext": [c_void_p, POINTER(c_void_p)],
    "GdipDeleteGraphics": [c_void_p],
    "GdipDisposeImage": [c_void_p],
    "GdipDeleteBrush": [c_void_p],
    "GdipDeletePen": [c_void_p],
    "GdipDeleteFont": [c_void_p],
    "GdipDeleteFontFamily": [c_void_p],
    "GdipDeleteStringFormat": [c_void_p],
    "GdipSetInterpolationMode": [c_void_p, c_int],
    "GdipDrawImageRectRect": [c_void_p, c_void_p, _F, _F, _F, _F, _F, _F, _F, _F, c_int, c_void_p, c_void_p, c_void_p],
    "GdipSetSmoothingMode": [c_void_p, c_int],
    "GdipSetTextRenderingHint": [c_void_p, c_int],
    "GdipSetPixelOffsetMode": [c_void_p, c_int],
    "GdipGraphicsClear": [c_void_p, c_uint32],
    "GdipScaleWorldTransform": [c_void_p, _F, _F, c_int],
    "GdipFlush": [c_void_p, c_int],
    "GdipCreateSolidFill": [c_uint32, POINTER(c_void_p)],
    "GdipCreatePen1": [c_uint32, _F, c_int, POINTER(c_void_p)],
    "GdipSetPenLineCap197819": [c_void_p, c_int, c_int, c_int],
    "GdipSetPenLineJoin": [c_void_p, c_int],
    "GdipFillRectangle": [c_void_p, c_void_p, _F, _F, _F, _F],
    "GdipDrawRectangle": [c_void_p, c_void_p, _F, _F, _F, _F],
    "GdipDrawLine": [c_void_p, c_void_p, _F, _F, _F, _F],
    "GdipDrawArc": [c_void_p, c_void_p, _F, _F, _F, _F, _F, _F],
    "GdipFillEllipse": [c_void_p, c_void_p, _F, _F, _F, _F],
    "GdipDrawEllipse": [c_void_p, c_void_p, _F, _F, _F, _F],
    "GdipFillPolygon": [c_void_p, c_void_p, POINTER(_PointF), c_int, c_int],
    "GdipDrawPolygon": [c_void_p, c_void_p, POINTER(_PointF), c_int],
    "GdipDrawLines": [c_void_p, c_void_p, POINTER(_PointF), c_int],
    "GdipCreatePath": [c_int, POINTER(c_void_p)],
    "GdipDeletePath": [c_void_p],
    "GdipAddPathArc": [c_void_p, _F, _F, _F, _F, _F, _F],
    "GdipClosePathFigure": [c_void_p],
    "GdipFillPath": [c_void_p, c_void_p, c_void_p],
    "GdipDrawPath": [c_void_p, c_void_p, c_void_p],
    "GdipCreateFontFamilyFromName": [c_wchar_p, c_void_p, POINTER(c_void_p)],
    "GdipCreateFont": [c_void_p, _F, c_int, c_int, POINTER(c_void_p)],
    "GdipGetCellAscent": [c_void_p, c_int, POINTER(c_uint16)],
    "GdipGetEmHeight": [c_void_p, c_int, POINTER(c_uint16)],
    "GdipStringFormatGetGenericTypographic": [POINTER(c_void_p)],
    "GdipCloneStringFormat": [c_void_p, POINTER(c_void_p)],
    "GdipSetStringFormatFlags": [c_void_p, c_int],
    "GdipGetStringFormatFlags": [c_void_p, POINTER(c_int)],
    "GdipDrawString": [c_void_p, c_wchar_p, c_int, c_void_p, POINTER(_RectF), c_void_p, c_void_p],
    "GdipMeasureString": [c_void_p, c_wchar_p, c_int, c_void_p, POINTER(_RectF), c_void_p,
                          POINTER(_RectF), POINTER(c_int), POINTER(c_int)],
}
for _name, _args in _API.items():
    getattr(gp, _name).argtypes = _args

def _argb(color):
    """(r, g, b, a in 0..1) -> ARGB as an int, premultiplied-free like the spike."""
    r, g, b, a = color
    return (int(max(0.0, min(1.0, a)) * 255 + 0.5) << 24) | (int(r) << 16) | (int(g) << 8) | int(b)


PIXEL_BY_PIXEL, SMOOTH = 5, 7  # how a picture is stretched, or not
UNIT_PIXEL = 2


class Picture:
    """A picture for `GdipCanvas.image`, made of blue, green, red and alpha bytes, each colour
    already multiplied by the alpha; or, with `each` = 3, of the first three, every line ending
    at a multiple of four. GDI+ draws from the copy that it keeps."""

    def __init__(self, width: int, height: int, pixels: bytes, each: int = 4):
        stride = (width * each + 3) // 4 * 4
        if width < 1 or height < 1 or len(pixels) != stride * height:
            raise ValueError(f"no picture of {width} by {height} in {len(pixels)} bytes")
        self.width, self.height = width, height
        self._pixels = (ctypes.c_ubyte * len(pixels)).from_buffer_copy(pixels)
        self.handle = c_void_p()
        gp.GdipCreateBitmapFromScan0(width, height, stride, PARGB if each == 4 else RGB24, ctypes.cast(self._pixels, c_void_p), byref(self.handle))

    def __del__(self):
        if getattr(self, "handle", None):
            gp.GdipDisposeImage(self.handle)


class GdipCanvas:
    """Immediate-mode canvas drawing into a flat BGRA buffer.

    `buffer` is a writable flat ctypes byte array of height*stride bytes, both in
    device pixels (stride >= width*4); when omitted the canvas allocates its own.
    `scale` maps logical pixels (the panel design's coordinates) to
    device pixels via the world transform.
    """

    name = "gdip"

    def __init__(self, width: int, height: int, scale: float = 1.0, buffer=None, stride: int | None = None):
        self.width, self.height = width, height
        stride = stride if stride is not None else int(round(width * scale)) * 4
        if buffer is None:
            buffer = (ctypes.c_ubyte * (stride * int(round(height * scale))))()
        self._open(scale, buffer, stride)

        base = c_void_p()
        gp.GdipStringFormatGetGenericTypographic(byref(base))
        self.format = c_void_p()
        gp.GdipCloneStringFormat(base, byref(self.format))
        flags = c_int()
        gp.GdipGetStringFormatFlags(self.format, byref(flags))
        # Measure trailing spaces and never wrap: the panel manages layout itself.
        gp.GdipSetStringFormatFlags(self.format, flags.value | 0x800 | 0x1000)

        self._brushes: dict[int, c_void_p] = {}
        self._pens: dict = {}
        self._fonts: dict = {}
        self._widths: dict = {}
        self._round_paths: dict = {}

    def _open(self, scale, buffer, stride):
        """The GDI+ surface over `buffer`, with logical pixels `scale` times larger."""
        self.scale, self.buffer, self.stride = scale, buffer, stride
        self._data = ctypes.cast(buffer, c_void_p)
        self.bitmap = c_void_p()
        self.graphics = c_void_p()
        gp.GdipCreateBitmapFromScan0(
            int(round(self.width * scale)), int(round(self.height * scale)),
            stride, PARGB, self._data, byref(self.bitmap),
        )
        gp.GdipGetImageGraphicsContext(self.bitmap, byref(self.graphics))
        gp.GdipSetSmoothingMode(self.graphics, SMOOTHING_ANTIALIAS)
        gp.GdipSetPixelOffsetMode(self.graphics, 4)  # half-pixel offset, as in the spike
        gp.GdipSetTextRenderingHint(self.graphics, TEXT_HINT_ANTIALIAS)
        if abs(scale - 1.0) > 1e-6:
            gp.GdipScaleWorldTransform(self.graphics, scale, scale, 0)

    def resize(self, scale, buffer, stride, height=None):
        """Draw from now on at another scale and into another buffer, as many logical
        pixels high as `height` says. The brushes, pens, fonts and paths are in logical
        pixels: they stay, and changing the zoom leaves nothing behind."""
        self.height = height or self.height
        gp.GdipDeleteGraphics(self.graphics)
        gp.GdipDisposeImage(self.bitmap)
        self._open(scale, buffer, stride)
        self._widths.clear()  # measured with the surface that is gone

    def close(self):
        """Give back all that Windows made for it: it draws no more. Who makes one canvas for
        the whole app needs none of this, and who makes one for each picture does."""
        for back, held in ((gp.GdipDeleteBrush, self._brushes), (gp.GdipDeletePen, self._pens), (gp.GdipDeletePath, self._round_paths)):
            for handle in held.values():
                back(handle)
            held.clear()
        for handle, _ascent in self._fonts.values():
            gp.GdipDeleteFont(handle)
        self._fonts.clear()
        if self.graphics is not None:
            gp.GdipDeleteStringFormat(self.format)
            gp.GdipDeleteGraphics(self.graphics)
            gp.GdipDisposeImage(self.bitmap)
            self.format = self.graphics = self.bitmap = None

    # -- frame -----------------------------------------------------------

    def begin(self):
        gp.GdipGraphicsClear(self.graphics, 0)

    def end(self):
        gp.GdipFlush(self.graphics, 1)
        return self.buffer

    # -- cached objects ----------------------------------------------------

    def _brush(self, color):
        key = _argb(color)
        brush = self._brushes.get(key)
        if brush is None:
            brush = c_void_p()
            gp.GdipCreateSolidFill(key, byref(brush))
            self._brushes[key] = brush
        return brush

    def _pen(self, color, width, cap="butt"):
        key = (_argb(color), round(width, 2), cap)
        pen = self._pens.get(key)
        if pen is None:
            pen = c_void_p()
            gp.GdipCreatePen1(key[0], key[1], 2, byref(pen))
            if cap == "round":
                gp.GdipSetPenLineCap197819(pen, 2, 2, 2)
            gp.GdipSetPenLineJoin(pen, 2)
            self._pens[key] = pen
        return pen

    def _font(self, size, weight):
        key = (size, weight)
        font = self._fonts.get(key)
        if font is None:
            name, style = FAMILIES.get(weight, FAMILIES[400])
            family = c_void_p()
            if gp.GdipCreateFontFamilyFromName(name, None, byref(family)):
                gp.GdipCreateFontFamilyFromName(FALLBACK_FAMILY, None, byref(family))
            font_handle = c_void_p()
            gp.GdipCreateFont(family, size, style, 2, byref(font_handle))
            ascent, em = c_uint16(), c_uint16()
            gp.GdipGetCellAscent(family, style, byref(ascent))
            gp.GdipGetEmHeight(family, style, byref(em))
            gp.GdipDeleteFontFamily(family)  # the font has its own hold of it
            # (font handle, ascent in em-fraction for baseline placement)
            font = self._fonts[key] = (font_handle, size * ascent.value / max(1, em.value))
        return font

    def _rounded_path(self, x, y, w, h, r):
        key = (round(x, 1), round(y, 1), round(w, 1), round(h, 1), r)
        path = self._round_paths.get(key)
        if path is None:
            if len(self._round_paths) > 300:
                for cached in self._round_paths.values():
                    gp.GdipDeletePath(cached)
                self._round_paths.clear()
            d = 2 * r
            path = c_void_p()
            gp.GdipCreatePath(0, byref(path))
            gp.GdipAddPathArc(path, x, y, d, d, 180, 90)
            gp.GdipAddPathArc(path, x + w - d, y, d, d, 270, 90)
            gp.GdipAddPathArc(path, x + w - d, y + h - d, d, d, 0, 90)
            gp.GdipAddPathArc(path, x, y + h - d, d, d, 90, 90)
            gp.GdipClosePathFigure(path)
            self._round_paths[key] = path
        return path

    def _glow_pen(self, glow, base_width, has_stroke, cap):
        """The spike's cheap glow: four wider, fainter round-capped strokes."""
        radius, color = glow
        r, g, b, a = color
        faint = (r, g, b, a * 0.13)
        base = base_width if has_stroke else 0
        return [
            self._pen(faint, base + 2 * radius * i / 4, cap)
            for i in range(4, 0, -1)
        ]

    # -- primitives ---------------------------------------------------------

    def rect(self, x, y, w, h, fill=None, stroke=None, sw=1, r=0, glow=None):
        if glow:
            for pen in self._glow_pen(glow, sw, bool(stroke), "round"):
                gp.GdipDrawRectangle(self.graphics, pen, x, y, w, h)
        if r:
            path = self._rounded_path(x, y, w, h, r)
            if fill:
                gp.GdipFillPath(self.graphics, self._brush(fill), path)
            if stroke:
                gp.GdipDrawPath(self.graphics, self._pen(stroke, sw), path)
            return
        if fill:
            gp.GdipFillRectangle(self.graphics, self._brush(fill), x, y, w, h)
        if stroke:
            gp.GdipDrawRectangle(self.graphics, self._pen(stroke, sw), x, y, w, h)

    def poly(self, points, fill=None, stroke=None, sw=1, closed=True, glow=None):
        n = len(points)
        array = (_PointF * n)(*[_PointF(px, py) for px, py in points])
        draw = gp.GdipDrawPolygon if closed else gp.GdipDrawLines
        if glow:
            for pen in self._glow_pen(glow, sw, bool(stroke), "round"):
                draw(self.graphics, pen, array, n)
        if fill and closed:
            gp.GdipFillPolygon(self.graphics, self._brush(fill), array, n, 1)
        if stroke:
            draw(self.graphics, self._pen(stroke, sw), array, n)

    def line(self, x1, y1, x2, y2, color, sw=1, cap="butt", glow=None):
        if glow:
            for pen in self._glow_pen(glow, sw, True, cap):
                gp.GdipDrawLine(self.graphics, pen, x1, y1, x2, y2)
        gp.GdipDrawLine(self.graphics, self._pen(color, sw, cap), x1, y1, x2, y2)

    def arc(self, cx, cy, radius, start_deg, sweep_deg, color, sw, cap="butt", glow=None):
        x, y, d = cx - radius, cy - radius, 2 * radius
        if glow:
            for pen in self._glow_pen(glow, sw, True, cap):
                gp.GdipDrawArc(self.graphics, pen, x, y, d, d, start_deg - 90, sweep_deg)
        gp.GdipDrawArc(self.graphics, self._pen(color, sw, cap), x, y, d, d, start_deg - 90, sweep_deg)

    def circle(self, cx, cy, r, fill=None, stroke=None, sw=1, glow=None):
        x, y, d = cx - r, cy - r, 2 * r
        if glow:
            for pen in self._glow_pen(glow, sw, bool(stroke), "round"):
                gp.GdipDrawEllipse(self.graphics, pen, x, y, d, d)
        if fill:
            gp.GdipFillEllipse(self.graphics, self._brush(fill), x, y, d, d)
        if stroke:
            gp.GdipDrawEllipse(self.graphics, self._pen(stroke, sw), x, y, d, d)

    def image(self, picture, x, y, w, h):
        """A Picture in that rectangle: pixel by pixel when it has as many as the rectangle at
        this scale. It looks best so, and a map costs a tenth of what it takes to smooth it."""
        same = abs(w * self.scale - picture.width) < 0.01 and abs(h * self.scale - picture.height) < 0.01
        gp.GdipSetInterpolationMode(self.graphics, PIXEL_BY_PIXEL if same else SMOOTH)
        gp.GdipDrawImageRectRect(self.graphics, picture.handle, x, y, w, h, 0, 0, picture.width, picture.height, UNIT_PIXEL, None, None, None)

    def text_width(self, s, size, weight=400):
        key = (s, size, weight)
        width = self._widths.get(key)
        if width is None:
            box, chars, fit = _RectF(), c_int(), c_int()
            gp.GdipMeasureString(
                self.graphics, s, len(s), self._font(size, weight)[0],
                byref(_RectF(0, 0, 4000, 200)), self.format,
                byref(box), byref(chars), byref(fit),
            )
            if len(self._widths) > 4000:
                self._widths.clear()
            width = self._widths[key] = box.w
        return width

    def text(self, x, y, s, size, color, align="l", weight=400, glow=None):
        """`y` is the baseline; align is l, c or r."""
        if not s:
            return
        font, ascent = self._font(size, weight)
        if align != "l":
            w = self.text_width(s, size, weight)
            x -= w if align == "r" else w / 2
        gp.GdipDrawString(
            self.graphics, s, len(s), font,
            byref(_RectF(x, y - ascent, 4000, 200)), self.format, self._brush(color),
        )