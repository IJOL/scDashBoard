r"""Tests for helpers.core.autostart and its switch in SETTINGS: scDashBoard starting
with Windows.

Run from the project root:  .venv\Scripts\python.exe tests\test_autostart.py

Design of 2026-12-19 ("Tray, startup and single instance"): the switch writes the
packaged exe's path under HKCU\...\Run; from source it is off and says why. The
registry here is a dict: the real one is never opened, not even to read it.

Windows' own Startup page (Settings > Apps, or the Task Manager) does not take the
value out when somebody switches an app off there: it writes a mark for it in
HKCU\...\Explorer\StartupApproved\Run, bytes whose first one is odd (3) for off and
even (2) for on. A switch that only looks at Run would say on for an app that does
not start, and switching it on again would change nothing.
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


import winreg  # noqa: E402


def forbidden(*_args, **_kwargs):
    raise AssertionError("the real registry was opened")


for name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx", "SetValueEx", "DeleteValue", "QueryValueEx"):
    setattr(winreg, name, forbidden)

import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud import Toggle  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click  # noqa: E402

try:
    from helpers.core import autostart
    from helpers.core.autostart import Autostart
except ImportError as exc:
    check("helpers.core.autostart imports", False, f"{type(exc).__name__}: {exc}")
    finish()
from helpers.ui.settings_page import SettingsPage  # noqa: E402

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
OFF_THERE, ON_THERE = b"\x03\x00\x00\x00" + b"\x11" * 8, b"\x02" + b"\x00" * 11
EXE = r"C:\Games\Star Citizen\LIVE\scDashBoard.exe"


class FakeRegistry:
    """The few calls of winreg the module needs, over a dict for each of the two keys.
    `values` is the Run key, `marks` what the Startup page keeps (None: no such key)."""

    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ, REG_BINARY = "HKCU", 1, 2, 1, 3
    KEY_QUERY_VALUE, KEY_WRITE, KEY_ALL_ACCESS = 1, 2, 3

    def __init__(self, values=None, refuses=False, missing=False, marks=None):
        self.values, self.marks = dict(values or {}), None if marks is None else dict(marks)
        self.refuses, self.missing, self.open = refuses, missing, 0
        self.refuses_marks = False

    def OpenKey(self, root, path, reserved=0, access=1):
        assert root == "HKCU" and path in (RUN, APPROVED), (root, path)
        if self.missing if path == RUN else self.marks is None:
            raise FileNotFoundError(2, "no such key")
        if (self.refuses if path == RUN else self.refuses_marks) and access != self.KEY_READ:
            raise PermissionError(5, "access denied")
        registry = self

        class Key:
            def __enter__(self):
                registry.open += 1
                return path

            def __exit__(self, *_exc):
                registry.open -= 1
        return Key()

    def CreateKeyEx(self, root, path, reserved=0, access=2):
        assert path == RUN, "the Startup page's key is Windows' own: never made here"
        self.missing = False
        return self.OpenKey(root, path, reserved, access)

    def _held(self, key):
        assert self.open >= 1, "a key used after it was closed"
        return self.values if key == RUN else self.marks

    def QueryValueEx(self, key, name):
        held = self._held(key)
        if name not in held:
            raise FileNotFoundError(2, "no such value")
        return held[name], self.REG_SZ if key == RUN else self.REG_BINARY

    def SetValueEx(self, key, name, reserved, kind, value):
        assert key == RUN and kind == self.REG_SZ, "only the Run key gets a value"
        self._held(key)[name] = value

    def DeleteValue(self, key, name):
        held = self._held(key)
        if name not in held:
            raise FileNotFoundError(2, "no such value")
        del held[name]


# 1. The registry --------------------------------------------------------------------------------

def registry_checks():
    registry = FakeRegistry({"Discord": "x"})
    start = Autostart(EXE, registry=registry)
    check("off while Windows has nothing of ours", start.available and not start.on())
    start.set(True)
    check("switched on, the exe's path is under Run in quotes, beside the others",
          registry.values == {"Discord": "x", "scDashBoard": f'"{EXE}"'} and start.on(), registry.values)
    start.set(True)
    check("... twice is the same", registry.values["scDashBoard"] == f'"{EXE}"')
    start.set(False)
    check("switched off, only ours goes", registry.values == {"Discord": "x"} and not start.on(), registry.values)
    start.set(False)
    check("... twice is no error", registry.values == {"Discord": "x"} and registry.open == 0)
    registry.values["scDashBoard"] = f'"{EXE.upper()}"'
    check("the same path in another letter case is on", start.on())
    registry.values["scDashBoard"] = r'"D:\Old\scDashBoard.exe"'
    check("another copy's path is off here: this one does not start with Windows", not start.on())
    start.set(False)
    check("... and switching this one off leaves the other alone", registry.values["scDashBoard"] == r'"D:\Old\scDashBoard.exe"')
    start.set(True)
    check("... but switching it on takes its place", start.on())
    for odd in (5, None, b"x", ""):
        registry.values["scDashBoard"] = odd
        check(f"a value that is not a path ({odd!r}) is off", not start.on())
    empty = FakeRegistry(missing=True)
    start = Autostart(EXE, registry=empty)
    check("a Windows without the Run key is off", not start.on())
    start.set(False)
    start.set(True)
    check("... and gets it when it is switched on", empty.values == {"scDashBoard": f'"{EXE}"'}, empty.values)
    refusing = Autostart(EXE, registry=FakeRegistry(refuses=True))
    try:
        refusing.set(True)
        raised = None
    except OSError as exc:
        raised = exc
    check("a Windows that refuses is an OSError for the page to tell", raised is not None and not refusing.on(), raised)
    locked = FakeRegistry({"scDashBoard": f'"{EXE}"'}, refuses=True, marks={"scDashBoard": ON_THERE})
    locked.refuses_marks = True
    check("reading it needs no right to write", Autostart(EXE, registry=locked).on())
    source = Autostart(None, registry=registry)
    check("from source there is nothing to start: not available, off, and set() writes nothing",
          not source.available and not source.on(), registry.values)
    before = dict(registry.values)
    source.set(True)
    check("... whatever is asked", registry.values == before, registry.values)
    check("this run is from source", autostart.this_app().available is False)


section("the registry", registry_checks)


def startup_page_checks():
    """What Windows' own Startup page says about us counts, and never about the others."""
    mine = f'"{EXE}"'
    registry = FakeRegistry({"scDashBoard": mine, "Discord": "x"}, marks={"scDashBoard": OFF_THERE, "Discord": OFF_THERE})
    start = Autostart(EXE, registry=registry)
    check("switched off in Windows' own Startup page it is off here: Windows will not start it", not start.on())
    start.set(True)
    check("switched on here, Windows starts it again", start.on() and registry.values["scDashBoard"] == mine
          and "scDashBoard" not in registry.marks, registry.marks)
    check("... and what the page says of the others stays", registry.marks.get("Discord") == OFF_THERE and registry.open == 0)
    registry.marks["scDashBoard"] = OFF_THERE
    start.set(False)
    check("switched off here while it is off there: our value goes", "scDashBoard" not in registry.values, registry.values)
    for mark in (ON_THERE, b"\x06" + b"\x00" * 11, b"", "text", 3, None):
        registry = FakeRegistry({"scDashBoard": mine}, marks={"scDashBoard": mark})
        check(f"a mark that does not say off ({str(mark)[:14]!r}) leaves it on", Autostart(EXE, registry=registry).on())
    registry = FakeRegistry({"scDashBoard": mine}, marks={"scDashBoard": ON_THERE})
    Autostart(EXE, registry=registry).set(True)
    check("switching on what is on touches no mark", registry.marks == {"scDashBoard": ON_THERE}, registry.marks)
    registry = FakeRegistry(marks=None)
    start = Autostart(EXE, registry=registry)
    start.set(True)
    check("a Windows whose page never marked anything", start.on() and registry.marks is None)
    registry = FakeRegistry({"scDashBoard": mine}, marks={"scDashBoard": OFF_THERE})
    registry.refuses_marks = True
    start = Autostart(EXE, registry=registry)
    try:
        start.set(True)
        raised = None
    except OSError as exc:
        raised = exc
    check("a Windows that keeps its mark is an OSError for the page to tell", raised is not None and not start.on(), raised)


