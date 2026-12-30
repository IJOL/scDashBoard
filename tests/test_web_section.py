r"""The web panel in SETTINGS (helpers.ui.web_section): the way in, with its QR code.

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_section.py

Plan 2026-12-28-web-panel-1, Task 5. On a headless wxhud Surface, never shown; the services
and the panel are fakes, and so is whoever answers the question of NEW CODE.
"""

import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

import segno  # noqa: E402
import wx  # noqa: E402

app = wx.App(False)
wx.Log.SetActiveTarget(wx.LogStderr())

from wxhud import Button, Label, Toggle  # noqa: E402
from wxhud.surface import Surface  # noqa: E402
from wxhud.testing import click  # noqa: E402
from wxhud.theme import DEFAULT_THEME  # noqa: E402

from helpers.ui.settings_page import SettingsPage  # noqa: E402
from helpers.ui.settings_schema import SCHEMA  # noqa: E402
from helpers.ui.web_section import QrCode, WebSection  # noqa: E402

failures = []
TEMPLATE = json.loads((ROOT / "src" / "config.json.template").read_text(encoding="utf-8"))
TEMPLATE["web"] = {"enabled": False, "actions": True, "port": 8765, "screen": "", "mouse_out": False, "code": "", "secret": ""}


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail != "" and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def section(name, body):
    try:
        body()
    except Exception as exc:  # reported, never a traceback
        check(f"{name}: runs without an exception", False, f"{type(exc).__name__}: {exc}")


class FakePanel:
    def __init__(self, address="http://192.168.1.20:8765", code="4821", pages=0):
        self.address, self.code, self.pages, self.renewed = address, code, pages, 0

    here = "http://localhost:8765"

    @property
    def invitation(self):
        return f"{self.address}/{self.code}"

    def renew_code(self):
        self.renewed += 1
        self.code = "7350"


class FakeConfig:
    def __init__(self):
        self.values = json.loads(json.dumps(TEMPLATE))

    def get(self, key, default=None):
        node = self.values
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, key, value, save=True):
        *parents, last = key.split(".")
        node = self.values
        for part in parents:
            node = node[part]
        node[last] = value

    def all(self):
        return json.loads(json.dumps(self.values))


class FakeServices:
    def __init__(self, config=None):
        self.config, self.web, self.error, self.calls = config, None, "", []

    def running(self, part):
        return part == "web" and self.web is not None

    def last_error(self, part):
        return self.error if part == "web" else ""

    def set_enabled(self, part, on):
        self.calls.append(("set_enabled", part, on))
        self.config.set("web.enabled", on)
        self.web = FakePanel() if on and not self.error else None

    def start(self, part):
        self.calls.append(("start", part))

    def stop(self, part):
        self.calls.append(("stop", part))


def texts(widget):
    """What is shown under a widget, in order."""
    out = [widget.text] if isinstance(widget, (Label, Button)) and widget.text else []
    for child in widget.children:
        if child.visible:
            out += texts(child)
    return out


def shown(web):
    return [text for row in web.rows if row.visible for text in texts(row)]


def the_way_in():
    services, browsed = FakeServices(), []
    web = WebSection(services, confirm=lambda *_said: False, browse=browsed.append)
    check("off: nothing of it", shown(web) == [] and web.qr.modules == (), shown(web))
    services.web = FakePanel()
    web.tick()
    said = shown(web)
    check("on: the address and the code", {"http://192.168.1.20:8765", "4821", "NEW CODE"} <= set(said), said)
    check("on: the address on this PC", "http://localhost:8765" in said, said)
    web.here.on_click()
    check("... a click opens the browser there", browsed == ["http://localhost:8765"], browsed)
    check("on: for home only", "Not encrypted: for your network at home, not for a public one." in said, said)
    check("no device yet: nothing said", not [text for text in said if text.startswith("Open on")], said)
    for pages, words in ((1, "Open on 1 device"), (2, "Open on 2 devices")):
        services.web.pages = pages
        web.tick()
        check(words, words in shown(web), shown(web))
    services.web = FakePanel(address="http://127.0.0.1:8765")
    web.tick()
    check("with no network", "This PC is on no network" in shown(web) and web.qr.modules == (), shown(web))
    services.web, services.error = None, "port 8765 is in use"
    web.tick()
    check("it could not start: why, and nothing else", shown(web) == ["It could not start: port 8765 is in use"], shown(web))


