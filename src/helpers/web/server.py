"""The web panel's server (helpers.web.server).

A ThreadingHTTPServer on 0.0.0.0, port 8765 by Windows' choice when it is 0:
the page at /, the door at /<code> and /enter, the state as Server-Sent Events
at /stream, the presses at /press, and the files the page draws at
/files/<name> — one of the table of files the server made at start, never a
path. Every request is looked at first for its Host; every answer carries
Cache-Control: no-store, X-Content-Type-Options: nosniff and X-Frame-Options:
DENY.

Security, all of it: no path from a request ever reaches the disk (the table
is made at start, and a request only matches a name in it); the log takes
nothing of a request (its path can carry the code); the code, the secret and
the cookie are compared with hmac.compare_digest (helpers.web.door) and never
logged. One queue of one place for each page: a new state takes the place of
one not yet sent, so a slow page gets the newest, not a queue of all.

Nothing here touches the game: `look` gives the JSON of now, `press` presses
one action and answers dict | None (None when the buttons are off: 403).
"""

import collections
import hmac
import json
import logging
import secrets
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .buttons import ACTIONS
from .door import here, own_host, own_origin

log = logging.getLogger(__name__)

TOUCHES_MOST = 2000    # that wait for the page: seconds of ten fingers
MAX_BODY = 1024        # a body over this is refused: the page's bodies are small
MAX_AGE = 31536000     # the cookie's Max-Age: a year, "each device is asked once"
COOKIE_NAME = "scdash"
BEAT_S = 1.0           # a beat every so many seconds, so a page that went is found

