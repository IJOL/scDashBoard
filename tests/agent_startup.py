r"""Edge cases of the two startup tasks (items 293 and 294) that the reviewer's
tests leave out — protocol "Before coding a task item", step 3:

- 293: reading Windows for the Start with Windows switch asks for read access
  only, so a refresh() never trips a registry that refuses writes;
- 294: a config_version that is not the expected string — a number, or null —
  is another version, so renew brings the file up to date.

Nothing reaches the user's desktop: no window is shown, the real registry is
never opened (the autostart checks drive it with a dict), and the config
checks run in a temporary folder. Run from the project root:

    .venv\Scripts\python.exe -B tests\agent_startup.py
"""

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    """Run one group of checks; an unexpected exception is one FAIL line."""
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


# the real registry is never opened: winreg's functions raise if anything calls them
import winreg  # noqa: E402


def _forbidden(*_args, **_kwargs):
    raise AssertionError("the real registry was opened")


for _name in ("OpenKey", "OpenKeyEx", "CreateKey", "CreateKeyEx", "SetValueEx", "DeleteValue",
              "QueryValueEx", "EnumKey", "EnumValue", "CloseKey"):
    setattr(winreg, _name, _forbidden)

import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())  # a wx log error never becomes a message box

from wxhud.surface import Surface  # noqa: E402

from helpers.core import config_utils  # noqa: E402
from helpers.core.autostart import Autostart  # noqa: E402
from helpers.core.config_utils import ConfigManager  # noqa: E402
from helpers.ui.settings_page import SettingsPage  # noqa: E402

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
VERSION = "v0.9.9-test-quartz"


class FakeRegistry:
    """The few winreg calls autostart makes, over a dict for each of the two
    keys (the Run key and Windows' own StartupApproved one). Reads are always
    allowed; writes are refused (the case item 293's refresh must not trip),
    and the StartupApproved key starts missing, as on a Windows that never
    marked anything."""

    HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ, REG_BINARY = "HKCU", 1, 2, 1, 3

    def __init__(self, values=None, refuses=True):
        self.values, self.refuses = dict(values or {}), refuses
        self.marks = None  # the StartupApproved key: None means it is not there

    def OpenKey(self, root, path, reserved=0, access=1):
        assert root == "HKCU" and path in (RUN, APPROVED), (root, path)
        if path == RUN:
            if self.refuses and access != self.KEY_READ:
                raise PermissionError(5, "access denied")
        else:
            if self.marks is None:
                raise FileNotFoundError(2, "no such key")
        registry = self

        class Key:
            def __enter__(self):
                return path

            def __exit__(self, *_exc):
                return False
        return Key()

    def CreateKeyEx(self, root, path, reserved=0, access=2):
        assert path == RUN, "the Startup page's key is Windows' own: never made here"
        return self.OpenKey(root, path, reserved, access)

    def QueryValueEx(self, key, name):
        if key == RUN:
            if name not in self.values:
                raise FileNotFoundError(2, "no such value")
            return self.values[name], self.REG_SZ
        if self.marks is None or name not in self.marks:
            raise FileNotFoundError(2, "no such value")
        return self.marks[name], self.REG_BINARY

    def SetValueEx(self, key, name, reserved, kind, value):
        assert key == RUN and kind == self.REG_SZ, "only the Run key gets a value"
        self.values[name] = value

    def DeleteValue(self, key, name):
        held = self.values if key == RUN else self.marks
        if held is None or name not in held:
            raise FileNotFoundError(2, "no such value")
        del held[name]


class FakeConfig:
    def __init__(self):
        self.values = copy.deepcopy(TEMPLATE)

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        node = self.values
        *parents, last = key.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[last] = copy.deepcopy(value)

    def all(self):
        return copy.deepcopy(self.values)

    def shared_values(self):
        return {}


class FakeServices:
    def last_error(self, _part):
        return ""

    def running(self, _part):
        return False


# 293. Reading Windows for the switch needs no write access --------------------------------------
def refresh_needs_no_write():
    registry = FakeRegistry(refuses=True)  # every write is refused
    page = SettingsPage(FakeConfig(), FakeServices(), "1.2.3", template=TEMPLATE,
                        autostart=Autostart(r"C:\Games\scDashBoard.exe", registry=registry))
    Surface(page.widget).resize(900, 3200)
    raised = None
    try:
        page.refresh()  # reads Windows again for the switch: read access only
    except OSError as exc:
        raised = exc
    check("293: a refresh() never trips a registry that refuses writes (it reads only)",
          raised is None and page.autostart_row.control.value is False, raised)


# 294. A config_version that is not the expected string is another version --------------------------
class Files:
    """A temporary template and config.json, and a ConfigManager over them."""

    def __init__(self, saved=None):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "config.json"
        template = Path(self._tmp.name) / "config.json.template"
        template.write_text(json.dumps(TEMPLATE), encoding="utf-8")
        if saved is not None:
            self.path.write_text(json.dumps(saved), encoding="utf-8")
        self._old_paths = (config_utils.CONFIG_PATH, config_utils.TEMPLATE_PATH)
        config_utils.CONFIG_PATH, config_utils.TEMPLATE_PATH = self.path, template
        self.config = ConfigManager()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        config_utils.CONFIG_PATH, config_utils.TEMPLATE_PATH = self._old_paths
        self._tmp.cleanup()

    @property
    def saved(self):
        return json.loads(self.path.read_text(encoding="utf-8"))


def non_string_version():
    with Files({"config_version": 5, "legacy": 1, "overlay": {"position": "1,2"}}) as files:
        dropped = files.config.renew(VERSION)
        check("294: a config_version that is a number is another version: the file is renewed",
              dropped == ["legacy"] and files.saved == {"config_version": VERSION,
                                                        "overlay": {"position": "1,2"}},
              (dropped, files.saved))
    with Files({"config_version": None, "legacy": 1}) as files:
        dropped = files.config.renew(VERSION)
        check("294: a null config_version is no version: the file is renewed and stamped",
              dropped == ["legacy"] and files.saved == {"config_version": VERSION}, (dropped, files.saved))


section("293 the refresh reads only", refresh_needs_no_write)
section("294 a config_version that is not a string", non_string_version)

# -- the desktop rule held -------------------------------------------------------------------------
check("nothing showed a window", all(not w.IsShown() for w in wx.GetTopLevelWindows()
                                     if isinstance(w, wx.Frame)), "")

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")