r"""Tests for windows on monitors of other scales, and in another order.

2026-12-30 (a player with 200 % on the primary monitor and 150 % on the other): the
window shrank to nothing, and the tabs answered far to the right of where they are drawn.
Nothing is shown: Windows' own notice of another scale goes to windows that stay hidden.

Run from the repo root:
    .venv\Scripts\python.exe -B packages\wxhud\tests\test_mixed_dpi.py
"""

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


# As gui.py does, and before any window: wx does nothing with the notice otherwise.
_aware = ctypes.WinDLL("user32").SetProcessDpiAwarenessContext
_aware.argtypes, _aware.restype = [ctypes.c_void_p], ctypes.c_bool
check("(precondition) the process minds each monitor's scale", _aware(ctypes.c_void_p(-4)))

import wx  # noqa: E402

from wxhud import ConfirmDialog, HudFrame, Section, Tabs  # noqa: E402
from wxhud.painter import Painter  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click, ensure_app, paint  # noqa: E402
from wxhud.widget import Widget  # noqa: E402
from wxhud.widgets import Label  # noqa: E402
from wxhud.window import SurfaceWindow  # noqa: E402

ensure_app()
WM_DPICHANGED = 0x02E0
user32 = ctypes.WinDLL("user32")  # an instance of our own: these types are nobody else's
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


def tell_scale(window, dpi, rect):
    """What Windows sends when a window goes to a monitor of another scale."""
    x, y, w, h = rect
    asked = wintypes.RECT(x, y, x + w, y + h)
    user32.SendMessageW(window.GetHandle(), WM_DPICHANGED, dpi | (dpi << 16), ctypes.addressof(asked))


class Screens:
    """wx.Display for as long as the `with` lasts: `areas` in Windows' order, one of them
    the primary, and each with its scale."""

    def __init__(self, areas, primary=0, scales=None):
        self.areas, self.primary, self.scales = areas, primary, scales or [1.0] * len(areas)

    def scale_at(self, window):
        rect = window.GetTopLevelParent().GetRect()
        cx, cy = rect.x + rect.width / 2, rect.y + rect.height / 2
        for (x, y, w, h), scale in zip(self.areas, self.scales):
            if x <= cx < x + w and y <= cy < y + h:
                return scale
        return self.scales[self.primary]

    def __enter__(self):
        screens = self

        class Display:
            def __init__(self, index=0):
                self._index = index

            @staticmethod
            def GetCount():  # noqa: N802 - as wx has it
                return len(screens.areas)

            def GetClientArea(self):  # noqa: N802
                return wx.Rect(*screens.areas[self._index])

            def IsPrimary(self):  # noqa: N802
                return self._index == screens.primary

        self._real, wx.Display = wx.Display, Display
        SurfaceWindow.GetDPIScaleFactor = lambda window: screens.scale_at(window)
        return self

    def __exit__(self, *_exc):
        wx.Display = self._real
        del SurfaceWindow.GetDPIScaleFactor


PRIMARY, LEFT = (0, 0, 1920, 1032), (-1920, 0, 1920, 1032)


def another_scale():
    frame = HudFrame("T", Widget(), size=(820, 640), min_size=(560, 420), geometry=(100, 100, 820, 640))
    for dpi, rect in ((192, (100, 100, 1640, 1280)), (144, (100, 100, 1230, 960)), (96, (100, 100, 820, 640))):
        tell_scale(frame, dpi, rect)
        check(f"at {dpi * 100 // 96} % the window takes the size that Windows gives it", tuple(frame.GetRect()) == rect, tuple(frame.GetRect()))
        check("... and what is drawn fills it", tuple(frame.window.GetSize()) == rect[2:], tuple(frame.window.GetSize()))
    frame.Destroy()
    dialog = ConfirmDialog(None, "T", "A message")
    x, y, w, h = dialog.GetRect()
    rect = (x, y, w * 2, h * 2)
    tell_scale(dialog, 192, rect)
    check("a dialog takes it too", tuple(dialog.GetRect()) == rect and tuple(dialog.window.GetSize()) == rect[2:],
          (tuple(dialog.GetRect()), tuple(dialog.window.GetSize()), rect))
    dialog.Destroy()


