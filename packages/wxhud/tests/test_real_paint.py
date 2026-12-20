r"""Acceptance tests for the real window's paint (review item 127).

Written by the reviewer before the fix: implement until this prints
"FAILURES: none" and exits 0; do not edit these checks (say so in
revision.md if one looks wrong).

The bug: the first real window, the gallery, painted nothing and logged
    TypeError: GraphicsRenderer.CreateContext(): arguments did not match any
    overloaded call: ... argument 2 has unexpected type 'AutoBufferedPaintDC'
on every EVT_PAINT. The wrapper of wx.AutoBufferedPaintDC derives from wx.DC
alone, so it matches none of CreateContext's overloads (window, WindowDC,
MemoryDC, PrinterDC). The earlier tests put a wx.MemoryDC in its place,
which CreateContext accepts, so they could not see it.

Rules these checks pin:
- The window draws the surface offscreen, into a bitmap through a memory DC
  with the window's renderer (the path `render_to_bitmap()` and every test
  already use), and hands the finished bitmap to the paint DC with
  DrawBitmap or Blit. It never makes a graphics context on the paint DC
  itself, whatever its type.
- What reaches the paint DC is what `render_to_bitmap()` draws, on both
  renderers.
- A paint of part of the window (the update region of an invalidated rect)
  repaints that part and leaves the rest as it was: nothing outside the
  region turns to background.

The paint DC is replaced by a recorder that is no wx type at all; it accepts
DrawBitmap and Blit (and harmless clipping and clearing calls), and the test
puts the pieces together on a canvas to compare them with the full render.
No window is shown.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_real_paint.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import wx  # noqa: E402

from wxhud.testing import differs, ensure_app  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Button, Label  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
FRAMES = []
RECORDERS = []
SENTINEL = (255, 0, 255)  # never drawn by the theme: marks what no piece covered


class Swatch(Widget):
    """Fills its rect with the theme's CYAN."""

    def paint(self, painter):
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=painter.theme.cyan)


class Board(Widget):
    """Places each (widget, x, y, w, h) at that rect."""

    def __init__(self, *spots):
        super().__init__()
        self.spots = spots
        for spot in spots:
            self.add(spot[0])

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for widget, sx, sy, sw, sh in self.spots:
            widget.layout(sx, sy, sw, sh)


def copy(bitmap, x=0, y=0, w=None, h=None):
    w = bitmap.GetWidth() - x if w is None else w
    h = bitmap.GetHeight() - y if h is None else h
    return bitmap.GetSubBitmap(wx.Rect(int(x), int(y), int(w), int(h)))


class RecorderDC:
    """Takes the paint DC's place. Like wx.AutoBufferedPaintDC, it matches
    none of CreateContext's overloads; it records the bitmaps drawn on it."""

    def __init__(self, window, *args):
        self.window = window
        self.pieces = []  # (x, y, bitmap)
        RECORDERS.append(self)

    def DrawBitmap(self, bitmap, x, y=None, useMask=False):
        if isinstance(x, wx.Point):
            x, y = x.x, x.y
        self.pieces.append((int(x), int(y), copy(bitmap)))

    def Blit(self, xdest, ydest, width=None, height=None, source=None, xsrc=0, ysrc=0, *rest, **kwargs):
        if isinstance(xdest, wx.Point):  # Blit(destPt, size, source, srcPt, ...)
            dest, size, source, src = xdest, ydest, width, height
            xdest, ydest, width, height, xsrc, ysrc = dest.x, dest.y, size.width, size.height, src.x, src.y
        self.pieces.append((int(xdest), int(ydest),
                            copy(source.GetSelectedBitmap(), xsrc, ysrc, width, height)))
        return True

    def SetClippingRegion(self, *args):
        pass

    def DestroyClippingRegion(self):
        pass

    def Clear(self):
        pass

    def IsOk(self):
        return True

    def GetSize(self):
        return self.window.GetClientSize()


def window_for(root, size, renderer):
    frame = wx.Frame(None)
    FRAMES.append(frame)
    window = SurfaceWindow(frame, root, renderer=renderer)
    window.SetSize(size)
    window.scale = 1.0
    return window


def send_paint(window, box):
    """One EVT_PAINT with the given update box, the paint DC replaced by a recorder."""
    window.GetUpdateRegion = lambda: wx.Region(*box)
    names = ("AutoBufferedPaintDC", "PaintDC", "BufferedPaintDC", "ClientDC")
    saved = {name: getattr(wx, name) for name in names}
    for name in names:
        setattr(wx, name, RecorderDC)
    before = len(RECORDERS)
    error_before = getattr(sys, "last_value", None)
    try:
        event = wx.PyEvent(window.GetId(), wx.wxEVT_PAINT)
        event.SetEventObject(window)
        window.GetEventHandler().ProcessEvent(event)
    finally:
        for name, value in saved.items():
            setattr(wx, name, value)
    raised = getattr(sys, "last_value", None) is not error_before
    recorders = RECORDERS[before:]
    return recorders[0] if recorders else None, raised


def new_canvas(size):
    canvas = wx.Bitmap(size[0], size[1], 32)
    dc = wx.MemoryDC(canvas)
    dc.SetBackground(wx.Brush(wx.Colour(*SENTINEL)))
    dc.Clear()
    dc.SelectObject(wx.NullBitmap)
    return canvas


def lay(canvas, recorder):
    dc = wx.MemoryDC(canvas)
    for x, y, bitmap in recorder.pieces:
        dc.DrawBitmap(bitmap, x, y)
    dc.SelectObject(wx.NullBitmap)


SIZE = (200, 100)
for renderer in ("default", "direct2d"):
    label = Label("Off")
    scene = Board((Swatch(), 10, 10, 20, 20), (Button("APPLY"), 60, 10, 80, 22), (label, 10, 50, 150, 22))
    window = window_for(scene, SIZE, renderer)

    recorder, raised = send_paint(window, (0, 0) + SIZE)
    check(f"[{renderer}] EVT_PAINT on a paint DC of no Python DC type raises nothing (item 127)",
          not raised, getattr(sys, "last_value", None))
    check(f"[{renderer}] ... and hands the paint DC a finished bitmap (item 127)",
          recorder is not None and len(recorder.pieces) >= 1, recorder and recorder.pieces)
    canvas = new_canvas(SIZE)
    if recorder is not None:
        lay(canvas, recorder)
    check(f"[{renderer}] what reaches the paint DC is what render_to_bitmap() draws (item 127)",
          not differs(canvas, window.render_to_bitmap(), (0, 0) + SIZE))

    label.set_text("Connected")
    lx, ly, lw, lh = (int(v) for v in label.rect)
    recorder, raised = send_paint(window, (lx, ly, lw, lh))
    if recorder is not None:
        lay(canvas, recorder)
    check(f"[{renderer}] a paint of part of the window raises nothing (item 127)", not raised)
    check(f"[{renderer}] ... repaints that part and keeps the rest: the whole window matches the full render "
          "(item 127)", not differs(canvas, window.render_to_bitmap(), (0, 0) + SIZE))

for frame in FRAMES:
    frame.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
