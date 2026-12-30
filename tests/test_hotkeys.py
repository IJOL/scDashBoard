r"""The keys that open the app's windows (helpers.core.hotkeys).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_hotkeys.py

The keyboard is false: no real key is looked at, and no thread is started but for the last check.
"""

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.core.hotkeys import KEYS, MODIFIERS, NEEDS, TAKEN, VK_ESCAPE, Hotkeys, parse, words  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


def refused(text):
    try:
        return parse(text)
    except ValueError as exc:
        return str(exc)


same("a combination, whatever its case and its order", [parse(text) for text in ("ctrl+alt+insert", "ALT + Ctrl + PageUp", "shift+ctrl+F9", "F9", "", None)], ["ctrl+alt+insert", "ctrl+alt+pageup", "ctrl+shift+f9", "f9", "", ""])
same("what is none", [refused(text) for text in ("a", "insert", "ctrl", "ctrl+alt", "ctrl+ctrl+a", "a+ctrl", "ctrl+what")], [NEEDS] * 7)
same("Windows' own", [refused(text) for text in ("ctrl+alt+delete", "alt+f4", "alt+tab")], [TAKEN] * 3)
same("how they read", [words(one) for one in ("ctrl+alt+pageup", "ctrl+shift+num5", "f12", "alt+divide", "")], ["Ctrl+Alt+Page Up", "Ctrl+Shift+Num 5", "F12", "Alt+Num /", ""])
same("a sign of the keyboard reads as something", bool(words("ctrl+vk186")) and not words("ctrl+vk186").endswith("+"), True)
same("no two keys are the same one", len(set(KEYS.values())), len(KEYS))


class Keyboard:
    def __init__(self):
        self.held = set()

    def press(self, *names):
        self.held = {{**MODIFIERS, **KEYS, "escape": VK_ESCAPE}[name] for name in names}

    def down(self, vk):
        return vk in self.held


class Config(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def made(**values):
    done, keyboard = [], Keyboard()
    config = Config({"keys.overlay": "alt+shift+insert", "keys.window": "alt+shift+pageup", "keys.panel": "altgr+shift+pageup", **values})
    one = Hotkeys(config, lambda call: call(), keyboard)
    one._actions = {name: lambda name=name: done.append(name) for name in ("keys.overlay", "keys.window", "keys.panel")}
    one.look()
    return one, config, keyboard, done


def pressed(one, keyboard, *names):
    keyboard.press(*names)
    one.look()


one, config, keyboard, done = made()
pressed(one, keyboard, "alt", "shift")
same("the modifiers alone do nothing", done, [])
pressed(one, keyboard, "alt", "shift", "pageup")
for _ in range(20):
    one.look()
same("one press, however long, is one", done, ["keys.window"])
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("let go and pressed again is another", done, ["keys.window"] * 2)
pressed(one, keyboard, "altgr", "shift", "pageup")
same("the same key with other modifiers is another's", done[2:], ["keys.panel"])
done.clear()
for names in (("pageup",), ("ctrl", "pageup"), ("ctrl", "alt", "shift", "pageup"), ("ctrl", "alt", "home")):
    pressed(one, keyboard)
    pressed(one, keyboard, *names)
same("with fewer or more modifiers it is nobody's", done, [])

config["keys.window"] = ""
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("with none it does nothing", done, [])
config["keys.window"] = "what"
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("nor with what is no combination", done, [])
config.update({"keys.window": "alt+shift+pageup", "overlay.map_key": "pageup"})
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("one that opens the overlay's map already does that alone", done, [])
config.update({"keys.window": "alt+shift+b", "overlay.map_key": "off"})
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "b")
same("... and so does the mouse's", done, [])
keyboard.press("alt", "shift", "pageup")
config["keys.window"] = "alt+shift+pageup"
one.look()
one.look()
same("one that has just been chosen, and is still held, does not open it", done, [])
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("... the next press does", done, ["keys.window"])

one, config, keyboard, done = made()
pressed(one, keyboard)
keyboard.press("altgr", "shift", "pageup")
keyboard.held.add(0xA2)  # Windows adds a left Ctrl to AltGr, on a Spanish keyboard and on others
keyboard.held.add(0x11)
one.look()
same("the Ctrl that Windows adds to AltGr is nobody's", done, ["keys.panel"])
same("the two Alt are two keys", (parse("Shift+AltGr+F9"), words("altgr+shift+f9"), words("alt+shift+home")), ("altgr+shift+f9", "AltGr+Shift+F9", "Alt+Shift+Home"))

one, config, keyboard, done = made(**{"keys.panel": "alt+shift+pageup"})
pressed(one, keyboard)
pressed(one, keyboard, "alt", "shift", "pageup")
same("two things with one key: a press is one thing", len(done), 1)

one, config, keyboard, done = made()
told = []
keyboard.press("space")
one.record(told.append)
one.look()
same("recording waits for the key that pressed the button to be let go", told, [])
pressed(one, keyboard)
pressed(one, keyboard, "a")
same("a letter alone is no combination: it goes on waiting", told, [])
pressed(one, keyboard, "alt", "shift")
pressed(one, keyboard, "alt", "shift", "insert")
same("a combination is told, and it opens nothing", (told, done), (["alt+shift+insert"], []))
one.look()
one.look()
same("... nor while it goes on being held", done, [])
for names, wanted in ((("escape",), None), (("delete",), ""), (("backspace",), ""), (("f8",), "f8"), (("alt", "shift", "ctrl", "k"), "ctrl+alt+shift+k")):
    told.clear()
    pressed(one, keyboard)
    one.record(told.append)
    one.look()
    pressed(one, keyboard, *names)
    same(f"recorded: {'+'.join(names)}", told, [wanted])
told.clear()
one.record(told.append)
one.forget()
pressed(one, keyboard)
pressed(one, keyboard, "ctrl", "alt", "home")
same("forgotten: nobody is told", told, [])

heard, keyboard = threading.Event(), Keyboard()
live = Hotkeys(Config({"keys.window": "f9"}), lambda call: call(), keyboard)
live.start({"keys.window": heard.set})
time.sleep(0.15)
keyboard.press("f9")
same("its thread hears a press", heard.wait(1.0), True)
live.stop()
same("... and ends", [thread.name for thread in threading.enumerate() if thread.name == "hotkeys"], [])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
