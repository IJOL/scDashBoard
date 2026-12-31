"""The part of the app that joins the web panel to the bus (helpers.web.panel).

WebPanel is the app's part "web": it listens to the frames the telemetry
service already publishes (no second connection to the game), turns them into
what the page shows (helpers.web.state), keeps the door (helpers.web.door),
and serves (helpers.web.server). One thread asks PageState.shown every 0.1 s
and tells the pages when the JSON is another: at most ten messages a second,
only when what is shown changed.

The code and the secret are made once, saved in the config, and kept by the
next start; NEW CODE (renew_code) changes the code, saves it, and puts every
device out. Nothing of the code, the secret or a cookie is ever logged, and
the address is this PC's own (address_of_this_pc), with the code only in the
invitation SETTINGS shows as a QR code.
"""

import json
import logging
import socket
import threading
import time
from pathlib import Path

from ..core.channels import CHAT_CHANNEL, FRAME_CHANNEL, PARTICIPANTS_CHANNEL, POINT_CHANNEL, STATUS_CHANNEL
from ..core.paths import resource_dir
from ..atlas.drawings import ship_of
from ..core.telemetry_client import ActionCallError
from ..overlay.panel import PVE, PVP
from ..overlay.state import MENU_SHARD
from ..services.capture import REPLAY_KEY
from .door import Door, new_code, new_secret
from .demo import Demo
from .directory import Directory
from .group import Group
from .instruments import more
from .layouts import layouts
from . import locations
from .planet import PlanetMap
from .server import WebServer
from .state import PageState
from .talk import Talk
from .touch_screen import TouchScreen

log = logging.getLogger(__name__)

POLL_S = 0.1  # how often the state is asked: at most ten messages a second
NOT_THERE = "nobody knows where that is"
ANSWER_S = 4.0  # what the game is given to say where one is
NOT_PLAYING, POINT_OFF, NO_ANSWER = "you are not in the game", "it is off in SETTINGS: Find me with /showlocation", "the game has not answered: is its chat on?"


