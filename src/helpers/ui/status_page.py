"""The STATUS page: POWER and MISSION + EVENTS, drawn with wxhud.

There is no ME section: the overlay already shows the player's own state
(2026-12-21, user: "que repita el estado del overlay en ME es un desperdicio
de espacio"); where the player is stays in the window's title (game_mode).
Nor GROUP: who is in the group is in the GROUPS tab since 2026-12-29 (user).

The page listens to the same bus channels as the old window, and every
message hops to the wx main thread through wx.CallAfter. Every frame goes
into one overlay Tracker, the same one the overlay reads, so the page shows
the overlay's own data. It never has a second interpretation of it.

The widgets change only in refresh() (the window's 4 Hz tick) and only where
a value changed: a frame or a message only updates the page's state. POWER
is read again on every tick, because a switch can flip from the tray or from
SETTINGS without a message on the bus. A capture's frames go to a Tracker of
their own (the overlay's split), so the mission and the game mode
never mix live and replayed state; the replayed one goes when the playback
stops.
"""

import collections
import datetime
import time
from dataclasses import dataclass
from pathlib import Path

import wx
from wxhud import Label, Section, StatusDot, Table, TableColumn, Toggle
from wxhud.layout import Column, Row, Spacer
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.app_services import PARTS, SWITCH_KEYS
from ..core.channels import (
    FRAME_CHANNEL, GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL, PARTICIPANTS_CHANNEL,
    PLAYBACK_CHANNEL, REALTIME_STATUS_CHANNEL, STATUS_CHANNEL,
)
from ..core.game_env import GAME_LOG, GameEnvironment
from ..overlay.panel import own_shard
from ..overlay.state import EVENT_KINDS, EVENT_TEXT, Tracker
from ..realtime.groups import DEFAULT_GROUP_NAME, ERROR_TEXT
from ..services.capture import REPLAY_KEY
from .hud_parts import FixedLabel
from .view_text import mission_lines, mission_progress, select_mission

MAX_EVENTS = 6
MAX_OBJECTIVES = 6
DEFAULT_TARGET = "127.0.0.1:2942"
FPS_WINDOW_S = 1.0
PART_NAMES = {"telemetry": "Telemetry", "realtime": "Group", "gamelog": "Game.log", "overlay": "Overlay",
              "web": "Web panel"}
PLAYING_STATES = ("playing", "paused")
GAMELOG_LOOKUP_EVERY = 20  # refreshes: the install in use is looked up again every 5 s


@dataclass
class PowerRow:
    """One POWER row: the part's dot, its name, its live line and its switch."""
    dot: StatusDot
    name: Label
    line: Label
    switch: Toggle


def _error_text(status):
    """An error status in one line: "CODE: details", the code, or the detail. One that
    the app has its own words for (realtime.groups) is told with them alone."""
    code = status.get("code") or ""
    details = status.get("details") or ""
    if code in ERROR_TEXT and details:
        return details
    if code and details:
        return f"{code}: {details}"
    return code or status.get("detail") or details or "error"


def _day(at) -> str:
    """That moment as the list has it; "" for one that Windows cannot write."""
    try:
        return datetime.datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M")
    except (OSError, OverflowError, ValueError):
        return ""


