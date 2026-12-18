"""Main window: connection status, key live values and a raw frame log.

All bus callbacks arrive on the bus worker thread; every UI update is
marshalled with wx.CallAfter.
"""

import json

import wx

from ..core.channels import (
    FRAME_CHANNEL,
    GAMELOG_MISSION_CHANNEL,
    PARTICIPANTS_CHANNEL,
    STATUS_CHANNEL,
)
from ..core.config_utils import ConfigManager
from ..overlay.state import MissionCache

# MessageToDict renders enums as their names, and proto3 omits the zero
# value, so UNSPECIFIED arrives as a missing key, never as a value.
GAME_STATES = {
    "GAME_STATE_FRONT_END": "front end",
    "GAME_STATE_LOADING": "loading",
    "GAME_STATE_IN_GAME": "in game",
}
LOCOMOTION = {
    "ACTOR_LOCOMOTION_STATE_ON_FOOT": "on foot",
    "ACTOR_LOCOMOTION_STATE_EVA": "EVA",
    "ACTOR_LOCOMOTION_STATE_SEATED": "seated",
}

def mission_lines(mission, detailed=False):
    """The mission box lines, as plain strings.

    Telemetry encodes completed objectives as placeholder entries (the
    overlay only counts them); as text they would render as one identical
    "[x] done" line per completed objective, so without the detailed list
    they collapse to a single count line (review item 22). With the
    Game.log objective list (detailed) every objective keeps its real
    text and its done mark.
    """
    if not mission:
        return []
    objectives = mission.get("objectives") or []
    if detailed:
        return [("[x] " if done else "[ ] ") + text for text, done in objectives]
    done = [text for text, flag in objectives if flag]
    lines = [f"{len(done)} done"] if done else []
    lines.extend("[ ] " + text for text, flag in objectives if not flag)
    return lines


def select_mission(log_mission, telemetry_mission):
    """(mission, detailed) for the mission box (review items 28-29).

    The Game.log tracker follows the last accepted contract and telemetry
    the tracked one; when both exist and their titles disagree, the
    tracked contract wins. Without telemetry the log mission is what
    there is, so it shows (item 28): the box must not wipe it just
    because telemetry is off, and the wipe itself happens only on
    positive evidence that the tracked contract ended.
    """
    if log_mission is None:
        return telemetry_mission, False
    if telemetry_mission is not None:
        if log_mission.get("title") != telemetry_mission.get("title"):
            return telemetry_mission, False
        return log_mission, True
    return log_mission, True


def mission_progress(mission, detailed=False):
    """`done/total` for the mission box.

    Telemetry entries are N done placeholders plus at most the current
    objective, so the denominator is the game's objectives_total when it
    is known (review item 26); the detailed Game.log list has no total
    field and uses its length.
    """
    if not mission:
        return ""
    entries = mission.get("objectives") or []
    done = sum(1 for _text, flag in entries if flag)
    total = len(entries) if detailed else (mission.get("total") or len(entries))
    return f"{done}/{total}"


VALUE_FIELDS = (
    ("game_state", "Game state"),
    ("game_mode", "Game mode"),
    ("vehicle", "Vehicle"),
    ("hull", "Hull"),
    ("shields", "Shields (level [faces])"),
    ("speed", "Speed"),
    ("altitude", "Altitude"),
    ("boost", "Boost"),
    ("health", "Health"),
    ("locomotion", "Locomotion"),
)


# The game fills some float fields with FLT_MAX when it has no value (seen
# live on altitude); treat anything that large as missing.
NO_DATA_FLOAT = 1e38


def _fmt(value, suffix=""):
    if value is None:
        return "-"
    if isinstance(value, (int, float)) and abs(value) >= NO_DATA_FLOAT:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}{suffix}"
    return f"{value}{suffix}"


