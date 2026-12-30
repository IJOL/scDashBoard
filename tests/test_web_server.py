r"""The web panel's server and its part of the app (helpers.web.server, .panel, .buttons).

Run from the project root:  .venv\Scripts\python.exe -B tests\test_web_server.py

Plan 2026-12-28-web-panel-1, Task 3. A real server on 127.0.0.1's side of a port that Windows
chooses, a folder of its own with invented pages, and a `press` that only notes its calls: no
game, no window, no config.json.
"""

import http.client
import json
import logging
import select
import shutil
import socket
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from helpers.core.actions import Action  # noqa: E402
from helpers.core.app_services import AppServices  # noqa: E402
from helpers.core.channels import CHAT_CHANNEL, FRAME_CHANNEL, PARTICIPANTS_CHANNEL, POINT_CHANNEL, REALTIME_STATUS_CHANNEL, STATUS_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.core.telemetry_client import ActionCallError  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402
from helpers.services.capture import REPLAY_KEY  # noqa: E402
from helpers.web.buttons import ACTIONS  # noqa: E402
from helpers.web.door import Door  # noqa: E402
from helpers.web.panel import WebPanel, address_of_this_pc  # noqa: E402
from helpers.web.server import WebServer, _Handler, _Server  # noqa: E402

failures = []
SECRET, CODE = "ab" * 32, "4821"
JSON = "application/json"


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


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage() + (logging.Formatter().formatException(record.exc_info) if record.exc_info else ""))


records = Records()
logging.getLogger().addHandler(records)
logging.getLogger().setLevel(logging.DEBUG)
cookies = set()

FOLDER = Path(tempfile.mkdtemp(prefix="scdash-web-test-"))
(FOLDER / "fonts").mkdir()
for name, text in (("panel.html", "<p>THE PANEL</p>"), ("enter.html", "<p>THE DOOR</p>"), ("panel.js", "// script"), ("panel.css", "/* style */"),
                   ("notes.txt", "not for the web")):
    (FOLDER / name).write_text(text, encoding="utf-8")
(FOLDER / "fonts" / "a.woff2").write_bytes(b"wOF2 invented")


def until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


class Presses:
    """What the server presses with: it notes each name, and answers as the game would."""

    def __init__(self):
        self.calls, self.off, self.hold = [], False, None

    def __call__(self, name):
        if self.off:
            return None
        self.calls.append(name)
        if self.hold is not None:
            self.hold.wait(5)
        return {"status": "OK", "message": ""}


class Site:
    """A server that runs, and somebody who asks it things."""

    def __init__(self, **more):
        self.presses, self.now = Presses(), '{"n": 0}'
        self.server = WebServer(FOLDER, 0, Door(SECRET, CODE), look=lambda: self.now, press=self.presses, names=("DEMO-PC",), **more)
        self.server.start()
        self.host = f"127.0.0.1:{self.server.port}"
        self.origin = f"http://{self.host}"
        self.cookie = None

    def ask(self, method, path, body=None, cookie=True, **headers):
        """(status, headers, text). `cookie`: mine, none (None) or another text. A header None is left out."""
        asked = {"Host": self.host}
        if method == "POST":
            asked.update({"Origin": self.origin, "Content-Type": JSON})
        if cookie is True and self.cookie:
            asked["Cookie"] = self.cookie
        elif isinstance(cookie, str):
            asked["Cookie"] = cookie
        asked.update({key.replace("_", "-"): value for key, value in headers.items()})
        data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
        line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        try:
            line.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for key, value in asked.items():
                if value is not None:
                    line.putheader(key, value)
            if data is not None:
                line.putheader("Content-Length", str(len(data)))
            line.endheaders(data)
            answer = line.getresponse()
            return answer.status, dict(answer.getheaders()), answer.read().decode("utf-8", "replace")
        finally:
            line.close()

    def enter(self):
        status, headers, _text = self.ask("GET", f"/{CODE}", cookie=None)
        self.cookie = headers.get("Set-Cookie", "").split(";")[0]
        cookies.add(self.cookie.partition("=")[2])
        return status, headers

    def stream(self, query=""):
        line = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=5)
        line.request("GET", "/stream" + query, headers={"Host": self.host, "Cookie": self.cookie})
        return line, line.getresponse()

    def close(self):
        self.server.stop()


def next_state(answer):
    """The next state of a stream, its beats left out; None when it has ended."""
    event = b""
    while True:
        line = answer.fp.readline()
        if not line:
            return None
        if line.startswith(b"event: "):
            event = line[7:].strip()
        elif line.startswith(b"data: ") and not event:
            return line[6:].strip().decode()
        elif not line.strip():
            event = b""


