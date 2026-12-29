r"""Edge cases of the confirm dialog as a notice (review items 318 and 319)
that the reviewer's test_dialog_notice.py and the root tests/test_update_question.py
leave open — protocol "Before coding a task item", step 3.

The reviewer's checks pin the notice's one button and its answers, the 480 px
wrap and the height rule over the cut lines, the title and the top window's
icons, and the update question in the app's look. These cover what they leave
out:

- cancel=None with danger: DELETE alone at the right and focused, the four
  answers (OK and Enter True, Escape and the close icon False, each ending it
  once), and a second answer that answers no more.
- the wrap's boundary from the other side: the line one character wider than
  the one that fits is cut inside it; a short line stays as written even where
  wrapping would change it (double and trailing spaces); an empty message
  alone is one empty Label.
- the icons when the top window is taken away again: a dialog built after
  SetTopWindow(None), over one with an icon, has none; and a dialog wearing
  the icon keeps its title.
- the update question's edges at the gui level: the failed-download notice
  with no window goes on the first display, and over a window hidden in the
  tray it goes where the window would be — the notice that tells it, with
  the whole reason cut in as many lines as it needs.

Nothing here shows a window: Show and ShowModal are recorders for the whole
run; the gui section replaces ConfirmDialog.ShowModal with one that reads the
dialog and clicks an answer, and goes to no network (the download is staged
by a stand-in that raises). Run from the repo root:

    .venv\Scripts\python.exe -B packages\wxhud\tests\agent_dialog_notice.py
"""

import ctypes
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # packages/wxhud
REPO = ROOT.parent.parent                   # the repository
sys.path.insert(0, str(ROOT / "src"))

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
NATIVE = []
for _cls, _method, _value in ((wx.Frame, "Show", False), (wx.Dialog, "Show", False), (wx.Dialog, "ShowModal", wx.ID_CANCEL)):
    setattr(_cls, _method, lambda self, *a, _n=_method, _v=_value, **k: SHOWN.append(f"{type(self).__name__}.{_n}") or _v)
wx.MessageBox = lambda *args, **kwargs: NATIVE.append(args) or wx.NO

import wxhud  # noqa: E402
from wxhud import Button, IconButton, Label  # noqa: E402
from wxhud import dialog as dialog_module  # noqa: E402
from wxhud.dialog import ConfirmDialog  # noqa: E402
from wxhud.painter import measuring_painter  # noqa: E402
from wxhud.testing import click, press  # noqa: E402
from wxhud.theme import DEFAULT_THEME as T  # noqa: E402

MP = measuring_painter()
WIDEST = 480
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


# 1. cancel=None with danger ----------------------------------------------------------------------------------------

def notice_danger():
    dlg = build(None, "Delete", "It cannot be undone.", ok="DELETE", cancel=None, danger=True)
    alone = widgets(dlg, Button)
    check("a danger notice: DELETE alone, the danger one, and the focus on it",
          [(b.text, b.kind) for b in alone] == [("DELETE", "danger")] and dlg.window.surface.focused is alone[0],
          [(b.text, b.kind) for b in alone])
    wide, _tall = size(dlg)
    x, _y, w, _h = alone[0].rect
    check("... at the right, inside the window", x > wide / 2 and x + w <= wide - 4, (alone[0].rect, wide))

    def answered(how):
        dlg = build(None, "T", "msg", ok="DELETE", cancel=None, danger=True)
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
    check("a danger notice answers like a plain one: OK and Enter True, Escape and the close icon False, each once",
          got == {"ok": (True, 1), "enter": (True, 1), "escape": (False, 1), "close": (False, 1)}, got)

    dlg = build(None, "T", "msg", cancel=None)
    ends = []
    dlg.IsModal, dlg.EndModal = (lambda: True), ends.append
    surface = dlg.window.surface
    click(surface, *middle(widgets(dlg, Button)[0]))
    click(surface, *middle(widgets(dlg, Button)[0]))  # a second answer
    check("a second answer calls EndModal no more and the result stays the first",
          len(ends) == 1 and dlg.result is True, (ends, dlg.result))


section("the notice under danger", notice_danger)


# 2. The wrap's boundary and what stays as written ------------------------------------------------------------------

def wrap_edges():
    # the reviewer's "one that fits by a hair" is the longest run that fits;
    # one character more is the other side of the line
    n = next(n for n in range(1, 2000) if MP.text_width("i" * (n + 1), T.size_body, 400) > WIDEST)
    over = "i" * (n + 1)
    dlg = build(None, "T", over)
    got = [w.text for w in lines(dlg, "T")]
    check("the line one character wider than the one that fits is cut inside it, nothing lost",
          len(got) > 1 and "".join(got) == over and max(MP.text_width(w, T.size_body, 400) for w in got) <= WIDEST,
          [len(g) for g in got])
    written = ["keep   this  ", " a  b "]
    dlg = build(None, "T", "\n".join(written))
    check("a short line stays as written even where wrapping would change it: double and trailing spaces",
          [w.text for w in lines(dlg, "T")] == written, [w.text for w in lines(dlg, "T")])
    dlg = build(None, "T", "")
    check("an empty message alone is one empty Label", [w.text for w in lines(dlg, "T")] == [""],
          [w.text for w in lines(dlg, "T")])


section("the wrap's edges", wrap_edges)


# 3. The icons when the top window goes away --------------------------------------------------------------------------

