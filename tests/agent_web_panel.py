r"""Item 340's checks: the web panel's server, reviewed (tests/agent_web_panel.py).

Run from the worktree root:  .venv\Scripts\python.exe -B tests\agent_web_panel.py

One check per point of item 340 (the web panel's server, reviewed at a9a365e);
each fails before its fix and passes after. A real server on a port Windows
chooses, invented pages, a `press` that only notes its calls: no game, no
window, no config.json, and the real src/config.json is never read.
"""

import contextlib
import http.client
import io
import json
import logging
import re
import socket
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "wxhud" / "src"))
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from helpers.web import panel as panel_mod  # noqa: E402
from helpers.web import server as server_mod  # noqa: E402
from helpers.web.door import Door, own_host  # noqa: E402
from helpers.web.panel import WebPanel  # noqa: E402
from helpers.web.server import BEAT_S, WebServer  # noqa: E402
from helpers.web.state import PageState  # noqa: E402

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


class Sink(logging.Handler):
    """Takes the log, so that a fault logged by the server never reaches the
    stderr the handle_error check watches."""

    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


sink = Sink()
logging.getLogger().addHandler(sink)
logging.getLogger().setLevel(logging.DEBUG)

FOLDER = Path(tempfile.mkdtemp(prefix="scdash-agent-web-"))
(FOLDER / "panel.html").write_text("<p>THE PANEL</p>", encoding="utf-8")
(FOLDER / "enter.html").write_text("<p>THE DOOR</p>", encoding="utf-8")


def until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def quiet(fn, *args):
    """The answer of fn, or "raised ..." when it raises: an odd text must be a
    plain no, never a raise."""
    try:
        return fn(*args)
    except Exception as exc:
        return f"raised {type(exc).__name__}"


class Presses:
    def __init__(self):
        self.calls = []

    def __call__(self, name):
        self.calls.append(name)
        return {"status": "OK", "message": ""}


class Site:
    """A server that runs, and somebody who asks it things."""

    def __init__(self, **more):
        self.presses = Presses()
        self.now = '{"n": 0}'
        self.server = WebServer(FOLDER, 0, Door(SECRET, CODE), look=lambda: self.now,
                                press=self.presses, names=("DEMO-PC",), **more)
        self.server.start()
        self.host = f"127.0.0.1:{self.server.port}"
        self.origin = f"http://{self.host}"
        self.cookie = None

    def ask(self, method, path, body=None, cookie=True, **headers):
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
        return status, headers

    def close(self):
        self.server.stop()


class RawStream:
    """GET /stream on a raw socket: the headers, then SSE frames and lines with
    a deadline, so a check can count what one second brings."""

    def __init__(self, site):
        self.sock = socket.create_connection(("127.0.0.1", site.server.port), timeout=5)
        self.sock.sendall(f"GET /stream HTTP/1.0\r\nHost: {site.host}\r\nCookie: {site.cookie}\r\n\r\n".encode("ascii"))
        self.buf = b""
        while b"\r\n\r\n" not in self.buf:  # the headers, then the body
            chunk = self.sock.recv(4096)
            if not chunk:
                raise OSError("the stream closed before its headers")
            self.buf += chunk
        self.buf = self.buf.split(b"\r\n\r\n", 1)[1]

    def _recv(self, timeout):
        self.sock.settimeout(timeout)
        try:
            self.buf += self.sock.recv(65536)
        except OSError:
            pass

    def next_frame(self, deadline):
        """The next frame that has an event or data, as (event, data); None at
        the deadline. A comment frame is left out: it is not a frame the page hears."""
        while time.monotonic() < deadline:
            while b"\n\n" in self.buf:
                frame, self.buf = self.buf.split(b"\n\n", 1)
                event, data = "", []
                for line in frame.split(b"\n"):
                    if line.startswith(b"event:"):
                        event = line[6:].strip().decode("utf-8", "replace")
                    elif line.startswith(b"data:"):
                        data.append(line[5:].strip().decode("utf-8", "replace"))
                if event or data:
                    return event, "\n".join(data)
            self._recv(0.05)
        return None

    def count_seconds(self, seconds):
        """(states, beats) arriving in `seconds`: a `data:` line that is not the
        beat's `data: 1` is a state; every other non-empty line is a beat."""
        end = time.monotonic() + seconds
        states = beats = 0
        while time.monotonic() < end:
            self._recv(0.05)
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                if line.startswith(b"data: ") and line != b"data: 1":
                    states += 1
                else:
                    beats += 1
        return states, beats

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def shown(frame, buttons=True):
    state = PageState(clock=Clock())
    state.heard(frame)
    return state.shown(buttons)