def next_event(answer):
    """(its name, its data) of the next one that is not a beat."""
    event = b""
    while True:
        line = answer.fp.readline().strip()
        if line.startswith(b"event: "):
            event = line[7:]
        elif line.startswith(b"data: ") and event != b"beat":
            return event.decode(), json.loads(line[6:])
        elif not line:
            event = b""


def without_the_code():
    site = Site()
    try:
        status, _headers, text = site.ask("GET", "/", Host="DEMO-PC")
        check("without the code: / is the door", (status, "THE DOOR" in text, "PANEL" in text) == (200, True, False), (status, text))
        for cookie in (None, "scdash=", "scdash=0000", "other=1", "scdash"):
            check(f"without the code: no stream, no press {cookie!r}",
                  (site.ask("GET", "/stream", cookie=cookie)[0], site.ask("POST", "/press", {"action": "v_lights_on"}, cookie=cookie)[0]) == (401, 401))
        check("without the code: nothing pressed", site.presses.calls == [], site.presses.calls)
    finally:
        site.close()


def with_the_code():
    site = Site()
    try:
        status, headers = site.enter()
        check("the address with the code: in, and to /", (status, headers.get("Location")) == (303, "/"), (status, headers))
        flags = headers.get("Set-Cookie", "")
        check("its cookie", all(f in flags for f in ("scdash=", "HttpOnly", "SameSite=Lax", "Path=/", "Max-Age=31536000")), flags)
        check("then / is the panel", "THE PANEL" in site.ask("GET", "/")[2])
        check("another cookie beside ours does no harm", "THE PANEL" in site.ask("GET", "/", cookie=f"a=1; {site.cookie}; b=2")[2])
        status, headers, text = site.ask("GET", "/", cookie=None, Host="DEMO-PC")
        check("nothing is kept, sniffed or framed", (headers.get("Cache-Control"), headers.get("X-Content-Type-Options"), headers.get("X-Frame-Options"))
              == ("no-store", "nosniff", "DENY"), headers)
        status, headers, _text = site.ask("POST", "/enter", {"code": CODE}, cookie=None)
        check("the code typed: in", status == 200 and headers.get("Set-Cookie", "").startswith(site.cookie), (status, headers))
        line, answer = site.stream()
        check("the stream", (answer.status, answer.getheader("Content-Type").split(";")[0], next_state(answer)) == (200, "text/event-stream", '{"n": 0}'))
        line.close()
    finally:
        site.close()


def wrong_codes():
    site = Site()
    try:
        status, headers, text = site.ask("GET", "/0000", cookie=None)
        check("a wrong code in the address: the door, and no cookie", "THE DOOR" in text and "Set-Cookie" not in headers, (status, headers, text))
        got = site.ask("POST", "/enter", {"code": "0000"}, cookie=None)
        check("a wrong code typed", (got[0], json.loads(got[2])) == (403, {"wait": 0}), got)
        for body in (b"", b"[]", b"{", b'"4821"', b'{"code": 4821}', b"\xff\xfe", b'{"other": 1}'):
            check(f"a body that is no code: {body!r}", site.ask("POST", "/enter", body, cookie=None)[0] in (400, 403))
        for _ in range(6):
            got = site.ask("POST", "/enter", {"code": "0000"}, cookie=None)
        check("too many: a pause that says how long", got[0] == 429 and 0 < json.loads(got[2])["wait"] <= 30, got)
        check("... for the right one too", site.ask("GET", f"/{CODE}", cookie=None)[0] != 303)
    finally:
        site.close()


def only_from_our_page():
    site = Site()
    try:
        site.enter()
        for path in ("/", "/stream", f"/{CODE}", "/files/panel.js"):
            check(f"another host name: {path}", site.ask("GET", path, Host="evil.example")[0] == 403)
        check("another host name: a press", site.ask("POST", "/press", {"action": "v_lights_on"}, Host="evil.example", Origin="http://evil.example")[0] == 403)
        check("the PC's own name will do", site.ask("GET", "/", Host=f"demo-pc:{site.server.port}")[0] == 200)
        for origin in (None, "null", "http://evil.example", "https://" + site.host, "http://127.0.0.1:1"):
            check(f"a press from {origin}", site.ask("POST", "/press", {"action": "v_lights_on"}, Origin=origin)[0] == 403)
            check(f"a code from {origin}", site.ask("POST", "/enter", {"code": CODE}, cookie=None, Origin=origin)[0] == 403)
        for kind in (None, "text/plain", "application/x-www-form-urlencoded"):
            check(f"a press as {kind}", site.ask("POST", "/press", {"action": "v_lights_on"}, Content_Type=kind)[0] == 403)
        check("... none was pressed", site.presses.calls == [], site.presses.calls)
        check("... and a proper one is", site.ask("POST", "/press", {"action": "v_lights_on"}, Content_Type="application/json; charset=utf-8")[0] == 200
              and site.presses.calls == ["v_lights_on"], site.presses.calls)
        for method in ("PUT", "DELETE", "OPTIONS"):
            status, headers, _text = site.ask(method, "/press")
            check(f"{method}: no", status in (404, 405, 501) and not any("access-control" in key.lower() for key in headers), (status, headers))
    finally:
        site.close()


