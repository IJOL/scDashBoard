# The main menu without alarms, and five fixes — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the overlay treats the main menu and the loading screen as normal
phases (no PILOT DOWN, `LIVE · MENU` instead of `local_shard`), the group sees
MENU / LOADING, STATUS loses ME, the version shows one `v`, the app has a
taskbar identity of its own, and the overlay drag works without the window's
mouse messages.

**Architecture:** the phase comes from `game.state` in `helpers.overlay.state`
and travels on the PanelState; the panel, the payload and the STATUS page read
it. The overlay adds the install name to the state on each tick and polls the
mouse faster while grabbed. Everything is plain functions or small methods on
the existing classes.

**Tech Stack:** Python 3.12, wxPython 4.4, ctypes (Win32), GDI+ canvas,
wxhud; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-21-menu-state-and-fixes-design.md`

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\menu-state`, branch `menu-state`; absolute paths, `git -C`.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py` from the worktree; a file passes when its last line is `FAILURES: none`. Whole suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite.sh <worktree> <out dir>`.
- Never show a window, never move the real cursor, never write through wx SaveFile in tests.
- Commit messages in English, no task or item numbers; end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Rebase onto `main` after every commit.
- UI text in English; the separator in `LIVE · MENU` is ` \u00b7 ` as in the window title.

## Review Focus

1. The game in front holding the mouse (raw input): only the user can check the drag there; the poll path must not depend on any window message. (Task 6 tests a drag with no message at all.)
2. Leaving the PU: 9 FRONT_END frames still carry the actor with health 100; the phase must win (menu look, no own block). (Task 3 test "the menu phase wins over an actor that is still there".)
3. Dying, then quitting to the menu before the respawn: the dead flag must not survive into the menu or into the next session's first actor-less in-game frame. (Task 3 test "a game-state change clears the vitals cache".)
4. A peer on v0.1.2 at the menu still sends DOWN with `game_mode` SC_Frontend: its row keeps DOWN and the MENU tag (the tag is dropped only next to a MENU or LOADING status). (Task 4 test.)
5. The mode button (½ / 1×) is still a window-message click: over the game it may not respond; the poll must never turn a click on it into a drag. (Task 6 test "a press on the mode button does not start a drag from the poll".)

---

### Task 1: One v in the version

**Files:**
- Modify: `src/helpers/ui/view_text.py` (add `version_label`)
- Modify: `src/helpers/ui/main_window.py:154-160` (`_subtitle`)
- Modify: `src/helpers/ui/settings_page.py:162` (the version line)
- Test: `tests/test_view_text.py`, `tests/test_main_window.py`, `tests/test_settings_page.py`

**Interfaces:**
- Produces: `version_label(version: str) -> str` — `"v"` + the version without its leading `v`/`V`; an empty version stays `""`.

- [ ] **Step 1: failing tests**
  - `test_view_text.py`: `version_label("v0.1.2-a70692e-quartz") == "v0.1.2-a70692e-quartz"`, `version_label("1.2.3") == "v1.2.3"`, `version_label("V1.2.3") == "v1.2.3"`, `version_label("") == ""`.
  - `test_main_window.py`: a second window built with `"v1.2.3"` has the subtitle `"v1.2.3 \u00b7 LIVE"` (the existing `"1.2.3"` checks stay).
  - `test_settings_page.py`: the APPLICATION line is exactly `"scDashBoard v1.2.3"` for `"1.2.3"` and for `"v1.2.3"` (replace the loose `"1.2.3" in t` check).
- [ ] **Step 2: run the three files** — Expected: FAIL (ImportError for `version_label`; `vv1.2.3`).
- [ ] **Step 3: implement** `version_label`; `_subtitle` and the settings line use it.
- [ ] **Step 4: run the three files** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Show the version with one v in the title and in SETTINGS"; rebase onto main.

### Task 2: STATUS without ME

**Files:**
- Modify: `src/helpers/ui/status_page.py` (drop `_build_me`, `_refresh_me`, `NO_DATA`, the ME widgets; docstring: POWER, MISSION + EVENTS and GROUP)
- Modify: `README.md` (the STATUS paragraph: no ME; where you are stays in the title)
- Test: `tests/test_status_page.py`

**Interfaces:**
- Keeps: `StatusPage.game_mode` (the window title reads it), `refresh()`, `chrome_state()`, `power`, `group`, `mission_title`.

