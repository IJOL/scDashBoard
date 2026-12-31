"""The app's parts, owned in one place.

AppServices is the only way to start and stop the app's parts — telemetry,
the group (realtime), Game.log, the overlay and the web panel — so the POWER switches, the
tray menu and gui.py share one owner. Building it starts nothing: every part
starts on its switch (start_configured) or on demand (start), and the switch
is the setting (set_enabled saves the key and applies it now).

Every part is replaceable through `factories` (the tests hand in fakes); the
telemetry service and the capture controller are handed in as they are. The
overlay has no start(): its factory makes it and shows it, and while it runs
AppServices feeds it the group rows and the Game.log events, always hopping
to the wx main thread with wx.CallAfter. Nothing here touches the desktop.

The desk of the group's orders (`orders`, helpers.services.orders_desk) is not one
of the parts: it has no switch, and lives as long as the app, whichever group's
bridge there is. It does nothing out of a group that takes them. Neither is my own
place to meet (`meeting`, helpers.services.meeting), which the overlay sets and the
bridge tells.
"""

import logging

import wx

from ..atlas.calibration import Calibration
from ..realtime.groups import owned_token
from ..realtime.wings import Wings
from ..services.calibration_sync import CalibrationSync
from ..services.capture import REPLAY_KEY
from ..services.group_admin import GroupAdmin
from ..services.locate import Locator
from ..services.meeting import Meeting
from ..services.orders_desk import OrdersDesk
from ..services.saved_spots import SavedSpots
from ..services.server_tables import ServerTables
from ..services.locations import Locations
from .channels import CHAT_CHANNEL, GAMELOG_CHANNEL, PARTICIPANTS_CHANNEL
from .hotkeys import Hotkeys

log = logging.getLogger(__name__)

PARTS = ("telemetry", "realtime", "gamelog", "overlay", "web")
# start_configured's order: the overlay first, so it hears telemetry's first status
START_ORDER = ("overlay", "telemetry", "realtime", "gamelog", "web")

SWITCH_KEYS = {
    "telemetry": "telemetry.auto_connect",
    "realtime": "realtime.enabled",
    "gamelog": "gamelog.enabled",
    "overlay": "overlay.enabled",
    "web": "web.enabled",
}

CAPTURE_PLAYING = "a capture is playing; live telemetry stays off until it stops"