def foot_frame(change=None):
    frame = {"game": {"state": "GAME_STATE_IN_GAME"},
             "actor": {"vitals": {"health": {"current": 100.0, "max": 100.0},
                                  "oxygen": {"current": 0.98, "max": 1.0},
                                  "hunger": {"current": 64.0, "max": 100.0},
                                  "thirst": {"current": 51.0, "max": 100.0},
                                  "heart_rate": 72.0},
                       "environment": {"external_temperature": -38.0},
                       "state": {"locomotion": "ACTOR_LOCOMOTION_STATE_ON_FOOT"}}}
    if change:
        change(frame)
    return frame


# 1. (important) the stream never rests: page.wake is set by tell() and never
#    cleared, so after the first change wait() returns at once for ever.
def the_stream_rests():
    site = Site(beat_s=10.0)  # a beat far away: what comes in a second is the tell's own
    stream = None
    try:
        site.enter()
        stream = RawStream(site)
        stream.next_frame(time.monotonic() + 3.0)  # the state of now
        site.now = '{"n": 1}'
        site.server.tell(site.now)
        states, beats = stream.count_seconds(1.0)
        check("1 the stream rests after one tell: one state and at most a couple of beats in a second",
              states == 1 and beats <= 2, f"{states} states and {beats} beats in a second")
    finally:
        if stream is not None:
            stream.close()
        site.close()


# 2. the beat is event: beat with data: 1, every second (beat_s=1.0)
def the_beat():
    check("2 the beat is every second", BEAT_S == 1.0, BEAT_S)
    site = Site()  # the default beat
    stream = None
    try:
        site.enter()
        stream = RawStream(site)
        stream.next_frame(time.monotonic() + 3.0)  # the state of now
        frame = stream.next_frame(time.monotonic() + 3.0)  # the next one is the beat
        check("2 the beat is an event the page can hear: event: beat, data: 1", frame == ("beat", "1"), frame)
    finally:
        if stream is not None:
            stream.close()
        site.close()


# 3. a phone that sleeps: a socket timeout, and no traceback to stderr
def the_sleeping_phone():
    check("3 the handler's socket has a timeout of 10 s",
          getattr(server_mod._Handler, "timeout", None) == 10.0, getattr(server_mod._Handler, "timeout", None))
    site = Site()
    try:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            try:
                raise ValueError("a fault that carries nothing of the request")
            except ValueError:
                site.server._server.handle_error(("127.0.0.1", 1), ("127.0.0.1", 1))
        check("3 handle_error prints no traceback to stderr (the windowed exe has none)",
              err.getvalue() == "", err.getvalue())
    finally:
        site.close()


# 4. the address is only read at start: SETTINGS would say 127.0.0.1 for ever
def the_address():
    from helpers.core.message_bus import MessageBus

    class FakeConfig:
        def __init__(self):
            self.values = {"web.enabled": True, "web.actions": True, "web.port": 0, "web.screen": "none", "web.code": "", "web.secret": ""}

        def get(self, key, default=None):
            return self.values.get(key, default)

        def set(self, key, value, save=True):
            self.values[key] = value

    bus = MessageBus()
    bus.start()
    panel = WebPanel(bus, FakeConfig(), lambda name: ("OK", ""), folder=FOLDER)
    panel.start()
    try:
        real = panel_mod.address_of_this_pc
        panel_mod.address_of_this_pc = lambda: "10.2.3.4"  # the Wi-Fi comes up after the start
        try:
            got = panel.address
        finally:
            panel_mod.address_of_this_pc = real
        check("4 the address is asked each time, not read once at start",
              got == f"http://10.2.3.4:{panel.server.port}", got)
    finally:
        panel.stop()
        bus.stop()