section("Windows' own Startup page", startup_page_checks)


# 2. The switch ------------------------------------------------------------------------------------

TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))


class FakeConfig:
    def __init__(self):
        self.values, self.sets = copy.deepcopy(TEMPLATE), []

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        self.sets.append(key)

    def all(self):
        return copy.deepcopy(self.values)


class FakeServices:
    def last_error(self, _part):
        return ""

    def running(self, _part):
        return False


def texts(widget):
    out, stack = [], [widget]
    while stack:
        node = stack.pop()
        if isinstance(getattr(node, "text", None), str) and node.text and node.visible:
            out.append(node.text)
        stack.extend(node.children)
    return out


def page_for(registry, exe=EXE):
    config = FakeConfig()
    page = SettingsPage(config, FakeServices(), "1.2.3", template=TEMPLATE, autostart=Autostart(exe, registry=registry))
    surface = Surface(page.widget)
    surface.resize(900, 3200)
    return page, surface, config


def flip(page, surface):
    x, y, w, h = page.autostart_row.control.rect
    click(surface, x + w / 2, y + h / 2)


def switch_checks():
    registry = FakeRegistry()
    page, surface, config = page_for(registry)
    row = page.autostart_row
    shown = texts(page.sections["APPLICATION"])
    check("APPLICATION has the switch, off, with what it does", isinstance(row.control, Toggle) and row.control.value is False
          and "Start with Windows" in shown and "With your Windows session, in the tray next to the clock." in shown, shown)
    flip(page, surface)
    check("a click switches it on in Windows, and nothing goes to config.json",
          registry.values == {"scDashBoard": f'"{EXE}"'} and row.control.value is True and config.sets == [], registry.values)
    check("... and says it is saved", row.note.text == "\u2713 saved", row.note.text)
    flip(page, surface)
    check("another click switches it off", registry.values == {} and row.control.value is False)
    registry.values["scDashBoard"] = f'"{EXE}"'
    page.refresh()
    check("changed outside, it shows when SETTINGS is shown", row.control.value is True)
    registry.marks = {"scDashBoard": OFF_THERE}
    page.refresh()
    check("... also when it was switched off in Windows' own Startup page", row.control.value is False)
    flip(page, surface)
    check("... and one click here brings it back", row.control.value is True and registry.marks == {} and not row.error.visible,
          (row.control.value, registry.marks))
    check("it is no row of the config", "autostart" not in page.rows and set(page.rows) == {
        key for key in page.rows if "." in key})

    refusing = FakeRegistry(refuses=True)
    page, surface, _config = page_for(refusing)
    row = page.autostart_row
    flip(page, surface)
    check("Windows refuses: the switch goes back and says so",
          row.control.value is False and row.error.visible and row.error.text == "Not saved: Windows did not allow it."
          and row.note.text != "\u2713 saved", (row.control.value, row.error.text))
    refusing.refuses = False
    flip(page, surface)
    check("... and the next good one clears the error", row.control.value is True and not row.error.visible)

    page, surface, _config = page_for(FakeRegistry(), exe=None)
    row = page.autostart_row
    shown = texts(page.sections["APPLICATION"])
    flip(page, surface)
    check("from source the switch is off, takes no click and says why", row.control.value is False and not row.control.enabled
          and "Only the packaged exe can start with Windows." in shown, shown)


section("the switch", switch_checks)
finish()
