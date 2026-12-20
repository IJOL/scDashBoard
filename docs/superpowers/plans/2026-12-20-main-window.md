# The scDashBoard main window in wxhud — implementation plan (plan 4 of 5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.
>
> **Execution (as plans 1 and 2):** the coding agent (deepseek-harness on the local qwen4) implements each task. For every task the reviewer first writes that task's failing test file on a branch `main4-tN-tests`, validates it against a throwaway implementation and mutants, and announces the task as a numbered item in `review-inbox.md`. The agent follows `REVIEW-PROTOCOL.md` (its own `agent_<topic>.py` checks, subagents in parallel, `git branch -d` after merging), never edits the reviewer's tests, keeps every test file green (the app's `tests\` and `packages\wxhud\tests\`), and merges into `main` with `--ff-only`. The reviewer reviews every commit.

**Goal:** Replace the classic wx main window with the one the design describes — STATUS, SETTINGS and CAPTURES drawn with wxhud in a HudFrame, plus the tray menu — and remove `main_frame.py`.

**Architecture:** One `AppServices` object owns the app's parts (telemetry, group, Game.log, overlay) and is the only way to start and stop them, so the POWER switches, the tray menu and `gui.py` share it. Each tab is a module that builds a wxhud widget tree and is fed by the message bus, exactly as the old window is today; a `MainWindow` puts the three tabs in a `HudFrame` and owns the tray icon. Everything that touches the desktop (the file dialog, the Recycle Bin, the tray, showing the frame) sits behind a seam the tests replace.

**Tech Stack:** Python 3.12, wxPython 4.4, wxhud (`packages/wxhud`, plans 1–2), ctypes for `SHFileOperationW`.

**Spec:** `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md`, Part 2 ("STATUS", "SETTINGS", "CAPTURES", "Tray, startup and single instance") and the mockups `docs/superpowers/specs/assets/2026-12-19-piece2/estado-capturas.html` (STATUS, CAPTURES) and `ajustes.html` (SETTINGS). The throwaway prototype this plan learns from: branch `spike-hud-window` (c2c2564), `src/helpers/ui/hud_window.py`, run with `python src/gui.py --hud`.

## Scope against the design's order of work

The user wanted to see the window before the plumbing (2026-12-20), so this plan takes from plan 3 **only AppServices** (the POWER switches and the tray need it). Plan 3 keeps config renewal, Start with Windows, `--start-hidden` and the second launch that shows the running window. ACTIONS stays plan 5: the tab bar is STATUS · SETTINGS · CAPTURES now, ACTIONS joins later.

## What the prototype taught (rulings for this plan)

- The window subscribes to the same bus channels as the old one (`FRAME_CHANNEL`, `STATUS_CHANNEL`, `PARTICIPANTS_CHANNEL`, `REALTIME_STATUS_CHANNEL`, `GAMELOG_CHANNEL`, `GAMELOG_MISSION_CHANNEL`, `PLAYBACK_CHANNEL`) and hops to the UI thread with `wx.CallAfter`. Every frame goes into one overlay `Tracker` (`helpers.overlay.state.Tracker.update(frame, t)`); the widgets refresh from it on a `wx.Timer` at **4 Hz** (250 ms) and only when something changed — the overlay's own data, drawn without a second interpretation and without repainting at 20 Hz.
- A capture loads in a worker thread (a capture is 66 MiB) and the `Tracker` is reset when a playback starts or stops, so ME and GROUP never mix live and replayed state.
- The window is a plain object wrapping the `HudFrame` and exposing `Show()` and `Close()`, so `gui.py` and the updater keep calling the frame the way they do today.
- **wxhud on the path:** like `src`, it is put on `sys.path` and never installed: `gui.py` inserts `packages/wxhud/src` when not frozen; `tools/build.py` adds `--paths packages/wxhud/src` to the PyInstaller arguments; every app test inserts it next to `src`.

## Global Constraints

- Plans 1 and 2's Global Constraints still hold: the overlay palette and type sizes, cut corners, English UI text, plain-script headless tests (`.venv\Scripts\python.exe -B tests\test_x.py`, a `check` helper, `FAILURES: none`, non-zero exit on failure), no new dependency.
- **No test touches the user's desktop:** never a shown frame, a tray icon, an OS dialog, the real clipboard, the Recycle Bin, the real `config.json` or the real `captures\` folder. Seams: `MainWindow(..., tray_factory=…)`, `CapturesPage(..., folder=…, choose_file=…, recycle=…, confirm=…)`, a fake config with `get`/`set`/`all`, `AppServices(..., factories=…)`. Every test that creates a `wx.App` calls `wx.Log.SetActiveTarget(wx.LogStderr())` right after it (a wx log error must never become a native message box — it did once on 2026-12-20).
- The switch **is** the setting: `telemetry.auto_connect`, `realtime.enabled`, `gamelog.enabled`, `overlay.enabled`. Flipping one saves the key through `ConfigManager.set` and starts or stops that part now.
- Commit messages in English with no review-item numbers (HANDOVER rule 13).

## Review Focus

1. A switch flipped on a part that cannot start (group without a Supabase key, Game.log with no install folder, telemetry with the game closed): the switch shows the saved setting, the POWER line shows the reason, and nothing raises out of the click. → Tasks 1 and 4.
2. A capture playing: the telemetry switch is locked, Record is refused, Stop brings live telemetry back only if it ran before Play. → Tasks 4 and 5.
3. A value that cannot be saved (letters in a number field, a number out of range): nothing is saved, the field shows why and keeps the old value after Escape or blur. → Task 3.
4. The captures folder changes under the window (a file deleted or renamed outside, a file with no frames, the replay tool's `*.sent.jsonl`, an unreadable file): the list refreshes without error, Play on a bad file says why, nothing crashes. → Task 5.
5. Closing: ✕ hides to the tray and an edited settings field commits before the hide; Quit stops every part once and leaves no subscription behind. → Task 6.

---

### Task 1: AppServices, the view helpers, wxhud on the path

**Files:** Create `src/helpers/core/app_services.py`, `src/helpers/ui/view_text.py`; Modify `src/gui.py`, `tools/build.py`; Test `tests/test_app_services.py`, `tests/test_view_text.py` (the helper checks move here from `tests/test_main_window.py`).

**Interfaces — Produces:**

- `PARTS = ("telemetry", "realtime", "gamelog", "overlay")` and `SWITCH_KEYS = {"telemetry": "telemetry.auto_connect", "realtime": "realtime.enabled", "gamelog": "gamelog.enabled", "overlay": "overlay.enabled"}`.
- `AppServices(bus, config, service, captures, factories=None, channel_override=None)` — `service` is the existing `TelemetryService`, `captures` the `CaptureController`. `factories` maps `"realtime"`, `"gamelog"`, `"overlay"` to callables `(bus, config) -> part` (defaults: `RealtimeBridge(bus, config, channel_override=…)`, `GameLogService(bus, config)`, `Overlay(bus, config)`; the overlay factory also calls `show()`). Methods: `start(part) -> None`, `stop(part) -> None`, `running(part) -> bool`, `set_enabled(part, on: bool) -> None` (saves the switch key, then starts or stops), `start_configured() -> None` (starts every part whose key is on), `close() -> None` (stops every running part once, unsubscribes), `last_error(part) -> str` ("" when none), and `overlay` (the live overlay or None).
- AppServices owns the wiring `gui.py` does today: while the overlay runs, `PARTICIPANTS_CHANNEL` → `overlay.set_participants` and `GAMELOG_CHANNEL` → `overlay.add_event` (through `wx.CallAfter`); stopping the overlay removes both subscriptions.
- `view_text.py` holds the old window's pure helpers, unchanged in behaviour: `mission_lines`, `select_mission`, `mission_progress`, `format_clock`, `playback_text`, and the time-bar maths as fractions: `slider_fraction(position, duration) -> float` (0..1, 0 when the duration is 0) and `fraction_seconds(value, duration) -> float`.

Rules the tests pin:

- `start` of a running part and `stop` of a stopped one do nothing; `start("telemetry")` while `captures.playing` does nothing and leaves `last_error("telemetry")` saying a capture is playing.
- A factory or `start()` that raises leaves the part stopped, `last_error(part)` holding the message, and raises nothing to the caller; `set_enabled` still saves the key (the switch shows the setting; POWER shows the reason).
- `close()` stops each part exactly once, even when one stop raises, and a second `close()` does nothing.

- [ ] **Step 1: Write the failing tests** with fake parts (recording start/stop, one that raises on start), a fake config and a real `MessageBus`: start/stop/running per part; `set_enabled` saves the right key and starts or stops; the telemetry lock while playing; the overlay subscriptions appear and go with the overlay; `start_configured` follows the keys; `close` idempotent; the moved helper checks.
- [ ] **Step 2: Run** `tests\test_app_services.py` and `tests\test_view_text.py` — Expected: ImportError.
- [ ] **Step 3: Implement** both modules; `gui.py` builds `AppServices` and calls `start_configured()` instead of creating the parts itself (the old window still opens); add `packages/wxhud/src` to `sys.path` in `gui.py` (not frozen) and `--paths packages/wxhud/src` in `tools/build.py`'s `pyinstaller_args`.
- [ ] **Step 4: Run** every test file in `tests\` and `packages\wxhud\tests\` — Expected: `FAILURES: none` in each (`tests\test_build.py` checks the new `--paths`).
- [ ] **Step 5: Commit** "Own the app's parts in AppServices and move the view helpers".

### Task 2: The settings model

**Files:** Create `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_model.py`; Modify `src/config.json.template`; Test `tests/test_settings_model.py`.

**Interfaces — Produces:**

- `settings_schema.Field(label: str, help: str = "", section: str = "", kind: str = "", choices: tuple = (), minimum=None, maximum=None, advanced: bool = False, hidden: bool = False)` (dataclass) and `SCHEMA: dict[str, Field]` keyed by dotted config path. Kinds: `bool`, `choice`, `path`, `secret`, `text`, `int`, `float`.
- `settings_model.Setting(key: str, field: Field, value, locked: bool)` and `SettingsSection(title: str, settings: list[Setting], advanced: list[Setting])`.
- `build_sections(template: dict, values: dict, schema=SCHEMA, shared_keys=SHARED_KEYS) -> list[SettingsSection]` — every leaf of the template appears exactly once unless its field is `hidden`; a key missing from the schema goes under ADVANCED of the section its template group maps to, with its kind inferred from the template value (`bool` → bool, `int` → int, `float` → float, anything else → text) and the key itself as the label; shared keys are `locked`.
- `parse_value(setting: Setting, text_or_value) -> tuple[bool, object, str]` — (ok, parsed value, error message): ints and floats parsed and checked against the field's range; choices checked; text and paths kept as given (trimmed).
- `environment_choices(installs: dict) -> list[str]` — `["auto"]` plus the channels whose folder is not empty, in the template's order.

Rules the tests pin:

- Sections in this order and these titles: APPLICATION, GAME, OVERLAY, TELEMETRY AND GAME.LOG, GROUP (REALTIME). APPLICATION holds no config key in this plan: the page adds the version and the note of what the app reads and what it sends to the group (Task 3).
- The template's `game.installs` holds exactly the five channels — LIVE, PTU, EPTU, TECH-PREVIEW, HOTFIX — the three new ones with empty folders; each is a `path` field. `ui.frame_log_max_lines` is removed from the template and the schema.
- `realtime.supabase_key` is a `secret`; `game.environment` is a `choice` whose choices come from `environment_choices`; the switch keys are `bool`; intervals are `float` or `int` with ranges (broadcast 0.2–10 s, heartbeat 5–300 s, stale 10–3600 s, overlay `refresh_hz` 1–30).

- [ ] **Step 1: Write the failing tests**: every template leaf appears once (none lost when the schema misses it), the inferred kinds, shared keys locked, section order and titles, the five installs, `environment_choices` with empty folders skipped, `parse_value` for each kind (good, bad, out of range, padded), the removed key gone.
- [ ] **Step 2: Run** `tests\test_settings_model.py` — Expected: ImportError.
- [ ] **Step 3: Implement** the schema, the model and the template change (`game_env` already skips empty folders: confirm with `tests\test_game_env.py`).
- [ ] **Step 4: Run** every test file — Expected: `FAILURES: none`.
- [ ] **Step 5: Commit** "Generate the settings from the template and a schema".

### Task 3: The SETTINGS page

**Files:** Create `src/helpers/ui/settings_page.py`; Test `tests/test_settings_page.py`.

**Interfaces — Consumes:** Task 1 (`AppServices.set_enabled`, `restart` through `stop`+`start`), Task 2 (`build_sections`, `parse_value`, `environment_choices`).
**Interfaces — Produces:** `SettingsPage(config, services, version: str, choose_folder=None)` with `widget` (the wxhud root, a `ScrollView`) and `refresh()` (re-reads the values, e.g. after the shared config arrives).

Rules the tests pin:

- One wxhud `Section` per `SettingsSection`, advanced settings in its ADVANCED part. Controls by kind: bool → `Toggle`; choice → `Segmented` (labels upper case); path → `PathField(choose=choose_folder)`; secret → `TextField(masked=True)`; text, int, float → `TextField`; a locked setting → its value as a `Label` with the `lock` icon and the help line "Set for the whole group".
- **Saved on change and applied live:** a toggle or segmented choice saves at once; a text field saves on Enter or blur (`on_commit`), never per keystroke. A value `parse_value` rejects is not saved: the field shows the error in a `Note` under it and goes back to the saved value on Escape or blur. A switch key goes through `services.set_enabled`; any other key under `overlay.`, `realtime.`, `gamelog.` or `telemetry.` restarts that part if it runs (stop then start); `game.` keys restart telemetry and Game.log if they run.
- The environment `Segmented` shows `environment_choices` of the current installs and rebuilds when an install folder changes.
- APPLICATION shows the version and two lines: what the app reads (the game's telemetry on this PC, the Game.log) and what it sends to the group (ship, status, hull, mission, location, shard, tags — only while the group switch is on).

- [ ] **Step 1: Write the failing tests** on a headless wxhud `Surface` with a fake config and fake services: every section and control kind present; a toggle saves and calls `set_enabled`; typing into an int field and Enter saves the parsed int once; letters show the error and save nothing; an overlay key restarts a running overlay and not a stopped one; the environment choices follow the installs; a locked key cannot be edited; nothing calls the real folder dialog.
- [ ] **Step 2: Run** `tests\test_settings_page.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `settings_page.py`.
- [ ] **Step 4: Run** every test file — Expected: `FAILURES: none`.
- [ ] **Step 5: Commit** "Add the generated SETTINGS page".

### Task 4: The STATUS page

**Files:** Create `src/helpers/ui/status_page.py`; Test `tests/test_status_page.py`.

**Interfaces — Consumes:** Task 1 (`AppServices`, `select_mission`, `mission_lines`).
**Interfaces — Produces:** `StatusPage(bus, config, services, captures, clock=time.monotonic)` with `widget` (a `ScrollView`), `refresh()` (the 4 Hz tick; does nothing when nothing changed), `chrome_state() -> str` (the title dot: `ok` connected, `busy` connecting, `error` error, `off` otherwise) and `close()` (unsubscribes).

Rules the tests pin (layout as the prototype and the mockup's ESTADO page):

- **POWER** — one row per part: status dot, name, one line of live state, the switch. Telemetry: "Connected to 127.0.0.1:2942 · 19 fps" (fps over the last second of frames), "Connecting to …", the error code and its hint, "Stopped"; group: "scdashboard · 3 online" (channel and participant count) or its error; Game.log: `Reading <install>` or `Off`; overlay: "On screen" or "Off". A part that failed to start shows `services.last_error(part)`. The telemetry switch is disabled while a capture plays.
- **ME** — ship name, mode and speed (m/s), hull as a `Bar` with its percentage, location, shard, tags (ARMISTICE, CS n, MISSILE LOCK) — from the `Tracker`'s `PanelState`; "On foot" without a ship, "Unknown location" without one.
- **MISSION + EVENTS** — `select_mission(log mission, tracker mission)`, its title and `mission_lines`; then the last 6 events, newest first, with their time.
- **GROUP** — a `Table` (max 8 rows, empty text "Nobody else in the group right now"): handle, ship, status, hull bar, mission › objective, location, shard, tags; the shard cell in AMBER when it differs from mine.
- Frames update the `Tracker` on every `FRAME_CHANNEL` message; widgets change only in `refresh()`; a playback start or stop resets the `Tracker`.

- [ ] **Step 1: Write the failing tests** on a headless `Surface` with a real `MessageBus`, fake services and captures: status messages map to the dot, the line and `chrome_state()`; 20 frames in one second give "· 20 fps"; ME texts from real frames of a small fixture capture; mission from the log wins on the same title; GROUP rows and the amber shard; the telemetry switch disabled while playing; a switch flip calls `set_enabled`; `refresh()` with nothing new changes nothing; `close()` leaves no subscription.
- [ ] **Step 2: Run** `tests\test_status_page.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `status_page.py`.
- [ ] **Step 4: Run** every test file — Expected: `FAILURES: none`.
- [ ] **Step 5: Commit** "Add the STATUS page".

### Task 5: The CAPTURES page

**Files:** Create `src/helpers/ui/captures_page.py`; Test `tests/test_captures_page.py` (the capture-control checks of `tests/test_main_window.py` move here, rewritten for wxhud).

**Interfaces — Consumes:** Task 1 (`playback_text`, `slider_fraction`, `fraction_seconds`).
**Interfaces — Produces:** `CapturesPage(bus, captures, folder=None, choose_file=None, recycle=None, confirm=None)` — `folder` defaults to `captures_dir()`; `choose_file() -> str | None` defaults to a `wx.FileDialog` for `*.jsonl`; `recycle(path) -> bool` defaults to `SHFileOperationW` with `FO_DELETE | FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT`; `confirm(title, message) -> bool` defaults to `wxhud.confirm`. Attributes `widget`, and `refresh_list()`. Module function `capture_duration(path) -> float` (seconds between the first and the last record's timestamps, read from the first and last lines only; 0.0 when unreadable).

Rules the tests pin:

- **Record** / **Stop recording** with the file name and frame count, and the reason when the disk stopped it; refused while playing.
- **The list** — the folder's `*.jsonl` newest first, without the replay tool's `*.sent.jsonl`: name, date, duration (`format_clock(capture_duration)`), size; the playing one marked with the `play` icon; rows keyed by file path. Double click or the `play` action plays (loaded in a worker thread; a file with no frames or unreadable shows why); the `rename` action renames inline (the `.jsonl` kept; a name taken or invalid is refused and shown); the `delete` action asks `confirm` and sends the file to the Recycle Bin through `recycle`; **Open…** plays a file chosen through `choose_file`. The list refreshes when a recording ends and when the page is shown.
- **The player bar** — Pause/Resume, 1×/2×/4× (`Segmented`), Stop, the time bar (`Slider`, seeks on release only, never moved under the pointer) and the time line (`playback_text`); disabled when nothing plays; Stop brings live telemetry back only if it ran before Play (the controller's rule).

- [ ] **Step 1: Write the failing tests** with a temporary folder of small fixture captures, a `FakeCaptures` (from the old test), and fake `choose_file`/`recycle`/`confirm`: list order, the `.sent.jsonl` skipped, durations from first/last lines, Play hands the file over after the worker, a bad file shows why, rename keeps `.jsonl` and refuses a taken name, delete asks then recycles (and not when refused), Open… plays the chosen file, Record refused while playing, the player bar's states and calls (pause, resume, speed 4×, seek on release).
- [ ] **Step 2: Run** `tests\test_captures_page.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `captures_page.py`.
- [ ] **Step 4: Run** every test file — Expected: `FAILURES: none`.
- [ ] **Step 5: Commit** "Add the CAPTURES page".

### Task 6: MainWindow, the tray, gui.py, goodbye main_frame

**Files:** Create `src/helpers/ui/main_window.py`; Modify `src/gui.py`, `README.md`, `src/config.json.template` (`ui.window` hidden); Delete `src/helpers/ui/main_frame.py`; Test `tests/test_main_window.py` (rewritten).

**Interfaces — Consumes:** Tasks 1, 3, 4, 5; wxhud `HudFrame`, `Tabs`, `TrayIcon`, `MenuItem`.
**Interfaces — Produces:** `MainWindow(bus, config, services, captures, version: str, tray_factory=None)` — `Show()`, `Close()` (hide to the tray), `quit()` (closes everything), `frame` (the `HudFrame`).

Rules the tests pin:

- `HudFrame("SCDASHBOARD", Tabs([("Status", …), ("Settings", …), ("Captures", …)]), subtitle=f"v{version} · {environment}")`, size 820 × 640, min 560 × 420, the geometry restored from and saved to the hidden key `ui.window` (a `GetRect` as four ints); the title dot follows `StatusPage.chrome_state()`; one 250 ms timer drives `StatusPage.refresh()`.
- ✕ hides the window to the tray; the first time, a balloon says scDashBoard is still running (once per run). Minimize iconizes as before.
- The tray menu (built fresh each time): Show window, Overlay on/off (checked, through `services.set_enabled("overlay", …)`), Record / Stop recording (disabled while playing), Quit. A left click shows the window.
- `quit()` commits a focused field, saves the geometry, closes every page (`close()`), `services.close()`, `captures.close()`, destroys the tray icon once and the frame, and ends the main loop.
- `gui.py` builds `MainWindow` instead of `MainFrame`; `main_frame.py` and the `--hud` prototype switch do not exist on `main`; the README describes the three tabs, the tray and that settings are never edited by hand.
- The updater quits through `frame.Close()` then `app.ExitMainLoop()`: `Close()` only hides, so `gui.py` runs `quit()`'s cleanup once after the main loop returns, whatever ended it (Quit or the updater); a second `quit()` does nothing.

- [ ] **Step 1: Write the failing tests** with every show path, `TaskBarIcon` call and `chrome.native_drag` replaced by recorders (as `packages/wxhud/tests/test_tray_gallery.py` does) and a fake config/services/captures: the frame is built and never shown by the test; the tabs and title; ✕ hides and the balloon comes once; the tray menu's entries, check mark and calls; Quit's order (commit, save geometry, pages closed, services closed once, tray destroyed once); the geometry round trip; `helpers.ui.main_frame` no longer imports.
- [ ] **Step 2: Run** `tests\test_main_window.py` — Expected: failures (ImportError of `main_window`).
- [ ] **Step 3: Implement** `main_window.py`, switch `gui.py`, delete `main_frame.py`, update the README and the template.
- [ ] **Step 4: Run** every test file and a frozen-build self-test (`python tools\build.py --build`, then `dist\scDashBoard.exe --self-test out.txt` gives `ok <version>`) — Expected: `FAILURES: none`, "ok".
- [ ] **Step 5: Commit** "Open the main window drawn with wxhud and live in the tray".

### Finish

A final review of the whole plan by a fresh reviewer (this plan, the spec, the Review Focus), one fix pass for Critical/Important with tests that fail first, then the app from `main` shown to the user (with their OK) — **no push, no release**.
