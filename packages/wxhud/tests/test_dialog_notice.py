r"""ConfirmDialog as a notice (2026-12-25): the app asks about its updates with it, and it is
the first dialog that appears with no window behind it.

- ConfirmDialog(..., cancel=None) and confirm(..., cancel=None): there is nothing to choose,
  so OK is alone, right-aligned and focused, also when danger. It answers True; Escape and
  the close icon answer False.
- A line of the message wider than 480 px is cut at its words (Painter.wrap) in as many
  labels as it needs, in order, and nothing of it is lost; a shorter line stays as it was
  written, one label each, an empty one too. The rule of the display's height goes on: only
  the lines that fit, the last one ending in an ellipsis.
- The wx window has the title (GetTitle(): what the taskbar and Alt+Tab say) and the icons of
  the app's top window when that one has any; with no such window, or one without icons, it
  is built all the same. It still has no native caption.

- details=(title, lines) puts a list under the message (2026-12-31, the About's changes): its title, and a line
  for each thing, cut at its words with what follows under its first letter. It is as tall as it needs, up to
  DETAILS_H; from there it scrolls with the wheel. With no lines there is nothing of it. On a display with little
  room it is the list that gives way.

Nothing here shows a window: Show and ShowModal are recorders for the whole run.

Run from the project root:  .venv\Scripts\python.exe -B packages\wxhud\tests\test_dialog_notice.py
"""

import ctypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii")[:900])
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box
SHOWN = []
for _cls, _method, _value in ((wx.Frame, "Show", False), (wx.Dialog, "Show", False), (wx.Dialog, "ShowModal", wx.ID_CANCEL)):
    setattr(_cls, _method, lambda self, *a, _n=_method, _v=_value, **k: SHOWN.append(f"{type(self).__name__}.{_n}") or _v)

from wxhud import Button, IconButton, Label, confirm  # noqa: E402
from wxhud import dialog as dialog_module  # noqa: E402
from wxhud.dialog import ConfirmDialog  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402
from wxhud.testing import click, press, wheel  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402

MP = measuring_painter()
WIDEST = 480
REASON = ("The update could not be downloaded: <urlopen error [WinError 10060] A connection attempt failed because the connected party did not "
          "properly respond after a period of time, or established connection failed because connected host has failed to respond>")
BUILT = []


def build(*args, **kwargs):
    dlg = ConfirmDialog(*args, **kwargs)
    BUILT.append(dlg)
    dlg.window.scale = 1.0
    return dlg


def widgets(dlg, kind):
    found, waiting = [], [dlg.window.surface.root]
    while waiting:
        widget = waiting.pop()
        waiting += widget.children
        if isinstance(widget, kind) and not (kind is Button and isinstance(widget, IconButton)):
            found.append(widget)
    return sorted(found, key=lambda w: (w.rect[1], w.rect[0]))


def lines(dlg, title):
    return [w for w in widgets(dlg, Label) if w.text != title]


def middle(widget):
    x, y, w, h = widget.rect
    return x + w / 2, y + h / 2


def size(dlg):
    """The dialog's size as its surface counts it."""
    return dlg.window.surface.size


# 1. One button ------------------------------------------------------------------------------------