def the_presses():
    listed = {one["action_name"] for one in json.loads((ROOT / "tools" / "actions-example.json").read_text(encoding="utf-8"))}
    check("the page's actions: 43, all of the game's", len(ACTIONS) == 43 and ACTIONS <= listed, ACTIONS - listed)
    check("... and none that cannot be undone", not [name for name in ACTIONS if Action(name, "", False).no_way_back])
    site = Site()
    try:
        site.enter()
        for bad in ("v_self_destruct", "v_eject", "v_emergency_exit", "v_jettison_volatile_cargo", "V_LIGHTS_ON", "", 7, None, ["v_lights_on"]):
            check(f"not the page's: {bad!r}", site.ask("POST", "/press", {"action": bad})[0] == 400)
        for body in (b"", b"{", b"[]", b"\xff", json.dumps({"action": "v_lights_on", "more": "x" * 1100}).encode()):
            check(f"no press in it: {body[:12]!r}", site.ask("POST", "/press", body)[0] == 400)
        check("... nothing was pressed", site.presses.calls == [], site.presses.calls)
        got = site.ask("POST", "/press", {"action": "v_invoke_ping", "hold_ms": 9000})
        check("a press: its name once and nothing else", (got[0], json.loads(got[2]), site.presses.calls) == (200, {"status": "OK", "message": ""}, ["v_invoke_ping"]),
              (got, site.presses.calls))
        site.presses.calls.clear()
        site.presses.hold = threading.Event()
        first = threading.Thread(target=site.ask, args=("POST", "/press", {"action": "v_lights_on"}))
        first.start()
        until(lambda: site.presses.calls == ["v_lights_on"])
        again = site.ask("POST", "/press", {"action": "v_lights_on"})
        check("the same one while it waits: busy, and not pressed", (json.loads(again[2]).get("status"), site.presses.calls) == ("BUSY", ["v_lights_on"]),
              (again, site.presses.calls))
        other = threading.Thread(target=site.ask, args=("POST", "/press", {"action": "v_atc_request"}))
        other.start()
        check("another one goes through", until(lambda: site.presses.calls == ["v_lights_on", "v_atc_request"]), site.presses.calls)
        site.presses.hold.set()
        first.join(5)
        other.join(5)
        site.presses.hold = None
        check("after its answer it can be pressed again", json.loads(site.ask("POST", "/press", {"action": "v_lights_on"})[2])["status"] == "OK")
        site.presses.off = True
        check("the buttons are off: 403", site.ask("POST", "/press", {"action": "v_lights_on"})[0] == 403)
    finally:
        site.close()


def the_files():
    site = Site()
    try:
        for name, kind in (("panel.js", "text/javascript"), ("panel.css", "text/css"), ("fonts/a.woff2", "font/woff2")):
            status, headers, _text = site.ask("GET", f"/files/{name}", cookie=None)
            check(f"a file: {name}", status == 200 and headers.get("Content-Type", "").startswith(kind), (status, headers))
        for path in ("/files/", "/files/notes.txt", "/files/../panel.js", "/files/../../gui.py", "/files/%2e%2e%2fgui.py", "/files/..\\panel.js", "/files/C:/Windows/win.ini",
                     "/files//panel.js", "/files/panel.html", "/panel.html", "/config.json", "/12345", "/482", "/enter"):
            check(f"no such file: {path}", site.ask("GET", path, cookie=None)[0] == 404, site.ask("GET", path, cookie=None)[:1])
    finally:
        site.close()


