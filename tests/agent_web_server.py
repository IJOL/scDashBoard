r"""Edge cases of the web panel's door, server and part, the ones
tests/test_web_server.py leaves out (item 339, plan 2026-12-28-web-panel-1).

Run from the project root:  .venv\Scripts\python.exe -B tests\agent_web_server.py

A real server on a port Windows chooses, a folder of invented pages, and a
`press` that only notes its calls: no game, no window, no config.json. The
checks are mine: the door's renew and its pause that never goes negative, the
host check before the method, the security headers in every answer, the cookie
of /enter, query strings, the log holding no code nor cookie, a folder with no
pages, two servers on two ports, the panel's bad saved code and secret, its
state going old, and the BUSY answer whole.
"""

import http.client
import ipaddress
import json
import logging
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))

from helpers.core.channels import FRAME_CHANNEL  # noqa: E402
from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.web.door import Door, own_host  # noqa: E402
from helpers.web.panel import WebPanel, address_of_this_pc  # noqa: E402
from helpers.web.server import WebServer  # noqa: E402

failures = []
SECRET, CODE = "ab" * 32, "4821"
JSON = "application/json"
SAFE = ("Cache-Control", "X-Content-Type-Options", "X-Frame-Options")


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


def until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


records = Records()
logging.getLogger().addHandler(records)
logging.getLogger().setLevel(logging.DEBUG)

FOLDER = Path(tempfile.mkdtemp(prefix="scdash-agent-web-"))
for name, text in (("panel.html", "<p>THE PANEL</p>"), ("enter.html", "<p>THE DOOR</p>"),
                   ("panel.js", "// script"), ("panel.css", "/* style */")):
    (FOLDER / name).write_text(text, encoding="utf-8")
EMPTY = Path(tempfile.mkdtemp(prefix="scdash-agent-empty-"))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Site:
    """A server that runs, and somebody who asks it things."""

    def __init__(self, folder=FOLDER, **more):
        self.presses, self.now = [], '{"n": 0}'
        self.server = WebServer(folder, 0, Door(SECRET, CODE), look=lambda: self.now,
                                press=self._press, names=("DEMO-PC",), **more)
        self.server.start()
        self.host = f"127.0.0.1:{self.server.port}"
        self.origin = f"http://{self.host}"
        self.cookie = None

    def _press(self, name):
        self.presses.append(name)
        return {"status": "OK", "message": ""}

    def ask(self, method, path, body=None, cookie=True, host=True, **headers):
        """(status, headers, text). `cookie`: mine, none or another text. A header
        None is left out; host False sends no Host at all."""
        asked = {}
        if host:
            asked["Host"] = self.host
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
        status, headers = self.ask("GET", f"/{CODE}", cookie=None)[:2]
        self.cookie = headers.get("Set-Cookie", "").split(";")[0]
        return status

    def close(self):
        self.server.stop()


def the_door():
    door = Door(SECRET, "4821", clock=Clock())
    old = door.enter("4821")
    door.renew("1234")
    check("renew: the old cookie is out", door.knows(old) is False)
    check("renew: the new code enters, and the old one does not",
          door.enter("1234") is not None and door.enter("4821") is None)
    check("renew: the cookie is the one a fresh door with the new code gives",
          Door(SECRET, "1234", clock=Clock()).knows(door.enter("1234")))
    check("renew: no pause came with it", door.waiting() == 0)
    clock = Clock()
    paused = Door(SECRET, "4821", clock=clock)
    for _ in range(5):
        paused.enter("0000")
    check("the pause is on", paused.waiting() == 30)
    clock.now += 100.0
    check("the pause never counts below zero", paused.waiting() == 0)
    check("a door with no code renews into one that opens",
          (lambda shut: (shut.renew("7777"), shut.enter("7777") is not None)[1])(Door(SECRET, "", clock=Clock())))


def the_names():
    check("own host: no names at all takes localhost and nothing else",
          own_host("localhost:8765", ()) is True and own_host("NACHOPC:8765", ()) is False)
    check("own host: empty and missing names are no names",
          own_host("NACHOPC:8765", ("", None)) is False and own_host("NACHOPC:8765", ()) is False)
    check("own host: the name whatever its case", own_host("nachopc:8765", ("NACHOPC",)) is True)