class StatusPage:
    """The STATUS tab. `widget` is its wxhud root (a ScrollView); the window
    calls refresh() at 4 Hz, reads chrome_state() for its title dot and
    calls close() when the app quits."""

    def __init__(self, bus, config, services, captures, clock=time.monotonic):
        self._bus = bus
        self._config = config
        self._services = services
        self._captures = captures
        self._clock = clock
        self._started = clock()
        self._closed = False

        self._tracker = Tracker()      # the live frames
        self._replay_tracker = None    # a capture's frames while one plays (the overlay's split)
        self._state = None             # the last PanelState, live or replayed
        self._last_sequence = None     # the last frame's header.sequence
        self._frame_times = collections.deque()
        self._dirty = False            # the mission or the events changed
        self._telemetry_status = None
        self._realtime_status = None
        self._participants = []
        self._saw_contract = False     # live telemetry has shown a tracked contract
        # The Game.log's mission, and the events, newest first: the live ones [False] and
        # those of a capture that plays [True].
        self._log_mission = {False: None, True: None}
        self._events = {replay: collections.deque(maxlen=MAX_EVENTS) for replay in (False, True)}
        self._playing = bool(getattr(captures, "playing", False))
        self._environment = GameEnvironment(config)
        self._gamelog_key = None
        self._gamelog_active = None    # (name, folder) of the install in use, or None
        self._gamelog_reads = 0

        self.widget = ScrollView(Column(
            self._build_power(), self._build_spots(), self._build_mission(),
            padding=12, gap=10))

        hops = (
            (FRAME_CHANNEL, self._on_frame),
            (STATUS_CHANNEL, self._on_status),
            (PARTICIPANTS_CHANNEL, self._on_participants),
            (REALTIME_STATUS_CHANNEL, self._on_realtime),
            (GAMELOG_CHANNEL, self._on_gamelog_event),
            (GAMELOG_MISSION_CHANNEL, self._on_gamelog_mission),
            (PLAYBACK_CHANNEL, self._on_playback),
        )
        self._subs = [bus.subscribe(channel, self._hop(handler)) for channel, handler in hops]

    # -- building ------------------------------------------------------------------------

    def _build_power(self):
        self.power = {}
        rows = []
        for part in PARTS:
            row = PowerRow(
                dot=StatusDot("off"),
                name=FixedLabel(PART_NAMES[part], 84, weight=700, upper=True),
                line=Label("", color=T.dim),
                switch=Toggle(bool(self._config.get(SWITCH_KEYS[part], False)),
                              on_change=lambda on, part=part: self._flip(part, on)),
            )
            row.line.flex = 1
            self.power[part] = row
            rows.append(Row(row.dot, row.name, row.line, row.switch, gap=10, align="center"))
        return Section("POWER", *rows)

    def _build_spots(self):
        """The spots that the player saved on the planets (helpers.services.saved_spots), while there
        are some: here they are named, and it is the only list of those on a planet whose turn is not known."""
        self.spots_table = Table(
            [TableColumn("", width=18), TableColumn("Name", flex=3), TableColumn("Planet", flex=1), TableColumn("Saved", width=130), TableColumn("Shared", width=110),
             TableColumn("", width=92)],  # room for the icons, which are painted over the end of the row
            on_activate=self._go_back, actions=[("play", self._go_back), ("rename", lambda ident: self.spots_table.start_rename(ident)),
                                                ("share", self._share_spot), ("delete", self._forget_spot)],
            on_rename=self._rename_spot, rename_column=1, max_rows=6)
        self.spots_said = Label("", color=T.dim)  # what came of the last one that was shared
        self.spots_said.visible = False
        self.spots_section = Section("SAVED SPOTS", self.spots_table, self.spots_said)
        self.spots_section.visible = False
        return self.spots_section

    def _go_back(self, ident):
        """Back to that one, or no more when it is the one."""
        spots = self._services.spots
        if spots.chosen is not None and spots.chosen.ident == ident:
            spots.halt()
        else:
            spots.go(ident)

    @property
    def _shared(self):
        return getattr(self._services, "shared", None)

    def _share_spot(self, ident):
        if self._shared is not None:
            self._shared.toggle(ident)

    def _rename_spot(self, ident, name):
        self._services.spots.rename(ident, name)
        if self._shared is not None:
            self._shared.renamed(ident)

    def _forget_spot(self, ident):
        """One's own goes, for the others too; another's is not seen on this PC any more."""
        spots = self._services.spots
        saved = spots.find(ident) if self._shared is not None else None
        spots.forget(ident)
        if saved is not None:
            self._shared.forgotten(saved)

    def _refresh_spots(self):
        spots = getattr(self._services, "spots", None)
        said = self._shared.said if self._shared is not None else ""
        self.spots_said.set_text(said)
        if bool(said) != self.spots_said.visible:
            self.spots_said.set_visible(bool(said))
        kept, back = (spots.all, spots.chosen) if spots is not None else ([], None)
        self.spots_table.set_rows([(spot.ident, [("\u25b6", T.cyan) if back is not None and back.ident == spot.ident else "", spot.name, spot.planet,
                                                 _day(spot.at),
                                                 (f"by {spot.by}", T.cyan) if spot.by else {None: "", "": "everybody"}.get(spot.group, "group")]) for spot in kept])
        if bool(kept) != self.spots_section.visible:
            self.spots_section.set_visible(bool(kept))

    def _build_mission(self):
        self.mission_title = Label("No mission tracked", weight=700)
        self.objectives = [Label("") for _ in range(MAX_OBJECTIVES)]
        self.event_lines = [Label("", color=T.dim) for _ in range(MAX_EVENTS)]
        for label in self.objectives + self.event_lines:
            label.visible = False  # shown when they hold a line
        return Section("MISSION + EVENTS", self.mission_title, *self.objectives, Spacer(h=4),
                       *self.event_lines)

    # -- the bus (every handler runs on the wx main thread) ----------------------------------

    def _hop(self, handler):
        def deliver(message):
            wx.CallAfter(self._run, handler, message.content)
        return deliver

    def _run(self, handler, content):
        if not self._closed:  # a hop queued before close() lands after it
            handler(content)

    def _on_frame(self, frame):
        frame = frame or {}
        sequence = (frame.get("header") or {}).get("sequence")
        if sequence is not None and sequence == self._last_sequence:
            return  # the same frame delivered twice
        self._last_sequence = sequence
        now = self._clock()
        self._frame_times.append(now)
        self._prune_frames(now)
        replay = bool(frame.get(REPLAY_KEY))
        if replay:
            if self._replay_tracker is None:
                self._replay_tracker = Tracker()
            self._state = self._replay_tracker.update(frame, now - self._started)
        else:
            self._state = self._tracker.update(frame, now - self._started)
            if self._state.mission is not None:
                self._saw_contract = True
            elif (frame.get("game") or {}).get("state") == "GAME_STATE_IN_GAME" and self._saw_contract:
                # positive evidence the tracked contract ended (review item 28):
                # the Game.log's list goes with it; without frames nothing is wiped
                self._log_mission[False] = None
                self._saw_contract = False
        stamp = time.strftime("%H:%M:%S")
        for event in (frame.get("events") or {}).get("events") or []:
            kind = EVENT_KINDS.get((event or {}).get("type"))
            if kind:
                self._events[replay].appendleft(f"{stamp}  {EVENT_TEXT.get(kind, kind.upper())}")
        self._dirty = True

    def _on_status(self, status):
        """Keep the latest telemetry status. A retry ("connecting" right after
        an error) keeps the error on screen, as the overlay does: the client
        retries every few seconds and the error is what the player needs."""
        status = status or {}
        if status.get("state") == "connecting" and (self._telemetry_status or {}).get("state") == "error":
            return
        self._telemetry_status = status

    def _on_realtime(self, status):
        status = status or {}
        if status.get("state") == "shared_config":
            return  # the shared settings' fetch result, not the connection
        self._realtime_status = status

    def _on_participants(self, participants):
        self._participants = list(participants or [])  # POWER counts them

    def _on_gamelog_event(self, event):
        event = event or {}
        text = event.get("text") or str(event.get("kind") or "").upper()
        if text:
            self._events[bool(event.get(REPLAY_KEY))].appendleft(f"{time.strftime('%H:%M:%S')}  {text}")
            self._dirty = True

    def _on_gamelog_mission(self, mission):
        """The live one as it is, or a capture's: {"mission": ..., REPLAY_KEY: True}."""
        replay = bool((mission or {}).get(REPLAY_KEY))
        self._log_mission[replay] = mission["mission"] if replay else mission
        self._dirty = True

    def _on_playback(self, status):
        """A start or a stop (not a pause or a seek). The player publishes its
        first, seeded frame before its "playing" state, so the replay's own
        Tracker is kept at the start; the live state leaves the screen until
        replayed frames come. A stop drops the replay's Tracker."""
        playing = (status or {}).get("state") in PLAYING_STATES
        if playing == self._playing:
            return
        self._playing = playing
        if playing:
            if self._state is not None and not self._state.replay:
                self._state = None
        else:
            self._replay_tracker = None
            self._log_mission[True] = None
            self._events[True].clear()
            if self._state is not None and self._state.replay:
                self._state = None
        self._last_sequence = None
        self._dirty = True

    # -- the switches ------------------------------------------------------------------------

    def _flip(self, part, on):
        if part == "telemetry" and getattr(self._captures, "playing", False):
            # the switch is disabled while a capture plays; never start the
            # live client under a playback
            self.power[part].switch.set_value(bool(self._config.get(SWITCH_KEYS[part], False)))
            return
        self._services.set_enabled(part, on)

    # -- reading -----------------------------------------------------------------------------

    def _prune_frames(self, now):
        while self._frame_times and now - self._frame_times[0] >= FPS_WINDOW_S:
            self._frame_times.popleft()

    def _fps(self):
        self._prune_frames(self._clock())
        return len(self._frame_times)

    @property
    def game_mode(self) -> str:
        """The game mode of the state on screen (live or replayed), or ""."""
        return getattr(self._state, "game_mode", "") if self._state is not None else ""

    @property
    def my_shard(self) -> str:
        """The server where the player is, live or replayed, or ""."""
        return own_shard(self._state) if self._state is not None else ""

    def chrome_state(self) -> str:
        """The window's title dot: ok connected, busy connecting, error on an
        error, off otherwise (telemetry stopped or a capture playing)."""
        if not self._services.running("telemetry"):
            return "off"
        state = (self._telemetry_status or {}).get("state")
        return {"connected": "ok", "error": "error"}.get(state, "busy")

    def _off_view(self, part, text="Off"):
        """A part that does not run: why it could not start while its switch is
        on, else simply off (a part switched off is not an error)."""
        error = self._services.last_error(part)
        if error and self._config.get(SWITCH_KEYS[part], False):
            return "error", error
        return "off", text

    def _telemetry_view(self):
        if getattr(self._captures, "playing", False):
            return "off", "Off while a capture plays"
        if not self._services.running("telemetry"):
            return self._off_view("telemetry", "Stopped")
        status = self._telemetry_status or {}
        state = status.get("state")
        target = status.get("target") or self._config.get("telemetry.target", DEFAULT_TARGET) or DEFAULT_TARGET
        if state == "connected":
            return "ok", f"Connected to {target} \u00b7 {self._fps()} fps"
        if state == "error":
            code = status.get("code") or "ERROR"
            hint = status.get("hint") or status.get("details") or ""
            return "error", f"{code} \u00b7 {hint}" if hint else code
        return "busy", f"Connecting to {target}\u2026"

    def _realtime_view(self):
        if not self._services.running("realtime"):
            return self._off_view("realtime")
        status = self._realtime_status or {}
        state = status.get("state")
        if state == "connected":
            return "ok", f"{self._group_name(status)} \u00b7 {len(self._participants)} online"
        if state == "group_gone":
            return "warn", f"{status.get('group') or 'The group'} is gone: back in {DEFAULT_GROUP_NAME}"
        if state == "error":
            return "error", _error_text(status)
        if state in ("disabled", "stale"):
            return "warn", status.get("detail") or state
        return "busy", "Connecting\u2026"

    def _group_name(self, status):
        """The group a connected status names; an older bridge's status only
        has the channel."""
        return (status.get("group") or status.get("channel") or self._config.get("realtime.channel", "")
                or "group")

    def _gamelog_view(self):
        if not self._services.running("gamelog"):
            return self._off_view("gamelog")
        installs = self._config.get("game.installs", {}) or {}
        key = (str(self._config.get("game.environment", "auto")), tuple(sorted(installs.items())))
        self._gamelog_reads += 1
        if key != self._gamelog_key or self._gamelog_reads % GAMELOG_LOOKUP_EVERY == 0:
            # AUTO follows the newest Game.log: looked up again on a change, and every 5 s
            self._gamelog_key = key
            self._gamelog_active = self._environment.active()
        if self._gamelog_active is None:
            return "warn", "Game not found yet: open it once, or set its folder (SETTINGS > GAME)"
        name, folder = self._gamelog_active
        if not (Path(folder) / GAME_LOG).is_file():
            return "warn", f"No Game.log in the {name} folder yet"
        return "ok", f"Reading {name}"

    def _overlay_view(self):
        if not self._services.running("overlay"):
            return self._off_view("overlay")
        return "ok", "On screen"

    def _web_view(self):
        """The web panel's line: its address while it runs, else off or why."""
        if not self._services.running("web"):
            return self._off_view("web")
        panel = getattr(self._services, "web", None)
        return "ok", panel.address if panel is not None and getattr(panel, "address", "") else "On the network"

    # -- refresh -----------------------------------------------------------------------------

    def refresh(self):
        """The 4 Hz tick: POWER every time, the rest when something arrived;
        a widget is touched only when its value changed."""
        if self._closed:
            return
        self._refresh_power()
        self._refresh_spots()
        if self._dirty:
            self._dirty = False
            self._refresh_mission()

    def _refresh_power(self):
        # A part seen stopped forgets its status: the next run starts clean. Never
        # at the start itself, where the new run's first status (the group's
        # "no key" says it once) may already have arrived.
        if not self._services.running("telemetry"):
            self._telemetry_status = None
        if not self._services.running("realtime"):
            self._realtime_status = None
            if self._participants:
                self._participants = []  # the group is gone with the bridge
        views = {"telemetry": self._telemetry_view(), "realtime": self._realtime_view(),
                 "gamelog": self._gamelog_view(), "overlay": self._overlay_view(), "web": self._web_view()}
        playing = bool(getattr(self._captures, "playing", False))
        for part, (state, line) in views.items():
            row = self.power[part]
            row.dot.set_state(state)
            row.line.set_text(line)
            row.switch.set_value(bool(self._config.get(SWITCH_KEYS[part], False)))
        self.power["telemetry"].switch.set_enabled(not playing)

    def _refresh_mission(self):
        S = self._state
        # A capture's mission and events alone while it plays: the live ones come back on Stop.
        replay = self._playing or (S is not None and S.replay)
        tracked = S.mission if S is not None and S.replay == replay else None
        # The Game.log never says that a contract ended, and a capture always has its telemetry:
        # there the log only adds the objectives of the one that is tracked.
        mission, detailed = select_mission(None if replay and tracked is None else self._log_mission[replay], tracked)
        if mission:
            title = mission.get("title") or ""
            progress = mission_progress(mission, detailed)
            self.mission_title.set_text(f"{title}  {progress}" if progress else title)
            lines = mission_lines(mission, detailed)
        else:
            self.mission_title.set_text("No mission tracked")
            lines = []
        _fill(self.objectives, lines)
        _fill(self.event_lines, list(self._events[replay]))

    # -- closing -----------------------------------------------------------------------------

    def close(self):
        """Unsubscribe from the bus; a hop already queued then does nothing.
        A second close() does nothing."""
        if self._closed:
            return
        self._closed = True
        for subscription_id in self._subs:
            self._bus.unsubscribe(subscription_id)
        self._subs = []


def _fill(labels, lines):
    """Put `lines` in the labels, in order; the labels left over are hidden."""
    for label, line in zip(labels, list(lines) + [""] * len(labels)):
        label.set_text(line)
        label.set_visible(bool(line))