def one_button():
    dlg = build(None, "Update failed", "It could not be downloaded.", cancel=None)
    buttons = widgets(dlg, Button)
    check("nothing to choose: OK alone, the primary one", [(b.text, b.kind) for b in buttons] == [("OK", "primary")], [(b.text, b.kind) for b in buttons])
    check("... with the focus", dlg.window.surface.focused is buttons[-1], dlg.window.surface.focused)
    wide, _tall = size(dlg)
    x, _y, w, _h = buttons[-1].rect
    check("... at the right, inside the window", x > wide / 2 and x + w <= wide - 4, (buttons[-1].rect, wide))
    two = widgets(build(None, "Update failed", "It could not be downloaded."), Button)
    check("... where it is with Cancel at its side", two[-1].text == "OK" and abs(two[-1].rect[0] - x) < 1 and abs(two[-1].rect[1] - buttons[-1].rect[1]) < 1,
          (two[-1].rect, buttons[-1].rect))
    odd = build(None, "T", "msg", ok="GOT IT", cancel=None, danger=True)
    alone = widgets(odd, Button)
    check("a dangerous one too, with its own word", [(b.text, b.kind) for b in alone] == [("GOT IT", "danger")] and odd.window.surface.focused is alone[0],
          [(b.text, b.kind) for b in alone])

    def answered(how):
        dlg = build(None, "T", "msg", cancel=None)
        ends = []
        dlg.IsModal, dlg.EndModal = (lambda: True), ends.append
        surface = dlg.window.surface
        if how == "ok":
            click(surface, *middle(widgets(dlg, Button)[0]))
        elif how == "close":
            click(surface, *middle(next(w for w in widgets(dlg, IconButton) if w.icon == "close")))
        else:
            press(surface, how)
        return dlg.result, len(ends)

    got = {how: answered(how) for how in ("ok", "enter", "escape", "close")}
    check("OK and Enter answer True, Escape and the close icon False, each ending it once",
          got == {"ok": (True, 1), "enter": (True, 1), "escape": (False, 1), "close": (False, 1)}, got)

    real, seen = ConfirmDialog.ShowModal, []

    def shown(self):
        seen.append([b.text for b in widgets(self, Button)])
        self.IsModal, self.EndModal = (lambda: True), (lambda code: None)
        press(self.window.surface, "enter")
        return wx.ID_OK

    ConfirmDialog.ShowModal = shown
    try:
        got = confirm(None, "T", "msg", cancel=None), confirm(None, "T", "msg", "YES", "NO")
    finally:
        ConfirmDialog.ShowModal = real
    check("confirm() takes it too, and still has two buttons when it is told two", got == (True, True) and seen == [["OK"], ["NO", "YES"]], (got, seen))


section("one button", one_button)


# 2. Long lines ------------------------------------------------------------------------------------

def long_lines():
    dlg = build(None, "Update failed", REASON, cancel=None)
    got = lines(dlg, "Update failed")
    check("a long line is cut in as many as it needs, with all its words in order", len(got) > 1 and " ".join(w.text for w in got) == REASON,
          [w.text for w in got])
    check("... none of them wider than 480 px", max(MP.text_width(w.text, T.size_body, 400) for w in got) <= WIDEST, [w.text for w in got])
    full = [MP.text_width(a.text + " " + b.text.split(" ")[0], T.size_body, 400) > WIDEST for a, b in zip(got, got[1:])]
    check("... each with all the words it can hold", all(full), full)
    wide, tall = size(dlg)
    check("... each drawn whole, under the one before, and above the button",
          all(MP.text_width(w.text, T.size_body, 400) <= w.rect[2] + 0.5 for w in got)
          and all(a.rect[1] + a.rect[3] <= b.rect[1] + 0.5 for a, b in zip(got, got[1:]))
          and got[-1].rect[1] + got[-1].rect[3] <= widgets(dlg, Button)[0].rect[1] + 0.5 and widgets(dlg, Button)[0].rect[1] + T.row_h <= tall,
          [w.rect for w in got])
    check("the dialog is as wide as a line and its margins", wide <= WIDEST + 24, (wide, tall))

    written = ["Two  spaces stay", "", "a short one"]
    dlg = build(None, "T", "\n".join(written))
    check("short lines are as they were written, an empty one too", [w.text for w in lines(dlg, "T")] == written, [w.text for w in lines(dlg, "T")])
    just = "i" * next(n for n in range(1, 2000) if MP.text_width("i" * (n + 1), T.size_body, 400) > WIDEST)
    dlg = build(None, "T", just)
    check("one that fits by a hair is not cut", [w.text for w in lines(dlg, "T")] == [just], len(lines(dlg, "T")))
    dlg = build(None, "T", "first\n" + REASON + "\nlast")
    got = [w.text for w in lines(dlg, "T")]
    check("only the long one is", got[0] == "first" and got[-1] == "last" and " ".join(got[1:-1]) == REASON, got)
    dlg = build(None, "T", "W" * 300)
    got = [w.text for w in lines(dlg, "T")]
    check("a word that fills several lines is cut inside", "".join(got) == "W" * 300 and len(got) > 1, got)
    title = "A title that is quite a lot wider than any line of the message can be, so that it is what counts"
    dlg = build(None, title, "short")
    check("a wide title still makes it as wide as it needs", size(dlg)[0] > MP.text_width(title, 12, 700), size(dlg))

    def fitting(area, message):
        """The lines of a dialog on a display of this size."""
        class Display:
            def __init__(self, _index=0):
                pass

            @staticmethod
            def GetCount():  # noqa: N802 - as wx has it
                return 1

            def GetClientArea(self):  # noqa: N802
                return wx.Rect(0, 0, *area)

            def IsPrimary(self):  # noqa: N802
                return True

        real, dialog_module.wx.Display = wx.Display, Display
        try:
            dlg = ConfirmDialog(None, "T", message)
        finally:
            dialog_module.wx.Display = real
        BUILT.append(dlg)
        return dlg, [w.text for w in lines(dlg, "T")]

    dlg, got = fitting((900, 300), "\n".join([REASON] * 20))
    check("more lines than the display has room for: those that fit, and an ellipsis", 1 < len(got) < 20 and got[-1].endswith("\u2026")
          and dlg.GetSize()[1] <= 300, (len(got), tuple(dlg.GetSize())))