def the_drawings():
    asked = []

    def art(kind, name):
        asked.append((kind, name))
        return {("ship", "drak_cutlass"): (b"PNG of ours", "image/png"), ("icon", "vtol"): (b"<svg/>", "image/svg+xml"),
                ("icon", "body/head"): (b"<svg>1</svg>", "image/svg+xml")}.get((kind, name))
    site = Site(art=art)
    try:
        check("a drawing without the code: no", site.ask("GET", "/art/ship/drak_cutlass", cookie=None)[0] == 401 and asked == [], asked)
        site.enter()
        for path, body, kind in (("ship/drak_cutlass?9.9.9", "PNG of ours", "image/png"), ("icon/vtol", "<svg/>", "image/svg+xml"), ("icon/body/head?1", "<svg>1</svg>", "image/svg+xml")):
            status, headers, text = site.ask("GET", "/art/" + path)
            check(f"a drawing: {path}", (status, text, headers.get("Content-Type")) == (200, body, kind), (status, headers, text))
            check("... which the browser may keep, and nothing in it runs", (headers.get("Cache-Control"), headers.get("Content-Security-Policy"), headers.get("X-Content-Type-Options"))
                  == ("private, max-age=86400", "default-src 'none'", "nosniff"), headers)
        check("... and the rest is still not kept", site.ask("GET", "/")[1].get("Cache-Control") == "no-store")
        for path in ("ship/none", "ship/", "ship", "", "icon/../vtol", "ship/%2e%2e%2fdrak_cutlass", "icon/" + "x" * 300):
            check(f"no such drawing: {path[:30]!r}", site.ask("GET", "/art/" + path)[0] == 404)
        check("another host: no", site.ask("GET", "/art/icon/vtol", Host="evil.example")[0] == 403)
    finally:
        site.close()


def the_stream():
    before = set(threading.enumerate())
    site = Site(beat_s=0.2)
    try:
        site.enter()
        (one, first), (two, second) = site.stream(), site.stream()
        check("two pages", (next_state(first), next_state(second)) == ('{"n": 0}', '{"n": 0}') and until(lambda: site.server.pages == 2), site.server.pages)
        site.now = '{"n": 1}'
        site.server.tell(site.now)
        check("both hear a change", (next_state(first), next_state(second)) == ('{"n": 1}', '{"n": 1}'))
        second.fp.readline()  # the empty line that ends the change
        beats = [second.fp.readline() for _ in range(6)]
        check("with nothing new, a beat that the page can hear", [line.strip() for line in beats] == [b"event: beat", b"data: 1", b""] * 2, beats)
        first.close()
        one.close()
        check("one that goes is forgotten", until(lambda: site.server.pages == 1), site.server.pages)
        site.server.drop()
        check("drop() ends them", next_state(second) is None and until(lambda: site.server.pages == 0), site.server.pages)
        two.close()
        three, third = site.stream()
        next_state(third)
        began = time.monotonic()
        site.server.stop()
        check("stop() with a page open: at once", time.monotonic() - began < 2.0, time.monotonic() - began)
        three.close()
        left = lambda: [t.name for t in threading.enumerate() if t not in before]  # noqa: E731
        check("... and no thread stays", until(lambda: not left()), left())
        site.server.stop()  # a second time does nothing
    finally:
        site.close()


def from_this_very_pc():
    """A browser on this PC types no code."""
    site = Site()
    try:
        for host in (site.host, f"localhost:{site.server.port}"):
            status, headers, text = site.ask("GET", "/", cookie="scdash=an-old-one", Host=host)
            check(f"in with no code: {host[:9]}", status == 200 and "THE PANEL" in text and headers.get("Set-Cookie", "").startswith("scdash="), (status, headers))
        site.cookie = headers["Set-Cookie"].split(";")[0]
        cookies.add(site.cookie.partition("=")[2])
        line, answer = site.stream()
        check("... and its stream", (answer.status, next_state(answer)) == (200, '{"n": 0}'))
        line.close()
        for host in ("DEMO-PC", "192.168.1.20:8765", "localhost.evil.example"):
            got = site.ask("GET", "/", cookie=None, Host=host)
            check(f"by another name it is asked: {host}", "THE PANEL" not in got[2] and "Set-Cookie" not in got[1], got)
    finally:
        site.close()


