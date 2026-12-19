r"""Regression tests for the main window: its pure helpers, and the capture
controls wired to a fake controller (a wx App and a window that is never shown).

Run from the project root:  .venv\Scripts\python.exe tests\test_main_window.py
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from helpers.ui.main_frame import mission_lines, mission_progress, select_mission  # noqa: E402

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    # Labels carry symbols (the record dot, x for speed); a redirected
    # Windows console encodes cp1252 and would raise on them.
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


telemetry_mission = {
    "title": "A Chance to Impress",
    "objectives": [("done", True)] * 3 + [("Go to Glaciem Ring", False)],
    "total": 4,
}
check("completed placeholders collapse to one count line",
      mission_lines(telemetry_mission) == ["3 done", "[ ] Go to Glaciem Ring"])
check("detailed list keeps every real text",
      mission_lines({"title": "T", "objectives": [("A", True), ("B", False)]}, detailed=True)
      == ["[x] A", "[ ] B"])
check("no mission, no lines", mission_lines(None) == [] and mission_lines({}) == [])
check("open only", mission_lines({"objectives": [("Go", False)]}) == ["[ ] Go"])
check("progress uses the game total for telemetry missions",
      mission_progress({"objectives": [("done", True)] * 3 + [("Go", False)], "total": 5}) == "3/5")
check("progress uses the list length for detailed log missions",
      mission_progress({"objectives": [("a", True), ("b", False)]}, detailed=True) == "1/2")
check("no mission, no progress", mission_progress(None) == "")

log_mission = {"title": "Cease and Desist", "objectives": [("A", True), ("B", False)]}
telemetry_same = {"title": "Cease and Desist", "objectives": [("done", True), ("B", False)], "total": 2}
telemetry_other = {"title": "Other Contract", "objectives": [("done", True)], "total": 1}
check("the log mission shows when telemetry has nothing (review item 28)",
      select_mission(log_mission, None) == (log_mission, True))
check("same title: the log list wins", select_mission(log_mission, telemetry_same) == (log_mission, True))
check("disagreeing titles: the tracked contract wins (review item 29)",
      select_mission(log_mission, telemetry_other) == (telemetry_other, False))
check("no log: telemetry", select_mission(None, telemetry_same) == (telemetry_same, False))
check("nothing: no mission", select_mission(None, None) == (None, False))

# Recording and playing captures from the main window ----------------------------
# 2026-12-19 (user): record and play captures inside the app, from the main
# window: Record/Stop, Play..., pause, speed 1x/2x/4x and a time bar.
from helpers.ui.main_frame import (  # noqa: E402
    SLIDER_STEPS,
    format_clock,
    playback_text,
    slider_seconds,
    slider_value,
)

check("the clock shows minutes and seconds", format_clock(0) == "0:00" and format_clock(83) == "1:23")
check("the clock shows hours past one hour", format_clock(3725) == "1:02:05")
check("the clock never goes negative", format_clock(-4) == "0:00")
check("the time bar maps the position over the duration",
      slider_value(30, 120) == SLIDER_STEPS // 4 and slider_value(0, 0) == 0 and slider_value(200, 120) == SLIDER_STEPS)
check("the time bar maps back to seconds", slider_seconds(SLIDER_STEPS // 4, 120) == 30.0
      and slider_seconds(500, 0) == 0.0)
STATUS = {"state": "playing", "file": "a.jsonl", "position_s": 83.0, "duration_s": 1308.0, "speed": 1.0, "ended": False}
check("the playback line names the file and the time", playback_text(STATUS) == "a.jsonl  1:23 / 21:48")
check("it adds the speed when it is not 1x, and the pause",
      playback_text(dict(STATUS, state="paused", speed=2.0)) == "a.jsonl  1:23 / 21:48  2\u00d7  paused")
check("it says when the capture ended", playback_text(dict(STATUS, state="paused", ended=True)).endswith("  ended"))

import types  # noqa: E402

import wx  # noqa: E402

from helpers.core.message_bus import MessageBus  # noqa: E402
from helpers.ui.main_frame import MainFrame  # noqa: E402


class FakeConfig:
    def get(self, path, default=None):
        return default


class FakeService:
    def __init__(self, running):
        self.is_running = running

    def start(self):
        self.is_running = True

    def stop(self):
        self.is_running = False


class FakePlayer:
    def __init__(self, calls):
        self.calls = calls

    def pause(self):
        self.calls.append("pause")

    def resume(self):
        self.calls.append("resume")

    def set_speed(self, speed):
        self.calls.append(("speed", speed))

    def seek(self, seconds):
        self.calls.append(("seek", seconds))


class FakeCaptures:
    """The capture controller as the window sees it."""

    def __init__(self, service):
        self.calls = []
        self.service = service
        self.recording = self.playing = False
        self.player = None
        self.recorder = types.SimpleNamespace(path=None, frames=0, error=None)

    def record(self):
        self.calls.append("record")
        self.recording = True
        self.recorder.path, self.recorder.frames, self.recorder.error = Path("20261219-201500.jsonl"), 0, None
        return self.recorder.path

    def stop_recording(self):
        self.calls.append("stop_recording")
        self.recording = False
        return self.recorder.path, self.recorder.frames

    def play(self, path):
        self.calls.append(("play", Path(path).name))
        self.recording = False
        self.playing = True
        self.service.stop()
        self.player = FakePlayer(self.calls)
        return self.player

    def stop_playback(self):
        self.calls.append("stop_playback")
        self.playing = False
        self.player = None
        self.service.start()


app = wx.App(False)
service = FakeService(running=True)
captures = FakeCaptures(service)
window = MainFrame(MessageBus(), FakeConfig(), service, captures=captures)
try:
    check("at first Record and Play are on, the playback controls are off",
          window._record.IsEnabled() and window._play.IsEnabled()
          and not any(c.IsEnabled() for c in (window._pause, window._speed, window._stop_play, window._slider)))
    window._on_record(None)
    check("Record starts a recording and offers to stop it",
          captures.calls[-1] == "record" and "Stop" in window._record.GetLabel()
          and "20261219-201500.jsonl" in window._capture_text.GetLabel(), window._capture_text.GetLabel())
    captures.recorder.frames = 42
    window._refresh_capture()
    check("the frame count shows while recording", "42" in window._capture_text.GetLabel(), window._capture_text.GetLabel())
    captures.recording, captures.recorder.error = False, "No space left on device"
    window._refresh_capture()
    check("a recording the disk stopped says so and offers Record again",
          "No space left on device" in window._capture_text.GetLabel() and "Stop" not in window._record.GetLabel(),
          (window._capture_text.GetLabel(), window._record.GetLabel()))

    window._play_file(Path("x.jsonl"))
    check("Play hands the capture to the controller", ("play", "x.jsonl") in captures.calls)
    check("while playing the playback controls are on, Record and the telemetry switch off",
          all(c.IsEnabled() for c in (window._pause, window._speed, window._stop_play, window._slider))
          and not window._record.IsEnabled() and not window._toggle.IsEnabled())
    window._handle_playback({"state": "playing", "file": "x.jsonl", "position_s": 30.0, "duration_s": 120.0,
                             "speed": 1.0, "ended": False})
    check("a playback state moves the time bar and the time line",
          window._slider.GetValue() == SLIDER_STEPS // 4 and window._time_text.GetLabel() == "x.jsonl  0:30 / 2:00",
          (window._slider.GetValue(), window._time_text.GetLabel()))
    window._on_pause(None)
    check("Pause pauses", captures.calls[-1] == "pause")
    window._handle_playback({"state": "paused", "file": "x.jsonl", "position_s": 30.0, "duration_s": 120.0,
                             "speed": 1.0, "ended": False})
    check("paused, the button resumes", "Resume" in window._pause.GetLabel(), window._pause.GetLabel())
    window._on_pause(None)
    check("Resume resumes", captures.calls[-1] == "resume")
    window._speed.SetSelection(2)
    window._on_speed(None)
    check("the speed choice sets 4x", captures.calls[-1] == ("speed", 4.0))
    window._slider.SetValue(SLIDER_STEPS // 2)
    window._on_seek(None)
    check("letting go of the time bar seeks there", captures.calls[-1] == ("seek", 60.0), captures.calls[-1])
    window._dragging = True
    window._handle_playback({"state": "playing", "file": "x.jsonl", "position_s": 90.0, "duration_s": 120.0,
                             "speed": 1.0, "ended": False})
    check("a playback state never moves the time bar under the mouse", window._slider.GetValue() == SLIDER_STEPS // 2)
    window._dragging = False
    window._handle_playback({"state": "paused", "file": "x.jsonl", "position_s": 120.0, "duration_s": 120.0,
                             "speed": 1.0, "ended": True})
    check("at the end Resume is off until the time bar moves back", not window._pause.IsEnabled())
    window._on_stop_playback(None)
    check("Stop ends the playback and puts the controls back",
          captures.calls[-1] == "stop_playback" and window._record.IsEnabled() and window._toggle.IsEnabled()
          and not any(c.IsEnabled() for c in (window._pause, window._speed, window._stop_play, window._slider)))
    check("the telemetry switch follows the service after Stop", window._toggle.GetLabel() == "Stop telemetry",
          window._toggle.GetLabel())
finally:
    window.Destroy()

print()
if failures:
    print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
    sys.exit(1)
print("FAILURES: none")