def address_of_this_pc() -> str:
    """Guty's way: a UDP socket "connected" to 192.0.2.1 (TEST-NET-1, which
    sends nothing) — the OS says which address it would go out by. 127.0.0.1
    when there is no network."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        finally:
            probe.close()
    except OSError:
        return "127.0.0.1"


def _is_secret(value) -> bool:
    """Whether a saved secret is one of ours: 32 bytes in hex."""
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        return len(bytes.fromhex(value)) == 32
    except ValueError:
        return False


class WebPanel:
    """The web panel as a part of the app: `bus` to hear the frames, `config`
    for the switch and the code, `press(name)` to the game's door — the answer
    as (status, message), or ActionCallError when the game does not answer.
    `folder` is where the page is (the app's own when None), `clock` the time.

    start() makes the code and the secret when they are not saved yet, opens
    the server and listens; a port in use raises OSError, as the server does.
    stop() leaves no thread and no subscription. look() is the JSON of now;
    pages, address, invitation and code are what SETTINGS asks for.
    """

    def __init__(self, bus, config, press, folder=None, clock=time.monotonic, keeper=None,
                 log=lambda: None, group=dict, wings=None, rooms=lambda data: {"why": ""},
                 places=lambda: None, meeting=None, turns=None, say=None, locate=None, spots=None, shared=None):
        self._bus = bus
        self._config = config
        self._press_game = press
        self._clock = clock
        self._folder = Path(folder) if folder is not None else resource_dir() / "web"
        self._keeper = keeper  # who has the game's drawings (AtlasKeeper), or None
        self._state = PageState(clock=clock, atlas=lambda: getattr(keeper, "atlas", None), log=log)
        self.screen = TouchScreen(config, lambda: self._server)  # the panel on a touch screen of this PC
        self._door = None
        self._server = None
        self._code = ""
        self._subs = []
        self._thread = None
        self._stop = threading.Event()
        self._last = ""    # the last JSON told, so an unchanged state is not sent
        self._replay = False  # the last frame carries a capture's mark
        self._planet = PlanetMap(places, meeting, turns, spots, clock)  # the map of a big screen
        self._group = Group(wings)
        self._wings = wings
        self._rooms = rooms  # the groups themselves (services.group_admin)
        self._meeting = meeting  # where one says to meet (services.meeting), or None
        self._talk = Talk(say)   # what is said in the group
        self._locate, self._pointed = locate, threading.Event()  # asks the game where one is (services.locate), and whether it has said it
        self._spots, self._shared = spots, shared  # the saved spots (services.saved_spots), and who shares them (services.locations), or None
        self._directory = Directory(places, spots)  # the places that one looks for in LOCATIONS
        self._demo = None  # the made-up group, while it is on
        self._group_said = group  # gives what the group last told (AppServices)
        self._shard = ""  # the server where the player is, to tell who is in another

    # -- what SETTINGS and POWER read --------------------------------------------------

    @property
    def server(self):
        """The WebServer, once started."""
        return self._server

    @property
    def code(self) -> str:
        """The code of four digits the devices type."""
        return self._code

    @property
    def address(self) -> str:
        """The address of the panel on this PC: http://192.168.1.20:8765. Asked
        each time: the Wi-Fi can come up after the app starts, and a start
        before it would say 127.0.0.1 for ever."""
        server = self._server
        return f"http://{address_of_this_pc()}:{server.port}" if server is not None else ""

    @property
    def here(self) -> str:
        """The address for a browser on this PC, which needs no code."""
        return f"http://localhost:{self._server.port}" if self._server is not None else ""

    @property
    def invitation(self) -> str:
        """The address with the code: http://192.168.1.20:8765/4821."""
        return f"{self.address}/{self._code}"

    @property
    def pages(self) -> int:
        """How many devices are in."""
        return self._server.pages if self._server is not None else 0

    def look(self) -> str:
        """The JSON of now: the state the page shows, with the buttons as the
        settings say."""
        state, demo = self._state.shown(self._buttons_ok()), self._demo
        self._talk.entered(self._group.name)
        state.update(more=more(self._state.parts(), state["where"]), map=self._planet.shown if state["where"] else None)  # or it would be where one was
        if demo is None:
            meet = self._meeting.meet if self._meeting is not None else None
            group = self._group.shown(bool(self._config.get("realtime.enabled")), self._shard, self._planet.far)
            return json.dumps({**state, "group": self._drawn(group), "talk": self._talk.shown, "meet": meet.spot.name if meet is not None else "", "mode": self._mode(),
                               "spots": locations.told(self._spots, self._planet.here if state["where"] else None, self._shared) if self._spots is not None else locations.NOTHING})
        if not state["where"]:  # nobody in the game: never over a real ship and its warnings
            state = demo.state()
            state["art"] = self._state.art(state["ship"])
        return json.dumps({**state, "group": self._drawn(demo.group()), "talk": demo.talk.shown, "meet": demo.meet, "mode": demo.mode, "spots": demo.spots.told()})

    def _mode(self) -> str:
        """PVE, with everybody's missions, or PVP, with how they are holding up: the overlay's own switch."""
        return PVP if str(self._config.get("overlay.mode")).lower() == PVP else PVE

    def _set_mode(self, data) -> str:
        """The page's switch: the overlay changes with it."""
        mode = data.get("mode")
        if mode not in (PVE, PVP):
            return "no such mode"
        if self._demo is not None:
            self._demo.mode = mode
        else:
            self._config.set("overlay.mode", mode)
        return ""

    def _drawn(self, group) -> dict:
        """The group, with the name of the game's drawing of each one's ship in the place of the ship's class."""
        atlas = getattr(self._keeper, "atlas", None)
        for one in group["pilots"]:
            name = one.pop("cls")
            one["art"] = ship_of(atlas, name) if atlas is not None and name else ""
        return group

    # -- starting and stopping ----------------------------------------------------------

    def start(self):
        """The code and the secret, made once and saved; the server on its
        port; the bus heard; the state asked every 0.1 s. A port in use raises
        OSError and leaves nothing started."""
        secret = self._config.get("web.secret") or ""
        if not _is_secret(secret):
            secret = new_secret()
            self._config.set("web.secret", secret)
        code = self._config.get("web.code") or ""
        if not (isinstance(code, str) and len(code) == 4 and code.isascii() and code.isdigit()):
            code = new_code()
            self._config.set("web.code", code)
        self._code = code
        self._door = Door(secret, code, clock=self._clock)
        port = self._config.get("web.port")
        port = port if isinstance(port, int) and not isinstance(port, bool) and 0 <= port <= 65535 else 8765
        self._server = WebServer(self._folder, port, self._door, self.look, self._press,
                                 names=(socket.gethostname(),), on_mouse=self.screen.toggle_mouse,
                                 on_wing=self._wing, on_say=self._say, on_meet=self._meet, on_mode=self._set_mode, on_locate=self._where_am_i, on_spots=self._spot, on_groups=self._rooms, on_places=self._directory.asked, on_layout=lambda data: layouts(self._config, data),
                                 **({"art": self._keeper.drawing} if self._keeper is not None else {}))
        self._server.start()  # raises OSError when another program has the port
        self._subs = [
            self._bus.subscribe(FRAME_CHANNEL, self._on_frame),
            self._bus.subscribe(STATUS_CHANNEL, self._on_status),
            self._bus.subscribe(PARTICIPANTS_CHANNEL, lambda message: self._planet.pilots(message.content)),
            self._bus.subscribe(POINT_CHANNEL, self._on_point),
            self._bus.subscribe(CHAT_CHANNEL, lambda message: self._talk.heard(message.content)),
            *self._group.listen(self._bus, self._group_said()),
        ]
        self._stop.clear()
        self._thread = threading.Thread(target=self._poll, name="web-panel", daemon=True)
        self._thread.start()
        log.info("the web panel serves on port %d", self._server.port)  # the port, never the code
        self.screen.open_at_start()

    def stop(self):
        """The poll thread, the subscriptions and the server: nothing of this
        panel is left. A second stop does nothing."""
        self.screen.close()  # it needs the server to the end
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=2.0)
        for subscription_id in self._subs:
            self._bus.unsubscribe(subscription_id)
        self._subs = []
        server, self._server = self._server, None
        if server is not None:
            server.stop()

    def renew_code(self):
        """NEW CODE: another code, saved; every device is put out — the cookies
        of the old code stop being known, and the pages end."""
        self._code = new_code()
        self._config.set("web.code", self._code)
        self._door.renew(self._code)
        if self._server is not None:
            self._server.drop()

    # -- the bus ---------------------------------------------------------------------------

    def _on_frame(self, message):
        frame = message.content
        if not isinstance(frame, dict):
            return
        self._replay = bool(frame.get(REPLAY_KEY))
        self._state.heard(frame)
        self._planet.heard(frame)
        game = frame.get("game")
        debug = game.get("debug") if isinstance(game, dict) else None
        if isinstance(debug, dict):  # as the overlay reads it: the name, or else the id
            shard = (debug.get("shard_name") or "").strip() or (debug.get("shard_id") or "").strip()
            self._shard = shard if shard != MENU_SHARD else ""

    def _on_point(self, message):
        self._planet.point(message.content)
        if not message.content.get(REPLAY_KEY):
            self._pointed.set()

    def _on_status(self, message):
        self._state.status(message.content)

    def _poll(self):
        """Every 0.1 s the state of now; told to the pages when it is another."""
        while not self._stop.wait(POLL_S):
            if self._server is None:
                return
            text = self.look()
            if text != self._last:
                self._last = text
                self._server.tell(text)

    # -- the game's door --------------------------------------------------------------------

    def _buttons_ok(self) -> bool:
        """The buttons act when SETTINGS says so and no capture plays."""
        return bool(self._config.get("web.actions")) and not self._replay

    def _wing(self, data):
        """The server's: a wing that is given a name, or pilots, or the made-up group switched on or
        off; "" when done, else why not."""
        if "demo" in data:
            self._demo = Demo(self._group.me or self._config.get("realtime.username") or "Pilot", self._clock) if data["demo"] is True else None
            return ""
        wings = self._demo.wings if self._demo is not None else self._wings
        if wings is None:
            return "no wings"
        if "name" in data:
            return wings.name(data.get("wing"), data["name"])
        return wings.put(data.get("who"), data.get("wing"))

    def _say(self, data) -> str:
        """A line for the group, from the page: "" when it was taken, or why not."""
        self._talk.entered(self._group.name)
        return (self._demo.talk if self._demo is not None else self._talk).say(data)

    def _meet(self, data) -> str:
        """To meet where a pilot of the group is now, or nowhere with no name: "" when done, or why not."""
        name = data.get("who")
        if self._demo is not None:
            return self._demo.meet_at(name)
        if self._meeting is None:
            return NOT_THERE
        if not name:
            self._meeting.clear()
            return ""
        spot = self._group.spot_of(name)
        return NOT_THERE if spot is None else self._meeting.set(spot)

    def _where_am_i(self, _data) -> str:
        """The player's button: `/showlocation` in the game's chat; "" once the game has said it, or why not."""
        if self._locate is None or not self._state.shown(False)["where"] or self._replay:
            return NOT_PLAYING
        if self._config.get("overlay.point") is False:
            return POINT_OFF
        self._pointed.clear()
        return self._locate() or ("" if self._pointed.wait(ANSWER_S) else NO_ANSWER)

    def _spot(self, data) -> str:
        """A touch on LOCATIONS: "" when it was taken, or why not. What the game answers comes with the state."""
        if self._demo is not None:
            return self._demo.spots.do(data)
        if self._spots is None:
            return NOT_PLAYING
        return locations.do(self._spots, data, lambda: NOT_PLAYING if self._replay or not self._state.shown(False)["where"] else "", self._shared)

    def _press(self, name):
        """The server's press: None when the buttons are off (403); the game's
        answer as a dict, or its reason when the game does not answer."""
        demo = self._demo
        if demo is not None and not self._state.shown(False)["where"]:
            return demo.press(name)
        if not self._buttons_ok():
            return None
        try:
            status, message = self._press_game(name)
        except ActionCallError as exc:
            return {"status": exc.code, "message": ""}
        return {"status": status, "message": message}