# The files the page draws, by their ending; the pages themselves (panel.html,
# enter.html) are served at / and are not in the table, and nothing else is.
TYPES = {
    ".js": "text/javascript",
    ".css": "text/css",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".webp": "image/webp",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class _Page:
    """One open stream: a slot of one place — a new state takes the place of
    one not yet sent — and the wakes that end it."""

    def __init__(self, screen=False):
        self.screen = screen                # the one that the app opened on a touch screen
        self.touches = collections.deque(maxlen=TOUCHES_MOST)  # all of them, in order
        self.lock = threading.Lock()
        self.text = None                    # the newest state not yet sent
        self.wake = threading.Event()       # a state arrived, or it is time for a beat
        self.end = threading.Event()        # drop() or stop(): this page ends


class _Server(ThreadingHTTPServer):
    """daemon_threads: a page that went does not keep the app from closing.
    allow_reuse_address stays False: a second server on the port in use must
    fail, and say so (POWER says why).
    request_queue_size: Windows refuses whoever does not fit in it, and Python's 5 are fewer than
    what one page asks for at once."""

    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 128
    web = None  # the WebServer that owns it

    def handle_error(self, request, client_address):
        """The default prints a traceback to stderr, which the windowed exe does
        not have: the log takes the type of the fault, nothing of the request."""
        exc = sys.exc_info()[1]
        if isinstance(exc, OSError):
            return  # a phone that went away in the middle: it happens all the time
        log.error("the web panel's server faulted on a request: %s",
                  type(exc).__name__ if exc is not None else "unknown")


class _Handler(BaseHTTPRequestHandler):
    """One request. The routing is the plan's table; the log takes nothing of
    it — a request's path can carry the code."""

    protocol_version = "HTTP/1.0"  # every answer ends at its body; the stream ends when it ends
    server_version = "scdash"
    timeout = 10.0           # a phone that sleeps does not leave its thread stuck in write()

    def version_string(self):
        return self.server_version  # the Python version is nobody's business here

    # -- what the server says --------------------------------------------------------

    def log_message(self, format, *args):
        pass  # nothing of a request reaches the log: its path can carry the code

    def send_response(self, code, message=None, keep="no-store"):
        super().send_response(code, message)
        self.send_header("Cache-Control", keep)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")

    # -- answering -------------------------------------------------------------------

    def _reply(self, status, body=b"", content_type="text/plain; charset=utf-8", extra=(), keep="no-store"):
        self.send_response(status, keep=keep)
        self.send_header("Content-Type", content_type)
        for key, value in extra:
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, status, answer, extra=()):
        self._reply(status, json.dumps(answer).encode("utf-8"), "application/json", extra)

    def _cookie(self):
        """The scdash cookie of the request, or "" when there is none."""
        header = self.headers.get("Cookie") or ""
        for piece in header.split(";"):
            piece = piece.strip()
            if piece.startswith(COOKIE_NAME + "="):
                return piece[len(COOKIE_NAME) + 1:]
        return ""

    def _in(self):
        cookie = self._cookie()
        return bool(cookie) and self.server.web._door.knows(cookie)

    def _body(self):
        """The request's body, or None when there is no body to read: a body
        over MAX_BODY is refused without reading it all."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if length < 0 or length > MAX_BODY:
            return None
        return self.rfile.read(length) if length else b""

    # -- the routes -------------------------------------------------------------------

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_HEAD(self):
        self._refuse_method()

    def do_PUT(self):
        self._refuse_method()

    def do_DELETE(self):
        self._refuse_method()

    def do_OPTIONS(self):
        self._refuse_method()

    def _refuse_method(self):
        if not self._own_host():
            self._reply(403)
            return
        self._reply(405)

    def _route(self, method):
        web = self.server.web
        try:
            if not self._own_host():  # every request first: another host is refused
                self._reply(403)
                return
            path = urllib.parse.unquote(self.path.partition("?")[0])
            if method == "GET":
                self._get(path, web)
            elif path == "/enter" and method == "POST":
                self._enter(web)
            elif path == "/press" and method == "POST":
                self._press(web)
            elif path == "/wing" and method == "POST":
                self._wing(web)
            elif path == "/say" and method == "POST":
                self._told(web._on_say)
            elif path == "/meet" and method == "POST":
                self._told(web._on_meet)
            elif path == "/mode" and method == "POST":
                self._told(web._on_mode)
            elif path == "/locate" and method == "POST":
                self._told(web._on_locate)
            elif path == "/spots" and method == "POST":
                self._told(web._on_spots)
            elif path == "/groups" and method == "POST":
                self._groups(web)
            elif path == "/places" and method == "POST":
                self._places(web)
            elif path == "/layout" and method == "POST":
                self._layout(web)
            elif path == "/mouse" and method == "POST":
                self._mouse(web)
            elif method == "POST":
                self._reply(404)
            else:
                self._reply(404)  # the rest is 404; /stream and /press say 401 without the cookie
        except Exception as exc:  # a handler that raises says nothing of itself, and the log
            log.error("the web panel's handler failed: %s", type(exc).__name__)  # takes no request
            try:
                self._reply(500)
            except Exception:
                pass

    def _own_host(self):
        return own_host(self.headers.get("Host"), self.server.web._names)

    def _get(self, path, web):
        if path == "/":
            known = self._in()
            free = not known and self._here()  # this PC types no code
            page = web._page if known or free else web._door_page
            if page is not None:
                self._reply(200, page, "text/html; charset=utf-8", (("Set-Cookie", _cookie_line(web._door.cookie())),) if free else ())
            else:
                self._reply(404)
            return
        if len(path) == 5 and path[0] == "/" and path[1:].isascii() and path[1:].isdigit():
            self._code(path[1:], web)
            return
        if path.startswith("/screen/"):
            self._screen(path[len("/screen/"):], web)
            return
        if path == "/stream":
            self._stream(web)
            return
        if path.startswith("/files/"):
            self._file(path[len("/files/"):], web)
            return
        if path.startswith("/art/"):
            self._drawing(path[len("/art/"):], web)
            return
        self._reply(404)

    def _here(self):
        return here(self.client_address[0], self.headers.get("Host"))

    def _screen(self, token, web):
        """GET /screen/<token>: the page that the app opens on a touch screen of this PC. The app
        knows whom it has invited, so there is no code to type; from another device it is nothing."""
        if not self.client_address[0].startswith("127.") or not web.invited(token):
            self._reply(404)
            return
        self._reply(303, b"", "text/html; charset=utf-8", (("Location", f"/?screen={token}"), ("Set-Cookie", _cookie_line(web._door.cookie()))))

    def _mouse(self, web):
        """POST /mouse, from the page of the touch screen: keep the pointer out of it, or let it in."""
        data = self._from_the_page()
        if data is None:
            return
        if not web.invited(data.get("screen")):
            self._reply(403)
            return
        web._on_mouse()
        self._json(200, {})

    def _wing(self, web):
        """POST /wing: pilots of the group to a wing, or a name for it. It does nothing in the game."""
        data = self._from_the_page()
        if data is not None:
            self._json(200, {"why": web._on_wing(data)})

    def _told(self, do):
        """POST /say, a line for the group, /meet, where to meet, /mode, PVE or PVP, /locate, that the game says where
        one is, and /spots, the saved ones: "" when it was done, or why not."""
        data = self._from_the_page()
        if data is not None:
            self._json(200, {"why": do(data)})

    def _groups(self, web):
        """POST /groups: the list, join, create, leave or delete. It waits for the group's server."""
        data = self._from_the_page()
        if data is not None:
            self._json(200, web._on_groups(data))

    def _places(self, web):
        """POST /places: the places of the game, or how far the ones of a planet are."""
        data = self._from_the_page()
        if data is not None:
            self._json(200, web._on_places(data))

    def _layout(self, web):
        """POST /layout: what a device has on MY PANEL, and what it wants kept."""
        data = self._from_the_page()
        if data is not None:
            self._json(200, web._on_layout(data))

    def _from_the_page(self):
        """The JSON of a POST of our own page, by a device that is in; None once it was refused."""
        if not self._in():
            self._reply(401)
            return None
        kind = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if not own_origin(self.headers.get("Origin"), self.headers.get("Host")) or kind != "application/json":
            self._reply(403)
            return None
        try:
            data = json.loads((self._body() or b"").decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            data = None
        if not isinstance(data, dict):
            self._reply(400)
            return None
        return data

    def _drawing(self, what, web):
        """GET /art/<kind>/<name>: one of the game's drawings, for a device that is in. The name is
        only ever looked up (AtlasKeeper.drawing). Its address has the game's version in it, so a
        browser may keep it; and as a page of its own nothing in it runs."""
        if not self._in():
            self._reply(401)
            return
        kind, _, name = what.partition("/")
        found = web._art(kind, name) if name and len(name) <= 64 else None
        if found is None:
            self._reply(404)
            return
        self._reply(200, *found, (("Content-Security-Policy", "default-src 'none'"),), keep="private, max-age=86400")

    def _code(self, code, web):
        """The address with the code: the right one gives the cookie and 303
        to /; the wrong one gives the door, which says so (its own script sees
        the four digits in its own address)."""
        cookie = web._door.enter(code)
        if cookie is None:
            page = web._door_page
            if page is not None:
                self._reply(200, page, "text/html; charset=utf-8")
            else:
                self._reply(404)
            return
        self._reply(303, b"", "text/html; charset=utf-8",
                    (("Location", "/"), ("Set-Cookie", _cookie_line(cookie))))

    def _enter(self, web):
        """POST /enter with the code typed: own origin only. 200 and the
        cookie; 403 {"wait": 0} for a wrong one; 429 {"wait": n} in the pause."""
        if not own_origin(self.headers.get("Origin"), self.headers.get("Host")):
            self._reply(403)
            return
        body = self._body()
        if body is None:
            self._reply(400)
            return
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._reply(400)
            return
        code = data.get("code") if isinstance(data, dict) else None
        if not isinstance(code, str):
            self._reply(400)
            return
        cookie = web._door.enter(code)
        if cookie is not None:
            self._reply(200, b"", "text/html; charset=utf-8", (("Set-Cookie", _cookie_line(cookie)),))
            return
        wait = web._door.waiting()
        if wait:
            self._json(429, {"wait": wait})
        else:
            self._json(403, {"wait": 0})

    def _stream(self, web):
        """GET /stream: the state now, then each change; a beat every second,
        so a page that closed its socket is gone from pages."""
        if not self._in():
            self._reply(401)
            return
        asked = urllib.parse.parse_qs(self.path.partition("?")[2]).get("screen", [""])[0]
        page = _Page(screen=web.invited(asked))
        with web._lock:
            web._pages.append(page)
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(b"data: " + web._look().encode("utf-8") + b"\n\n")
            self.wfile.flush()
            while not web._stopping and not page.end.is_set():
                page.wake.wait(web._beat_s)
                if web._stopping or page.end.is_set():
                    break
                with page.lock:
                    page.wake.clear()  # the wake is spent: else wait() returns at once for ever
                    text = page.text
                    page.text = None
                    touches = list(page.touches)
                    page.touches.clear()
                if touches:
                    self.wfile.write(b"".join(b"event: touch\ndata: " + json.dumps(one).encode("utf-8") + b"\n\n" for one in touches))
                if text is None and touches:
                    pass  # they are as good as a beat
                elif text is None:
                    self.wfile.write(b"event: beat\ndata: 1\n\n")  # a beat the page can hear
                else:
                    self.wfile.write(b"data: " + text.encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except (OSError, ValueError):  # the page went: BrokenPipe, ConnectionReset, ...
            pass
        finally:
            self.close_connection = True  # the stream is over: the connection ends with it
            with web._lock:
                if page in web._pages:
                    web._pages.remove(page)

    def _press(self, web):
        """POST /press: in, own origin, application/json, and one of the
        page's actions. The press waits for its own answer: the same action
        again while it waits gets BUSY, and another goes through."""
        data = self._from_the_page()
        if data is None:
            return
        action = data.get("action")
        if not isinstance(action, str) or action not in ACTIONS:
            self._reply(400)
            return
        with web._lock:
            if action in web._busy:
                self._json(200, {"status": "BUSY", "message": ""})
                return
            web._busy.add(action)
        try:
            answer = web._press(action)
        finally:
            with web._lock:
                web._busy.discard(action)
        if answer is None:  # the buttons are off in SETTINGS, or a capture plays
            self._reply(403)
            return
        self._json(200, answer)

    def _file(self, name, web):
        """GET /files/<name>: one of the table the server made at start. The
        name is matched in the table and never reaches the disk as a path."""
        entry = web._files.get(name)
        if entry is None:
            self._reply(404)
            return
        content, content_type = entry
        self._reply(200, content, content_type)


def _cookie_line(value):
    return f"{COOKIE_NAME}={value}; HttpOnly; SameSite=Lax; Path=/; Max-Age={MAX_AGE}"


class WebServer:
    """The server of one web panel: `folder` is where the page and its files
    are, `port` the one asked for (0: Windows chooses, and `port` says the
    real one), `door` who comes in, `look()` the JSON of now, `press(name)`
    the game's answer (None when the buttons are off), `names` the PC's own
    names and `beat_s` the stream's comment. start() raises OSError when the
    port is in use; stop() ends every page and leaves no thread of it."""

    def __init__(self, folder: Path, port: int, door, look, press, names=(), beat_s=BEAT_S,
                 art=lambda kind, name: None, on_mouse=lambda: None, on_wing=lambda data: "", on_say=lambda data: "", on_meet=lambda data: "", on_mode=lambda data: "", on_locate=lambda data: "", on_spots=lambda data: "", on_groups=lambda data: {"why": ""}, on_places=lambda data: {}, on_layout=lambda data: {"layouts": {}}):
        self._folder = Path(folder)
        self._port = port
        self._door = door
        self._look = look
        self._press = press
        self._art = art
        self._on_mouse = on_mouse
        self._on_wing = on_wing
        self._on_say = on_say
        self._on_meet = on_meet
        self._on_mode = on_mode
        self._on_locate = on_locate
        self._on_spots = on_spots
        self._on_places = on_places
        self._on_groups = on_groups
        self._on_layout = on_layout
        self._invited = ""  # the token of the page on a touch screen of this PC
        self._names = tuple(names)
        self._beat_s = beat_s
        self._server = None
        self._thread = None
        self._stopping = False
        self._lock = threading.Lock()
        self._pages = []
        self._busy = set()
        self._files = {}      # relative name -> (content, content type), made at start
        self._page = None     # panel.html, read at start
        self._door_page = None  # enter.html, read at start

    # -- the real port ---------------------------------------------------------------

    @property
    def port(self) -> int:
        """The port it really listens on: the one asked for before start()."""
        return self._server.server_address[1] if self._server is not None else self._port

    @property
    def pages(self) -> int:
        """How many streams are open."""
        with self._lock:
            return len(self._pages)

    # -- starting and stopping ---------------------------------------------------------

    def start(self):
        """Makes the table of files, binds the port — and raises OSError when
        another program has it — then serves in one thread."""
        self._build_files()
        self._stopping = False
        try:
            server = _Server(("0.0.0.0", self._port), _Handler)
        except OSError:
            raise OSError(f"port {self._port} is in use") from None
        server.web = self
        self._server = server
        self._thread = threading.Thread(target=server.serve_forever, name="web-server", daemon=True)
        self._thread.start()

    def stop(self):
        """Ends every stream, stops serving and leaves no thread of the server.
        A second stop does nothing."""
        self._stopping = True
        self.drop()
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=2.0)

    # -- what the panel says -----------------------------------------------------------

    def tell(self, text: str):
        """The JSON for every page: a new state takes the place of one not yet
        sent, so a slow page gets the newest, not a queue of all."""
        with self._lock:
            pages = list(self._pages)
        for page in pages:
            with page.lock:
                page.text = text
            page.wake.set()

    # -- the page on a touch screen of this PC (touch_screen.py) ---------------------------

    def invite_screen(self) -> str:
        """The token of the address for it, /screen/<token>: the last one alone is good."""
        self._invited = secrets.token_urlsafe(24)
        return self._invited

    def forget_screen(self):
        self._invited = ""

    def invited(self, token) -> bool:
        return bool(self._invited) and isinstance(token, str) and token.isascii() and hmac.compare_digest(token, self._invited)

    def touch(self, event: dict):
        """What a finger did, for the page of the touch screen alone."""
        with self._lock:
            pages = [page for page in self._pages if page.screen]
        for page in pages:
            with page.lock:
                page.touches.append(event)
            page.wake.set()

    def drop(self):
        """Ends every stream; the server goes on serving."""
        with self._lock:
            pages = list(self._pages)
        for page in pages:
            page.end.set()
            page.wake.set()

    # -- the table of files, made at start ------------------------------------------------

    def _build_files(self):
        """The files the page draws, read now: a request only matches a name
        in this table, and no path from a request ever reaches the disk."""
        table = {}
        if self._folder.is_dir():
            for path in sorted(self._folder.rglob("*")):
                if path.is_file() and path.suffix.lower() in TYPES:
                    try:
                        content = path.read_bytes()
                    except OSError:
                        continue
                    table[path.relative_to(self._folder).as_posix()] = (content, TYPES[path.suffix.lower()])
        self._files = table
        self._page = self._read("panel.html")
        self._door_page = self._read("enter.html")

    def _read(self, name):
        try:
            return (self._folder / name).read_bytes()
        except OSError:
            return None