def the_host_first():
    site = Site()
    try:
        check("no Host at all: 403", site.ask("GET", "/", cookie=None, host=False)[0] == 403)
        check("another host on a press method: 403 before the method",
              site.ask("PUT", "/press", cookie=None, Host="evil.example")[0] == 403)
        check("HEAD of the page's press: 405, and our own host",
              site.ask("HEAD", "/press", cookie=None)[0] == 405)
        check("OPTIONS of the page: 405, and no CORS",
              site.ask("OPTIONS", "/", cookie=None)[0] == 405)
    finally:
        site.close()


def the_headers_everywhere():
    site = Site()
    try:
        site.enter()
        answers = [site.ask("GET", "/"), site.ask("GET", "/files/panel.js", cookie=None),
                   site.ask("GET", "/nope", cookie=None), site.ask("GET", "/stream", cookie=None),
                   site.ask("POST", "/enter", {"code": "0000"}, cookie=None),
                   site.ask("POST", "/press", {"action": "no_such_action"})]
        wanted = [(200, "THE PANEL"), (200, "// script"), (404, ""), (401, ""), (403, ""), (400, "")]
        for (status, headers, _text), (want_status, _want) in zip(answers, wanted):
            whole = all(headers.get(key) == value for key, value in
                        zip(SAFE, ("no-store", "nosniff", "DENY")))
            check(f"the headers of a {status} answer", status == want_status and whole, (status, headers))
        flags = site.ask("POST", "/enter", {"code": CODE}, cookie=None)[1].get("Set-Cookie", "")
        check("the cookie of /enter carries every flag",
              all(flag in flags for flag in ("scdash=", "HttpOnly", "SameSite=Lax", "Path=/", "Max-Age=31536000")),
              flags)
    finally:
        site.close()


def the_query_and_the_pause():
    site = Site()
    try:
        site.enter()
        check("the page with a query", "THE PANEL" in site.ask("GET", "/?x=1")[2])
        status, headers, _text = site.ask("GET", f"/{CODE}?x=1", cookie=None)
        check("the code with a query: in, and a cookie", status == 303 and headers.get("Set-Cookie", "").startswith("scdash="),
              (status, headers))
        site2 = Site()
        try:
            for _ in range(5):
                site2.ask("POST", "/enter", {"code": "0000"}, cookie=None)
            status, headers, _text = site2.ask("GET", f"/{CODE}", cookie=None)
            check("in the pause the right code in the address: no cookie, no 303",
                  status != 303 and "Set-Cookie" not in headers, (status, headers))
        finally:
            site2.close()
    finally:
        site.close()


def the_encoded_paths():
    site = Site()
    try:
        for path in ("/files/%2E%2E%2Fpanel.js", "/files/panel.js%00.txt", "/files/./panel.js", "/files/fonts/a.woff2"):
            check(f"no such file: {path}", site.ask("GET", path, cookie=None)[0] == 404, path)
    finally:
        site.close()


def the_empty_folder():
    site = Site(folder=EMPTY)
    try:
        check("a folder with no pages: / is 404, not in yet", site.ask("GET", "/", cookie=None)[0] == 404)
        check("... the door still opens with the code, and / is still 404",
              site.enter() == 303 and site.ask("GET", "/")[0] == 404)
        check("a folder with no pages: a file is 404", site.ask("GET", "/files/panel.js", cookie=None)[0] == 404)
        check("... and the stream refuses the cookie-less", site.ask("GET", "/stream", cookie=None)[0] == 401)
    finally:
        site.close()


def the_quiet_server():
    site = Site()
    try:
        site.server.tell("not sent anywhere")  # no page: nothing happens, nothing raises
        site.server.drop()
        check("tell and drop with no page: pages stays 0", site.server.pages == 0)
        other = Site()
        try:
            check("two servers, two ports", other.server.port != site.server.port and other.server.port > 0)
        finally:
            other.close()
    finally:
        site.close()