def first_place():
    with Screens([LEFT, PRIMARY], primary=1):
        frame = HudFrame("T", Widget(), size=(820, 640))
        check("with nothing saved it is on the primary monitor, whatever Windows lists first",
              tuple(frame.GetRect()) == (550, 196, 820, 640), tuple(frame.GetRect()))
        frame.Destroy()
        frame = HudFrame("T", Widget(), size=(820, 640), geometry=(-1500, 100, 820, 640))
        check("one saved on the other monitor stays there", tuple(frame.GetRect()) == (-1500, 100, 820, 640), tuple(frame.GetRect()))
        frame.Destroy()
        dialog = ConfirmDialog(None, "T", "A message")
        check("a dialog with no window under it is on the primary one too", dialog.GetRect().x >= 0, tuple(dialog.GetRect()))
        dialog.Destroy()
    with Screens([LEFT, PRIMARY], primary=1, scales=[1.5, 1.0]):
        frame = HudFrame("T", Widget(), size=(820, 640), min_size=(560, 420), geometry=(-1500, 50, 600, 500))
        check("its smallest size is of the monitor where it goes", tuple(frame.GetSize()) == (840, 630) and frame.window.scale == 1.5,
              (tuple(frame.GetSize()), frame.window.scale))
        frame.Destroy()


def back_in_sight():
    with Screens([PRIMARY, LEFT]):
        frame = HudFrame("T", Widget(), size=(820, 640), min_size=(560, 420), geometry=(-1500, 100, 820, 640))
        frame.bring_into_sight()
        check("a window in sight is left where it is", tuple(frame.GetRect()) == (-1500, 100, 820, 640), tuple(frame.GetRect()))
        half = (-400, 100, 820, 640)
        frame.SetRect(half)
        frame.bring_into_sight()
        check("... one across two monitors as well", tuple(frame.GetRect()) == half, tuple(frame.GetRect()))
        frame.SetRect((-1500, 100, 820, 640))
    with Screens([PRIMARY]):
        frame.bring_into_sight()
        check("its monitor gone, it comes to the one there is", tuple(frame.GetRect()) == (550, 196, 820, 640), tuple(frame.GetRect()))
        user32.SetWindowPos(wintypes.HWND(frame.GetHandle()), None, 300, 200, 2, 2, 0x0014)
        frame.bring_into_sight()
        check("one that has shrunk is as large as at first", tuple(frame.GetSize()) == (820, 640), tuple(frame.GetSize()))
        frame.SetRect((10, 20, 600, 500))
        frame.reset_place()
        check("reset_place: the first size, in the middle of the primary monitor", tuple(frame.GetRect()) == (550, 196, 820, 640), tuple(frame.GetRect()))
        frame.Destroy()


def tabs_where_they_are_drawn():
    """The widths of the paint are not those of the measuring context: at 200 % they were far apart."""
    real = Painter.text_width
    drawn = {}
    real_text = Painter.text

    def text(self, x, y, s, *args, **kwargs):
        drawn[s] = x
        return real_text(self, x, y, s, *args, **kwargs)

    from wxhud.painter import measuring_painter
    measuring = measuring_painter()
    Painter.text_width = lambda self, *args, **kwargs: real(self, *args, **kwargs) * (2 if self is measuring else 1)
    Painter.text = text
    try:
        names = ["Status", "Groups", "Actions", "Settings", "Captures"]
        tabs = Tabs([(name, Widget()) for name in names])
        surface = Surface(tabs)
        surface.resize(820, 300)
        paint(surface)
        for index in (3, 1, 4, 2, 0):
            click(surface, drawn[names[index].upper()] + 5, 10)
            check(f"a click on {names[index].upper()}, where it is drawn, opens it", tabs.index == index, tabs.index)
        part = Section("Title", Label("a"), advanced=[Label("b")])
        surface = Surface(part)
        surface.resize(400, 200)
        paint(surface)
        click(surface, 400 - 8 - 70 * 1.6, 8)
        check("a click well to the left of ADVANCED opens nothing", not part.expanded)
        click(surface, 400 - 8 - 20, 8)
        check("... on it, it does", part.expanded)
    finally:
        Painter.text_width, Painter.text = real, real_text


section("another scale", another_scale)
section("the first place", first_place)
section("back in sight", back_in_sight)
section("the tabs", tabs_where_they_are_drawn)
print()
print("FAILURES: " + (f"{len(failures)}: " + ", ".join(failures) if failures else "none"))
sys.exit(1 if failures else 0)