- [ ] **Step 1: rewrite the tests that read ME**
  - build: sections are `["POWER", "MISSION + EVENTS", "GROUP"]`; no `hull` attribute on the page.
  - drop `me_checks`.
  - refresh: a contract frame (`frame(contract=("Patrol Levski", "Go to Levski"))`) changes no widget before `refresh()` (`"No mission tracked"` still shown) and shows `Patrol Levski` after it; a second `refresh()` invalidates nothing.
  - playback: `page.game_mode == "SC_Default"` after a live frame; `""` right after a playback start; `"SC_Default"` again once a replayed frame arrives, and a pause keeps it; `""` after the stop.
  - close: after `close()` a frame leaves `page.game_mode == ""`.
  - game mode: drop "ME says where I am"; at the main menu `page.game_mode == "SC_Frontend"`.
- [ ] **Step 2: run** `tests/test_status_page.py` — Expected: FAIL on the sections check and `hasattr(page, "hull")`.
- [ ] **Step 3: implement** the removal; README.
- [ ] **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Take ME out of STATUS: the overlay already shows it"; rebase.

### Task 3: The menu and loading phases on the overlay

**Files:**
- Modify: `src/helpers/overlay/state.py` (phase, dead, vitals cache)
- Modify: `src/helpers/overlay/panel.py` (`own_block_height`, `phase_tag`, `height`, `compact_height`, `panel`, `compact_panel`, `_location_line`, `Changes.visible`)
- Modify: `src/helpers/overlay/overlay.py` (the install name on the state)
- Modify: `README.md` (the overlay section)
- Test: `tests/test_overlay.py`

**Interfaces:**
- Produces (state): `PHASE_MENU = "menu"`, `PHASE_LOADING = "loading"`, `PHASE_GAME = "game"`; `GAME_PHASES = {"GAME_STATE_FRONT_END": PHASE_MENU, "GAME_STATE_LOADING": PHASE_LOADING, "GAME_STATE_IN_GAME": PHASE_GAME}`; `PanelState.phase: str`.
- Produces (panel): `own_block_height(S, compact: bool = False) -> int` (OWN_H / COMPACT_OWN_H in the game phase, 0 otherwise); `phase_tag(S) -> str` (`""` in game; `"<install> · MENU"` / `"<install> · LOADING"`, or `"MENU"` / `"LOADING"` without an install; the install is `getattr(S, "install", "")`).
- Produces (overlay): `INSTALL_EVERY_S = 5.0`; `Overlay._on_tick` sets `state.install` to the name of `GameEnvironment(config).active()` (or `""`), looked up at the first tick and then at most every 5 s.

- [ ] **Step 1: failing tests** (`test_overlay.py`, a new section at the end; frames shaped like the capture: `{"header": …, "game": {"state": …, "game_mode": …, "debug": {"shard_id": "local_shard"}}}` with no actor)
  - menu frame → `S.phase == "menu"`, `S.dead is False`, `status_line(S)[1] != RED`.
  - loading frame without `game_mode` → `phase == "loading"`, not dead.
  - in-game death (actor with `vitals: {}`) → `dead is True`, `status_line(S) == ("PILOT DOWN", RED)`.
  - right after it, an in-game frame without the actor → still dead; after an alive frame (health 100), an in-game frame without the actor → not dead and `health == 100`.
  - "a frame without a state keeps the phase" (menu, then `{"game": {}}`) and "the first phase is game" (`Tracker().update({"header": {}}, 1.0).phase == "game"`).
  - "a game-state change clears the vitals cache": death in game → menu frame → in-game frame without the actor → not dead.
  - "the menu phase wins over an actor that is still there": FRONT_END frame with the actor (health 100) → `phase == "menu"`, `own_block_height(S) == 0`.
  - `own_block_height`: 0 at the menu and while loading, `OWN_H` / `COMPACT_OWN_H` in game; `height(menu) == height(game) - OWN_H` and `compact_height(menu) == compact_height(game) - COMPACT_OWN_H` (same participants, no event).
  - `phase_tag`: `"LIVE \u00b7 MENU"`, `"LIVE \u00b7 LOADING"`, `"MENU"` without an install, `""` in game.
  - drawing at the menu (a recording canvas: `text()` and `poly()` calls recorded, widths from a real `GdipCanvas`): the texts include `"LIVE \u00b7 MENU"` drawn in CYAN and none of `"PILOT"`, `"PILOT DOWN"`, `"HEALTH"`, `"local_shard"`; no poly is stroked in RED. The compact panel the same. In game the short shard is drawn and `"LIVE \u00b7 MENU"` is not.
  - `Changes`: a phase change redraws; an install change at the menu redraws.
  - the overlay hands the install to the panel: an `Overlay(MessageBus(), FakeConfig({"game.installs": {"LIVE": "C:/x"}, "game.environment": "LIVE"}), inputs=NoKeys())` with a FakeWindow, one menu frame and one tick → `overlay._state.install == "LIVE"`.