def the_log_holds_nothing():
    site = Site()
    try:
        records.lines.clear()
        site.ask("GET", f"/{CODE}", cookie=None)
        status, headers, _text = site.ask("POST", "/enter", {"code": CODE}, cookie=None)
        cookie = headers.get("Set-Cookie", "").partition("=")[2].split(";")[0]
        said = "\n".join(records.lines)
        standalone = re.findall(r"(?<!\d)\d{4}(?!\d)", said)
        check("the log holds no code nor cookie of the requests",
              status == 200 and len(cookie) == 64 and "4821" not in standalone and cookie not in said,
              (status, standalone, cookie[:8]))
    finally:
        site.close()


class FakeConfig:
    def __init__(self, **values):
        self.values = {"web.enabled": True, "web.actions": True, "web.port": 0, "web.code": "", "web.secret": "", **values}

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value, save=True):
        self.values[key] = value


class Presses:
    def __init__(self):
        self.calls, self.hold = [], None

    def __call__(self, name):
        self.calls.append(name)
        if self.hold is not None:
            self.hold.wait(5)
        return {"status": "OK", "message": ""}


def the_panel():
    check("the address of this PC is an IPv4 string",
          bool(re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", address_of_this_pc()))
          and isinstance(ipaddress.ip_address(address_of_this_pc()), ipaddress.IPv4Address))
    config = FakeConfig(**{"web.code": "12", "web.secret": "nothex!"})
    bus = MessageBus()
    bus.start()
    panel = WebPanel(bus, config, lambda name: ("OK", ""), folder=FOLDER)
    try:
        panel.start()
        code, secret = config.values["web.code"], config.values["web.secret"]
        check("a saved code that is no code is made again", len(code) == 4 and code.isdigit() and panel.code == code)
        check("a saved secret that is no secret is made again",
              len(secret) == 64 and len(bytes.fromhex(secret)) == 32)
    finally:
        panel.stop()
        bus.stop()

    clock = Clock()
    config = FakeConfig()
    bus = MessageBus()
    bus.start()
    panel = WebPanel(bus, config, lambda name: ("OK", ""), folder=FOLDER, clock=clock)
    try:
        panel.start()
        check("pages with no device: 0", panel.pages == 0)
        bus.publish(FRAME_CHANNEL, {"game": {"state": "GAME_STATE_IN_GAME"},
                                    "vehicle": {"state": {"name": "Cutlass", "class_name": "D", "health": 0.9}}})
        check("a frame: live", until(lambda: json.loads(panel.look())["link"] == "live"))
        clock.now += 3.1
        gone = json.loads(panel.look())
        check("the frame goes old: waiting, no ship, no buttons",
              (gone["link"], gone["ship"], gone["buttons"]) == ("waiting", None, False), gone)
    finally:
        panel.stop()
        bus.stop()


def the_busy_whole():
    site = Site()
    try:
        site.enter()
        site.server._press = Presses()
        hold = threading.Event()
        site.server._press.hold = hold
        first = threading.Thread(target=site.ask, args=("POST", "/press", {"action": "v_lights_on"}))
        first.start()
        check("the first press waits", until(lambda: site.server._press.calls == ["v_lights_on"]))
        again = site.ask("POST", "/press", {"action": "v_lights_on"})
        check("the same one while it waits: the BUSY answer whole",
              (again[0], json.loads(again[2])) == (200, {"status": "BUSY", "message": ""}), (again[0], again[2]))
        hold.set()
        first.join(5)
        check("after its answer it can be pressed again",
              json.loads(site.ask("POST", "/press", {"action": "v_lights_on"})[2])["status"] == "OK")
    finally:
        site.close()


try:
    for title, body in (("the door", the_door), ("the names", the_names), ("the host first", the_host_first),
                        ("the headers everywhere", the_headers_everywhere), ("the query and the pause", the_query_and_the_pause),
                        ("the encoded paths", the_encoded_paths), ("the empty folder", the_empty_folder),
                        ("the quiet server", the_quiet_server), ("the log holds nothing", the_log_holds_nothing),
                        ("the panel", the_panel), ("the busy whole", the_busy_whole)):
        section(title, body)
finally:
    shutil.rmtree(FOLDER, ignore_errors=True)
    shutil.rmtree(EMPTY, ignore_errors=True)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures).encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")