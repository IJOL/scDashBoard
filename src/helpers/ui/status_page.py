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
SETTINGS without a message on the bus. A playback start or stop resets the
Tracker, so ME and GROUP never mix live and replayed state.
"""

import collections
import time
from dataclasses import dataclass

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
from ..core.game_env import GameEnvironment
from ..overlay.panel import STATUS_COLORS, participant_shard_color
from ..overlay.panel import tags as overlay_tags
from ..overlay.state import EVENT_KINDS, EVENT_TEXT, Tracker, short_shard
from .view_text import mission_lines, mission_progress, select_mission

MAX_EVENTS = 6
MAX_OBJECTIVES = 6
GROUP_EMPTY = "Nobody else in the group right now"
NO_DATA = "No live data"
DEFAULT_TARGET = "127.0.0.1:2942"
FPS_WINDOW_S = 1.0
PART_NAMES = {"telemetry": "Telemetry", "realtime": "Group", "gamelog": "Game.log", "overlay": "Overlay"}
PLAYING_STATES = ("playing", "paused")


@dataclass
class PowerRow:
    """One POWER row: the part's dot, its name, its live line and its switch."""
    dot: StatusDot
    name: Label
    line: Label
    switch: Toggle


class _FixedLabel(Label):
    """A Label measured at a fixed width, so a column of them lines up."""

    def __init__(self, text, width, **kwargs):
        super().__init__(text, **kwargs)
        self._width = float(width)

    def measure(self, painter, width):
        return (self._width, super().measure(painter, width)[1])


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

        self._tracker = Tracker()
        self._state = None             # the Tracker's last PanelState
        self._last_sequence = None     # the last frame's header.sequence
        self._frame_times = collections.deque()
        self._dirty = False            # ME, mission, events or group changed
        self._telemetry_status = None
        self._realtime_status = None
        self._participants = []
        self._log_mission = None
        self._events = collections.deque(maxlen=MAX_EVENTS)  # newest first
        self._playing = bool(getattr(captures, "playing", False))
        self._was_running = {part: services.running(part) for part in PARTS}
        self._gamelog_key = None
        self._gamelog_name = ""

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
                name=_FixedLabel(PART_NAMES[part], 84, weight=700, upper=True),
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
            Row(self.ship, self.motion, gap=12, align="center"),
            Row(_FixedLabel("HULL", 44, color=T.dim, weight=700), self.hull, self.hull_text,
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
        self._state = self._tracker.update(frame, now - self._started)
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
        self._tracker.set_participants(self._participants)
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
        playing = (status or {}).get("state") in PLAYING_STATES
        if playing != self._playing:  # a start or a stop, not a pause or a seek
            self._playing = playing
            self._reset_tracker()

    def _reset_tracker(self):
        self._tracker = Tracker()
        self._tracker.set_participants(self._participants)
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

    def chrome_state(self) -> str:
        """The window's title dot: ok connected, busy connecting, error on an
        error, off otherwise (telemetry stopped or a capture playing)."""
        if not self._services.running("telemetry"):
            return "off"
        state = (self._telemetry_status or {}).get("state")
        return {"connected": "ok", "error": "error"}.get(state, "busy")

    def _telemetry_view(self):
        if getattr(self._captures, "playing", False):
            return "off", "Off while a capture plays"
        if not self._services.running("telemetry"):
            error = self._services.last_error("telemetry")
            return ("error", error) if error else ("off", "Stopped")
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
            error = self._services.last_error("realtime")
            return ("error", error) if error else ("off", "Off")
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
            error = self._services.last_error("gamelog")
            return ("error", error) if error else ("off", "Off")
        installs = self._config.get("game.installs", {}) or {}
        key = (str(self._config.get("game.environment", "auto")), tuple(sorted(installs.items())))
        if key != self._gamelog_key:  # the install is looked up again only when it can change
            self._gamelog_key = key
            active = GameEnvironment(self._config).active()
            self._gamelog_name = active[0] if active else ""
        return "ok", f"Reading {self._gamelog_name}" if self._gamelog_name else "Reading the Game.log"

    def _overlay_view(self):
        if not self._services.running("overlay"):
            error = self._services.last_error("overlay")
            return ("error", error) if error else ("off", "Off")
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
        for part in PARTS:
            running = self._services.running(part)
            if running and not self._was_running[part]:
                # a restart starts from a clean slate: the old status no longer applies
                if part == "telemetry":
                    self._telemetry_status = None
                elif part == "realtime":
                    self._realtime_status = None
            if part == "realtime" and self._was_running[part] and not running and self._participants:
                self._on_participants([])  # the group is gone with the bridge
            self._was_running[part] = running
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
        telemetry_mission = self._state.mission if self._state is not None else None
        mission, detailed = select_mission(self._log_mission, telemetry_mission)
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
                "  ".join(text for text, _colour in overlay_tags(bool(p.get("armistice")),
                                                                p.get("crime_stat") or 0, short=True)),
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
