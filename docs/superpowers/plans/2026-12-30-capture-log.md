# The Game.log in the captures: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a capture keeps the helmet, the contracts, the mission, the log's events and each `/showlocation`, and gives them back when it is played.

**Architecture:** the recorder writes lines of their own beside the frames. The loader gives them apart from the frames, so whoever reads frames does not change. The player keeps the state (`seen`) for whoever asks, and publishes events and readings on their usual channels with the replay mark.

**Tech Stack:** Python 3.12, wxPython; the tests are plain scripts with `check(name, cond, detail)`, ending in `FAILURES: none`.

**Spec:** `docs/superpowers/specs/2026-12-30-capture-log-design.md`

## Global Constraints

- Work only in `C:\Users\nacho\git\scDashBoard-worktrees\capture-log`; main's `.venv\Scripts\python.exe` runs everything.
- Frame lines stay as they are; `load_capture(path)` goes on returning `[(t, frame)]`.
- Nothing played reaches the group or `turns.json`. Nothing of a capture is sent or logged.
- Text and commits in English. After each commit, `git rebase main`.

## Review Focus

1. A capture cut by a crash, or a line with the wrong types: that line is skipped, the rest plays. (Task 2)
2. Jumping back along the time bar: a later helmet or position does not stay on the screen. (Task 2, 3)
3. Stop in the middle: the live helmet, mission and position come back, not the played ones. (Task 3)
4. The Game.log reader switched on or off while recording: the recording goes on. (Task 1)
5. `I AM HERE` during a replay: it would teach a turn from another moment. It is not offered. (Task 3)

---

### Task 1: The recorder writes them

**Files:** modify `src/helpers/services/capture.py`, `src/helpers/gamelog/service.py`, `src/helpers/core/app_services.py`, `src/gui.py`; test `tests/test_capture.py`, `tests/test_gamelog.py`

**Interfaces, produced:**
- `GameLogService.seen(now=None)` also has `"mission"`: the last snapshot that was published, or None.
- `CaptureRecorder.log`: a callable giving `seen()` or None; `lambda: None` at first.
- `CaptureController.hears(log)`: sets it.
- `AppServices.live_log()`: today's `_log_says` body.
- Lines: `{"t", "seen": {...}}`, `{"t", "log": {"kind", "text"}}`, `{"t", "point": [x, y, z]}`.

- [ ] **Step 1: Failing tests**, with `FakeBus` and a clock that is set by hand:
  - after `start()` and one frame, a `seen` line equal to what `log()` gives; none when it gives None
  - the same `seen` again writes nothing; a changed one writes a line; `log` is asked at most once a second
  - `GAMELOG_CHANNEL {"kind": "kill", "text": "A"}` writes `{"t": clock, "log": {"kind": "kill", "text": "A"}}`
  - `POINT_CHANNEL {"at": 50.0, "point": (1.0, 2.0, 3.0)}` writes `{"t": 50.0, "point": [1.0, 2.0, 3.0]}`
  - content with `_replay` writes nothing on any channel; after `stop()` nothing is written and no subscription is left
  - `frames` counts frames only
  - `log()` that turns to None, or raises, half way: frames go on being written
  - `test_gamelog.py`: `seen()["mission"]` is the published snapshot, on the priming poll too
- [ ] **Step 2:** `.venv\Scripts\python.exe tests\test_capture.py` and `test_gamelog.py`: the new checks FAIL
- [ ] **Step 3: Implement.** One `_write(entry)` holds today's lock, error and close handling; all lines go through it. `gui.py` calls `captures.hears(services.live_log)` after building the services.
- [ ] **Step 4:** both files end in `FAILURES: none`
- [ ] **Step 5:** commit `Record what the Game.log says, and the showlocations, in the captures`

### Task 2: The player gives them back

**Files:** modify `src/helpers/services/capture.py`, `src/helpers/ui/captures_page.py:329`, `src/helpers/core/app_services.py`; test `tests/test_capture.py`, `tests/test_captures_page.py`, `tests/test_app_services.py`