# 5. the cookie: SameSite=Lax, not Strict
def the_cookie():
    site = Site()
    try:
        _status, headers = site.enter()
        flags = headers.get("Set-Cookie", "")
        check("5 the cookie is SameSite=Lax, so a link from a chat comes back after the 303",
              "SameSite=Lax" in flags and "SameSite=Strict" not in flags, flags)
    finally:
        site.close()


# 6. odd texts break it inside: a plain no, never a raise
def the_odd_texts():
    door = Door(SECRET, "4821")
    check("6 a code with a lone surrogate is a plain no, not a raise",
          quiet(door.enter, "\ud800") is None, quiet(door.enter, "\ud800"))
    for number, odd in enumerate(("\ud800", "\u0664\u0668\u0662\u0661", "4821\ud800", 4821, None)):
        check(f"6 an odd code is a plain no: {number}", quiet(door.enter, odd) is None, quiet(door.enter, odd))
    names = ("NACHOPC",)
    for host in ("1.2.3.4:\u00b2", "192.168.1.1:\u00b2", "nachopc:\u00b2", "[::1]:\u00b2", "1.2.3.4:\u0660", "ni\u00f1oPC"):
        check(f"6 a Host with an odd text is a plain no: {host!r}",
              quiet(own_host, host, names) is False, quiet(own_host, host, names))
    site = Site()
    try:
        got = site.ask("POST", "/enter", {"code": "\ud800"}, cookie=None)
        check("6 the odd code through the server: a plain no (403), not a fault (500)",
              got[0] == 403 and json.loads(got[2]) == {"wait": 0}, got)
    finally:
        site.close()


# 7. enter.html: empty the boxes after a wrong code; say when the PC is unreachable
def the_door_page():
    text = (ROOT / "src" / "web" / "enter.html").read_text(encoding="utf-8")
    script = text[text.index("<script>"):]
    check("7 the PC that cannot be reached says so, not Wrong code",
          "Cannot reach the PC" in script, "no 'Cannot reach the PC' in the script")
    check("7 a wrong code empties the four boxes and goes to the first",
          re.search(r"box\.value\s*=\s*\"\"", script) is not None and re.search(r"boxes\[0\]\.focus\(\)", script) is not None,
          "the boxes are not emptied")


# 8. state.py, on foot: health, gauges without current, heart, temperature
def the_foot():
    def hurt(frame):
        frame["actor"]["vitals"]["health"] = {"current": 95.0, "max": 95.0}
    got = shown(foot_frame(hurt))["foot"]
    check("8 health: 95 of 95 says 95, and the ceiling tells the max",
          (got["health"], got["ceiling"]) == (95, 95), got)

    def over(frame):
        frame["actor"]["vitals"]["health"] = {"current": 150.0, "max": 150.0}
    got = shown(foot_frame(over))["foot"]
    check("8 health: a figure over 100 says 100: the page writes a %", got["health"] == 100, got["health"])

    def down(frame):
        frame["actor"]["vitals"]["health"] = {"max": 100.0}  # no current: a pilot who is down
        del frame["actor"]["vitals"]["oxygen"]
        frame["actor"]["vitals"]["oxygen"] = {"max": 1.0}
    got = shown(foot_frame(down))["foot"]
    check("8 a gauge that is there without current is 0, not unknown",
          (got["health"], got["oxygen"]) == (0, 0), got)

    def no_heart(frame):
        del frame["actor"]["vitals"]["heart_rate"]
        del frame["actor"]["environment"]["external_temperature"]
    got = shown(foot_frame(no_heart))["foot"]
    check("8 heart_rate and external_temperature left out in their message are 0",
          (got["heart"], got["outside"]) == (0, 0), got)

    def warm(frame):
        frame["actor"]["environment"]["external_temperature"] = -38.6
    got = shown(foot_frame(warm))["foot"]
    check("8 the temperature is rounded, not cut", got["outside"] == -39, got["outside"])


