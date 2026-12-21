"""The STATUS page: POWER, ME, MISSION + EVENTS and GROUP, drawn with wxhud.

The page listens to the same bus channels as the old window, and every
message hops to the wx main thread through wx.CallAfter. Every frame goes
into one overlay Tracker, the same one the overlay reads, so the page shows
the overlay's own data. It never has a second interpretation of it: the
telemetry status rule, the tags, the shard colour and the participant
status colours come from the overlay's own helpers.

The widgets change only in refresh() (the window's 4 Hz tick) and only where
a value changed: a frame or a message only updates the page's state. POWER
is read again on every tick, because a switch can flip from the tray or from
SETTINGS without a message on the bus. A capture's frames go to a Tracker of
their own (the overlay's split), so ME, the mission and GROUP never mix live
and replayed state; the replayed one goes when the playback stops.
"""

import collections
import time
from dataclasses import dataclass
from pathlib import Path

import wx
from wxhud import Bar, Label, Section, StatusDot, Table, TableColumn, Toggle
from wxhud.layout import Column, Row, Spacer
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.app_services import PARTS, SWITCH_KEYS
from ..core.channels import (
    FRAME_CHANNEL, GAMELOG_CHANNEL, GAMELOG_MISSION_CHANNEL, PARTICIPANTS_CHANNEL,
    PLAYBACK_CHANNEL, REALTIME_STATUS_CHANNEL, STATUS_CHANNEL,
)
from ..core.game_env import GAME_LOG, GameEnvironment
from ..overlay.panel import STATUS_COLORS, participant_shard_color, participant_tags
from ..overlay.panel import tags as overlay_tags
from ..overlay.state import EVENT_KINDS, EVENT_TEXT, Tracker, mode_name, short_shard
from ..services.capture import REPLAY_KEY
from .hud_parts import FixedLabel
from .view_text import mission_lines, mission_progress, select_mission