section("long lines", long_lines)


# 3. A list under the message -----------------------------------------------------------------------

def details():
    few, many = ["The first change", "Another one"], [f"Change number {n}" for n in range(30)]
    plain = build(None, "About", "One\nTwo", ok="GITHUB", cancel="CLOSE")
    dlg = build(None, "About", "One\nTwo", ok="GITHUB", cancel="CLOSE", details=("Recent changes", few))
    words = [w.text for w in lines(dlg, "About")]
    check("the message, the list's title and each thing in it, in order", [one for one in words if one != "\u2022"] == ["One", "Two", "Recent changes", *few] and words.count("\u2022") == 2, words)
    views = widgets(dlg, ScrollView)
    check("a short list needs no scroll, and makes it as tall as it needs", len(views) == 1 and views[0].max_offset() <= 0 and size(plain)[1] < size(dlg)[1] < size(plain)[1] + dialog_module.DETAILS_H, (size(plain), size(dlg)))
    buttons = widgets(dlg, Button)
    check("... with the buttons under it, inside the window", views[0].rect[1] + views[0].rect[3] <= buttons[0].rect[1] + 0.5 and buttons[-1].rect[1] + buttons[-1].rect[3] <= size(dlg)[1], (views[0].rect, buttons[0].rect, size(dlg)))
    check("nothing to tell: as with no list at all", size(build(None, "About", "One\nTwo", ok="GITHUB", cancel="CLOSE", details=("Recent changes", []))) == size(plain) and not widgets(plain, ScrollView))

    dlg = build(None, "About", "One\nTwo", details=("Recent changes", many))
    view = widgets(dlg, ScrollView)[0]
    x, y, w, h = view.rect
    check("a long one scrolls, and is no taller than DETAILS_H", abs(h - dialog_module.DETAILS_H) < 1 and view.max_offset() > 0, (view.rect, view.max_offset()))
    wheel(dlg.window.surface, x + w / 2, y + h / 2, -3)
    check("... with the wheel", view.offset > 0, view.offset)
    press(dlg.window.surface, "enter")
    check("... and the buttons answer as ever", dlg.result is True, dlg.result)

    dlg = build(None, "About", "One", details=("Recent changes", [REASON, "last"]))
    view = widgets(dlg, ScrollView)[0]
    pieces = [w for w in widgets(dlg, Label) if w.text not in ("About", "One", "Recent changes", "\u2022", "last")]
    check("a long thing is cut at its words, nothing lost, and what follows goes under its first letter", len(pieces) > 1 and " ".join(w.text for w in pieces) == REASON and len({w.rect[0] for w in pieces}) == 1, [(w.text, w.rect) for w in pieces])
    check("... each piece whole, and clear of the thumb", all(MP.text_width(w.text, T.size_body, 400) <= w.rect[2] + 0.5 and w.rect[0] + MP.text_width(w.text, T.size_body, 400) <= view.rect[0] + view.rect[2] - ScrollView.THUMB_W for w in pieces), [w.rect for w in pieces])
    check("the dialog is as wide as a line of a message may be, and a little more for the point and the thumb", size(dlg)[0] <= WIDEST + 60, size(dlg))

    class Display:
        area = (900, 1000)

        def __init__(self, _index=0):
            pass

        @staticmethod
        def GetCount():  # noqa: N802 - as wx has it
            return 1

        def GetClientArea(self):  # noqa: N802
            return wx.Rect(0, 0, *self.area)

        def IsPrimary(self):  # noqa: N802
            return True

    real, dialog_module.wx.Display = wx.Display, Display
    try:
        for area, there in (((900, 1000), True), ((900, 230), True), ((900, 170), False)):
            Display.area = area
            dlg = ConfirmDialog(None, "About", "One\nTwo", details=("Recent changes", many))
            BUILT.append(dlg)
            views, buttons = widgets(dlg, ScrollView), widgets(dlg, Button)
            ends = max((view.rect[1] + view.rect[3] for view in views), default=0)
            check(f"on a display {area[1]} px high it is {'shorter' if there else 'left out'}, and the message and the buttons are whole", bool(views) is there and dlg.GetSize()[1] <= area[1]
                  and ends <= buttons[0].rect[1] + 0.5 and {"One", "Two"} <= {w.text for w in lines(dlg, "About")}, (tuple(dlg.GetSize()), [view.rect for view in views], buttons[0].rect))
    finally:
        dialog_module.wx.Display = real

    real, seen = ConfirmDialog.ShowModal, []

    def shown(self):
        seen.append(len(widgets(self, ScrollView)))
        return wx.ID_CANCEL

    ConfirmDialog.ShowModal = shown
    try:
        confirm(None, "T", "msg", details=("Changes", few))
    finally:
        ConfirmDialog.ShowModal = real
    check("confirm() takes it too", seen == [1], seen)


