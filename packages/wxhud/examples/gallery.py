"""wxhud gallery: every widget of the toolkit in one HudFrame.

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

import wxhud  # noqa: E402
from wxhud import (Bar, Button, Group, HudFrame, Label, Note, PathField, Section,  # noqa: E402
                   Segmented, Slider, StatusDot, Table, TableColumn, Tabs, TextField,
                   Toggle)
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
            Button("Mini", small=True, on_click=_say("mini")),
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
        Group("Channels", Label("LIVE"), Label("PTU"), note="2"),
        padding=12,
        gap=6,
    )


def _input_page():
    """INPUT: the text fields, the path field and the slider as a time bar."""
    return Column(
        Label("Input", upper=True, weight=700),
        Label("Target name"),
        TextField("BOEY-9", on_commit=lambda text: print("[gallery] target: " + text)),
        Spacer(h=6),
        Label("Access key"),
        TextField("s3cret", masked=True,
                  on_commit=lambda text: print("[gallery] access key changed")),
        Spacer(h=6),
        Label("Capture folder"),
        PathField("C:\\Games", on_commit=lambda text: print("[gallery] folder: " + text)),
        Spacer(h=6),
        Label("Playback position"),
        Slider(0.35, on_commit=lambda value: print("[gallery] position %.2f" % value)),
        padding=12,
        gap=6,
    )


def _captures_page(holder):
    """CAPTURES: the sample capture table with its actions, over the log
    scroll view. Delete asks through wxhud.confirm — the module's attribute
    at call time — over the gallery frame, and a False answer keeps the
    row."""
    rows = [("cap-01", ["cap-01", "128 MB", "2026-12-20", 0.62, "ok"]),
            ("cap-02", ["cap-02", "256 MB", "2026-12-20", 0.31, "warn"]),
            ("cap-03", ["cap-03", "64 MB", "2026-12-19", 0.88, "ok"])]

    def _play(key):
        print("[gallery] play " + str(key))

    def _rename_action(key):
        table.start_rename(key)

    def _rename(key, new):
        nonlocal rows
        rows = [(k, ([new] + list(cells)[1:]) if k == key else list(cells))
                for k, cells in rows]
        table.set_rows(rows)

    def _delete(key):
        nonlocal rows
        if wxhud.confirm(holder.get("frame"), "Delete capture",
                         "Delete " + str(key) + "? This cannot be undone.", danger=True):
            rows = [row for row in rows if row[0] != key]
            table.set_rows(rows)

    table = Table([TableColumn("Capture", 120), TableColumn("Size", 80),
                   TableColumn("Date", 100), TableColumn("Health", 60, kind="bar"),
                   TableColumn("State", 50, kind="dot")],
                  rows=rows, empty="No captures yet", on_rename=_rename,
                  actions=[("play", _play), ("rename", _rename_action), ("delete", _delete)])
    view = ScrollView(Column(*[Label("capture %02d ok" % i) for i in range(30)],
                             gap=4, padding=4))
    view.flex = 1  # the view takes the leftover height, never its content
    return Column(
        Label("Captures", upper=True, weight=700),
        table,
        Spacer(h=6),
        view,
        padding=12,
        gap=6,
    )


def make_frame():
    """Build (do not show) the gallery frame: a HudFrame hosting the plan 1
    tabs plus the new widgets, laid out so it has a real size."""
    _ensure_app()  # a wx.Window needs an app; __main__ creates one too
    holder = {}  # the frame, for the pages that ask over it
    root = Tabs([("STATUS", _status_page()),
                 ("SETTINGS", _settings_page()),
                 ("INPUT", _input_page()),
                 ("CAPTURES", _captures_page(holder))])
    frame = HudFrame("wxhud gallery", root, size=(560, 460), min_size=(400, 320))
    holder["frame"] = frame
    frame.Layout()  # give the SurfaceWindow its real client size
    return frame


if __name__ == "__main__":
    app = wx.App()
    frame = make_frame()
    frame.Show()
    frame.Raise()
    app.MainLoop()