def the_new_code():
    asked, answer, services = [], [False], FakeServices()
    services.web = FakePanel()
    web = WebSection(services, confirm=lambda title, message: (asked.append(message), answer[0])[1])
    before = web.qr.modules
    web.new_code.on_click()
    check("NEW CODE asks first", asked == ["Every device will need the new code."] and services.web.renewed == 0, asked)
    answer[0] = True
    web.new_code.on_click()
    check("... and then there is another one, once", services.web.renewed == 1 and "7350" in shown(web) and "4821" not in shown(web), shown(web))
    check("... in the QR code too", web.qr.modules != before)


class Recorder:
    theme = DEFAULT_THEME

    def __init__(self):
        self.rects = []

    def rect(self, x, y, w, h, fill=None, **_more):
        self.rects.append((x, y, w, h, fill))


def the_qr():
    text = "http://192.168.1.20:8765/4821"
    code = QrCode()
    code.set_text(text)
    wanted = tuple(tuple(bool(one) for one in row) for row in segno.make(text, error="m", micro=False).matrix)
    check("the QR code is that of the address with the code", code.modules == wanted)
    count, size = len(wanted), code.MODULE
    side = (count + 8) * size
    check("it takes its room, with four modules of white around", code.measure(None, 500) == (side, side), code.measure(None, 500))
    code.layout(10.4, 20.6, side, side)
    painter = Recorder()
    code.paint(painter)
    white, dark = painter.rects[0], painter.rects[1:]
    check("on white", white == (10, 21, side, side, (255, 255, 255)), white)
    drawn = {((x - 10) // size - 4 + n, (y - 21) // size - 4) for x, y, w, h, fill in dark for n in range(w // size) if fill == (0, 0, 0) and h == size}
    check("each dark module in its place, and no other", drawn == {(x, y) for y, row in enumerate(wanted) for x, one in enumerate(row) if one})
    code.set_text("")
    painter = Recorder()
    code.paint(painter)
    check("without a text: no room and nothing drawn", code.measure(None, 500) == (0.0, 0.0) and painter.rects == [])


class FakeScreen:
    def __init__(self, config):
        self.config, self.names, self.state, self.error, self.did = config, ["2560x1440 at 0,0", "2560x720 at 0,1440"], "", "", []
        self.touch, self.target = [], ""

    def touch_names(self):
        return list(self.touch)

    chosen = property(lambda self: self.config.get("web.screen", ""))
    mouse_out = property(lambda self: self.config.get("web.mouse_out", False))

    def screens(self):
        return list(self.names)

    def open(self):
        self.did.append("open")
        self.state = "opening"

    def close(self):
        self.did.append("close")
        self.state = ""


OPEN = "OPEN ON THE TOUCH SCREEN"


def the_touch_screen():
    config, services = FakeConfig(), FakeServices()
    web = WebSection(services, confirm=lambda *_said: False, config=config)
    services.web = FakePanel()
    services.web.screen = screen = FakeScreen(config)
    web.tick()
    check("the screens that there are", web.names == ["AUTOMATIC", "NONE", "2560x1440 at 0,0", "2560x720 at 0,1440"] and web.choice.index == 0, web.names)
    check("none is found: said, and the button is there all the same", OPEN in shown(web) and "No touch screen was found" in shown(web), shown(web))
    screen.touch, screen.target = ["2560x720 at 0,1440"], "2560x720 at 0,1440"
    web.tick()
    check("one is found: which", {OPEN, "2560x720 at 0,1440"} <= set(shown(web)) and web.names[3] == "2560x720 at 0,1440 (touch)" and not web.elsewhere.visible, (shown(web), web.names))
    screen.touch = ["2560x1440 at 0,0"]
    web.tick()
    check("Windows sends the touches elsewhere: said", web.elsewhere.visible and "Tablet PC Settings" in web.elsewhere.text)
    screen.touch = []
    web._picked(3)
    check("chosen: saved, and it does not open by itself", config.get("web.screen") == "2560x720 at 0,1440" and screen.did == [] and OPEN in shown(web), (screen.did, shown(web)))
    web.open_button.on_click()
    check("OPEN", screen.did == ["open"] and "CLOSE IT" in shown(web) and "Opening\u2026" in shown(web), shown(web))
    screen.state = "open"
    web._picked(2)
    check("another one while it is open: it goes there", screen.did == ["open", "close", "open"] and config.get("web.screen") == "2560x1440 at 0,0", screen.did)
    web._picked(1)
    check("none: it closes", screen.did[-1] == "close" and config.get("web.screen") == "none" and OPEN in shown(web), screen.did)
    web._picked(3)
    screen.names = ["2560x1440 at 0,0"]
    screen.error = "that screen is not there now"
    web.tick()
    check("unplugged: it is still the chosen one, and why it is not open", web.choice.index == 3 and "that screen is not there now" in shown(web), (web.names, shown(web)))
    web._mouse_chosen(True)
    check("the mouse out", config.get("web.mouse_out") is True)
    config.set("web.mouse_out", False)  # by Alt+Shift+B
    web.tick()
    check("... and SETTINGS follows the keys", web.mouse.value is False)
    services.web = None
    web.tick()
    check("the panel off: none of it", shown(web) == [], shown(web))


def the_page():
    config = FakeConfig()
    services = FakeServices(config)
    page = SettingsPage(config, services, "1.2.3", template=TEMPLATE, autostart=types.SimpleNamespace(available=False, on=lambda: False),
                        confirm=lambda *_said: True)
    surface = Surface(page.widget)
    surface.resize(900, 4000)
    titles = list(page.sections)
    check("WEB PANEL comes after OVERLAY", titles[titles.index("OVERLAY") + 1] == "WEB PANEL", titles)
    check("its rows, and neither the code nor the secret", [key for key in page.rows if key.startswith("web.")] == ["web.enabled", "web.actions", "web.port"],
          [key for key in page.rows if key.startswith("web.")])
    check("their labels", [SCHEMA[key].label for key in ("web.enabled", "web.actions", "web.port")] == ["Web panel", "Buttons act on the game", "Port"])
    check("the port is an advanced one", SCHEMA["web.port"].advanced and (SCHEMA["web.port"].minimum, SCHEMA["web.port"].maximum) == (1024, 65535))
    check("Windows' question is told before it comes", "private networks" in SCHEMA["web.enabled"].help, SCHEMA["web.enabled"].help)
    switch = page.rows["web.enabled"].control
    check("its switch is there", isinstance(switch, Toggle) and switch.value is False)
    x, y, w, h = switch.rect
    click(surface, x + w / 2, y + h / 2)
    check("switched on: the part starts, and its address shows at once", services.calls == [("set_enabled", "web", True)]
          and "http://192.168.1.20:8765" in shown(page.web), (services.calls, shown(page.web)))
    services.calls.clear()
    page._chosen("web.actions", False)
    check("the buttons' switch restarts nothing", services.calls == [] and config.get("web.actions") is False, services.calls)
    page._typed("web.port", "9000")
    check("another port starts it again", services.calls == [("stop", "web"), ("start", "web")] and config.get("web.port") == 9000, services.calls)
    page._typed("web.port", "80")
    check("a port that Windows keeps for others is refused", config.get("web.port") == 9000 and page.rows["web.port"].error.visible)
    services.web.pages = 2
    page.tick(visible=False)
    check("off the screen nothing is read", "Open on 2 devices" not in shown(page.web))
    page.tick(visible=True)
    check("on the screen it is up to date", "Open on 2 devices" in shown(page.web), shown(page.web))
    config.set("web.enabled", False)  # from the tray's menu
    services.web = None
    page.tick(visible=True)
    check("switched off from the tray: SETTINGS follows", switch.value is False and shown(page.web) == [], (switch.value, shown(page.web)))
    everything = " ".join(texts(page.widget))
    check("what the app says it sends", "here or on the web panel" in everything)


for title, body in (("the way in", the_way_in), ("the new code", the_new_code), ("the QR code", the_qr), ("the touch screen", the_touch_screen), ("the page", the_page)):
    section(title, body)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")
