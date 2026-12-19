# Record and play captures inside the app — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (the user chose inline execution). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Record the frames the app receives to timestamped captures, and play captures inside the app with pause, speed and a time bar, from the main window.

**Architecture:** `src/helpers/services/capture.py` holds the capture format and rules shared with the tools, a recorder that subscribes to the frame channel, a player thread that publishes a capture's frames on the same channel (marked `_replay`) and its state on a new playback channel, and a controller that swaps the live client for the player and back. The overlay shows `REPLAY` and holds the last frame while paused; the realtime bridge stops broadcasting the own state for replayed frames; the main window gets the controls.

**Tech Stack:** Python, wxPython (main window), the in-process message bus.

**Spec:** `docs/superpowers/specs/2026-12-19-record-play-design.md`

## Global Constraints

- Capture lines are `{"t": <unix seconds>, "frame": {...}}`, the tools' format, both ways.
- File names `captures\YYYYMMDD-HHMMSS.jsonl`; `captures\` is the repo's folder from source and the exe's folder when frozen.
- Replayed frames carry `"_replay": true`; nothing else in a frame changes, apart from contract details seeded at a cut or seek.
- Playback starts at the first `GAME_STATE_IN_GAME` frame (0 when none); speeds 1, 2, 4; no loop; the end pauses on the last frame.
- Recording is off while a capture plays; Stop returns to live telemetry only if it was running before Play.
- New bus channel `PLAYBACK_CHANNEL = "playback.status"`: `{"state": "playing"|"paused"|"stopped", "file", "position_s", "duration_s", "speed", "ended"}`.

## Review Focus

1. A capture with no in-game frame, a single frame, or blank and broken lines: playback starts at 0, never raises, and broken lines are skipped like the tool does.
2. Seeking backwards or forwards to a point without contract details: the mission still shows (seeded), and the overlay's duplicate-sequence check does not drop the frame after a seek.
3. Pausing for minutes: the overlay keeps the frozen frame with a paused `REPLAY` tag, not the "no live data" status panel; realtime still sends no own state.
4. Stop while paused, at the end, or during a seek: the player thread ends, live telemetry restarts only if it was running, and nothing more is published by the player.
5. Recording when the disk write fails (folder missing, file locked): the app keeps running and says so; no half-open file handle stays.

---

### Task 1: The capture module (format, rules, recorder, player)

**Files:** Create `src/helpers/services/capture.py`; Modify `src/helpers/core/channels.py`, `tools/replay_server.py` (import the shared logic); Test `tests/test_capture.py` (new), `tests/test_capture_roundtrip.py` (still green).

**Interfaces — Produces:** `captures_dir() -> Path`; `capture_name(now: datetime) -> str`; `load_capture(path) -> list[(t, frame)]`; `seeded_frame(records, index) -> dict` (a copy of frame `index` with the last earlier contract details when it lacks them); `first_in_game(records) -> int`; `apply_start_offset(records, start_seconds)` (the tool's, on top of `seeded_frame`); `CaptureRecorder(bus, folder=None)` with `start() -> Path`, `stop() -> (Path, int)`, `recording`, `frames`; `CapturePlayer(bus, records, name, clock=time.monotonic, wait=None)` with `play()`, `pause()`, `resume()`, `seek(seconds)`, `set_speed(x)`, `stop()`, `position()`, `duration()`; `PLAYBACK_CHANNEL`.

- [ ] Step 1: failing tests — names and folders; load skips broken lines; `seeded_frame` copies details from earlier frames and never mutates the records; `first_in_game`; the recorder writes the tools' format, ignores `_replay` frames, survives a write error; the player (fake clock) publishes from the first in-game frame, marks `_replay`, honours speed, pause, seek (seeded) and stop, pauses at the end, and publishes its state.
- [ ] Step 2: run — Expected: ImportError for `helpers.services.capture`.
- [ ] Step 3: implement; `tools/replay_server.py` imports `load_capture` and `apply_start_offset` from the module.
- [ ] Step 4: run every test file. Step 5: commit "Add the capture module: recorder, player and the rules shared with the replay tool".

### Task 2: The controller, the overlay and realtime during playback

**Files:** Modify `src/helpers/services/capture.py` (controller), `src/helpers/overlay/state.py`, `panel.py`, `overlay.py`, `src/helpers/realtime/bridge.py`; Test `tests/test_capture.py`, `tests/test_overlay.py`, `tests/test_realtime.py`.

**Interfaces — Produces:** `CaptureController(bus, service)` with `record()`, `stop_recording()`, `play(path)`, `stop_playback()`, `recording`, `playing`; `S.replay` (bool) from the frame; the panel's `REPLAY` tag (speed when not 1, `❚❚` when paused); the overlay holds the last frame while `PLAYBACK_CHANNEL` says paused; the bridge's `broadcastable(frame) -> bool`.

- [ ] Step 1: failing tests — play stops the live service and Stop restarts it only if it ran; record refused while playing; `S.replay`; the tag changes the pixels; a paused replay does not go stale; `broadcastable` is False for `_replay` frames.
- [ ] Step 2: run — Expected: ImportError/AttributeError.
- [ ] Step 3: implement. Step 4: run every test file. Step 5: commit "Keep replays out of realtime and show them on the overlay".

### Task 3: The main window controls

**Files:** Modify `src/helpers/ui/main_frame.py`, `src/gui.py` (pass the controller), `README.md`; Test `tests/test_main_window.py`.

- [ ] Step 1: failing tests — the frame has Record/Stop, Play…, pause, speed and time-bar controls wired to a fake controller; a playback state message updates the time label and the slider.
- [ ] Step 2: run. Step 3: implement; README section "Recording and playing in the app". Step 4: run every test file. Step 5: commit "Record and play captures from the main window".

### Finish

Final review by a fresh reviewer; fix what matters; merge `--ff-only` into main; remove the worktree. No push without the user's OK.