**Interfaces, produced:**
- `class Capture(NamedTuple): records: list; says: list`, with `says` as `(t, kind, value)` sorted by `t`, kind one of `"seen"`, `"log"`, `"point"`.
- `read_capture(path) -> Capture`; `load_capture(path)` is `read_capture(path).records`.
- `CapturePlayer(bus, records, name, says=())`, with the property `seen`: the state at this moment, or None.
- `CaptureController.play_records(records, name, says=())`; `CaptureController.seen`: the player's, or None.
- `AppServices._log_says()`: `captures.seen` while `captures.playing`, else `live_log()`.
- Published, all with `_replay: True`: the event on `GAMELOG_CHANNEL`; `{"mission": snapshot or None}` on `GAMELOG_MISSION_CHANNEL` when it changes and after every jump; `{"at", "point"}` on `POINT_CHANNEL`, and `{"point": None}` after every jump, which means forget it.

- [ ] **Step 1: Failing tests:**
  - `read_capture` splits a mixed file; `load_capture` of it gives only the frames, with no warning
  - skipped, and the rest kept: `"seen"` that is a list, `"log"` without text, `"point"` with two numbers or a NaN, a half-written last line
  - an old capture gives `says == []` and `seen` None
  - playing past an event publishes it once, after the frame it follows
  - from the first in-game frame: `seen` is the last one at or before it
  - a jump forward: the last `seen` before it, and no event or point that was jumped over; a jump back: the earlier `seen`, and `{"point": None}`
  - `_log_says()` gives the capture's while it plays and the live one after Stop
- [ ] **Step 2:** run the three files: FAIL
- [ ] **Step 3: Implement.** Advancing from frame `a` to `b` gives what has `a.t < t <= b.t`; a seeded publish finds the `seen` with `bisect`. `captures_page` loads with `read_capture` and hands `says` on.
- [ ] **Step 4:** the three files end in `FAILURES: none`; so do `test_capture_roundtrip.py` and `test_contract_details.py`
- [ ] **Step 5:** commit `Play back what the Game.log said and the showlocations of a capture`

### Task 3: The screens show them, and only them

**Files:** modify `src/helpers/overlay/overlay.py`, `src/helpers/overlay/whereabouts.py`, `src/helpers/overlay/map_hand.py`, `src/helpers/core/app_services.py:314`, `src/helpers/ui/status_page.py:210-240`, `src/helpers/web/state.py:372`, `src/helpers/web/panel.py:266`, `src/helpers/web/planet.py`; test `tests/test_overlay_map.py`, `tests/test_status_page.py`, `tests/test_web_state.py`, `tests/agent_web_panel.py`, `tests/test_app_services.py`

**Interfaces, produced:**
- `whereabouts.Known`: today's `planet._Known`, moved, so both use it.
- `Whereabouts.heard(reading)` with `point` None forgets the reading.
- `Overlay.add_event(kind, text, replay=False)`: to the replay's tracker when True.

- [ ] **Step 1: Failing tests:**
  - overlay: during a replay `S.helmet` is the capture's; a played event shows in the replay and not after Stop
  - overlay: a played reading puts my mark there; after Stop the live reading is back; `Turns.learn` is never called during a replay, and no `map_here` button is offered
  - STATUS: while a capture plays a live event is not listed and a played one is; the played mission shows; after Stop the live mission is back, also when it changed meanwhile
  - web state: during a replay the helmet and the objectives are the capture's; with an old capture there are none, as today
  - web panel: a played reading moves the mark of the map and does not answer a *Locate me* that is waiting; after Stop the live one is back
- [ ] **Step 2:** run the five files: FAIL
- [ ] **Step 3: Implement.** Two `Whereabouts` in the overlay and two in `PlanetMap`, one live and one for the replay (with `Known`), chosen by the frame's mark. `overlay.py:644` and `state.py:372` ask `_log()` during a replay too: it answers with the capture's.
- [ ] **Step 4:** the five files end in `FAILURES: none`
- [ ] **Step 5:** commit `Show the helmet, the events and the spot of a capture while it plays`

### Task 4: Said, and tried whole

**Files:** modify `docs/GUIDE.md` (captures), `docs/TODO.md`, `docs/live-session.md`; look at `tools/flight/*.py`, `tools/replay_server.py`

- [ ] **Step 1:** the guide says what a capture keeps, that it may have other players' names, and that it stays on the PC; the live session gets: record, take the helmet off and on, `/showlocation`, play it.
- [ ] **Step 2:** `tools/flight/review.py`, `no_actor.py` and `replay_server.py` open a capture with the new lines without failing.
- [ ] **Step 3:** `tools/dev/run-suite-parallel.sh <this worktree> <scratch folder>`: no file fails
- [ ] **Step 4:** commit `Say what a capture keeps`

Then a fresh review, one pass of fixes, `git rebase main` and `git merge --ff-only`.
