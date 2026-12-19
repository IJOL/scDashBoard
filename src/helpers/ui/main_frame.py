"""Main window: connection status, key live values, a raw frame log, and
recording and playing captures.

All bus callbacks arrive on the bus worker thread; every UI update is
marshalled with wx.CallAfter.

2026-12-19 (user): record and play captures inside the app, from this
window: Record/Stop, Play..., pause, speed 1x/2x/4x and a time bar. The
controls drive a helpers.services.capture.CaptureController; the player's
state comes back on PLAYBACK_CHANNEL.
"""

import json
import threading
from pathlib import Path

import wx

from ..core.channels import (
    FRAME_CHANNEL,
    GAMELOG_MISSION_CHANNEL,
    PARTICIPANTS_CHANNEL,
    PLAYBACK_CHANNEL,
    STATUS_CHANNEL,
)
from ..services.capture import REPLAY_KEY, SPEEDS, captures_dir, load_capture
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


SLIDER_STEPS = 1000        # the time bar's resolution
CAPTURE_REFRESH_MS = 500   # how often the recording line is refreshed


def format_clock(seconds) -> str:
    """m:ss, or h:mm:ss past one hour."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def slider_value(position, duration) -> int:
    """The time bar's value for a position in a capture of `duration` seconds."""
    if duration <= 0:
        return 0
    return max(0, min(SLIDER_STEPS, round(position / duration * SLIDER_STEPS)))


def slider_seconds(value, duration) -> float:
    """The position in seconds the time bar's value stands for."""
    return duration * value / SLIDER_STEPS if duration > 0 else 0.0


def playback_text(status) -> str:
    """The playback line: file, position / duration, the speed when it is not
    1x, and whether the capture is paused or ended."""
    text = (f"{status.get('file') or '?'}  {format_clock(status.get('position_s') or 0)}"
            f" / {format_clock(status.get('duration_s') or 0)}")
    speed = float(status.get("speed") or 1.0)
    if speed != 1:
        text += f"  {speed:g}\u00d7"
    if status.get("ended"):
        text += "  ended"
    elif status.get("state") == "paused":
        text += "  paused"
    return text


def _fmt(value, suffix=""):
    if value is None:
        return "-"
    if isinstance(value, (int, float)) and abs(value) >= NO_DATA_FLOAT:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}{suffix}"
    return f"{value}{suffix}"


RECORD_LABEL = "\u25cf Record"
STOP_RECORD_LABEL = "\u25a0 Stop recording"
PAUSE_LABEL = "Pause"
RESUME_LABEL = "\u25b6 Resume"