class MainFrame(wx.Frame):
    def __init__(self, bus, config: ConfigManager | None = None, service=None):
        from version import VERSION

        super().__init__(None, title=f"scDashBoard {VERSION}", size=(860, 620))
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._service = service
        self._running = bool(service.is_running) if service is not None else False
        self._lines: list[str] = []
        self._max_lines = int(self._config.get("ui.frame_log_max_lines", 200))
        self._mission_cache = MissionCache()
        self._log_mission = None  # Game.log objective list, when available
        self._saw_contract = False  # a tracked contract was seen this session
        self._participants: list[dict] = []
        self._create_ui()
        self._subs = [
            self._bus.subscribe(FRAME_CHANNEL, self._on_frame_message),
            self._bus.subscribe(STATUS_CHANNEL, self._on_status_message),
            self._bus.subscribe(PARTICIPANTS_CHANNEL, self._on_participants_message),
            self._bus.subscribe(GAMELOG_MISSION_CHANNEL, self._on_mission_message),
        ]
        self.Bind(wx.EVT_CLOSE, self._on_close)

    # -- UI construction ----------------------------------------------------

    def _create_ui(self):
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        self._status_text = wx.StaticText(panel, label="not connected")
        sizer.Add(self._status_text, 0, wx.ALL, 8)

        values_box = wx.StaticBox(panel, label="Live values")
        values = wx.StaticBoxSizer(values_box, wx.VERTICAL)
        grid = wx.FlexGridSizer(cols=2, vgap=4, hgap=12)
        self._labels: dict[str, wx.StaticText] = {}
        for key, label in VALUE_FIELDS:
            grid.Add(wx.StaticText(values_box, label=label + ":"), 0, wx.ALIGN_CENTER_VERTICAL)
            self._labels[key] = wx.StaticText(values_box, label="-")
            grid.Add(self._labels[key], 0)
        values.Add(grid, 0, wx.ALL, 8)
        sizer.Add(values, 0, wx.EXPAND | wx.ALL, 4)

        mission_box_widget = wx.StaticBox(panel, label="Mission")
        mission_box = wx.StaticBoxSizer(mission_box_widget, wx.VERTICAL)
        mission_head = wx.BoxSizer(wx.HORIZONTAL)
        self._mission_title = wx.StaticText(mission_box_widget, label="No mission")
        mission_head.Add(self._mission_title, 1, wx.RIGHT, 8)
        self._mission_progress = wx.StaticText(mission_box_widget, label="")
        mission_head.Add(self._mission_progress, 0)
        mission_box.Add(mission_head, 0, wx.ALL, 6)
        self._mission_objectives = wx.StaticText(mission_box_widget, label="")
        mission_box.Add(self._mission_objectives, 0, wx.LEFT | wx.BOTTOM, 6)
        sizer.Add(mission_box, 0, wx.EXPAND | wx.ALL, 4)

        participants_box_widget = wx.StaticBox(panel, label="Participants")
        participants_box = wx.StaticBoxSizer(participants_box_widget, wx.VERTICAL)
        self._participants_list = wx.ListCtrl(participants_box_widget, style=wx.LC_REPORT)
        for column, (title, width) in enumerate(
            [("Handle", 110), ("Ship", 90), ("Status", 80),
             ("Hull %", 50), ("Health %", 50), ("Mission", 260)]
        ):
            self._participants_list.InsertColumn(column, title, width=width)
        self._participants_list.SetMinSize((-1, 120))
        participants_box.Add(self._participants_list, 0, wx.EXPAND | wx.ALL, 6)
        sizer.Add(participants_box, 0, wx.EXPAND | wx.ALL, 4)

        self._log = wx.TextCtrl(
            panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP | wx.HSCROLL,
        )
        sizer.Add(self._log, 1, wx.EXPAND | wx.ALL, 4)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self._toggle = wx.Button(panel, label="Stop telemetry" if self._running else "Start telemetry")
        self._toggle.Bind(wx.EVT_BUTTON, self._on_toggle)
        buttons.Add(self._toggle, 0, wx.RIGHT, 8)
        clear = wx.Button(panel, label="Clear log")
        clear.Bind(wx.EVT_BUTTON, lambda _evt: self._clear_log())
        buttons.Add(clear, 0)
        sizer.Add(buttons, 0, wx.ALL, 4)

        panel.SetSizer(sizer)

    # -- bus callbacks (worker thread → wx main thread) ----------------------

    def _on_frame_message(self, message):
        wx.CallAfter(self._handle_frame, message.content)

    def _on_status_message(self, message):
        wx.CallAfter(self._handle_status, message.content)

    def _on_participants_message(self, message):
        wx.CallAfter(self.set_participants, message.content)

    def _on_mission_message(self, message):
        wx.CallAfter(self.set_log_mission, message.content)

    # -- mission and participants ---------------------------------------------

    def set_log_mission(self, mission):
        """Store the Game.log mission snapshot (the accurate objective list)."""
        if mission:
            self._log_mission = {
                "title": mission.get("title") or "",
                "objectives": [(text, bool(done))
                               for text, done in (mission.get("objectives") or [])],
            }
        else:
            self._log_mission = None
        self._refresh_mission_view()

    def _refresh_mission_view(self):
        """Render the best mission available without destroying stored state."""
        mission, detailed = select_mission(self._log_mission, self._mission_cache.mission)
        title = mission["title"] if mission else "No mission"
        if self._mission_title.GetLabel() != title:
            self._mission_title.SetLabel(title)
        objectives = "\n".join(mission_lines(mission, detailed=detailed))
        progress = mission_progress(mission, detailed)
        if self._mission_objectives.GetLabel() != objectives:
            self._mission_objectives.SetLabel(objectives)
        if self._mission_progress.GetLabel() != progress:
            self._mission_progress.SetLabel(progress)

    def set_participants(self, participants):
        """Replace the participant rows (realtime layer feeds this)."""
        self._participants = list(participants)
        self._refresh_participants()

    def _refresh_participants(self):
        ctrl = self._participants_list
        ctrl.DeleteAllItems()
        for row in self._participants:
            index = ctrl.InsertItem(ctrl.GetItemCount(), row.get("handle", "?"))
            ctrl.SetItem(index, 1, row.get("ship") or "-")
            ctrl.SetItem(index, 2, row.get("status", "?"))
            if row.get("ship"):
                ctrl.SetItem(index, 3, f"{(row.get('hull') or 0) * 100:.0f}")
                ctrl.SetItem(index, 4, "-")
            else:
                ctrl.SetItem(index, 3, "-")
                ctrl.SetItem(index, 4, f"{row.get('health') or 0:.0f}")
            mission = row.get("mission")
            ctrl.SetItem(index, 5, f"{mission[0]} > {mission[1]}" if mission else "-")

    def _handle_status(self, status: dict):
        state = status.get("state", "?")
        if state == "connecting":
            text = f"connecting to {status.get('target', '?')}..."
        elif state == "connected":
            text = f"connected to {status.get('target', '?')}"
        elif state == "error":
            text = f"error [{status.get('code', '?')}]: {status.get('hint') or status.get('details') or ''}"
        else:
            text = state
        self._status_text.SetLabel(text.strip())

    def _handle_frame(self, frame: dict):
        game = frame.get("game") or {}
        vehicle = (frame.get("vehicle") or {}).get("state") or {}
        actor = frame.get("actor") or {}
        vitals = actor.get("vitals") or {}
        actor_state = actor.get("state") or {}

        state_value = game.get("state")
        self._labels["game_state"].SetLabel(GAME_STATES.get(state_value, str(state_value) if state_value is not None else "-"))
        self._labels["game_mode"].SetLabel(str(game.get("game_mode") or "-"))

        self._labels["vehicle"].SetLabel(str(vehicle.get("name") or vehicle.get("class_name") or "-"))
        self._labels["hull"].SetLabel(_fmt(vehicle.get("health")))

        shields = vehicle.get("shields") or {}
        if "level" in shields:
            faces = shields.get("faces") or []
            face_text = " [" + " ".join(_fmt(face) for face in faces) + "]" if faces else ""
            self._labels["shields"].SetLabel(_fmt(shields.get("level")) + face_text)
        else:
            self._labels["shields"].SetLabel("-")

        flight = vehicle.get("flight") or {}
        instruments = flight.get("instruments") or {}
        # boost belongs to VehicleFlightInstruments, not to VehicleFlight
        boost = instruments.get("boost") or {}
        self._labels["speed"].SetLabel(_fmt(instruments.get("speed"), " m/s"))
        self._labels["altitude"].SetLabel(_fmt(instruments.get("altitude"), " m"))
        if boost:
            engaged = "ON" if boost.get("engaged") else "off"
            self._labels["boost"].SetLabel(f"{engaged} (reserves {_fmt(boost.get('reserves'))})")
        else:
            self._labels["boost"].SetLabel("-")

        self._labels["health"].SetLabel(_fmt((vitals.get("health") or {}).get("current")))
        locomotion = actor_state.get("locomotion")
        self._labels["locomotion"].SetLabel(
            LOCOMOTION.get(locomotion, str(locomotion) if locomotion is not None else "-")
        )

        self._mission_cache.update(frame)
        if self._mission_cache.mission is not None:
            self._saw_contract = True
        elif game.get("state") == "GAME_STATE_IN_GAME" and self._saw_contract:
            # Positive evidence the tracked contract ended (review item 28):
            # only now is the stored log mission dropped. Without frames
            # (telemetry off, menus, startup) nothing is wiped.
            self._log_mission = None
            self._saw_contract = False
        self._refresh_mission_view()

        sequence = (frame.get("header") or {}).get("sequence", "?")
        raw = json.dumps(frame, separators=(",", ":"), default=str)
        if len(raw) > 400:
            raw = raw[:400] + "…"
        self._append_log(f"#{sequence} {raw}")

    # -- log ------------------------------------------------------------------

    def _append_log(self, line: str):
        self._lines.append(line)
        if len(self._lines) > self._max_lines + 50:
            self._lines = self._lines[-self._max_lines:]
            self._log.SetValue("\n".join(self._lines))
        else:
            self._log.AppendText(line + "\n")

    def _clear_log(self):
        self._lines = []
        self._log.SetValue("")

    # -- controls ---------------------------------------------------------------

    def _on_toggle(self, _evt):
        if self._service is None:
            return
        if self._running:
            self._service.stop()
        else:
            self._service.start()
        self._running = self._service.is_running
        self._toggle.SetLabel("Stop telemetry" if self._running else "Start telemetry")

    def _on_close(self, _evt):
        for subscription_id in self._subs:
            self._bus.unsubscribe(subscription_id)
        self.Destroy()