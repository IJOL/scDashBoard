r"""The question about a new version (2026-12-25, user): in the look of the app, as the rest,
and no longer a message box of Windows.

A release newer than the app: gui.start_updater() finds it in the background and the app
asks with wxhud's confirm: "Update available", "scDashBoard <tag> is available. Update
now?", Update or Later. Update downloads it in a thread and then closes the app, so the
updater can swap the exe; a download that fails is told in a notice with one button, and
the app goes on. The question goes where the app's window is, on the screen or in the
tray, and works without one.

The dialogs are the real ones: only ShowModal is replaced, by one that reads the dialog
and clicks a button. Nothing here shows a window nor goes to the network.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_update_question.py
"""

import os
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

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
SHOWN, NATIVE = [], []
for _cls in (wx.Frame, wx.Dialog):
    _cls.Show = lambda self, show=True: SHOWN.append(type(self).__name__) or False
wx.MessageBox = lambda *args, **kwargs: NATIVE.append(args) or wx.NO

import gui  # noqa: E402 - puts wxhud on the path when it runs from source

gui.log.addHandler(gui.logging.NullHandler())  # the failures below are made on purpose: they need not be read here
gui.log.propagate = False
from wxhud import Button, IconButton, Label  # noqa: E402
from wxhud import dialog as dialog_module  # noqa: E402
from wxhud.testing import click  # noqa: E402

UPDATE = {"tag": "v0.1.4-abcdef0-topaz", "url": "https://github.com/IJOL/scDashBoard/releases/download/v0.1.4/scDashBoard.zip"}
ASKED = []    # every dialog: {title, lines, buttons, focus, rect, main}
ANSWERS = []  # the button to click in each, in order


def widgets(root, kind):
    found, waiting = [], [root]
    while waiting:
        widget = waiting.pop()
        waiting += widget.children
        if isinstance(widget, kind) and not (kind is Button and isinstance(widget, IconButton)):
            found.append(widget)
    return sorted(found, key=lambda w: (w.rect[1], w.rect[0]))


def shown(self):
    """In place of ShowModal: note what the dialog says and click the next answer."""
    self.window.scale = 1.0
    surface = self.window.surface
    buttons = {b.text: b for b in widgets(surface.root, Button)}
    texts = [w.text for w in widgets(surface.root, Label)]
    ASKED.append({"title": self.GetTitle(), "lines": texts, "buttons": {text: b.kind for text, b in buttons.items()},
                  "focus": getattr(surface.focused, "text", None), "rect": tuple(self.GetRect()),
                  "main": threading.current_thread() is threading.main_thread()})
    self.IsModal, self.EndModal = (lambda: True), (lambda code: None)
    x, y, w, h = buttons[ANSWERS.pop(0)].rect
    click(surface, x + w / 2, y + h / 2)
    return wx.ID_OK


dialog_module.ConfirmDialog.ShowModal = shown


class Window:
    """What gui.py knows of the main window: its frame, and the two ways to go. Close() is
    the window's X: it goes to the tray and says that the app is still running, which is not
    what an update does (2026-12-26). quit() closes everything and ends the main loop."""

    def __init__(self, happened, rect=(300, 200, 700, 500)):
        self.happened = happened
        self.frame = wx.Frame(None, pos=rect[:2], size=rect[2:])

    def Close(self):  # noqa: N802 - as wx has it
        self.happened.append("the window went to the tray")

    def quit(self):
        self.happened.append("the app quit")


class App:
    def __init__(self, happened):
        self.happened = happened

    def ExitMainLoop(self):  # noqa: N802 - as wx has it
        self.happened.append("the app ended")


def run(answers, stage=None, window=True, rect=(300, 200, 700, 500), found=UPDATE):
    """One start of the app with a newer version; returns (what was asked, what happened)."""
    ASKED.clear()
    ANSWERS[:] = answers
    happened = []

    def staged(update, app_dir):
        happened.append(("staged", update["tag"], Path(app_dir)))
        if not isinstance(threading.current_thread(), threading._MainThread):
            happened.append("in a thread")
        if stage is not None:
            stage()

    real, gui.fetch_and_stage = gui.fetch_and_stage, staged
    main = Window(happened, rect) if window else None
    try:
        gui.start_updater(True, "v0.1.3-a87d189-quartz", App(happened), main, finder=lambda _version: found, spawn=lambda fn: fn())
        until = time.monotonic() + 5
        app.ProcessPendingEvents()
        while time.monotonic() < until and [t for t in threading.enumerate() if t.name == "update-download"]:
            time.sleep(0.01)
        app.ProcessPendingEvents()
    finally:
        gui.fetch_and_stage = real
        if main is not None:
            main.frame.Destroy()
    return list(ASKED), happened


# 1. The question ----------------------------------------------------------------------------------

def question():
    asked, happened = run(["Later"])
    check("a newer version: one question, in the look of the app", len(asked) == 1 and NATIVE == [], (asked, NATIVE))
    first = asked[0]
    check("... that says which version it is, and what one can answer", first["title"] == "Update available"
          and "scDashBoard v0.1.4-abcdef0-topaz is available. Update now?" in first["lines"]
          and first["buttons"] == {"Later": "normal", "Update": "primary"} and first["focus"] == "Update", first)
    check("Later: nothing is downloaded and the app goes on", happened == [], happened)
    asked, happened = run([], found=None)
    check("no newer version: nothing is asked", asked == [] and happened == [] and NATIVE == [], (asked, happened))


