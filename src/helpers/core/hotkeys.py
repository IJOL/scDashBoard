"""The keys that open the app's windows from anywhere, the game too (2026-12-29, user).

A combination is written as it is kept in the config: "alt+shift+insert", its modifiers in that order
and then one key; "" is none. "alt" is the left one and "altgr" the right one. None of the app's own has Ctrl
(the user, 2026-12-30): in the game it takes the ship down, and a person on foot to the ground. The game lets no other program's hotkey through (RegisterHotKey never
hears it), so the keys are looked at, some thirty times a second, as the overlay does with its own.

`record` waits for the next combination that is pressed, for SETTINGS; meanwhile no window opens.
Nothing of what is typed is kept nor logged: a key counts only while a combination is being asked for,
or when it is one of those that were chosen.
"""

import ctypes
import logging
import threading

log = logging.getLogger(__name__)

LOOK_S = 0.03
MODIFIERS = {"ctrl": 0x11, "alt": 0xA4, "altgr": 0xA5, "shift": 0x10}
LEFT_CTRL, RIGHT_CTRL = 0xA2, 0xA3
VK_ESCAPE = 0x1B
KEYS = {"insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
        "space": 0x20, "tab": 0x09, "enter": 0x0D, "backspace": 0x08, "multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "decimal": 0x6E, "divide": 0x6F,
        **{f"num{n}": 0x60 + n for n in range(10)}, **{f"f{n}": 0x6F + n for n in range(1, 25)}, **{str(n): 0x30 + n for n in range(10)},
        **{chr(n).lower(): n for n in range(0x41, 0x5B)}, **{f"vk{n}": n for n in (*range(0xBA, 0xC1), *range(0xDB, 0xE0), 0xE2)}}  # the last ones: signs, another in each layout
WORDS = {"altgr": "AltGr", "pageup": "Page Up", "pagedown": "Page Down", "multiply": "Num *", "add": "Num +", "subtract": "Num -", "decimal": "Num .", "divide": "Num /"}
WINDOWS = {"ctrl+alt+delete", "alt+f4", "alt+tab", "alt+shift+tab", "ctrl+alt+tab", "alt+space"}  # they are Windows' own
# The app's other keys, which go with Alt+Shift: the overlay's, by the setting that has each, and what locks the mouse out
# of the web panel. They were there before: one of these that is the same as one of them does nothing.
OTHERS = ("overlay.chat_key", "overlay.orders_key", "overlay.map_key")
MOUSE_KEYS = "alt+shift+b"
NEEDS = "Alt, Shift or Ctrl, and another key."
TAKEN = "Windows uses it."


def parse(text) -> str:
    """The combination as it is kept, or ValueError with why it cannot be one."""
    parts = [part.strip() for part in str(text or "").lower().split("+") if part.strip()]
    if not parts:
        return ""
    *with_, key = parts
    if key not in KEYS or len(set(with_)) != len(with_) or any(one not in MODIFIERS for one in with_) or not with_ and key not in {f"f{n}" for n in range(1, 25)}:
        raise ValueError(NEEDS)
    combination = "+".join([*(one for one in MODIFIERS if one in with_), key])
    if combination in WINDOWS:
        raise ValueError(TAKEN)
    return combination


def combination_of(key, value) -> str:
    """The combination that a setting stands for: one of these as it is, one of OTHERS with its Alt+Shift; "" for none."""
    value = str(value or "").lower()
    return value if key not in OTHERS else "" if value in ("", "off") else f"alt+shift+{value}"


def words(combination) -> str:
    """How it reads: "Alt+Shift+Page Up"; "" for none."""
    out = []
    for part in str(combination or "").split("+") if combination else ():
        if part.startswith("vk"):
            sign = ctypes.WinDLL("user32").MapVirtualKeyW(int(part[2:]), 2) & 0xFFFF  # MAPVK_VK_TO_CHAR
            out.append(chr(sign) if sign else part)
        else:
            out.append(WORDS.get(part) or (f"Num {part[3:]}" if part.startswith("num") else part.capitalize()))
    return "+".join(out)


class Win32Keys:
    def __init__(self):
        user32 = ctypes.WinDLL("user32")  # of our own: argtypes set on the shared one would reach every module
        user32.GetAsyncKeyState.argtypes, user32.GetAsyncKeyState.restype = [ctypes.c_int], ctypes.c_short
        self._state = user32.GetAsyncKeyState

    def down(self, vk) -> bool:
        return bool(self._state(vk) & 0x8000)


class Hotkeys:
    """`config` has the combinations, `hop(call)` takes what they do to the window's thread."""

    def __init__(self, config, hop, keys=None):
        self._config, self._hop, self._keys = config, hop, keys
        self._actions = {}   # config key -> what it does
        self._was = {}       # config key -> (its combination, whether it was down at the last look)
        self._recording = None  # who waits for a combination
        self._released = False  # whether every key was up since the recording began
        self._stop, self._thread = threading.Event(), None

    def start(self, actions):
        """Look from now on: `actions` is what each key of the config does."""
        self._actions = dict(actions)
        if self._thread is None:
            self._keys = self._keys or Win32Keys()
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(1.0)

    def record(self, done):
        """The next combination that is pressed, to `done`: as it is kept, "" with Backspace or
        Delete alone, or None with Escape. None of the windows opens meanwhile."""
        self._released, self._recording = False, done

    def forget(self):
        """Nobody waits for a combination any more."""
        self._recording = None

    def _run(self):
        while not self._stop.wait(LOOK_S):
            try:
                self.look()
            except Exception as exc:  # one bad look must not end the thread
                log.error("the app's keys could not be looked at: %s", type(exc).__name__)

    def look(self):
        if self._recording is not None:
            self._record()
            self._was = {}  # what is pressed now is no press of a window's key
            return
        held, pressed = set(self._held()), False
        taken = {MOUSE_KEYS, *(combination_of(key, self._config.get(key, "")) for key in OTHERS)}
        for name, do in self._actions.items():
            try:
                combination = parse(self._config.get(name, ""))
            except ValueError:
                combination = ""
            if combination in taken:
                combination = ""
            before, was = self._was.get(name, (None, True))
            *with_, key = combination.split("+")
            down = bool(combination) and set(with_) == held and self._keys.down(KEYS[key])
            if down and not was and before == combination and not pressed:  # one that has just been chosen may still be held
                self._hop(do)
                pressed = True  # a press is one thing, though two may have the same key in a config.json written by hand
            self._was[name] = combination, down or before != combination

    def _held(self) -> list:
        """The modifiers that are down. On a Spanish keyboard, and on others, Windows adds a left Ctrl to
        AltGr that nobody has pressed."""
        held = [name for name, vk in MODIFIERS.items() if self._keys.down(vk)]
        added = "altgr" in held and self._keys.down(LEFT_CTRL) and not self._keys.down(RIGHT_CTRL)
        return [name for name in held if name != "ctrl" or not added]

    def _record(self):
        held = self._held()
        pressed = [name for name, vk in KEYS.items() if self._keys.down(vk)]
        escape = self._keys.down(VK_ESCAPE)
        if not self._released:
            self._released = not (pressed or escape)  # the Enter or the space that pressed the button
            return
        if escape:
            answer = None
        elif not held and pressed and pressed[0] in ("backspace", "delete"):
            answer = ""
        elif pressed and (held or pressed[0].startswith("f") and len(pressed[0]) > 1):
            answer = "+".join([*held, pressed[0]])
        else:
            return
        done, self._recording = self._recording, None
        if done is not None:
            self._hop(lambda: done(answer))