def the_screen_of_this_pc():
    """The page that the app opens on a touch screen: it alone is told of the touches."""
    mouse = []
    site = Site(on_mouse=lambda: mouse.append(1))
    try:
        for path in ("/screen/", "/screen/nothing", "/screen/" + "x" * 24):
            check(f"nobody is invited: {path[:12]}", site.ask("GET", path, cookie=None)[0] == 404)
        first = site.server.invite_screen()
        token = site.server.invite_screen()
        cookies.update((first, token))
        check("an invitation cannot be guessed, and the one before is no good", len(token) >= 20 and site.ask("GET", f"/screen/{first}", cookie=None)[0] == 404)
        status, headers, _text = site.ask("GET", f"/screen/{token}", cookie=None)
        check("in without the code, and to its page", (status, headers.get("Location")) == (303, f"/?screen={token}") and "scdash=" in headers.get("Set-Cookie", ""), (status, headers))
        site.cookie = headers["Set-Cookie"].split(";")[0]
        check("... which is the panel", "THE PANEL" in site.ask("GET", f"/?screen={token}")[2])
        check("it can come back by the same way", site.ask("GET", f"/screen/{token}", cookie=None)[0] == 303)
        (one, phone), (two, screen) = site.stream(), site.stream(f"?screen={token}")
        next_state(phone), next_state(screen)
        for number in range(300):
            site.server.touch({"t": "move", "id": 1, "x": number, "y": 0})
        got = [next_event(screen) for _ in range(300)]
        check("every touch, in its order", [(kind, data["x"]) for kind, data in got] == [("touch", n) for n in range(300)], got[:3])
        site.now = '{"n": 1}'
        site.server.tell(site.now)
        check("the others hear nothing of it", next_state(phone) == '{"n": 1}' and next_state(screen) == '{"n": 1}')
        check("the mouse, from its page", site.ask("POST", "/mouse", {"screen": token})[0] == 200 and mouse == [1], mouse)
        for body, more in (({"screen": first}, {}), ({"screen": ""}, {}), ({}, {}), ({"screen": None}, {}), ({"screen": token}, {"Origin": "http://evil.example"}), ({"screen": token}, {"Content_Type": "text/plain"})):
            check(f"the mouse, from another: {list(body)} {list(more)}", site.ask("POST", "/mouse", body, **more)[0] in (400, 403) and mouse == [1], mouse)
        check("... nor with no cookie", site.ask("POST", "/mouse", {"screen": token}, cookie=None)[0] == 401)
        site.server.forget_screen()
        check("closed: the invitation is over", site.ask("GET", f"/screen/{token}", cookie=None)[0] == 404 and site.ask("POST", "/mouse", {"screen": token})[0] == 403)
        site.server.touch({"t": "down"})  # to nobody
        one.close()
        two.close()
    finally:
        site.close()


def a_slow_page():
    site = Site()
    try:
        site.enter()
        line, answer = site.stream()
        next_state(answer)
        for number in range(1, 501):
            site.now = json.dumps({"n": number, "fill": "x" * 4000})
            site.server.tell(site.now)
        seen = []
        while not seen or seen[-1] < 500:
            seen.append(json.loads(next_state(answer))["n"])
        check("a page that reads slowly gets the newest, not a queue of all", len(seen) < 500 and seen == sorted(seen), len(seen))
        line.close()
    finally:
        site.close()


class FakeConfig:
    def __init__(self, **values):
        self.values = {"web.enabled": True, "web.actions": True, "web.port": 0, "web.screen": "none", "web.code": "", "web.secret": "", **values}

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value


class CountingBus(MessageBus):
    @property
    def listeners(self):
        return len(self._subscriptions)


def ship(hull=0.86):
    return {"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": {"name": "Cutlass Black", "class_name": "DRAK_Cutlass_Black", "health": hull}}}


class PanelSite(Site):
    """The same questions, asked to a WebPanel on a bus."""

    def __init__(self, config=None, press=None, keeper=None, **more):
        self.bus, self.config, self.pressed = CountingBus(), config or FakeConfig(), []
        self.bus.start()
        self.panel = WebPanel(self.bus, self.config, press or (lambda name: (self.pressed.append(name), ("OK", ""))[1]), folder=FOLDER, keeper=keeper, **more)
        self.panel.start()
        self.server = self.panel.server
        self.host = f"127.0.0.1:{self.server.port}"
        self.origin, self.cookie = f"http://{self.host}", None

    def enter(self):
        global CODE
        kept, CODE = CODE, self.panel.code
        try:
            return super().enter()
        finally:
            CODE = kept

    def close(self):
        self.panel.stop()
        self.bus.stop()