section("a list under the message", details)


# 4. What Windows says of it ------------------------------------------------------------------------

user32 = ctypes.WinDLL("user32")
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]


def named():
    dlg = build(None, "Update available", "msg")
    check("with no other window at all it is built, without an icon", dlg.GetIcons().IsEmpty())
    check("the taskbar and Alt+Tab can say its title", dlg.GetTitle() == "Update available", dlg.GetTitle())
    check("... and it still has no caption of Windows", not user32.GetWindowLongW(int(dlg.GetHandle()), -16) & 0x00C00000
          and tuple(dlg.GetClientSize()) == tuple(dlg.GetSize()), (tuple(dlg.GetClientSize()), tuple(dlg.GetSize())))
    drawn = [w for w in widgets(dlg, Label) if w.text == "msg"]
    check("... nor is anything of it drawn elsewhere", len(drawn) == 1 and drawn[0].rect[1] >= 32, [w.rect for w in drawn])

    frame = wx.Frame(None)
    app.SetTopWindow(frame)
    check("the app's window without an icon: none either", build(None, "T", "msg").GetIcons().IsEmpty())
    bitmap = wx.Bitmap(16, 16)
    icon = wx.Icon()
    icon.CopyFromBitmap(bitmap)
    frame.SetIcon(icon)
    for who, parent in (("no parent", None), ("the window as its parent", frame)):
        got = build(parent, "T", "msg").GetIcons()
        check(f"it has the icon of the app's window ({who})", got.GetIconCount() == 1 and got.GetIconByIndex(0).GetWidth() == 16, got.GetIconCount())
    app.SetTopWindow(None)
    for dlg in BUILT:
        dlg.Destroy()
    frame.Destroy()


section("what Windows says of it", named)
check("no window was shown", SHOWN == [], SHOWN)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