MAX_EVENTS = 6
MAX_OBJECTIVES = 6
GROUP_EMPTY = "Nobody else in the group right now"
NO_DATA = "No live data"
DEFAULT_TARGET = "127.0.0.1:2942"
FPS_WINDOW_S = 1.0
PART_NAMES = {"telemetry": "Telemetry", "realtime": "Group", "gamelog": "Game.log", "overlay": "Overlay"}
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
    """An error status in one line: "CODE: details", the code, or the detail."""
    code = status.get("code") or ""
    details = status.get("details") or ""
    if code and details:
        return f"{code}: {details}"
    return code or status.get("detail") or details or "error"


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
        self._saw_contract = False     # live telemetry has shown a tracked contract
        self._last_sequence = None     # the last frame's header.sequence
        self._frame_times = collections.deque()
        self._dirty = False            # ME, mission, events or group changed
        self._telemetry_status = None
        self._realtime_status = None
        self._participants = []
        self._log_mission = None
        self._events = collections.deque(maxlen=MAX_EVENTS)  # newest first
        self._playing = bool(getattr(captures, "playing", False))
        self._environment = GameEnvironment(config)
        self._gamelog_key = None
        self._gamelog_active = None    # (name, folder) of the install in use, or None
        self._gamelog_reads = 0

        self.widget = ScrollView(Column(
            self._build_power(), self._build_me(), self._build_mission(), self._build_group(),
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

    def _build_me(self):
        self.ship = Label(NO_DATA, size=T.size_name, weight=700)
        self.motion = Label("", color=T.dim)
        self.game_mode_label = Label("", color=T.dim)  # where the player is: PU, Arena Commander...
        self.hull = Bar(0.0)
        self.hull_text = Label("", color=T.dim)
        self.location = Label("")
        self.location.flex = 1
        self.shard = Label("", color=T.dim)
        self.tag_armistice = Label("", color=T.green, weight=700)
        self.tag_crime = Label("", color=T.amber, weight=700)
        self.tag_missile = Label("", color=T.red, weight=700)
        self.tag_replay = Label("", color=T.cyan, weight=700)
        return Section(
            "ME",
            Row(self.ship, self.motion, self.game_mode_label, gap=12, align="center"),
            Row(FixedLabel("HULL", 44, color=T.dim, weight=700), self.hull, self.hull_text,
                gap=8, align="center"),
            Row(self.location, self.shard, gap=12, align="center"),
            Row(self.tag_armistice, self.tag_crime, self.tag_missile, self.tag_replay, gap=12),
        )

    def _build_mission(self):
        self.mission_title = Label("No mission tracked", weight=700)
        self.objectives = [Label("") for _ in range(MAX_OBJECTIVES)]
        self.event_lines = [Label("", color=T.dim) for _ in range(MAX_EVENTS)]
        for label in self.objectives + self.event_lines:
            label.visible = False  # shown when they hold a line
        return Section("MISSION + EVENTS", self.mission_title, *self.objectives, Spacer(h=4),
                       *self.event_lines)

    def _build_group(self):
        self.group = Table(
            [TableColumn("Pilot", flex=2), TableColumn("Ship", flex=2), TableColumn("Status", flex=1),
             TableColumn("Hull", width=70, kind="bar"), TableColumn("Mission", flex=3),
             TableColumn("Location", flex=3), TableColumn("Shard", flex=1), TableColumn("Tags", flex=1)],
            rows=[], max_rows=8, empty=GROUP_EMPTY)
        return Section("GROUP", self.group)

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
                self._replay_tracker.set_participants(self._participants)
            self._state = self._replay_tracker.update(frame, now - self._started)
        else:
            self._state = self._tracker.update(frame, now - self._started)
            if self._state.mission is not None:
                self._saw_contract = True
            elif (frame.get("game") or {}).get("state") == "GAME_STATE_IN_GAME" and self._saw_contract:
                # positive evidence the tracked contract ended (review item 28):
                # the Game.log's list goes with it; without frames nothing is wiped
                self._log_mission = None
                self._saw_contract = False
        stamp = time.strftime("%H:%M:%S")
        for event in (frame.get("events") or {}).get("events") or []:
            kind = EVENT_KINDS.get((event or {}).get("type"))
            if kind:
                self._events.appendleft(f"{stamp}  {EVENT_TEXT.get(kind, kind.upper())}")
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
        self._participants = list(participants or [])
        for tracker in (self._tracker, self._replay_tracker):
            if tracker is not None:
                tracker.set_participants(self._participants)
        self._dirty = True

    def _on_gamelog_event(self, event):
        event = event or {}
        text = event.get("text") or str(event.get("kind") or "").upper()
        if text:
            self._events.appendleft(f"{time.strftime('%H:%M:%S')}  {text}")
            self._dirty = True

    def _on_gamelog_mission(self, mission):
        self._log_mission = mission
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
            channel = status.get("channel") or self._config.get("realtime.channel", "") or "group"
            return "ok", f"{channel} \u00b7 {len(self._participants)} online"
        if state == "error":
            return "error", _error_text(status)
        if state in ("disabled", "stale"):
            return "warn", status.get("detail") or state
        return "busy", "Connecting\u2026"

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
            return "warn", "No game folder set (SETTINGS > GAME)"
        name, folder = self._gamelog_active
        if not (Path(folder) / GAME_LOG).is_file():
            return "warn", f"No Game.log in the {name} folder yet"
        return "ok", f"Reading {name}"

    def _overlay_view(self):
        if not self._services.running("overlay"):
            return self._off_view("overlay")
        return "ok", "On screen"

    # -- refresh -----------------------------------------------------------------------------

    def refresh(self):
        """The 4 Hz tick: POWER every time, the rest when something arrived;
        a widget is touched only when its value changed."""
        if self._closed:
            return
        self._refresh_power()
        if self._dirty:
            self._dirty = False
            self._refresh_me()
            self._refresh_mission()
            self._refresh_group()

    def _refresh_power(self):
        # A part seen stopped forgets its status: the next run starts clean. Never
        # at the start itself, where the new run's first status (the group's
        # "no key" says it once) may already have arrived.
        if not self._services.running("telemetry"):
            self._telemetry_status = None
        if not self._services.running("realtime"):
            self._realtime_status = None
            if self._participants:
                self._on_participants([])  # the group is gone with the bridge
        views = {"telemetry": self._telemetry_view(), "realtime": self._realtime_view(),
                 "gamelog": self._gamelog_view(), "overlay": self._overlay_view()}
        playing = bool(getattr(self._captures, "playing", False))
        for part, (state, line) in views.items():
            row = self.power[part]
            row.dot.set_state(state)
            row.line.set_text(line)
            row.switch.set_value(bool(self._config.get(SWITCH_KEYS[part], False)))
        self.power["telemetry"].switch.set_enabled(not playing)

    def _refresh_me(self):
        S = self._state
        armistice = crime = missile = replay = ""
        crime_colour = T.amber
        if S is None:
            ship, motion, hull, hull_text, location, shard = NO_DATA, "", 0.0, "", "", ""
        else:
            if S.ship:
                ship = S.name or "Ship"
                motion = " \u00b7 ".join(part for part in (S.mode, f"{S.speed:.0f} m/s") if part)
                hull, hull_text = S.hull, f"{S.hull * 100:.0f}%"
            else:
                ship = "Pilot down" if S.dead else ("EVA" if S.loco == 2 else "On foot")
                motion, hull, hull_text = "", 0.0, ""
            location = S.location or "Unknown location"
            shard = f"Shard {S.shard}" if S.shard else ""
            for text, colour in overlay_tags(S.armistice, S.crime_stat):
                if text.startswith("CS"):
                    crime, crime_colour = text, colour
                else:
                    armistice = text
            missile = "MISSILE LOCK" if S.missile else ""
            replay = "REPLAY" if S.replay else ""
        self.ship.set_text(ship)
        self.motion.set_text(motion)
        self.game_mode_label.set_text(mode_name(S.game_mode) if S is not None else "")
        self.hull.set_value(hull)
        self.hull_text.set_text(hull_text)
        self.location.set_text(location)
        self.shard.set_text(shard)
        self.tag_armistice.set_text(armistice)
        if tuple(self.tag_crime.color) != tuple(crime_colour):
            self.tag_crime.color = crime_colour
            self.tag_crime.invalidate()
        self.tag_crime.set_text(crime)
        self.tag_missile.set_text(missile)
        self.tag_replay.set_text(replay)

    def _refresh_mission(self):
        S = self._state
        if self._playing or (S is not None and S.replay):
            # a capture's mission alone: the live Game.log list comes back on Stop
            mission, detailed = (S.mission if S is not None and S.replay else None), False
        else:
            mission, detailed = select_mission(self._log_mission, S.mission if S is not None else None)
        if mission:
            title = mission.get("title") or ""
            progress = mission_progress(mission, detailed)
            self.mission_title.set_text(f"{title}  {progress}" if progress else title)
            lines = mission_lines(mission, detailed)
        else:
            self.mission_title.set_text("No mission tracked")
            lines = []
        _fill(self.objectives, lines)
        _fill(self.event_lines, list(self._events))

    def _refresh_group(self):
        own_shard = self._state.shard if self._state is not None else ""
        rows, seen = [], collections.Counter()
        for p in self._participants:
            handle = p.get("handle") or "?"
            seen[handle] += 1
            key = handle if seen[handle] == 1 else f"{handle}#{seen[handle]}"
            status = p.get("status") or ""
            mission = p.get("mission")
            shard = p.get("shard") or ""
            rows.append((key, [
                handle,
                p.get("ship") or "",
                (status, STATUS_COLORS.get(status, T.dim)),
                float(p.get("hull") or 0.0) if p.get("ship") else float(p.get("health") or 0.0) / 100.0,
                " \u203a ".join(part for part in mission if part) if mission else "",
                p.get("location") or "",
                (short_shard(shard), participant_shard_color(own_shard, shard)) if shard else "",
                "  ".join(text for text, _colour in participant_tags(p)),
            ]))
        self.group.set_rows(rows)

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