- [ ] **Step 2: run** `tests/test_overlay.py` — Expected: FAIL (ImportError for `own_block_height`/`phase_tag`; the existing sections still pass).
- [ ] **Step 3: implement.** State: `self._phase = PHASE_GAME`, `self._vitals = None` (a tuple health, o2, hunger, thirst, loco); the frame's `game.state` sets the phase when it maps; the session reset also clears `_vitals`; with an actor the vitals are read and cached, without one the cache is used (zeros and on foot when empty); `S.dead = S.phase == PHASE_GAME and self._vitals is not None and S.health <= 0`. Panel: `panel()` and `compact_panel()` skip the own block outside the game and start the location line at `own_block_height(S, compact)`; `_location_line` draws `phase_tag(S)` in CYAN where the shard goes when it is not empty; `Changes` adds `S.phase` and the install. Overlay: the install lookup; `state.install` set before `Changes.visible`.
- [ ] **Step 4: run** `tests/test_overlay.py`, `tests/test_overlay_grab.py`, `tests/test_realtime.py`, `tests/test_status_page.py` — Expected: `FAILURES: none` in all four.
- [ ] **Step 5: commit** "Show the main menu and the loading screen as LIVE · MENU, not as a death"; rebase.

### Task 4: The group at the menu

**Files:**
- Modify: `src/helpers/realtime/payload.py` (`STATUS_MENU`, `STATUS_LOADING`, `participant_status`)
- Modify: `src/helpers/overlay/panel.py` (`STATUS_COLORS`, `PHASE_STATUSES`, `participant_tags`, `_participant_row`)
- Modify: `src/helpers/ui/status_page.py` (`_refresh_group`: hull cell 0.0 for those rows)
- Test: `tests/test_realtime.py`, `tests/test_overlay.py`, `tests/test_status_page.py`

**Interfaces:**
- Consumes: `PanelState.phase` (Task 3).
- Produces: `STATUS_MENU = "MENU"`, `STATUS_LOADING = "LOADING"` (payload); `PHASE_STATUSES = ("MENU", "LOADING")` (panel); `STATUS_COLORS["MENU"] == STATUS_COLORS["LOADING"] == DIM`.

- [ ] **Step 1: failing tests**
  - realtime: a menu frame's status is `"MENU"`, a loading frame's `"LOADING"`, a real death is still `"DOWN"`; the payload of a menu state carries `"status": "MENU"`.
  - overlay: `participant_tags({"status": "MENU", "game_mode": "SC_Frontend"}) == []`; `participant_tags({"status": "DOWN", "game_mode": "SC_Frontend"})` texts `== ["MENU"]` (a v0.1.2 peer); the AC tag stays with `"FLYING"`; drawing a MENU row (recording canvas) draws `"MENU"` in DIM and no `rect` filled in the bar column (x from 200 to 270); `STATUS_COLORS["MENU"] == DIM`.
  - STATUS > GROUP: a MENU participant (with `game_mode` SC_Frontend) has the status cell `("MENU", DIM)`, the hull cell `0.0` and an empty tags cell.
- [ ] **Step 2: run** the three files — Expected: FAIL on the new checks.
- [ ] **Step 3: implement.** `participant_status` returns MENU / LOADING first by `S.phase`; rows with a phase status skip the bars; the mode tag is skipped next to a phase status; GROUP's hull cell is 0.0 for them.
- [ ] **Step 4: run** the three files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Tell the group MENU or LOADING instead of DOWN"; rebase.

Ruling (plan): in STATUS > GROUP the bar column is wxhud's, which always draws its track; a MENU / LOADING row gets an empty track (0.0) rather than a change to wxhud.

