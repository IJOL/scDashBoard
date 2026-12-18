"""Main window: connection status, key live values and a raw frame log.

All bus callbacks arrive on the bus worker thread; every UI update is
marshalled with wx.CallAfter.
"""

import json

import wx

from ..core.config_utils import ConfigManager
from ..services.telemetry_service import FRAME_CHANNEL, STATUS_CHANNEL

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
        self._create_ui()
        self._subs = [
            self._bus.subscribe(FRAME_CHANNEL, self._on_frame_message),
            self._bus.subscribe(STATUS_CHANNEL, self._on_status_message),
        ]
        self.Bind(wx.EVT_CLOSE, self._on_close)

    # -- UI construction ----------------------------------------------------

    def _create_ui(self):
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        self._status_text = wx.StaticText(panel, label="not connected")
        sizer.Add(self._status_text, 0, wx.ALL, 8)

        values = wx.StaticBoxSizer(wx.VERTICAL, panel, "Live values")
        grid = wx.FlexGridSizer(cols=2, vgap=4, hgap=12)
        self._labels: dict[str, wx.StaticText] = {}
        for key, label in VALUE_FIELDS:
            grid.Add(wx.StaticText(panel, label=label + ":"), 0, wx.ALIGN_CENTER_VERTICAL)
            self._labels[key] = wx.StaticText(panel, label="-")
            grid.Add(self._labels[key], 0)
        values.Add(grid, 0, wx.ALL, 8)
        sizer.Add(values, 0, wx.EXPAND | wx.ALL, 4)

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