def the_panel():
    site = PanelSite()
    try:
        code, secret = site.config.values["web.code"], site.config.values["web.secret"]
        check("the first start makes a code and a secret, and saves them", len(code) == 4 and code.isdigit() and len(secret) == 64 and site.panel.code == code)
        port = site.server.port
        check("its address, and the one with the code", (site.panel.address, site.panel.invitation)
              == (f"http://{address_of_this_pc()}:{port}", f"http://{address_of_this_pc()}:{port}/{code}"), site.panel.address)
        site.enter()
        line, answer = site.stream()
        check("before the game: a state all the same", json.loads(next_state(answer))["link"] == "no_game")
        site.bus.publish(FRAME_CHANNEL, ship())
        got = json.loads(next_state(answer))
        check("a frame reaches the page", (got["link"], got["ship"]["hull"], got["buttons"]) == ("live", 86, True), got)
        site.ask("POST", "/press", {"action": "v_lights_on"})
        check("a press reaches the game's door", site.pressed == ["v_lights_on"], site.pressed)
        site.config.values["web.actions"] = False
        check("switched off in SETTINGS: at once, with no restart", json.loads(next_state(answer))["buttons"] is False
              and site.ask("POST", "/press", {"action": "v_lights_on"})[0] == 403 and site.pressed == ["v_lights_on"], site.pressed)
        site.config.values["web.actions"] = True
        site.bus.publish(FRAME_CHANNEL, {**ship(), REPLAY_KEY: {"speed": 1.0}})
        check("a capture played: seen, and no press", until(lambda: json.loads(site.panel.look())["replay"])
              and site.ask("POST", "/press", {"action": "v_lights_on"})[0] == 403 and site.pressed == ["v_lights_on"], site.pressed)
        site.bus.publish(FRAME_CHANNEL, ship())
        check("the page has the map", until(lambda: json.loads(site.panel.look())["map"] is not None))
        site.bus.publish(FRAME_CHANNEL, {"game": {"state": "GAME_STATE_FRONT_END"}})
        check("... and none with nobody in the game: it would be where one was", until(lambda: json.loads(site.panel.look())["map"] is None))
        old = site.cookie
        site.panel.renew_code()
        check("NEW CODE: another one, saved", site.panel.code != code and site.config.values["web.code"] == site.panel.code)
        ended = False
        while not ended:
            ended = next_state(answer) is None
        check("... the pages are put out, and their cookies with them", ended and site.ask("GET", "/stream", cookie=old)[0] == 401)
        line.close()
        check("... and with the new code one is in again", site.enter()[0] == 303)
        site.panel.stop()
        check("stopped: nobody listens to the bus", site.bus.listeners == 0, site.bus.listeners)
        cookies.update((code, secret, site.panel.code))
        again = PanelSite(site.config)
        check("the next start keeps the code and the secret", (again.panel.code, site.config.values["web.secret"]) == (site.panel.code, secret))
        check("... and whoever was in stays in", again.ask("GET", "/", cookie=site.cookie)[2].count("THE PANEL") == 1)
        again.close()
    finally:
        site.close()


class Meeting:
    """helpers.services.meeting, as far as the panel asks it."""

    def __init__(self):
        self.meet = None

    def set(self, spot):
        self.meet = types.SimpleNamespace(spot=spot, at=0.0)
        return ""

    def clear(self):
        self.meet = None


def from_the_board():
    """What the page of a monitor asks for: to talk, to meet, PVE or PVP, and that the game says where one is."""
    said, meeting, asked = [], Meeting(), []
    site = PanelSite(say=lambda text: (said.append(text), "")[1], meeting=meeting, locate=lambda: (asked.append(1), site.bus.publish(POINT_CHANNEL, {"at": 1.0, "point": (1.0, 2.0, 3.0)}), "")[2])
    try:
        site.enter()
        post = lambda where, what: json.loads(site.ask("POST", where, what)[2])["why"]  # noqa: E731
        check("none of it without the code", [site.ask("POST", where, {}, cookie=None)[0] for where in ("/say", "/meet", "/mode", "/locate")] == [401] * 4)
        check("nor from another page", site.ask("POST", "/say", {"text": "x"}, Origin="http://elsewhere")[0] == 403)
        site.bus.publish(REALTIME_STATUS_CHANNEL, {"state": "connected", "group": "Night Ops", "handle": "Me"})
        site.bus.publish(PARTICIPANTS_CHANNEL, [participant_from_envelope("Ann", {"status": "FLYING", "cls": "ANVL_Arrow", "hull": 1.0, "health": 100.0, "spot": {"body": "Stanton1", "name": "Lorville", "km": [1000.0, 0.0, 0.0]}})])
        site.config.values["realtime.enabled"] = True
        check("the group", until(lambda: [one["name"] for one in json.loads(site.panel.look())["group"]["pilots"]] == ["Ann"]))
        check("a line for it", (post("/say", {"text": "on my way", "group": "Night Ops"}), said) == ("", ["on my way"]), said)
        check("... and not for another", (post("/say", {"text": "x", "group": "Everyone"}), said) == ("the group has changed", ["on my way"]), said)
        site.bus.publish(CHAT_CHANNEL, {"handle": "Ann", "text": "hurry up", "own": False, "lost": False})
        check("what they say", until(lambda: [line.get("text") for line in json.loads(site.panel.look())["talk"]][-1:] == ["hurry up"]))
        check("to meet where one is", (post("/meet", {"who": "Ann"}), json.loads(site.panel.look())["meet"]) == ("", "Lorville"))
        check("... nobody, nowhere", post("/meet", {"who": "Nobody"}) != "" and meeting.meet is not None)
        check("... no more", (post("/meet", {"who": ""}), meeting.meet) == ("", None))
        check("PVE at first", json.loads(site.panel.look())["mode"] == "pve")
        check("PVP: the overlay's own switch", (post("/mode", {"mode": "pvp"}), site.config.values.get("overlay.mode"), json.loads(site.panel.look())["mode"]) == ("", "pvp", "pvp"))
        check("... and nothing else", (post("/mode", {"mode": "x"}) != "", site.config.values["overlay.mode"]) == (True, "pvp"))
        check("where one is: not out of the game", (post("/locate", {}) != "", asked) == (True, []))
        site.bus.publish(FRAME_CHANNEL, ship())
        until(lambda: json.loads(site.panel.look())["where"])
        check("... in it, once the game has said it", (post("/locate", {}), asked) == ("", [1]))
        import helpers.web.panel as web_panel
        site.panel._locate, before, web_panel.ANSWER_S = lambda: (site.bus.publish(POINT_CHANNEL, {"at": 1.0, "point": (1.0, 2.0, 3.0), "_replay": True}), "")[1], web_panel.ANSWER_S, 0.3
        check("a reading of a capture is no answer to that", post("/locate", {}) == web_panel.NO_ANSWER)
        web_panel.ANSWER_S = before
        site.config.values["overlay.point"] = False
        check("... and not with it off in SETTINGS", (post("/locate", {}) != "", asked) == (True, [1]))
    finally:
        site.close()