def icons_go_away():
    frame = wx.Frame(None)
    bitmap = wx.Bitmap(24, 24)
    icon = wx.Icon()
    icon.CopyFromBitmap(bitmap)
    frame.SetIcon(icon)
    app.SetTopWindow(frame)
    try:
        dlg = build(None, "T", "msg")
        icons = dlg.GetIcons()
        check("the dialog wears the top window's icon, whatever its size",
              icons.GetIconCount() == 1 and icons.GetIconByIndex(0).GetWidth() == 24, icons.GetIconCount())
        check("... and keeps its title", dlg.GetTitle() == "T", dlg.GetTitle())
    finally:
        app.SetTopWindow(None)
        frame.Destroy()
    dlg = build(None, "T", "msg")
    check("the top window taken away: the next dialog has none either",
          dlg.GetIcons().IsEmpty(), dlg.GetIcons().GetIconCount())


section("the icons when the top window goes away", icons_go_away)


# 4. The update question's edges at the gui level ---------------------------------------------------------------------

UPDATE = {"tag": "v0.1.4-abcdef0-topaz", "url": "https://example.invalid/scDashBoard.zip"}
REASON = ("An existing connection was forcibly closed by the remote host (WinError 10054) while the download "
          "was under way, so the newer release could not be fetched and staged for the swap")
ASKED = []    # every dialog: {title, lines, buttons, rect}
ANSWERS = []  # the button to click in each, in order


def shown(self):
    """In place of ShowModal: note what the dialog says and click the next answer."""
    self.window.scale = 1.0
    surface = self.window.surface
    buttons = {b.text: b for b in widgets(self, Button)}
    ASKED.append({"title": self.GetTitle(), "lines": [w.text for w in widgets(self, Label)],
                  "buttons": {text: b.kind for text, b in buttons.items()},
                  "rect": tuple(self.GetRect())})
    self.IsModal, self.EndModal = (lambda: True), (lambda code: None)
    x, y, w, h = buttons[ANSWERS.pop(0)].rect
    click(surface, x + w / 2, y + h / 2)
    return wx.ID_OK


class Window:
    """What gui.py knows of the main window: its frame, and Close()."""

    def __init__(self, rect):
        self.frame = wx.Frame(None, pos=rect[:2], size=rect[2:])

    def Close(self):  # noqa: N802 - as wx has it
        pass


class App:
    def ExitMainLoop(self):  # noqa: N802 - as wx has it
        pass


def broken(exc):
    def stage(update, app_dir):
        raise exc
    return stage


def update_edges():
    sys.path.insert(0, str(REPO / "src"))
    import gui  # noqa: E402 - puts wxhud on the path when it runs from source

    gui.log.addHandler(gui.logging.NullHandler())  # the failure below is made on purpose
    gui.log.propagate = False
    real, dialog_module.ConfirmDialog.ShowModal = dialog_module.ConfirmDialog.__dict__["ShowModal"], shown
    real_stage = gui.fetch_and_stage
    area = tuple(wx.Display(0).GetClientArea())
    try:
        # no window: the question is asked on the first display, and the notice too
        ASKED.clear()
        ANSWERS[:] = ["Update", "OK"]
        gui.fetch_and_stage = broken(OSError(REASON))
        try:
            gui._offer_update(UPDATE, App(), None)
            until = time.monotonic() + 5
            app.ProcessPendingEvents()
            while time.monotonic() < until and [t for t in threading.enumerate() if t.name == "update-download"]:
                time.sleep(0.01)
            app.ProcessPendingEvents()
        finally:
            gui.fetch_and_stage = real_stage
        check("with no window: the question and the notice are both asked", len(ASKED) == 2, [a["title"] for a in ASKED])
        cx, cy = area[0] + area[2] / 2, area[1] + area[3] / 2
        for entry, title in ((ASKED[0], "Update available"), (ASKED[1], "Update failed")):
            x, y, w, h = entry["rect"]
            check(f"... {title} goes on the first display's centre",
                  abs(x + w / 2 - cx) <= 2 and abs(y + h / 2 - cy) <= 2, (entry["rect"], (cx, cy)))
        told = ASKED[1]
        check("... the notice tells the whole reason, cut in as many lines as it needs",
              told["title"] == "Update failed" and told["buttons"] == {"OK": "primary"}
              and " ".join(told["lines"]) == f"The update could not be downloaded: {REASON}", told)
        # over a window hidden in the tray: the notice goes where the window would be
        ASKED.clear()
        ANSWERS[:] = ["Update", "OK"]
        main = Window((200, 60, 500, 400))  # not in the middle of any screen, and the notice fits in the smallest: 1024x768
        gui.fetch_and_stage = broken(OSError(REASON))
        try:
            gui._offer_update(UPDATE, App(), main)
            until = time.monotonic() + 5
            app.ProcessPendingEvents()
            while time.monotonic() < until and [t for t in threading.enumerate() if t.name == "update-download"]:
                time.sleep(0.01)
            app.ProcessPendingEvents()
        finally:
            gui.fetch_and_stage = real_stage
            main.frame.Destroy()
        told = ASKED[1]
        x, y, w, h = told["rect"]
        check("... over a window hidden in the tray the notice goes where the window would be",
              abs(x + w / 2 - 450) <= 2 and abs(y + h / 2 - 260) <= 2, (told["rect"], (450, 260)))
    finally:
        dialog_module.ConfirmDialog.ShowModal = real
    check("no native message box was called", NATIVE == [], NATIVE)


section("the update question's edges", update_edges)

for dlg in BUILT:
    dlg.Destroy()
check("no window was shown", SHOWN == [], SHOWN)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")