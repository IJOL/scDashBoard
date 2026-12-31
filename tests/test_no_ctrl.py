r"""No key of the app has Ctrl in it (the user, 2026-12-30: "Ctrl es muy mala elección: en la nave hace down y a pie te
tumba en el suelo"), and the ones that somebody had saved move with it.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_no_ctrl.py
"""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.core import config_utils  # noqa: E402
from helpers.core.hotkeys import MOUSE_KEYS, OTHERS, combination_of, parse  # noqa: E402

failures = []


def same(name, got, wanted):
    ok = got == wanted
    print((("OK   " if ok else "FAIL ") + name + ("" if ok else f"  [{got!r}, not {wanted!r}]")).encode("ascii", "backslashreplace").decode("ascii"))
    if not ok:
        failures.append(name)


TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
ALL = {**{f"keys.{name}": value for name, value in TEMPLATE["keys"].items()}, **{key: TEMPLATE["overlay"][key.split(".")[1]] for key in OTHERS}}
used = [combination_of(key, value) for key, value in ALL.items()] + [MOUSE_KEYS]
same("none has Ctrl, and all are combinations", [one for one in used if "ctrl" in one or parse(one) != one], [])
same("nor are two the same", len(set(used)), len(used))
said = [f"{path.relative_to(ROOT)}: {line.strip()[:90]}" for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "src" / "web").rglob("*.*")] if path.suffix in (".py", ".js", ".html")
        for line in path.read_text(encoding="utf-8").splitlines() if "Ctrl+" in line]
same("nobody is told of a Ctrl any more", said, [])


def config(local):
    folder = Path(tempfile.mkdtemp(prefix="scdash-keys-"))
    config_utils.CONFIG_PATH = folder / "config.json"
    config_utils.CONFIG_PATH.write_text(json.dumps(local), encoding="utf-8")
    return config_utils.ConfigManager()


OLD = {"keys": {"window": "ctrl+alt+pageup", "overlay": "ctrl+alt+insert", "panel": "ctrl+shift+f9", "locate": "ctrl+shift+home", "save_spot": ""}, "overlay": {"chat_key": "home", "orders_key": "off", "map_key": "pagedown", "zoom": 2}}
one = config(OLD)
same("the ones of before are the new ones", [one.get(f"keys.{name}") for name in ("window", "overlay", "locate")], [TEMPLATE["keys"][name] for name in ("window", "overlay", "locate")])
same("... what the player had chosen, or taken away, stays", [one.get(key) for key in ("keys.panel", "keys.save_spot", "overlay.orders_key", "overlay.zoom")], ["ctrl+shift+f9", "", "off", 2])
same("... and the chat's and the map's too", [one.get(key) for key in ("overlay.chat_key", "overlay.map_key")], [TEMPLATE["overlay"]["chat_key"], TEMPLATE["overlay"]["map_key"]])
one.set("overlay.chat_key", "home")
one.set("keys.window", "ctrl+alt+pageup")
again = config_utils.ConfigManager()
same("it is done once: whoever wants one of those can have it", (again.get("overlay.chat_key"), again.get("keys.window")), ("home", "ctrl+alt+pageup"))
again.renew("v9")
same("... also after a new version", (config_utils.ConfigManager().get("overlay.chat_key"), config_utils.ConfigManager().get("keys.window")), ("home", "ctrl+alt+pageup"))
mine = config({"keys": {"window": "alt+shift+home", "panel": "alt+shift+insert"}, "overlay": {"zoom": 2}})
same("a key that the player had already is theirs, and the new one that is the same gives way", [mine.get(key) for key in ("keys.window", "keys.panel", "keys.locate", "overlay.chat_key", "keys.save_spot")],
     ["alt+shift+home", "alt+shift+insert", "", "off", TEMPLATE["keys"]["save_spot"]])
same("... also the next time", (config_utils.ConfigManager().get("keys.locate"), config_utils.ConfigManager().get("keys.window")), ("", "alt+shift+home"))
fresh = config({})
same("a new player has the new ones", fresh.get("keys.locate"), TEMPLATE["keys"]["locate"])

print()
print(f"FAILURES: {len(failures)}: " + ", ".join(failures) if failures else "FAILURES: none")
sys.exit(1 if failures else 0)
