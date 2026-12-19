"""wxhud gallery: every widget of the toolkit in one framed window.

A plain script, run by hand with the project venv from the repository root:

    .venv\\Scripts\\python.exe packages\\wxhud\\examples\\gallery.py

Importing this module shows nothing: it creates no wx.App and no frame. The
frame exists only once make_frame() is called, and it is shown only by the
__main__ block at the bottom.
"""

import sys
from pathlib import Path

# Run by hand without an install: put packages/wxhud/src on sys.path.
_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import wx  # noqa: E402

from wxhud import (Bar, Button, Label, Note, Section, Segmented, StatusDot,  # noqa: E402
                   SurfaceWindow, Tabs, Toggle)
from wxhud.layout import Column, Row, Spacer  # noqa: E402
from wxhud.scroll import ScrollView  # noqa: E402

_app = None  # the wx.App, kept alive for the life of the process


def _ensure_app():
    """wx requires an app before any window; create one if none exists yet."""
    global _app
    if wx.GetApp() is None:
        _app = wx.App()


def _status_page():
    """STATUS: the five status dots, a value bar and a confirmation note."""
    note = Note()
    note.show("Link established")
    return Column(
        Label("System status", upper=True, weight=700),
        Row(StatusDot("ok"), Label("ok"), gap=8),
        Row(StatusDot("warn"), Label("warning"), gap=8),
        Row(StatusDot("error"), Label("error"), gap=8),
        Row(StatusDot("busy"), Label("busy"), gap=8),
        Row(StatusDot("off"), Label("off"), gap=8),
        Spacer(h=6),
        Label("Hull integrity"),
        Row(Label("62%"), Bar(0.62), gap=8),
        note,
        padding=12,
        gap=6,
    )


def _settings_page():
    """SETTINGS: the button kinds, a toggle, a segmented control, a section."""
    def _say(what):
        return lambda: print("[gallery] " + what + " clicked")

    def _toggled(on):
        print("[gallery] telemetry is " + ("on" if on else "off"))

    def _segment(index):
        print("[gallery] segment " + str(index) + " selected")

    disabled = Button("Disabled", on_click=_say("disabled"))
    disabled.set_enabled(False)  # the half-alpha disabled look
    return Column(
        Label("Settings", upper=True, weight=700),
        Row(Button("Save", on_click=_say("save")),
            Button("Apply", on_click=_say("apply"), kind="primary"),
            Button("Reset", on_click=_say("reset"), kind="danger"),
            disabled,
            gap=8),
        Spacer(h=6),
        Row(Label("Telemetry"), Toggle(True, on_change=_toggled), gap=8),
        Segmented(["Auto", "Manual", "Off"], index=0, on_change=_segment),
        Spacer(h=6),
        Section("Capture",
                Label("Target: BOEY-9"),
                Label("Gain: 0.8"),
                advanced=[Label("Calibration: pending"),
                          Label("Firmware: 2.1.0")]),
        padding=12,
        gap=6,
    )


def _captures_page():
    """CAPTURES: a scroll view over a long column of log lines."""
    view = ScrollView(Column(*[Label("capture %02d ok" % i) for i in range(30)],
                             gap=4, padding=4))
    view.flex = 1  # the view takes the leftover height, never its content
    return Column(
        Label("Captures", upper=True, weight=700),
        view,
        padding=12,
        gap=6,
    )


def make_frame():
    """Build (do not show) the gallery frame: one SurfaceWindow hosting a
    three-page Tabs, inside a sizer, laid out so it has a real size."""
    _ensure_app()  # a wx.Window needs an app; __main__ creates one too
    frame = wx.Frame(None, title="wxhud gallery")
    frame.SetSize((560, 460))
    root = Tabs([("STATUS", _status_page()),
                 ("SETTINGS", _settings_page()),
                 ("CAPTURES", _captures_page())])
    sizer = wx.BoxSizer(wx.VERTICAL)
    sizer.Add(SurfaceWindow(frame, root), 1, wx.EXPAND)
    frame.SetSizer(sizer)
    frame.Layout()  # give the SurfaceWindow its real client size
    return frame


if __name__ == "__main__":
    app = wx.App()
    frame = make_frame()
    frame.Show()
    frame.Raise()
    app.MainLoop()