section("the question", question)


# 2. Update ------------------------------------------------------------------------------------------

def update():
    asked, happened = run(["Update"])
    check("Update: it is downloaded in a thread, next to the app, and then the app quits for it", happened[:3] == [
        ("staged", UPDATE["tag"], Path(gui.app_dir())), "in a thread", "the app quit"], happened)
    check("... it does not go to the tray, which says that it is still running", "the window went to the tray" not in happened, happened)
    check("... with nothing else to answer", len(asked) == 1 and NATIVE == [], (asked, NATIVE))
    asked, happened = run(["Update"], window=False)
    check("also when there is no window", len(asked) == 1 and happened[-1] == "the app ended" and "the app quit" not in happened, happened)


section("update", update)


# 3. It could not be ---------------------------------------------------------------------------------

def failure():
    reason = ("<urlopen error [WinError 10060] A connection attempt failed because the connected party did not properly respond after a period "
              "of time, or established connection failed because connected host has failed to respond>")

    def broken():
        raise OSError(reason)

    asked, happened = run(["Update", "OK"], stage=broken)
    check("a download that fails is told, in the look of the app too", len(asked) == 2 and NATIVE == [], (asked, NATIVE))
    told = asked[-1]
    check("... with the whole reason, and nothing to choose", told["title"] == "Update failed" and told["buttons"] == {"OK": "primary"}
          and " ".join(told["lines"]) == f"The update could not be downloaded: {reason}", told)
    check("... no wider than one can read", told["rect"][2] <= 800, told["rect"])
    check("... and the app goes on", not {"the window went to the tray", "the app quit", "the app ended"} & set(map(str, happened)), happened)
    check("every dialog is wx's own thread's", all(entry["main"] for entry in asked), asked)

    def odd():
        raise ValueError("two\nlines")

    asked, _happened = run(["Update", "OK"], stage=odd)
    check("a reason of several lines too", {"The update could not be downloaded: two", "lines"} <= set(asked[-1]["lines"]), asked[-1])


section("it could not be", failure)


# 4. Where it goes -----------------------------------------------------------------------------------

def by_hand():
    """Check for updates, in the tray's menu (2026-12-28, user)."""
    version = "v0.1.3-a87d189-quartz"

    def ask(answer, answers=(), frozen=True, times=1):
        ASKED.clear()
        ANSWERS[:] = answers
        said, looked = [], []
        main = types.SimpleNamespace(frame=None, quit=lambda: None, tell=lambda title, text: said.append((title, text)))
        look = gui.UpdateCheck(frozen, version, None, main, finder=lambda v: (looked.append(v), answer)[1], spawn=lambda fn: waiting.append(fn))
        waiting = []
        for _ in range(times):
            look()
        for fn in waiting:
            fn()
        app.ProcessPendingEvents()
        return said, looked, len(ASKED)
    check("by hand: there is a newer one: the same question", ask(("newer", UPDATE), ["Later"]) == ([], [version], 1), ASKED)
    said, looked, asked = ask(("latest", None))
    check("by hand: the latest one: said, with which", asked == 0 and len(said) == 1 and version in said[0][1] and "latest" in said[0][1], said)
    said, looked, asked = ask(("failed", None))
    check("by hand: it could not be asked: said, and not that it is the latest", asked == 0 and len(said) == 1 and "latest" not in said[0][1] and "could not" in said[0][1], said)
    said, looked, asked = ask(("latest", None), times=3)
    check("by hand: clicked three times, it asks once", looked == [version] and len(said) == 1, (looked, said))
    said, looked, asked = ask(("newer", UPDATE), frozen=False)
    check("by hand: from source it asks nobody, and says why", looked == [] and asked == 0 and len(said) == 1 and "exe" in said[0][1], said)


def place():
    for rect in ((300, 200, 700, 500), (500, 300, 600, 400)):
        asked, _happened = run(["Later"], rect=rect)
        x, y, w, h = asked[0]["rect"]
        middle, wanted = (x + w / 2, y + h / 2), (rect[0] + rect[2] / 2, rect[1] + rect[3] / 2)
        check(f"it goes over the app's window, also while it waits in the tray {rect[:2]}", abs(middle[0] - wanted[0]) <= 2 and abs(middle[1] - wanted[1]) <= 2,
              (middle, wanted))
    asked, _happened = run(["Later"], window=False)
    check("without a window it is asked all the same", len(asked) == 1, asked)


section("by hand", by_hand)
section("where it goes", place)


# 5. gui.py starts without wx ------------------------------------------------------------------------
# The updater's copy of the exe and the self-test run before any wx.App.

code = "import sys; sys.path.insert(0, sys.argv[1]); import gui; print(sorted({'wx', 'wxhud'} & set(sys.modules)))"
got = subprocess.run([sys.executable, "-B", "-c", code, str(SRC)], capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
check("gui.py brings neither wx nor wxhud by itself", got.stdout.strip() == "[]", (got.stdout, got.stderr[-300:]))
check("no window was shown", SHOWN == [], SHOWN)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