# 9. state.py, seated in somebody else's ship: where "foot", and seated
def the_seated():
    seated_frame = {"game": {"state": "GAME_STATE_IN_GAME"},
                    "actor": {"state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED"}}}
    got = shown(seated_frame)
    check("9 seated in somebody else's ship: where foot, with seated true",
          (got["where"], got["foot"] is not None and got["foot"].get("seated")) == ("foot", True), got)
    got = shown(foot_frame())
    check("9 on foot: seated is false", got["foot"].get("seated") is False, got["foot"])
    own_ship = {"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": {"name": "Cutlass"}},
                "actor": {"state": {"locomotion": "ACTOR_LOCOMOTION_STATE_SEATED"}}}
    got = shown(own_ship)
    check("9 in one's own ship: the ship, and no foot", (got["where"], got["foot"]) == ("ship", None), got)


# 10. state.py, doors: a state left out or UNSPECIFIED is not known (None)
def the_doors():
    def ship_with(open_state, lock_state):
        doors = {}
        if open_state is not None:
            doors["open_state"] = open_state
        if lock_state is not None:
            doors["lock_state"] = lock_state
        return {"game": {"state": "GAME_STATE_IN_GAME"}, "vehicle": {"state": {"doors": doors}}}

    def on(open_state, lock_state):
        return shown(ship_with(open_state, lock_state))["ship"]["on"]

    check("10 doors and locks left out are not known", (on(None, None)["doors"], on(None, None)["locks"]) == (None, None), on(None, None))
    check("10 doors and locks UNSPECIFIED are not known",
          (on("DOOR_OPEN_STATE_UNSPECIFIED", "DOOR_LOCK_STATE_UNSPECIFIED")["doors"],
           on("DOOR_OPEN_STATE_UNSPECIFIED", "DOOR_LOCK_STATE_UNSPECIFIED")["locks"]) == (None, None),
          on("DOOR_OPEN_STATE_UNSPECIFIED", "DOOR_LOCK_STATE_UNSPECIFIED"))
    check("10 closed and locked are known",
          (on("DOOR_OPEN_STATE_CLOSED", "DOOR_LOCK_STATE_LOCKED")["doors"],
           on("DOOR_OPEN_STATE_CLOSED", "DOOR_LOCK_STATE_LOCKED")["locks"]) == (False, True),
          on("DOOR_OPEN_STATE_CLOSED", "DOOR_LOCK_STATE_LOCKED"))
    check("10 opened and unlocked are known",
          (on("DOOR_OPEN_STATE_OPENED", "DOOR_LOCK_STATE_UNLOCKED")["doors"],
           on("DOOR_OPEN_STATE_OPENED", "DOOR_LOCK_STATE_UNLOCKED")["locks"]) == (True, False),
          on("DOOR_OPEN_STATE_OPENED", "DOOR_LOCK_STATE_UNLOCKED"))


try:
    for title, body in (("1 the stream rests", the_stream_rests), ("2 the beat", the_beat),
                        ("3 the sleeping phone", the_sleeping_phone), ("4 the address", the_address),
                        ("5 the cookie", the_cookie), ("6 the odd texts", the_odd_texts),
                        ("7 the door page", the_door_page), ("8 the foot", the_foot),
                        ("9 the seated", the_seated), ("10 the doors", the_doors)):
        section(title, body)
finally:
    import shutil
    shutil.rmtree(FOLDER, ignore_errors=True)

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures).encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")