def its_pace():
    site = PanelSite()
    try:
        site.enter()
        told, tell = [], site.server.tell
        site.server.tell = lambda text: (told.append(text), tell(text))
        for number in range(10):
            site.bus.publish(FRAME_CHANNEL, ship(0.5 + number / 100))
            time.sleep(0.01)
        time.sleep(0.25)
        check("ten frames in a tenth of a second: three states at most, the last one the newest",
              1 <= len(told) <= 3 and json.loads(told[-1])["ship"]["hull"] == 59, [json.loads(text)["ship"] and json.loads(text)["ship"]["hull"] for text in told])
        told.clear()
        for _ in range(10):
            site.bus.publish(FRAME_CHANNEL, ship(0.59))
            time.sleep(0.03)
        check("the same figures again: nothing is sent", told == [], told)
        site.bus.publish(STATUS_CHANNEL, {"state": "error", "code": "UNAUTHENTICATED"})
        check("the state of the telemetry reaches the page", until(lambda: told and json.loads(told[-1])["link"] == "passphrase"), told)
    finally:
        site.close()


def drawings_through_the_panel():
    class Keeper:
        atlas = types.SimpleNamespace(build="9.9.9.123", ships={"drak_cutlass": (0, 0, 0, 0)})

        @staticmethod
        def drawing(kind, name):
            return (b"PNG of ours", "image/png") if (kind, name) == ("ship", "drak_cutlass") else None
    site = PanelSite(keeper=Keeper())
    try:
        site.enter()
        site.bus.publish(FRAME_CHANNEL, ship())
        check("the page is told of the ship that is flown", until(lambda: json.loads(site.panel.look())["art"] == {"build": "9.9.9.123", "ship": "drak_cutlass"}), site.panel.look())
        check("... and gets its drawing", site.ask("GET", "/art/ship/drak_cutlass?9.9.9.123")[2] == "PNG of ours")
    finally:
        site.close()


def the_log_through_the_app():
    """AppServices gives the panel the log that runs, whichever started first."""
    config = FakeConfig(**{"gamelog.enabled": True, "overlay.enabled": False, "realtime.enabled": False, "telemetry.auto_connect": False})
    bus = MessageBus()
    bus.start()

    class Log:
        seen = staticmethod(lambda: {"helmet": {"on": True, "where": ""}, "active": [], "ended": {"title": "Courier", "how": "completed"}})

        def start(self):
            pass

        stop = start

    class Nothing:
        is_running = playing = False
    services = AppServices(bus, config, Nothing(), Nothing(), factories={"gamelog": lambda b, c: Log()})
    try:
        services.start("web")
        bus.publish(FRAME_CHANNEL, ship())
        check("without the log: nothing of it", until(lambda: json.loads(services.web.look())["where"] == "ship") and json.loads(services.web.look())["ended"] is None)
        services.start("gamelog")
        check("switched on later: at once", json.loads(services.web.look())["ended"] == {"title": "Courier", "how": "completed"}, services.web.look())
        services.stop("gamelog")
        check("switched off again: gone", json.loads(services.web.look())["ended"] is None)
    finally:
        services.close()
        bus.stop()