class MainFrame(wx.Frame):
    def __init__(self, bus, config: ConfigManager | None = None, service=None, captures=None):
        from version import VERSION

        super().__init__(None, title=f"scDashBoard {VERSION}", size=(860, 700))
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._service = service
        self._running = bool(service.is_running) if service is not None else False
        self._captures = captures      # helpers.services.capture.CaptureController
        self._playback = None          # the player's latest state while a capture plays
        self._dragging = False         # the time bar is under the mouse
        self._held_value = None        # where the held time bar was put, seeked on release
        self._was_recording = False
        self._loading_capture = False  # a capture is being read off the thread
        self._lines: list[str] = []
        self._max_lines = int(self._config.get("ui.frame_log_max_lines", 200))
        self._mission_cache = MissionCache()
        self._replay_missions = None  # a capture's own mission cache while it plays
        self._log_mission = None  # Game.log objective list, when available
        self._saw_contract = False  # a tracked contract was seen this session
        self._participants: list[dict] = []
        self._create_ui()
        self._subs = [
            self._bus.subscribe(FRAME_CHANNEL, self._on_frame_message),
            self._bus.subscribe(STATUS_CHANNEL, self._on_status_message),
            self._bus.subscribe(PARTICIPANTS_CHANNEL, self._on_participants_message),
            self._bus.subscribe(GAMELOG_MISSION_CHANNEL, self._on_mission_message),
            self._bus.subscribe(PLAYBACK_CHANNEL, self._on_playback_message),
        ]
        # The recording line (frame count, a write the disk refused) is read
        # from the recorder on a timer, not on every frame.
        self._capture_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda _evt: self._refresh_capture(), self._capture_timer)
        self._capture_timer.Start(CAPTURE_REFRESH_MS)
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

        sizer.Add(self._create_capture_controls(panel), 0, wx.EXPAND | wx.ALL, 4)
        panel.SetSizer(sizer)
        self._sync_capture_controls()

    def _create_capture_controls(self, panel):
        """Record, Play..., pause, speed, Stop and the time bar."""
        box = wx.StaticBox(panel, label="Captures")
        sizer = wx.StaticBoxSizer(box, wx.VERTICAL)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self._record = wx.Button(box, label=RECORD_LABEL)
        self._record.Bind(wx.EVT_BUTTON, self._on_record)
        self._play = wx.Button(box, label="\u25b6 Play\u2026")
        self._play.Bind(wx.EVT_BUTTON, self._on_play)
        self._pause = wx.Button(box, label=PAUSE_LABEL)
        self._pause.Bind(wx.EVT_BUTTON, self._on_pause)
        self._speed = wx.Choice(box, choices=[f"{speed:g}\u00d7" for speed in SPEEDS])
        self._speed.SetSelection(0)
        self._speed.Bind(wx.EVT_CHOICE, self._on_speed)
        self._stop_play = wx.Button(box, label="\u25a0 Stop")
        self._stop_play.Bind(wx.EVT_BUTTON, self._on_stop_playback)
        for control in (self._record, self._play, self._pause, self._speed, self._stop_play):
            row.Add(control, 0, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 6)
        self._capture_text = wx.StaticText(box, label="")
        row.Add(self._capture_text, 1, wx.LEFT | wx.ALIGN_CENTER_VERTICAL, 6)
        sizer.Add(row, 0, wx.EXPAND | wx.ALL, 6)
        bar = wx.BoxSizer(wx.HORIZONTAL)
        self._slider = wx.Slider(box, value=0, minValue=0, maxValue=SLIDER_STEPS)
        # Every scroll step (thumb drag, a click on the track, a key, the
        # wheel) holds the bar where it was put; the seek happens when the
        # scroll ends. A playback state landing in between must not move it
        # back (final review: track clicks were lost while playing).
        for event in (wx.EVT_SCROLL_THUMBTRACK, wx.EVT_SCROLL_LINEUP, wx.EVT_SCROLL_LINEDOWN,
                      wx.EVT_SCROLL_PAGEUP, wx.EVT_SCROLL_PAGEDOWN, wx.EVT_SCROLL_TOP,
                      wx.EVT_SCROLL_BOTTOM):
            self._slider.Bind(event, self._on_drag)
        self._slider.Bind(wx.EVT_SCROLL_CHANGED, self._on_seek)
        bar.Add(self._slider, 1, wx.RIGHT | wx.ALIGN_CENTER_VERTICAL, 8)
        self._time_text = wx.StaticText(box, label="")
        bar.Add(self._time_text, 0, wx.ALIGN_CENTER_VERTICAL)
        sizer.Add(bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        return sizer

    # -- bus callbacks (worker thread → wx main thread) ----------------------

    def _on_frame_message(self, message):
        wx.CallAfter(self._handle_frame, message.content)

    def _on_status_message(self, message):
        wx.CallAfter(self._handle_status, message.content)

    def _on_participants_message(self, message):
        wx.CallAfter(self.set_participants, message.content)

    def _on_mission_message(self, message):
        wx.CallAfter(self.set_log_mission, message.content)

    def _on_playback_message(self, message):
        wx.CallAfter(self._handle_playback, message.content)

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
        """Render the best mission available without destroying stored state.
        While a capture plays, its mission; the live one comes back on Stop."""
        if self._replay_missions is not None:
            mission, detailed = self._replay_missions.mission, False
        else:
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

        if frame.get(REPLAY_KEY):
            # A capture playing: its own mission cache, so a replay never
            # leaves its contract in the live one nor drops the Game.log list.
            if self._replay_missions is None:
                self._replay_missions = MissionCache()
            self._replay_missions.update(frame)
        else:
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

    # -- captures ---------------------------------------------------------------

    def _player(self):
        return self._captures.player if self._captures is not None else None

    def _sync_capture_controls(self):
        """Enable what applies: recording and the telemetry switch while no
        capture plays, the playback controls while one does."""
        captures = self._captures
        playing = bool(captures is not None and captures.playing)
        recording = bool(captures is not None and captures.recording)
        # A capture being read off the thread holds Record and Play out: a
        # second Play during the load is dropped, and a recording started
        # during it would end with no Saved line (review item 60).
        loading = self._loading_capture
        playback = self._playback or {}
        self._record.SetLabel(STOP_RECORD_LABEL if recording else RECORD_LABEL)
        self._record.Enable(captures is not None and not playing and not loading)
        self._play.Enable(captures is not None and not loading)
        self._pause.SetLabel(RESUME_LABEL if playback.get("state") == "paused" else PAUSE_LABEL)
        # At the end Resume has nothing to play: the time bar seeks back first.
        self._pause.Enable(playing and not playback.get("ended"))
        for control in (self._speed, self._stop_play, self._slider):
            control.Enable(playing)
        self._toggle.Enable(self._service is not None and not playing)
        if self._service is not None:
            self._running = bool(self._service.is_running)
            self._toggle.SetLabel("Stop telemetry" if self._running else "Start telemetry")

    def _on_record(self, _evt):
        if self._captures is None:
            return
        if self._captures.recording:
            path, frames = self._captures.stop_recording()
            label = f"Saved {Path(path).name} ({frames} frames)"
            if self._captures.recorder.error:
                # The last buffered lines never reached the disk (item 52).
                label += f", last write failed: {self._captures.recorder.error}"
            self._capture_text.SetLabel(label)
        else:
            try:
                path = self._captures.record()
            except (OSError, RuntimeError) as exc:
                self._capture_text.SetLabel(f"Cannot record: {exc}")
            else:
                self._capture_text.SetLabel(f"Recording {Path(path).name}")
        self._was_recording = self._captures.recording
        self._sync_capture_controls()

    def _refresh_capture(self):
        """The recording line, on a timer: the frame count, or the error when
        the disk stopped the recording."""
        if self._captures is None or self._loading_capture:
            return  # the Loading line must not be overwritten (item 60)
        recorder = self._captures.recorder
        if self._captures.recording:
            self._was_recording = True
            text = f"Recording {Path(recorder.path).name}  {recorder.frames} frames"
            if self._capture_text.GetLabel() != text:
                self._capture_text.SetLabel(text)
        elif self._was_recording:
            self._was_recording = False
            if recorder.error:
                self._capture_text.SetLabel(f"Recording stopped: {recorder.error}")
            self._sync_capture_controls()

    def _on_play(self, _evt):
        folder = captures_dir()
        with wx.FileDialog(self, "Play a capture", defaultDir=str(folder) if folder.is_dir() else "",
                           wildcard="Captures (*.jsonl)|*.jsonl|All files (*.*)|*.*",
                           style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return
            path = Path(dialog.GetPath())
        self._play_file(path)

    def _play_file(self, path):
        """Play `path` instead of the live telemetry (a recording in progress ends).

        The file is loaded in a worker thread: parsing a 66 MiB capture takes
        about a second on the wx main thread, which also draws the overlay
        (review item 53). The refusal rules (unreadable, not text, no frames)
        are validated in the worker, before anything changes."""
        if self._captures is None or self._loading_capture:
            return
        self._loading_capture = True
        self._capture_text.SetLabel(f"Loading {Path(path).name}...")
        self._sync_capture_controls()
        threading.Thread(target=self._load_capture_worker, args=(path,), daemon=True).start()

    def _load_capture_worker(self, path):
        try:
            records = load_capture(path)
        except Exception as exc:  # anything unreadable, even exotic (item 59):
            # a worker that dies here would leave the window loading forever
            # and every later Play ignored.
            wx.CallAfter(self._fail_capture_load, path, exc)
            return
        if not records:
            wx.CallAfter(self._fail_capture_load, path, ValueError(f"no frames in {Path(path).name}"))
            return
        wx.CallAfter(self._finish_capture_load, path, records)

    def _fail_capture_load(self, path, exc):
        self._loading_capture = False
        self._capture_text.SetLabel(f"Cannot play {Path(path).name}: {exc}")
        self._sync_capture_controls()

    def _finish_capture_load(self, path, records):
        """On the wx main thread, once the load finished."""
        self._loading_capture = False
        # The recording state is read now, not at click time: a recording
        # started during the load ends here, and its Saved line shows (60).
        # A recording the disk stopped during the load has already gone:
        # _was_recording keeps its place until the end is reported (66).
        was_recording = self._captures.recording or self._was_recording
        try:
            self._captures.play_records(records, Path(path).name)
        except (OSError, ValueError) as exc:
            self._capture_text.SetLabel(f"Cannot play {Path(path).name}: {exc}")
            self._sync_capture_controls()
            return
        if was_recording:
            recorder = self._captures.recorder
            label = f"Saved {Path(recorder.path).name} ({recorder.frames} frames)"
            if recorder.error:
                # The last buffered lines never reached the disk (item 52).
                label += f", last write failed: {recorder.error}"
            self._capture_text.SetLabel(label)
        else:
            # Nothing was recording: the Loading line must not stay on for
            # the whole playback (item 68).
            self._capture_text.SetLabel("")
        self._was_recording = False
        self._playback = None
        self._speed.SetSelection(0)
        self._time_text.SetLabel(Path(path).name)
        self._sync_capture_controls()

    def _on_pause(self, _evt):
        player = self._player()
        if player is None:
            return
        if (self._playback or {}).get("state") == "paused":
            player.resume()
        else:
            player.pause()

    def _on_speed(self, _evt):
        player = self._player()
        if player is not None:
            player.set_speed(SPEEDS[max(0, self._speed.GetSelection())])

    def _on_drag(self, evt):
        self._dragging = True
        self._held_value = evt.GetPosition()
        evt.Skip()

    def _on_seek(self, evt=None):
        self._dragging = False
        player = self._player()
        if player is not None:
            duration = float((self._playback or {}).get("duration_s") or 0.0)
            value = self._held_value if self._held_value is not None else self._slider.GetValue()
            player.seek(slider_seconds(value, duration))
        self._held_value = None
        if evt is not None:
            evt.Skip()

    def _on_stop_playback(self, _evt):
        if self._captures is None:
            return
        self._captures.stop_playback()
        self._clear_playback()

    def _clear_playback(self):
        self._playback = None
        self._dragging = False
        self._held_value = None
        self._time_text.SetLabel("")
        self._slider.SetValue(0)
        if self._replay_missions is not None:
            self._replay_missions = None  # the live mission and the Game.log list come back
            self._refresh_mission_view()
        self._sync_capture_controls()

    def _handle_playback(self, status: dict):
        """The player's state: the time line, the time bar (never under the
        mouse) and the controls."""
        if status.get("state") == "stopped":
            # A player that ended; when another capture already plays, its
            # own state follows and the controls stay on.
            self._clear_playback()
            return
        self._playback = status
        self._time_text.SetLabel(playback_text(status))
        if not self._dragging:
            self._slider.SetValue(slider_value(status.get("position_s") or 0.0, status.get("duration_s") or 0.0))
        speed = float(status.get("speed") or 1.0)
        if speed in SPEEDS and self._speed.GetSelection() != SPEEDS.index(speed):
            self._speed.SetSelection(SPEEDS.index(speed))
        self._sync_capture_controls()

    def _on_close(self, _evt):
        self._capture_timer.Stop()
        for subscription_id in self._subs:
            self._bus.unsubscribe(subscription_id)
        self.Destroy()