### Task 5: The app's own taskbar identity

**Files:**
- Modify: `src/gui.py` (add `APP_ID = "IJOL.scDashBoard"`, `set_app_id(shell32=None) -> bool`; call it in `main()` right after `_set_dpi_awareness()`, before `wx.App()`)
- Test: `tests/test_app_services.py` (the gui.py section)

**Interfaces:**
- Produces: `set_app_id(shell32=None) -> bool` — calls `shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)`; True when it returns 0 (S_OK); False, never raising, when it returns another HRESULT or raises; `shell32` defaults to `ctypes.windll.shell32`.

- [ ] **Step 1: failing tests** (import `gui` in a child process like the existing wxhud check, or directly with a fake): a fake shell32 records the id and returns 0 → True and the id is `"IJOL.scDashBoard"`; a fake returning `-2147024809` → False; a fake raising `OSError` → False; AST of `main()`: the call to `set_app_id` comes before the call to `wx.App` and before `MainWindow`.
- [ ] **Step 2: run** `tests/test_app_services.py` — Expected: FAIL (no `set_app_id`).
- [ ] **Step 3: implement.**
- [ ] **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Give the app its own taskbar identity"; rebase.

### Task 6: Drag the overlay without the window's mouse messages

**Files:**
- Modify: `src/helpers/overlay/overlay.py` (`FAST_POLL_MS = 15`, `_poll_grab`, `_on_mouse`, docstring)
- Modify: `README.md` (the drag paragraph)
- Test: `tests/test_overlay_grab.py`

**Interfaces:**
- Produces: `FAST_POLL_MS = 15`; `Overlay._pressed` (the primary button at the last poll).

- [ ] **Step 1: failing tests** (the existing harness: `windowed()`, `FakeInput`, `FakeWindow`; a `FakeTimer` with `Start(ms)` recording the intervals)
  - "a press seen by the poll while grabbed starts a drag with no window message": grabbed with the cursor at window + (50, 20); `pressed = True`; `_on_tick()` → dragging, the window not moved; cursor +(300, 100); `_on_tick()` → the window at its old place + (300, 100); `pressed = False`; `_on_tick()` → not dragging and `("overlay.position", "<x>,<y>")` saved.
  - "a drag started by a window message follows the cursor on the poll too": `"down"` message, cursor moved, no `"move"` message, `_on_tick()` → the window followed.
  - "a button already held when the grab starts does not start a drag": `pressed = True` before Ctrl+Alt, then Ctrl+Alt over it, `_on_tick()` twice → not dragging.
  - "a press on the mode button does not start a drag from the poll": cursor on `mode_button_rect(W)`, `pressed = True`, `_on_tick()` → not dragging.
  - "a down message during a drag started by the poll keeps that drag": offset unchanged.
  - "grabbing polls every 15 ms, letting go goes back to the redraw interval": `FakeTimer.started == [15]` after the grab, `[15, overlay._interval_ms]` after letting go.
- [ ] **Step 2: run** `tests/test_overlay_grab.py` — Expected: FAIL on the new checks; the old ones pass.
- [ ] **Step 3: implement** in `_poll_grab`: read the button once; a drag with the button up ends (as now); a drag with it down moves the window to `drag_position(cursor, offset, …)`; a grab change restarts the timer at `FAST_POLL_MS` or `_interval_ms` (when the timer exists); grabbed, not dragging, a new press (`pressed and not self._pressed`) off the mode button starts the drag (offset from the window's top-left, `_drag_origin` set, no capture); `self._pressed = pressed` last. `_on_mouse("down")` returns at once while dragging.
- [ ] **Step 4: run** `tests/test_overlay_grab.py` and `tests/test_overlay.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Drag the overlay by polling the mouse while it is grabbed"; rebase.

### Finish

- [ ] Whole suite with `run-suite.sh` — Expected: `N/N files: FAILURES none`.
- [ ] One fresh reviewer on the whole branch (spec, plan, Review Focus); one fix pass, each fix RED → GREEN.
- [ ] `git rebase main`, `git -C C:\Users\nacho\git\scDashBoard merge --ff-only menu-state`, `git worktree remove`, `git branch -d menu-state`. No push.
- [ ] The user checks with the app restarted (only with their OK): the menu look, the taskbar icon, the drag over the game.