def no_answer():
    def press(_name):
        raise ActionCallError("NOT_CONNECTED")
    site = PanelSite(press=press)
    try:
        site.enter()
        site.bus.publish(FRAME_CHANNEL, ship())
        until(lambda: json.loads(site.panel.look())["buttons"])
        got = site.ask("POST", "/press", {"action": "v_lights_on"})
        check("the game does not answer: its reason", (got[0], json.loads(got[2])["status"]) == (200, "NOT_CONNECTED"), got)
    finally:
        site.close()


def the_port():
    site = Site()
    config = FakeConfig(**{"web.port": site.server.port, "gamelog.enabled": True, "overlay.enabled": False, "realtime.enabled": False, "telemetry.auto_connect": False})
    bus = MessageBus()
    bus.start()

    class Part:
        def __init__(self, *_args):
            pass

        def start(self):
            pass

        def stop(self):
            pass
    try:
        second = WebServer(FOLDER, site.server.port, Door(SECRET, CODE), look=lambda: "{}", press=Presses())
        try:
            second.start()
            check("a second server on the same port", False, "it started")
            second.stop()
        except OSError:
            check("a second server on the same port", True)

        class Nothing:
            is_running = playing = False
        services = AppServices(bus, config, Nothing(), Nothing(), factories={
            "gamelog": Part, "web": lambda b, c: WebPanel(b, c, lambda name: ("OK", ""), folder=FOLDER)})
        services.start_configured()
        check("POWER says that the port is taken", services.last_error("web") == f"port {site.server.port} is in use", services.last_error("web"))
        check("... and the rest runs", services.running("gamelog") and not services.running("web"))
        check("... with no address to show", services.web is None)
        services.close()
        site.close()
        services = AppServices(bus, config, Nothing(), Nothing(), factories={
            "gamelog": Part, "web": lambda b, c: WebPanel(b, c, lambda name: ("OK", ""), folder=FOLDER)})
        services.set_enabled("web", True)
        check("with the port free it runs, and AppServices gives it", services.running("web") and services.web.address.endswith(f":{config.get('web.port')}"))
        services.set_enabled("web", False)
        check("switched off: gone", services.web is None and not services.running("web"))
        services.close()
    finally:
        site.close()
        bus.stop()


def all_at_once():
    """Several devices open the page together, as when the app starts again: some 25 drawings each, six at a time. Those that
    the server has not taken yet wait in Windows' queue, and the ones that do not fit are refused: a page without its icons."""
    server, asked = _Server(("127.0.0.1", 0), _Handler), []  # nobody takes them, as in a PC that is busy with the game
    try:
        for _ in range(60):
            one = socket.socket()
            one.setblocking(False)
            one.connect_ex(server.server_address)
            asked.append(one)
        until(lambda: len(select.select([], asked, [], 0)[1]) == len(asked))
        taken = len(select.select([], asked, [], 0)[1])
        check("ten devices that ask at once all wait their turn", taken == len(asked), f"{taken} of {len(asked)}")
    finally:
        for one in asked:
            one.close()
        server.server_close()


def the_real_door():
    text = (ROOT / "src" / "web" / "enter.html").read_text(encoding="utf-8")
    check("enter.html: its words", all(words in text for words in ("The code is in SETTINGS, on your PC", "Wrong code", "Too many tries")))
    check("enter.html: digits on the phone's keyboard", 'inputmode="numeric"' in text)
    check("enter.html: nothing from elsewhere", "http://" not in text and "https://" not in text)


def the_log():
    kept = [secret for secret in {SECRET, *cookies} if len(secret) > 4]
    check("the log holds no cookie nor secret", kept and not [line for line in records.lines if any(secret in line for secret in kept)])
    codes = {CODE, *(value for value in cookies if len(value) == 4)}
    import re
    words = {word for line in records.lines for word in re.findall(r"(?<![\w:])/?(\d{4})(?!\w)", line)}
    check("the log holds no code", not words & codes, words & codes)


try:
    for title, body in (("without the code", without_the_code), ("with the code", with_the_code), ("wrong codes", wrong_codes),
                        ("only from our page", only_from_our_page), ("the presses", the_presses), ("the files", the_files), ("the drawings", the_drawings), ("the stream", the_stream),
                        ("from this very PC", from_this_very_pc), ("the screen of this PC", the_screen_of_this_pc), ("a slow page", a_slow_page), ("the panel", the_panel), ("from the board", from_the_board), ("its pace", its_pace), ("drawings through the panel", drawings_through_the_panel), ("the log through the app", the_log_through_the_app), ("no answer", no_answer), ("the port", the_port), ("all at once", all_at_once),
                        ("the real door", the_real_door), ("the log", the_log)):
        section(title, body)
finally:
    shutil.rmtree(FOLDER, ignore_errors=True)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures).encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