class AppServices:
    """Starts, stops and describes the app's parts; owns the overlay wiring.

    `service` is the TelemetryService and `captures` the CaptureController
    (which stops and restarts the service around a playback itself, so
    running("telemetry") follows the service, not a copy). A part that
    cannot start leaves the message in last_error(part); nothing raises out
    of start, set_enabled, start_configured or close.
    """

    def __init__(self, bus, config, service, captures, factories=None, channel_override=None, places=lambda: None,
                 maps=None, turns=None, keeper=None, spots_file=None):
        self._bus = bus
        self._config = config
        self._service = service
        self._captures = captures
        self._channel_override = channel_override
        self._places = places  # gives the finder of the game's places that there is, or None
        self._maps = maps      # (body, width) -> a planet's flat map, or None
        self._turns = turns    # how the planets turn (helpers.atlas.calibration.Calibration)
        self._keeper = keeper  # who has the game's drawings, for the web panel (AtlasKeeper), or None
        self._factories = self._default_factories()
        if factories:
            self._factories.update(factories)
        self._parts = {}  # the live factory parts ("realtime", "gamelog")
        self._running = {part: False for part in PARTS}
        self._errors = {part: "" for part in PARTS}
        self._overlay = None  # the live overlay, or None
        self._overlay_subs = []
        self._closed = False
        self.orders = OrdersDesk(bus, config, self)
        self.meeting = Meeting()
        self.locator = Locator()
        # The spots that the player saves (2026-12-30): as the desk, they have no switch.
        calibration = turns if turns is not None else Calibration()
        self.spots = SavedSpots(bus, config, places, calibration, self.locator.ask, file=spots_file)
        self.shared = Locations(config, self.spots, self._handle, beside=(CalibrationSync(calibration, ServerTables(config)),))
        self.hotkeys = Hotkeys(config, lambda call: wx.CallAfter(call))  # what each one opens, gui.py says
        self.rooms = GroupAdmin(config, self, lambda call: wx.CallAfter(call))
        self.wings = Wings(config, lambda group: bool(owned_token(config, group)))

    # -- the parts ---------------------------------------------------------------

    def _default_factories(self):
        """The real parts. The overlay's factory makes it and shows it — the
        overlay has no start(); the others are started here afterwards."""

        def make_realtime(bus, config):
            from ..realtime.bridge import RealtimeBridge
            bridge = RealtimeBridge(bus, config, channel_override=self._channel_override, places=self._places, meeting=self.meeting, wings=self.wings, shared=self.shared)
            bridge.attach(self.orders)
            return bridge

        def make_gamelog(bus, config):
            from ..gamelog.service import GameLogService
            return GameLogService(bus, config)

        def make_overlay(bus, config):
            from ..overlay.overlay import Overlay
            overlay = Overlay(bus, config, say=self.say, orders=lambda: self.orders.state, places=self._places, maps=self._maps,
                              turns=self._turns, meeting=self.meeting, log=self._log_says, spots=self.spots, shared=self.shared)
            overlay.show()
            return overlay

        def make_web(bus, config):
            from ..web.panel import WebPanel
            return WebPanel(bus, config, self.trigger_action, keeper=self._keeper, log=self._log_says, group=self._group_said, wings=self.wings, rooms=self.rooms.do,
                            places=self._places, meeting=self.meeting, turns=self._turns, say=self.say, locate=self.locator.ask, spots=self.spots, shared=self.shared)

        return {"realtime": make_realtime, "gamelog": make_gamelog, "overlay": make_overlay, "web": make_web}

    def running(self, part) -> bool:
        """Whether the part runs now."""
        self._known(part)
        if part == "telemetry":
            # The capture controller stops and restarts the service itself
            # (Stop after a replay brings it back): follow the service.
            return bool(self._service.is_running)
        return bool(self._running[part])

    def last_error(self, part) -> str:
        """Why the part could not start or stop; "" when nothing failed."""
        self._known(part)
        return self._errors[part]

    @property
    def overlay(self):
        """The live overlay, or None."""
        return self._overlay

    def live_log(self):
        """What only the Game.log says (GameLogService.seen), or None while it is not read."""
        reader = self._parts.get("gamelog")
        return reader.seen() if reader is not None else None

    def _log_says(self):
        """The same, for the screens: while a capture plays, what the log said then."""
        captures = self._captures
        return captures.seen if captures is not None and captures.playing else self.live_log()

    def _handle(self) -> str:
        """This player's name for the group, "" while it is not known."""
        bridge = self._parts.get("realtime")
        return bridge.handle if bridge is not None else ""

    def _group_said(self):
        """What the group last told of itself (RealtimeBridge.said), for a panel opened later than it."""
        bridge = self._parts.get("realtime")
        return getattr(bridge, "said", None) or {}

    @property
    def web(self):
        """The live web panel, or None."""
        return self._parts.get("web")

    @property
    def captures(self):
        """The CaptureController."""
        return self._captures

    # -- starting and stopping ------------------------------------------------------

    def start(self, part):
        """Start one part. A part that is already running is left alone; a
        factory or start() that raises leaves the part stopped and says why
        in last_error, and raises nothing to the caller."""
        self._known(part)
        if part == "telemetry":
            self._start_telemetry()
            return
        if self._running[part]:
            return
        try:
            made = self._factories[part](self._bus, self._config)
            if part != "overlay":  # the overlay has no start(): its factory shows it
                made.start()
        except Exception as exc:
            self._errors[part] = _message(exc)
            return
        if part == "overlay":
            self._overlay = made
            self._subscribe_overlay()
        else:
            self._parts[part] = made
        self._running[part] = True
        self._errors[part] = ""

    def _start_telemetry(self):
        if self._service.is_running:
            return
        captures = self._captures
        if captures is not None and captures.playing:
            # The playback owns the frames; the controller brings the live
            # client back on Stop, only if it ran before Play.
            self._errors["telemetry"] = CAPTURE_PLAYING
            return
        try:
            self._service.start()
        except Exception as exc:
            self._errors["telemetry"] = _message(exc)
            return
        self._errors["telemetry"] = ""

    def stop(self, part, leave_group=False):
        """Stop one part exactly once; a stopped part is left alone. A stop
        that raises leaves the message in last_error and raises nothing.
        leave_group (quitting only) makes the group part leave its group."""
        self._known(part)
        if part == "telemetry":
            if not self._service.is_running:
                return
            try:
                self._service.stop()
            except Exception as exc:
                self._errors["telemetry"] = _message(exc)
            return
        if not self._running[part]:
            return
        self._running[part] = False
        if part == "overlay":
            self._unsubscribe_overlay()
            made = self._overlay
            self._overlay = None
        else:
            made = self._parts.pop(part, None)
        if made is not None:
            try:
                if leave_group:
                    made.stop(leave_group=True)
                else:
                    made.stop()
            except Exception as exc:
                self._errors[part] = _message(exc)

    def set_enabled(self, part, on):
        """The switch is the setting: save the key, then start or stop the
        part now. The key is saved even when the part cannot start — the
        switch shows the setting, POWER shows the reason. A part switched off
        keeps no error. While a capture plays, the telemetry switch decides
        what Stop brings back (the capture owns the frames until then)."""
        self._known(part)
        self._config.set(SWITCH_KEYS[part], bool(on))
        captures = self._captures
        if part == "telemetry" and captures is not None and captures.playing:
            self._errors["telemetry"] = ""
            captures.resume_live = bool(on)
            return
        if on:
            self.start(part)
        else:
            self._errors[part] = ""
            self.stop(part)

    def start_configured(self):
        """Start every part whose switch is on, the overlay first (it then
        hears telemetry's first status); one that cannot start leaves the rest
        running."""
        self.spots.start()
        self.shared.start()
        for part in START_ORDER:
            if self._config.get(SWITCH_KEYS[part]):
                self.start(part)

    def close(self):
        """The app is closing: stop every running part exactly once — even
        when one stop raises — and leave no subscription behind. The orders
        go first: with a rhythm under way they leave the lights on, which
        needs the game. Of the parts, the overlay: the line to write in may
        have the keyboard, and the group part takes a while to leave its group
        (the last one out deletes it). A second close does nothing, and
        nothing raises."""
        if self._closed:
            return
        self._closed = True
        self.hotkeys.stop()
        self.spots.stop()
        self.shared.stop()
        try:
            self.orders.close()
        except Exception:
            log.exception("closing the orders failed")
        for part in START_ORDER:
            try:
                self.stop(part, leave_group=(part == "realtime"))
            except Exception:  # a part that will not stop must not keep the others running
                log.exception("stopping %s failed", part)

    # -- the game's actions ----------------------------------------------------------

    def list_actions(self) -> list:
        """The actions the game lets a client trigger (TelemetryClient.list_actions).
        It waits for the game: never call it from the wx thread."""
        return self._service.list_actions()

    def trigger_action(self, name, hold_ms=None) -> tuple:
        """Press one action: for a click of the player, or for an order of the
        group's creator while the player follows them (`orders`), and never for
        anything else (TelemetryClient.trigger_action). It waits for the game too."""
        return self._service.trigger_action(name, hold_ms)

    # -- the group's door ---------------------------------------------------------

    def say(self, text, group=None) -> str:
        """One line of chat to the group (helpers.realtime.chat), for the
        window's SEND and the overlay's box: the bridge's answer — "" when
        it takes the message — or that the group is switched off. The
        bridge itself answers when no session is connected, or when the one
        there is is not in `group`, the id of the one that the words are for."""
        part = self._parts.get("realtime") if self._running["realtime"] else None
        if part is None:
            return "the group is switched off"
        return part.say(text, group)

    # -- the overlay's feeds ---------------------------------------------------------

    def _subscribe_overlay(self):
        """While the overlay runs, the group rows, its messages and the Game.log
        events reach it — with the group or Game.log switched off or not, the bus
        feeds it whenever it publishes; every hop runs on the wx main
        thread."""
        overlay = self._overlay

        def on_participants(message):
            wx.CallAfter(overlay.set_participants, message.content)

        def on_gamelog_event(message):
            content = message.content or {}
            wx.CallAfter(overlay.add_event, content.get("kind"), content.get("text"), bool(content.get(REPLAY_KEY)))

        def on_chat(message):
            wx.CallAfter(overlay.add_chat, message.content)

        self._overlay_subs = [
            self._bus.subscribe(CHAT_CHANNEL, on_chat),
            self._bus.subscribe(PARTICIPANTS_CHANNEL, on_participants),
            self._bus.subscribe(GAMELOG_CHANNEL, on_gamelog_event),
        ]

    def _unsubscribe_overlay(self):
        for subscription_id in self._overlay_subs:
            self._bus.unsubscribe(subscription_id)
        self._overlay_subs = []

    # -- helpers ----------------------------------------------------------------------

    @staticmethod
    def _known(part):
        if part not in PARTS:
            raise ValueError(f"unknown part: {part!r}")


def _message(exc) -> str:
    """The error line AppServices keeps: the exception's message, or its
    type when it carries none."""
    return str(exc) or type(exc).__name__
