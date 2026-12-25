r"""Starting scDashBoard with Windows: one value under the user's Run key.

The packaged exe writes its own path, in double quotes, as the value
`scDashBoard` under HKCU\Software\Microsoft\Windows\CurrentVersion\Run, so
Windows starts it with the session. From source there is no exe to start:
the switch says why and writes nothing. The registry comes in (winreg by
default), so a check can drive it with a dict and never open the real one.

Windows' own Startup page (Settings > Apps > Startup, or the Task Manager)
does not take the Run value out when somebody switches an app off there: it
writes a mark for it under HKCU\...\Explorer\StartupApproved\Run, bytes whose
first one is odd for off and even for on. The switch reads that mark too, so
it never says on for an app Windows will not start.
"""

import sys

import winreg

from .paths import is_frozen

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
VALUE_NAME = "scDashBoard"


class Autostart:
    """Whether one exe starts with the Windows session, through the Run key.

    `on()` never raises: a missing key, a missing value, a value that is not
    text, another copy's path, and a Startup-page mark that says off are all
    off; the same path in another letter case is on, as a Windows path's case
    never matters. `set()` raises OSError when Windows refuses either step:
    switching on writes our Run value and takes our Startup-page mark out when
    it says off (never another app's; that key is Windows' own and never made);
    switching off removes our Run value when it is this copy's, whether or not
    the page marked it, and leaves another copy's alone. From source (exe None)
    there is nothing to start: off, and set() writes nothing whatever is asked.
    """

    def __init__(self, exe, registry=winreg):
        self._exe = exe
        self._registry = registry

    @property
    def available(self) -> bool:
        """There is an exe to start: never from source."""
        return self._exe is not None

    def on(self) -> bool:
        """Whether Windows would start this exe with the session."""
        if not self.available:
            return False
        return self._run_is_ours() and not self._mark_says_off()

    def _run_is_ours(self) -> bool:
        """The Run value is this copy's path, whatever the Startup page says.
        A missing key or value, a value that is not text and another copy's
        path are all not ours; the path's case never matters."""
        registry = self._registry
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_READ) as key:
                try:
                    value, _kind = registry.QueryValueEx(key, VALUE_NAME)
                except FileNotFoundError:
                    return False
        except OSError:
            return False
        if not isinstance(value, str):
            return False
        path = value.strip()
        if len(path) >= 2 and path.startswith('"') and path.endswith('"'):
            path = path[1:-1]
        return path.casefold() == self._exe.casefold()

    def _mark_says_off(self) -> bool:
        """Windows' own Startup-page mark for us says off: bytes whose first
        one is odd. A mark that is missing, empty, or not bytes says nothing,
        so the app counts as on."""
        registry = self._registry
        try:
            with registry.OpenKey(registry.HKEY_CURRENT_USER, APPROVED_KEY, 0, registry.KEY_READ) as key:
                try:
                    mark, _kind = registry.QueryValueEx(key, VALUE_NAME)
                except FileNotFoundError:
                    return False
        except OSError:
            return False
        return isinstance(mark, (bytes, bytearray)) and len(mark) > 0 and mark[0] % 2 == 1

    def set(self, on: bool) -> None:
        """Ask Windows to start (or stop starting) this exe with the session.

        Raises OSError when Windows refuses either step. Switching on writes
        our Run value and takes our Startup-page mark out when it says off;
        switching off removes our Run value when it is this copy's, whether or
        not the page marked it, and leaves another copy's alone.
        """
        if not self.available:
            return
        if on:
            self._write()
            if self._mark_says_off():
                self._remove_mark()
        elif self._run_is_ours():
            self._remove()

    def _write(self):
        registry = self._registry
        try:
            key = registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE)
        except FileNotFoundError:
            key = registry.CreateKeyEx(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE)
        with key as handle:
            registry.SetValueEx(handle, VALUE_NAME, 0, registry.REG_SZ, f'"{self._exe}"')

    def _remove(self):
        registry = self._registry
        with registry.OpenKey(registry.HKEY_CURRENT_USER, RUN_KEY, 0, registry.KEY_SET_VALUE) as key:
            try:
                registry.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass  # taken out meanwhile: nothing of ours is left to remove

    def _remove_mark(self):
        """Take our Startup-page mark out. That key is Windows' own: never
        made here, and only our name goes, never another app's."""
        registry = self._registry
        with registry.OpenKey(registry.HKEY_CURRENT_USER, APPROVED_KEY, 0, registry.KEY_SET_VALUE) as key:
            try:
                registry.DeleteValue(key, VALUE_NAME)
            except FileNotFoundError:
                pass  # taken out meanwhile: nothing of ours is left to remove


def this_app() -> Autostart:
    """The switch of this app: the packaged exe's path, or None from source."""
    return Autostart(sys.executable if is_frozen() else None)