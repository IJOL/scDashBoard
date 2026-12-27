# SCLogAnalyzer code map

Produced on 2026-11-23 by a read-only exploration agent, as input for the scDashBoard design. Everything below this header is that agent's report, unedited.

How to read it:

- File and line references are relative to `SCLogAnalyzer\` at commit `ffff7d8`.
- Statements that cite the repository's own documents (`STARCITIZEN_STRINGS_VERIFICATION.md`, `CLAUDE.md`, `.cursor/`, `.spec-workflow/`, `planning_docs/`) must not be relied on: the owner says those documents and every plan in them are wrong. Only the statements derived from code count.
- One document-derived claim was confirmed by the owner the same day: none of the existing Game.log regex patterns match current game builds.

---

SCLogAnalyzer reuse investigation for scDashBoard (read-only, nothing modified)

All paths are relative to `SCLogAnalyzer\` unless shown as absolute. HEAD is `ffff7d8` (v0.17.3-e34d102-onyx, 2025-11-16).

**Three findings to read first:**
- **Most of the log patterns no longer work in the current game build.** The untracked doc `STARCITIZEN_STRINGS_VERIFICATION.md:57-66` (written 2026-08-19, SC 4.9) says `player_death`, `actor_death`, `actor_stall` and `vehicle_destruction` produce 0 hits in 4.9, and `corpse` changed form. Only `connected` and `connection_flow` still match. The Stalled widget and shared kill feed would therefore be empty today. The hard-coded mode/nickname/endpoint regexes are not covered by that doc, so their status is unverified.
- **The Python version differs from what the docs say.** `.venv/pyvenv.cfg` is Python **3.12.10**, as are CI (`.github/workflows/build-on-tag.yml:24`) and the `requirements.txt` header. `CLAUDE.md` and `.spec-workflow/steering/tech.md` say 3.11.
- **No module imports use `from src...`.** Every import is `from helpers.X` or `from version import ...` (0 matches for `from src.`). `CLAUDE.md` claims otherwise. In practice `src/` must be on `sys.path`.

---

## 1. Entry point, startup and tabs

**Startup sequence**
- `src/gui.py:4-10` makes the process DPI-aware. `:51` installs a global excepthook that logs via `message_bus`. `:55` calls `main()` from `helpers/ui/main_frame.py`.
- `main_frame.main()` (`main_frame.py:1272-1316`):
  - creates `wx.App`;
  - runs the updater if `argv[0]` is `SCLogAnalyzer_updater.exe`;
  - sets debug mode when running as a script or with `--debug`/`-d`;
  - enforces a single instance with mutex `Global\SCLogAnalyzer_SingleInstance_Mutex` (`:38`, `:1299`);
  - creates `LogAnalyzerFrame(debug_mode)`, shows it, calls `frame.async_init_tabs()`, then `MainLoop()`.
- `LogAnalyzerFrame.__init__` (`main_frame.py:47-178`), in order:
  - creates `get_config_manager(in_gui=True)`, `TabCreator`, `MonitoringService`, `DataDisplayManager`, `WindowStateManager`, `DynamicLabels` (`:72-77`);
  - creates `RealtimeBridge(supabase_manager.supabase, config)` only if `datasource=='supabase'` and Supabase is connected (`:80-108`). It does not connect here; connection happens later on `username_change` (see §3);
  - builds the UI (`_create_ui_components`, `:260-450`);
  - subscribes the log pane to the bus with history replay (`:119-125`) and to `shard_version_update`, `mode_change`, `username_change` (`:128-130`);
  - calls `initialize_config()` and `renew_config()`, creates the taskbar icon, schedules the update check (`:150`), auto-starts monitoring after 500 ms (`:153-154`), restores window state from the registry, and starts the hotkey system via `wx.CallAfter` (`:174`, `:196-257`).

**Tabs**
- Created directly in `_create_ui_components`:
  - **"Main Log"**: buttons (Notif toggle, `RecordingSwitchWidget`, Process, Shard, Start/Stop, Freeze, Profile Request, plus debug buttons); a green-on-black `wx.TextCtrl` log; underneath, a splitter with `StalledWidget` | `SharedLogsWidget(max_logs=500)` (`:363-410`).
  - **"Tournaments"**: `TournamentWidget` (`:282`).
  - **"Chat"**: `ChatWidget` (`:296`).
- Created later by `DataDisplayManager.create_tabs()` (`data_display_manager.py:243-312`, configs in `_get_required_tab_configs` `:738-820`):
  - **"Stats"**: grid of sheet `Resumen_Mes_Actual`.
  - **"Data"**: nested notebook (`_create_nested_notebook_tab` `:442-515`) with subtabs "Stats del mes pasado", "SC Default", "SC Squadrons Battle", "Materials" (a form tab), plus one subtab per SQL query in config `tabs`.
  - **"Usuarios conectados"**: `ConnectedUsersPanel`, only when using Supabase with a bridge (`_add_users_connected_tab` `:690-736`).
- `TabCreator` (`ui_components.py:12-204`): `add_tab(title, params, top_panel, tab_info)` and `add_form_tab(...)`. Each tab is a panel with a refresh `BitmapButton` and a `wx.grid.Grid`. `tab_references[title] = (grid, refresh_button)`. It binds directly to `self.parent.data_manager.on_refresh_tab` (`:86`).
- Fetching: `DataDisplayManager.fetch_and_update` runs in a thread → `get_data_provider(cfg).fetch_data(sheet, username)` → `GridManager.update_sheets_grid` (`ui_components.py:235-284`). Grids refresh on tab change (`main_frame.py:1180-1244`).
- Other UI in `ui_components.py`: `DynamicLabels` (username/shard/version/mode/private labels plus a red/green connection icon, `:287-424`); `DarkThemeButton`/`MiniDarkThemeButton` (`wx.lib.buttons.GenButton`, `:547-589`); `NumericValidator`; `safe_call_after`.
- `gui_module.py` contains:
  - `ConfigDialog` (`:117`). Tabs: General, Datos Adicionales, Regex Patterns, Messages, Discord, Colors, Dynamic Tabs, VIP, Hotkeys. On save it emits `config_saved` and `datasource_changed` (`:462-472`).
  - `ProcessDialog`, `AboutDialog`, `TaskBarIcon`, `DataTransferDialog`.
  - `WindowsHelper` (`:687-780`): find the SC window, send keystrokes with pynput, capture screenshots with mss.

**How tied the UI is to wx:** completely; there is no abstraction layer.
- Every UI class subclasses wx directly.
- Managers reach into the frame (`self.parent.notebook`, `.tab_creator`, `.SetStatusText`, `.monitoring_service.event_handler`).
- Some "core" modules import wx: `notification_manager.py:7` (top level, and `realtime_bridge` imports it), `updater.py:10`, `supabase_onboarding.py:1`, `log_analyzer.py:839` (lazy `wx.YieldIfNeeded`), `game_focus_detector.py:148` (lazy, optional).

## 2. Overlay system

**`DynamicOverlay(wx.Frame)`** (`helpers/overlay/overlay_base.py`)
- Constructor (`:43`): `(widget_class, widget_args=None, widget_kwargs=None, overlay_id=None, title, size=(600,400), pos=(200,200))`.
- Window style is `wx.STAY_ON_TOP | wx.FRAME_NO_TASKBAR | wx.BORDER_NONE` (`:60`). That is the only "always on top" mechanism. There is no periodic `HWND_TOPMOST` re-assert and no fullscreen-specific code.
- Layout (`:108-192`): `main_panel` (bg 25,30,35), a 25 px `title_panel` (title text, opacity slider 20–100 %, status dot), and a `widget_panel`.
- The overlay builds a **new instance** with `widget_class(widget_panel, *args, **kwargs)` (`:161`); it does not reparent the existing widget. If construction fails, it shows an error label instead.

**Transparency and click-through**
- `_apply_opacity` (`:439-456`): `SetTransparent` plus `WS_EX_LAYERED` and `SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA)`. This is whole-window alpha only; there is no colour key and no per-pixel alpha.
- Click-through (`toggle_click_through` `:458-503`, `_apply_click_through_mode` `:408-437`): adds `WS_EX_LAYERED | WS_EX_TRANSPARENT`, hides the title bar, and starts key polling.
- `_setup_resize_capabilities` (`:505-515`) calls `SetWindowStyle(STAY_ON_TOP | RESIZE_BORDER)` in normal mode, or `STAY_ON_TOP | BORDER_NONE` in gaming mode. Both drop `FRAME_NO_TASKBAR`, so after setup the overlay may show in the taskbar. In `_apply_click_through_mode` the win32 ex-style is set *before* `SetWindowStyle`; whether wx clobbers `WS_EX_TRANSPARENT` there is unverified.

**Interacting with a click-through overlay**
- A 100 ms `wx.Timer` polls `GetAsyncKeyState(Ctrl)` and `Alt` (`:275-340`). While both are held, a 25 ms mouse timer runs. Right-click inside the window rect (manual hit-test `:374-386`) temporarily removes `WS_EX_TRANSPARENT` and pops a menu (Enable/Disable Click-Through, Close). Click-through is re-applied afterwards (`:388-405`, `:630-666`).
- Normal mode: drag by the title bar (`:604-628`), right-click the title for a menu (toggle click-through, reset to 600×400 @200,200, close). ESC closes (`:569-575`).

**Persistence**
- Config key `overlays.<overlay_id>` = `{position:{x,y}, size:{width,height}, opacity:0-255 (default 200), click_through:bool}` (`:229-271`). It is written via `config_manager.set` only. The overlay never calls `save_config()`, so values reach disk only when something else saves (config dialog `gui_module.py:456`, Discord toggle `main_frame.py:673`, `renew_config`).
- `renew_config` (`config_utils.py:222-294`) replaces the config with the template on each new version and preserves only the keys listed at `:241-245`, which does not include `overlays`. The local `src/config.json` currently has no `overlays` key.
- Slider saves are throttled at 1 s (`:537-543`).
- Cleanup (`_cleanup_overlay` `:578-597`) stops timers and calls `widget_instance.Destroy()`.

**`OverlayManager`** (`overlay_manager.py`)
- Singleton via `get_instance()` (`:31-36`). Registry is `_active_overlays: Dict[str, DynamicOverlay]`.
- `create_overlay(widget_class, widget_args, widget_kwargs, overlay_id, size, position, title)` (`:38-119`): if the id exists it raises the existing overlay; otherwise it creates one and binds `EVT_CLOSE` for cleanup.
- `toggle_overlay(widget_class, ...)` (`:171-216`) uses the stable id `f"{ClassName}_overlay"`. This matters for persistence: `OverlayMixin._create_widget_overlay` uses a timestamp id, so those settings never persist.
- Also: `close_overlay`, `close_all_overlays`, `has_overlay_for_widget`.
- `initialize_hotkeys()` (`:269-305`) hard-codes ctrl+alt+1 → `overlay_toggle_stalled`, ctrl+alt+2 → `overlay_toggle_shared_logs`, ctrl+alt+0 → `overlay_toggle_all`, ctrl+alt+escape → `overlay_close_all`, with lazy imports of `StalledWidget`/`SharedLogsWidget`.

**`OverlayMixin`** (`overlay_mixin.py`) — the contract a widget must meet
- Subclass `wx.Panel` (or another `wx.Window`) and `OverlayMixin`. The constructor's first parameter must be `parent`.
- In the widget's own right-click menu, call `add_overlay_toggle_option(menu, ctx)` (`:96-141`) or `add_overlay_context_option` (`:41-94`).
- Optional overrides: `_get_overlay_widget_args(ctx) -> (args, kwargs)` (`:219-234`), `_get_overlay_default_size()` (defaults hard-coded by class name, `:236-253`), `_get_overlay_default_position()`.
- Because a fresh instance is created, live data must come from MessageBus subscriptions or class-level shared state.
- Override `Destroy()` to `message_bus.off(...)` and stop timers. `StalledWidget.Destroy` (`stalled_widget.py:673-687`) is the correct template.
- Only `StalledWidget` (`stalled_widget.py:16`) and `SharedLogsWidget` (`shared_logs_widget.py:10`) use the mixin.

**`GameFocusDetector`** (`services/game_focus_detector.py`)
- Hard-coded target: title "Star Citizen", class "CryENGINE", process "StarCitizen.exe" (`:24-26`).
- A daemon thread polls every 0.5 s with `GetForegroundWindow` plus a full `EnumWindows` (`:106-160`). Callbacks are delivered with `wx.CallAfter` when wx is importable.
- `additional_targets` count only when no SC window exists (`:93-102`). So while SC is running, hotkeys fire only when SC itself has focus.

**`HotkeyManager`** (`services/hotkey_manager.py`)
- Uses pynput `keyboard.GlobalHotKeys`.
- `register_hotkey(default_combo, event_name, description, category)` (`:78-118`) is config-first: it reads `hotkeys.<event_name>` and restarts the listener on every registration.
- When pressed: if `hotkey_system.game_focus_required` (default True) and the game is not focused, the press is blocked; otherwise `message_bus.emit(event_name)` (`:307-325`).
- `start_listening()`, `shutdown()`. Singleton `get_hotkey_manager()` (`:369-401`) needs `get_config_manager()`.
- System hotkeys registered in `main_frame.py:235-246`: ctrl+alt+m/s/c/r/n.

**Borderless / fullscreen:** not verified in code or docs. The only mechanisms are wx `STAY_ON_TOP` and a layered, transparent window. The memory-bank doc (`.cursor/rules/memory-bank/11-dynamic-overlay-system.mdc`) does not mention fullscreen and has inaccuracies: it cites `setup_overlay_mixin()`, which does not exist, and an `overlay_settings` key, whereas the code uses `overlays.<id>`.

**Adding a custom-drawn overlay (e.g. a shield/hull gauge)** needs, on the current design:
- a `wx.Panel` subclass with `__init__(parent, ...)` that paints on `EVT_PAINT` (BufferedPaintDC/GraphicsContext), subscribes to a bus event (e.g. `player_state`) and marshals updates with `wx.CallAfter(Refresh)`, and unsubscribes in `Destroy()`;
- opening it via `OverlayManager.get_instance().toggle_overlay(GaugeWidget, size=..., position=...)`;
- registering a hotkey through `get_hotkey_manager().register_hotkey(...)` plus `message_bus.on(...)`, because `initialize_hotkeys` is a hard-coded list;
- accepting the fixed frame chrome: dark background, 25 px title bar visible in normal mode, whole-window alpha only;
- a separate fix if overlay geometry should survive restarts (call `save_config`).

## 3. Real-time layer

**What is used**
- Only Supabase Realtime **broadcast** and **presence**, on a single channel named `'general'`: config `presence.key = username`, `broadcast.self = True` (`realtime_bridge.py:337-342`).
- **`postgres_changes` is not used anywhere** (grep finds no matches).
- One broadcast event name: `"realtime-event"` (`:371-374`, `:546`).

**Client model** (`supabase_manager.py`)
- The sync client is created with `create_client(url, key)` (`:174`). The URL is derived from the JWT `ref` claim of `supabase_key` (`_extract_url_from_key` `:78-124`). A key that is not a three-part JWT fails at `:97`.
- `connect_async(username)` (`:192-264`) first calls `self.supabase.auth.sign_in_anonymously({"options":{"data":{"username":username}}})` (`:223-225`). The result is unused, and failure is only a warning. It then runs `create_async_client(url, key, AsyncClientOptions(schema="public"))` and `realtime.connect()` through `run_coroutine`. No `set_auth` is called (`:247`), so the realtime socket uses the anon key and is not tied to the anonymous session. Usernames are self-asserted from Game.log.

**Threading and asyncio** (`realtime_bridge.py`)
- `connect()` (`:144-190`) starts a dedicated `asyncio` loop thread (`_start_event_loop` `:249-288`, with a `time.sleep(0.5)`).
- Every async call goes through `_run_in_loop(coro)`, which does `run_coroutine_threadsafe(...).result(10)` (`:307-322`). This **blocks the calling thread for up to 10 s**.
- The bridge's bus handlers (`_handle_realtime_event`, `set_username`, `_handle_shard_version_update`) run on the single MessageBus worker thread. Each outgoing broadcast therefore stalls all bus delivery for one network round trip.
- Module global `_realtime_bridge_instance` / `RealtimeBridge.get_instance()` (`:17`, `:52-56`). Helper `run_coroutine()` (`:20-45`).

**Connection trigger**
- `message_bus.on("username_change", self.set_username)` (`:115`). `set_username` (`:119-142`) connects, or disconnects and reconnects, when the username changes to a valid value.
- `realtime_disconnect` (emitted by `log_analyzer.reset_state`) disconnects (`:804-808`).

**Presence**
- Payload from `_build_presence_dict` (`:324-332`): `{username, shard, version, status:'online', mode}`.
- `track()` is called on SUBSCRIBED (`:343-359`), on every heartbeat, and on `shard_version_update` (`:398-425`, skipped if unchanged).
- `on_presence_sync/join/leave` all call `_handle_presence_sync`, which emits `users_online_updated(list)` (`:427-455`). Each item is `{username, shard, version, status, mode, last_active ('%Y-%m-%d %H:%M:%S' from the ping-based `self.last_activity`), metadata}`. Only these keys are copied, so new presence fields would need adding here.
- `get_connected_users()` (`:457-491`) is a synchronous snapshot.

**Broadcast envelope** (`_handle_realtime_event` `:531-565`)
- Sent as `send_broadcast('realtime-event', {username, timestamp(iso), shard, event_data})`.
- On receipt (`_handle_realtime_event_broadcast` `:567-675`):
  1. `actor_profile` → local `actor_profile` event;
  2. global mode/shard filters on `event_data.raw_data.mode/shard` (`_passes_global_filters` `:879-901`);
  3. content exclusion set;
  4. per-username filter (`filter_broadcast_usernames`);
  5. stalled-if-online filter;
  6. `type=='ping'` → update `last_activity` and **return**;
  7. if `type` is in `notifications_events` → `show_windows_notification`;
  8. emit `remote_realtime_event(username, event_data)`.

**`event_data` shapes in use**
- Log events (`log_analyzer.py:1198-1203`): `{timestamp, type:<pattern_name>, content:<formatted msg>, raw_data:{regex groups + player, action, username, mode, shard, version, script_version, datetime}}`.
- `ping`: `{type:'ping', username, timestamp}` (`:719-724`).
- Connect notice: `{username, timestamp, shard, version, last_active, metadata:{content, type:'info'}}` (`:377-384`).
- `chat_message`: `{type, chat, message, timestamp, sender}` (`chat_widget.py:427-433`).
- `shared_alarm`: `{type, name, seconds, content}` (`alarms_timers_widget.py:692-697`).
- Tournament events use **`event_type`**, not `type`: `tournament_activated` / `tournament_completed` (`tournament_manager.py:119-125`, `:354-360`).

**Heartbeat and reconnect**
- `_heartbeat_loop` (`:704-737`) runs every `active_users_update_interval` seconds (code default 30 `:77`; template and local config 120). Each tick does `track(presence)` and broadcasts a `ping`.
- `_ping_missing_loop` (`:757-802`) checks every 5 s. If no ping from anyone (own pings count, since `self:True`) for **120 s, hard-coded**, it emits `broadcast_ping_missing`; if `auto_reconnection` is set, it calls `reconnect()` (disconnect + connect, guarded by a non-blocking lock `:810-849`) and emits `realtime_reconnected`.
- Inference, not verified: with a 120 s heartbeat and a 120 s threshold, a lone user can trigger spurious reconnects.

**Rate limiting** (`core/rate_limiter.py`)
- `MessageRateLimiter(timeout=300, max_duplicates=1, cleanup_interval=60, global_limit_count=None, global_limit_window=None)`; `.should_send(message, message_type=None) -> bool`; `.get_stats()`. Pure Python, thread-locked.
- Users:
  - `log_analyzer.py:49` module limiter, keyed `f"{pattern}:{content}"` for both `discord` (`:470`) and `realtime` (`:1189`);
  - `main.rate_limiter` for stdout (`:1429`);
  - `NotificationManager`: 1 duplicate per 300 s, max 2 per 30 s (`notification_manager.py:32-34`).
- The bridge itself has **no** rate limit. Chat, alarms and pings bypass all limits.
- `send_realtime_event` also drops events unless `current_mode=="SC_Default"` or debug mode is on (`log_analyzer.py:1174-1175`), and requires the pattern to be in config `realtime` (`:1177`).

**Adding a ~1 Hz `player_state` snapshot**
- Option A (broadcast): `message_bus.emit("realtime_event", {"type":"player_state", ...})` directly; do **not** route it through `send_realtime_event`, which has the content dedupe and SC_Default gate. Receivers would filter `remote_realtime_event` by `type`. Changes needed:
  - `SharedLogsWidget` does not filter by type and would add a row per snapshot (`shared_logs_widget.py:70-88`);
  - snapshots lacking `raw_data.mode/shard` pass the global filters only while `include_unknown_*` is True (defaults True, `realtime_bridge.py:99-100`);
  - each send blocks the bus thread (`_run_in_loop`);
  - each emit is kept in bus history (1000 messages, `message_bus.py:114`) and, in debug mode, `repr(args)` is formatted.
- Option B (presence): extend `_build_presence_dict` and the dict built at `:435-443`.
- Supabase-side quotas (messages/sec, connections) are not handled anywhere in the code; not verified.

## 4. Log analysis

**Class:** `LogFileHandler(watchdog FileSystemEventHandler)` (`core/log_analyzer.py:94`).

**Tailing**
- `startup()` (`:1386-1461`) uses watchdog **`PollingObserver`** (`:14`). It schedules the *log directory* and the `ScreenShots` folder, both non-recursive (`:1448-1450`).
- The GUI path is `MonitoringService.run_monitoring` → `log_analyzer.startup(...)` → `observer.start()` (`monitoring_service.py:93-133`). **`process_all=True` is hard-coded** (`:49`), so at startup the whole log is parsed with `send_message=False` (no Discord/realtime/DB) to rebuild state (`process_entire_log` `:825-848`; it calls `wx.YieldIfNeeded()` from a worker thread, `:838-840`). After that it tails.
- `on_modified` → `process_new_entries` (`:792-823`): `getsize`; if `last_position > size` it treats the file as **truncated** → `reset_state()`; opens with `encoding='utf-8', errors='ignore'`, `seek(last_position)`, `readlines()`, `tell()`. There is no partial-line buffering (inference: a half-written line could be split).
- **Rotation:** `on_created` for the log path → `reset_state()` + reprocess (`:595-607`).
- `reset_state` (`:1141-1160`) clears shard/version/mode, resets username to config `username`, and emits `mode_change`, `shard_version_update`, `username_change`, `realtime_disconnect`.
- Environment switching: `live_log_path`/`ptu_log_path`/`auto_environment_detection`; a config thread checks every 30 s and emits `environment_changed`, and `MonitoringService` restarts (`config_utils.py:656-849`, `monitoring_service.py:160-193`).

**State tracked**
- `username` (from `nickname=` in `<Channel Connection Complete>`), `current_mode` (`gamerules=` from `<Context Establisher Done>`), `current_version` (`<ReuseChannel>` endpoint prefix, e.g. pub/ptu), `current_shard`, `block_private_lobby_recording` (EALobby Network Custom/Online), `in_ea_mode`.
- `current_shard` comes **only** from a QR code: Auto-Shard sends console keys `r_DisplaySessionInfo 1` + PrintScreen (`main_frame.py:642-660`); the new screenshot is cropped 200×200 top-right, binarized, decoded with pyzbar, and tokens [1] and [3] are taken (`log_analyzer.py:609-764`).
- **No ship or vehicle state is tracked.** `actor_state` is initialised and never used.

**Hard-coded regexes** (not in config): `mode_start_regex`, `nickname_regex`, `mode_end_regex`, `server_endpoint_regex`, `lobby_type_regex` (`:141-153`); VIP regexes are built from `important_players` (`:892-908`).

**Config-driven patterns** (`src/config.json.template:23-32`; the local `src/config.json` has the same 8 keys): `player_death`, `actor_death`, `actor_stall`, `connected`, `quantum_jump`, `vehicle_destruction`, `connection_flow`, `corpse`. Related keys: `messages` (format strings, `:43-55`), `colors`, `discord`, `realtime` list (`:11`), `scraping` (`:12`), `google_sheets_mapping:["player_death"]` (`:8`).

**Dispatch:** `parse_log_entry` (`:872-890`) runs in this order:
1. `detect_vip` (does not stop processing);
2. `detect_mode_change` (returns on match);
3. patterns listed in `google_sheets_mapping`;
4. the remaining `regex_patterns`.

The first match wins. `detect_and_emit_generic` (`:1092-1134`):
- adds `player`, `action=Title Case(pattern)`, `username`, and state (`add_state_data` `:364-393`: mode, shard, username, version, script_version, datetime);
- `output_message` → `message_bus.publish(content, timestamp, level, pattern_name)`; the log pane colours lines by `pattern_name` from `colors`;
- if `send_message`: Discord webhook; `update_data_queue` if the pattern is in `google_sheets_mapping` (this name controls persistence for **both** providers); `send_realtime_event`; `async_profile_scraping`.

**Path to the data provider**
- `update_data_queue` (`:550-589`) drops PTU versions and private EA lobbies, tags `tournament_id`, then queues.
- `process_data_queue` (`:481-548`) batches up to 20 items per 0.5 s → `data_provider.process_data([{data, sheet: data.get('sheet', current_mode)}])`. The table name is effectively the game mode (`sc_default`, `ea_squadronbattle`, …).

## 5. Data layer

**Provider selection** (`get_data_provider(config_manager)`, `data_provider.py:2212-2266`)
- `datasource=='supabase'` → a **new** `SupabaseDataProvider` per call. Its constructor makes an RPC `execute_generic_query('SELECT 1')` and creates the function if missing (`:363-459`).
- If Supabase cannot connect, it sets `datasource='googlesheets'` and falls back. The final fallback is `GoogleSheetsDataProvider('')` (`:2266`).
- `ConfigManager.setup_data_providers()` (`config_utils.py:467-503`) also falls back to googlesheets.
- The default datasource is `'googlesheets'` everywhere (template `:9`, `override_with_parameters` `:556-569`).

**`DataProvider` ABC** (`:11-76`): `fetch_data(table, username)`, `is_connected()`, `process_data(batch)`, `fetch_config()`, `purge(table, username)`.

**`SupabaseDataProvider`**
- Writes: `process_data` → `supabase_manager.insert_data(sheet, lowercased data minus direction_x/y/z)` (`:563-628`).
- Reads: `fetch_data` handles special views `resumen`, `resumen_mes_actual`, `resumen_mes_anterior` (created on demand, `:860+`, `:1146+`, `:1428+`), config `tabs` via `execute_generic_query` with string-built SQL (`:461-524`), and other tables via PostgREST `select('*')` with an optional `.eq('username')` (`:740-858`).
- Also `fetch_config()` from table `config` key/value (`:1716-1812`), `fetch_record_hashes` (paged), tournament CRUD on `tournaments` / `tournament_corpses` (`:1998-2198`), `execute_sql`.

**Dynamic DDL** (`supabase_manager.py`)
- `_execute_sql(sql)` → RPC **`run_sql(query)`** (`:367-394`).
- `_create_table(name, sample_data, enable_rls=True, rls_policies=None)` (`:396-576`) infers columns: `id uuid pk`, `created_at`, optional generated `hash_value = md5(username||killer||victim||timestamp)`, then BOOLEAN/BIGINT/NUMERIC/JSONB/TEXT by value type. Default RLS is **Public SELECT true, Public INSERT true**, UPDATE/DELETE only `CURRENT_USER='postgres'` (`:486-507`).
- `insert_data` auto-creates the table on first insert, with retries (`:578-664`).
- `get_metadata()` → RPC `get_metadata` (cached; invalidated on `schema_change`). `purge_table` uses string SQL.
- `run_sql` is `SECURITY DEFINER EXECUTE query` (`src/supbase_functions.sql:2-12`, `supabase_onboarding.py:28-40`), and `execute_generic_query` is also `SECURITY DEFINER` (`data_provider.py:418-434`). No GRANT restrictions appear in the code, so anyone holding the anon key can run arbitrary SQL.

**Onboarding** (`data/supabase_onboarding.py`)
- `check_needs_onboarding(cfg)` tests `rpc('run_sql', {'query':'SELECT 1'})`.
- `SupabaseOnboarding.start_onboarding()` (`:76-245`) shows the `run_sql` SQL for the user to paste into the dashboard, polls for it, creates `get_metadata` through `run_sql`, creates the `config` table, and on cancel/failure calls `_switch_to_google_sheets()`.

**Credentials:** plaintext `supabase_key` in `config.json` next to the exe/script (`config_utils.py:165`). `config.json` is gitignored (`.gitignore:163`).

**Tables and functions seen in code**
- Mode tables: `sc_default`, `ea_*`.
- `materials` (form tab), `config`, `tournaments`, `tournament_corpses` (DDL in `tournament/tournament_schema.py:16-50`, RLS enabled).
- Views: `resumen_view`, `resumen_mes_actual_view`, `resumen_mes_anterior_view`.
- RPCs: `run_sql`, `get_metadata`, `execute_generic_query`, `list_tables` (SQL file only).
- The `active_users` table and the row counts claimed in `CLAUDE.md` are not referenced in code; unverified.

**`data/data_transfer.py`:** one-shot Google Sheets → Supabase copy (`DataTransfer.transfer_all_data`, `transfer_config`, hash-based dedupe).

**Files referencing Google Sheets** (occurrence counts): `src/bot/bot.py` (8), `src/bot/config.json.template` (2), `src/config.json.template` (3), `helpers/core/config_utils.py` (23), `helpers/core/data_provider.py` (35), `helpers/core/log_analyzer.py` (11, mostly the `google_sheets_mapping` name), `helpers/data/data_transfer.py` (24), `helpers/data/supabase_onboarding.py` (19), `helpers/services/monitoring_service.py` (6), `helpers/ui/data_display_manager.py` (1), `helpers/ui/gui_module.py` (15: datasource choice, webhook field, `DataTransferDialog`), `helpers/ui/main_frame.py` (10).

## 6. MessageBus (`core/message_bus.py`)

**API**
- `MessageBus` is a singleton via `__new__`. Module instance `message_bus`; **`message_bus.start()` runs on import** (`:487-489`).
- `publish(content, timestamp=None, level=MessageLevel.INFO, pattern_name=None, metadata=None)` puts a message on a `queue.Queue`.
- `subscribe(name, callback, replay_history=False, max_replay_messages=100, min_replay_level=None)`; a duplicate name replaces the callback.
- `unsubscribe(name)`, `set_filter(name, 'level'|'patterns', value)`, `get_history(...)` (history 1000).
- `emit(event_name, *args, **kwargs)` publishes a DEBUG message with `metadata={'is_event':True, event_name, args, kwargs}` (`:398-445`).
- `on(event_name, cb) -> subscription_id` (`f"event_{name}_{int(time.time())}_{id(cb)}"`) wraps the callback as a normal subscriber (`:447-474`). `off(subscription_id)`.
- `set_debug_mode` / `is_debug_mode` is the global debug flag.

**Threading guarantees**
- One daemon worker thread delivers every message to every subscriber, in FIFO order (`:163-211`). Each `on()` is a separate subscriber that sees *all* traffic.
- **Callbacks run on the worker thread, never on the wx main thread**; handlers must use `wx.CallAfter`. Several do not: `main_frame.on_shard_version_update`/`on_mode_change` (`main_frame.py:510-543`), `shard_list_widget._on_mode_change` (`:67-69`).
- Exceptions are printed and swallowed (`:201-203`). There is no lock around the `subscribers` list. There is no wildcard support: `test_realtime_cli.py:90`'s `on("*")` matches only an event literally named `"*"`.

**Events** (emitter → main subscribers)

Log analysis and state:
- `username_change(username, old)` — `log_analyzer.py:926,1159` → main_frame, `RealtimeBridge.set_username`, chat, alarms, tournament_widget.
- `mode_change(new, old, live=)` — `log_analyzer.py:975,1015,1157` → main_frame (Shard button), shard_list (auto-shard).
- `shard_version_update(shard, version, username, mode[, private])` — `log_analyzer.py:733,983,1021,1059,1158` → labels, presence, ConnectedUsersPanel, ShardListWidget, RecordingSwitch.
- `realtime_disconnect()` — `log_analyzer.py:1160` → bridge disconnect.

Realtime:
- `realtime_event(dict)` — `log_analyzer.py:1206`, `chat_widget.py:436`, `alarms_timers_widget.py:692`, `tournament_manager.py:119,354` → bridge broadcast.
- `remote_realtime_event(username, event_data)` — `realtime_bridge.py:668` → SharedLogs, Stalled, Chat, Alarms, CorpseDetector, TournamentWidget.
- `users_online_updated(list)` — `realtime_bridge.py:444` → ConnectedUsersPanel, ShardList, Chat, TournamentCreationDialog.
- `broadcast_ping_missing()` / `realtime_reconnected()` — `realtime_bridge.py:764/786` → status bar, connection icon, reconnect alert.
- `show_windows_notification(text)` — many emitters → `NotificationManager` popup (another `STAY_ON_TOP` frame).

Profiles:
- `actor_profile(player, org, enlisted, metadata)` — `log_analyzer.py:1282`, `realtime_bridge.py:602`, `async_profile.py:87` → `log_analyzer._on_actor_profile`.
- `request_profile(event_data, source)` — main_frame, stalled, shared_logs, org_members → profile scraping.
- `force_broadcast_profile`, `send_discord` — `profile_cache.py` → log_analyzer.
- `profile_cached` → ProfileCacheWidget. `search_organization` → OrgMembersWidget.

Config and infrastructure:
- `config_updated(key_path)` — dotted keys only, `config_utils.py:403` → VIP recompile.
- `config_saved(old_config=, new_config=, config_manager=)` and `datasource_changed(old, new)` → main_frame.
- `environment_changed(old, new, path)` → MonitoringService.
- `schema_change()` → metadata cache invalidation.

Hotkeys (emitted by `HotkeyManager` as `emit(event_name)`):
- `system_toggle_monitoring|system_auto_shard|system_open_config|system_toggle_recording|system_toggle_notifications`;
- `overlay_toggle_stalled|overlay_toggle_shared_logs|overlay_toggle_all|overlay_close_all`.

Chat, alarms, org search, tournaments:
- `chat_message_received` (self-loop inside chat_widget).
- Emitted with no subscriber: `chat_message_sent`, `timer_lap_recorded`, `timer_state_changed`, `alarm_expired`, `org_search_cleared`, `org_search_complete`, `corpse_confirmed`, `tournament_statistics_updated`.
- Tournament events: `tournament_created/activated/paused/resumed/completed/archived/deleted`, `participant_added`, `tournament_status_changed`, `tournament_corpse_detected`, `user_left_tournament`, `corpse_record_deleted`, `combat_event_deleted`.

Subscribed but never emitted: `application_startup` (`tournament_manager.py:23`), `connected_users_updated` (`tournament_widget.py:608`), `chat_user_joined/left` (`chat_widget.py:192-193`), `send_realtime` (`log_analyzer.py:169`).

## 7. Widgets for a "participants" view

| Widget | What it shows | Data source | Overlay support |
|---|---|---|---|
| `ConnectedUsersPanel` (`widgets/connected_users_panel.py`) | Left: `ShardListWidget` + users `DarkListCtrl` (columns Filtrar/Usuario/Shard/Versión/Estado/Modo/Última actividad), mode/shard/stalled filter checkboxes that write into `RealtimeBridge` attributes, `AlarmsTimersWidget` + `SharedLogsWidget`, Refresh/Clear/Reconnect buttons. Right: `OrgMembersWidget`, `ProfileCacheWidget`, `FreezerWidget`. Double-click toggles a per-user broadcast filter (`:356-363`, `:556-566`). | `users_online_updated`, `shard_version_update`, `broadcast_ping_missing` (`:42-44`); reaches into `wx.GetTopLevelParent(self).realtime_bridge` (`:444-447`) and `_realtime_bridge_instance` (`:509`, `:547`, `:559`). `_ping_timer` is started but never bound (`:206-207`). | No |
| `ShardListWidget` (`shard_list_widget.py`) | Player / Shard (`region_number`, parsed `:44-55`) / Time history, deduped per user; "Auto-shard en modo Live" checkbox emits `system_auto_shard` on a live `mode_change` to `SC_Default`. | `shard_version_update`, `users_online_updated`, `mode_change` (`:39-42`) | No |
| `SharedLogsWidget(DarkListCtrl, OverlayMixin)` (`shared_logs_widget.py`) | Columns Hora/Hora local/Usuario/Tipo/Contenido/Shard/Modo; class-level shared list (500). The first instance is the "controller" and the only subscriber; others are listeners refreshed via `wx.CallAfter`. Context menu: content filters (stored in bridge), Get Profile, overlay toggle, clear. | `remote_realtime_event`, **every type except `ping`** (`:61`, `:90-118`). `Destroy` calls `message_bus.off("remote_realtime_event", cb)` with 2 args (`:313`), but `off()` takes 1 → the TypeError is swallowed and the subscription leaks. Listeners are never promoted if the controller dies. | **Yes** (ctrl+alt+2) |
| `ChatWidget` (`chat_widget.py`) | `@all` and ad-hoc chats, history, input, user-selection dialog. | Sends `realtime_event` `type:'chat_message'`; receives `remote_realtime_event` (ignores own) → `chat_message_received`; `users_online_updated` and `RealtimeBridge.get_connected_users()` for the user list. Recipients are not implemented (`:442-451`, TODO); everything is broadcast on `general`. | No |
| `AlarmsTimersWidget` (`alarms_timers_widget.py`, 1157 lines) | Stopwatches with laps and countdown alarms (classes `Timer` `:33`, `Alarm` `:149`); share an alarm to others. | Sends `realtime_event` `{type:'shared_alarm', name, seconds, content}` (`:692`); receives `remote_realtime_event` `shared_alarm` → local alarm `[sender] name` (`:707-757`). | No |
| `StalledWidget(wx.Panel, OverlayMixin)` (`stalled_widget.py`) | Players reported as stalled by any user: count, sources, age, progressive TTL (300 s first / 200 s returning, +30 s per extra source, +2 s per stall, +10 s per history, cap 600 s; `:105-138`), with an intensity colour. Per-instance data, so an overlay starts empty. | `remote_realtime_event` `type=='actor_stall'` (`:258-316`). Per the 4.9 doc, `actor_stall` no longer appears in logs. | **Yes** (ctrl+alt+1) |
| `FreezerWidget` / `FreezerPanel` (`freezer_widget.py`, `freezer_panel.py`, near duplicates) | Local "snapshot" index in `<app_path>/SCLogAnalyzer.freezer/freezer_index.json`; snapshot creates placeholder log/screenshot files (`freezer_widget.py:72-101`). | None (local disk) | No |
| `DarkListCtrl(wx.ListCtrl)` (`dark_listctrl.py`, 358 lines) | Dark-themed native list: disables uxtheme on the list and header (`:54-70`), click-to-sort with type detection, auto column sizing. | Imports only wx, ctypes, win32gui | Base class only |

## 8. Packaging and update

- **PyInstaller** (`src/build.py:740-773`, `SCLogAnalyzer.spec`, CI `build-on-tag.yml:33-50`): `--onefile --windowed --clean`; hidden imports `wx._xml`, `wx._core`, `wx.richtext`, `wx.xml`, `wx.xrc`; `--add-data` `config.json.template` and 3 assets; `--add-binary` pyzbar `libiconv.dll` and `libzbar-64.dll` from `.venv`; icon `SCLogAnalyzer.ico`. The `.spec` file has absolute paths of one PC.
- **Nuitka** alternative: `build.py:795-865`.
- `build.py` (1185 lines) also handles version bumps in `version.py` (MAJOR/MINOR/RELEASE/MATURITY/PATCH = commit hash, plus `COMMIT_MESSAGES`), git commit/tag/push via plumbum, venv activation, and the requirements update.
- CI triggers on tags `v*.*.*`/`test-*`, Python 3.12, uploads `SCLogAnalyzer-<tag>.zip` to a GitHub release, sends a Discord webhook, builds a Docker image of the bot, and deletes all but the latest 3 releases.
- **Updater** (`services/updater.py`):
  - `check_for_updates` queries `https://api.github.com/repos/IJOL/SCLogAnalyzer/releases` (`:14`), keeps releases whose name starts with "SCLogAnalyzer", and compares numeric `vX.Y.Z`;
  - `download_and_update` downloads the first asset zip, copies the new exe to `SCLogAnalyzer_updater.exe`, launches it with `(target_dir, exe)` and exits;
  - `update_application` (when `argv[0]` is the updater) replaces the exe with retries and relaunches.
- `version.py`: `VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"` = `v0.17.3-e34d102-onyx`.
- **requirements.in** (unpinned): wxPython, watchdog, requests, beautifulsoup4, pyinstaller, nuitka, discord.py, Pillow, pyzbar, pywin32, pynput, mss, psutil, webcolors, supabase, python-dotenv, pyperclip, plumbum, pytest, pytest-mock, playwright.
- **requirements.txt** pins (header says Python 3.12.10, 2025-10-18): wxPython 4.2.3, supabase 2.15.3, realtime 2.4.3, gotrue 2.12.0, postgrest 1.0.2, storage3 0.11.3, supafunc 0.9.4, httpx 0.28.1, websockets 14.2, websocket-client 1.8.0, aiohttp 3.12.12, pydantic 2.11.7, PyJWT 2.10.1, watchdog 6.0.0, pynput 1.8.1, pywin32 310, psutil 7.0.0, pillow 11.2.1, pyzbar 0.1.9, mss 10.0.0, requests 2.31.0, beautifulsoup4 4.13.4, discord.py 2.3.2, webcolors 24.11.1, python-dotenv 1.1.0, pyperclip 1.9.0, plumbum 1.9.0, pyinstaller 6.14.1, Nuitka 2.7.7, playwright 1.54.0, pytest 8.4.0, pytest-mock 3.14.1, SQLAlchemy 2.0.41 (plus transitive packages).
- No grpcio/protobuf and no pytest-cov/coverage are listed or installed. The installed versions of the key packages in `.venv` match the pins.

## 9. Coupling assessment

**Cleanly reusable as-is** (no project imports when copied):
- `core/rate_limiter.py` (stdlib only).
- `widgets/dark_listctrl.py` (wx, ctypes, win32gui).
- `services/game_focus_detector.py` (win32gui, win32process, psutil, optional wx; SC title/class/exe hard-coded `:24-26`).
- `core/message_bus.py` (stdlib only, but it starts a thread and adds a logging handler on import).
- `scraping/profile_parser_standalone.py` (its docstring says "no internal deps").

**Lightly coupled** (need a `.get()`-style config object plus `message_bus`):
- `services/hotkey_manager.py`: the class takes `config_manager`; the singleton getter pulls `get_config_manager`.
- `overlay/overlay_base.py`: `ConfigManager.get_instance()` (`:101`), `message_bus`, `debug_utils`.
- `overlay/overlay_manager.py`: its `initialize_hotkeys` hard-codes app widgets.
- `overlay/overlay_mixin.py`.
- `core/supabase_manager.py`: module singleton; uses `config.get('supabase_key')`; mixes relative imports (`.config_utils`, `.message_bus`) with absolute ones.
- `core/realtime_bridge.py`: needs the `supabase_manager` singleton, `message_bus`, and `NotificationManager` (wx); channel and event names are hard-coded.

**Heavily coupled:**
- `log_analyzer.py`: config singleton, `__getattr__` config passthrough, TournamentManager, ProfileCache, scraping, Discord, data provider, `main.in_gui` function attributes.
- `data_provider.py`, `config_utils.py` (auto-connects Supabase in `__init__` `:179-181`, fetches dynamic config, renews from template).
- All of `ui/*`, `ConnectedUsersPanel`, the tournament modules.

**Singletons and globals:** `message_bus`, `get_config_manager()`/`ConfigManager.get_instance()`, `supabase_manager`, `_realtime_bridge_instance`, `NotificationManager` (`__new__`), `OverlayManager.get_instance()`, `get_hotkey_manager()`, `ProfileCache.get_instance()`, `SharedLogsWidget` class-level state.

**Import-time side effects**
- Importing *any* `helpers.core.*` runs `helpers/core/__init__.py:6-16`, which eagerly imports `log_analyzer`, `data_provider`, `supabase_manager`, `realtime_bridge`. That pulls in watchdog, PIL, pyzbar (needs DLLs), bs4, requests, supabase, wx, and the tournament modules. It also triggers `log_analyzer.py:30-34` `logging.basicConfig(level=ERROR, filename=<dir of argv[0]>/<argv0 stem>.log)`, which overrides the host app's root logging; this is why `src/gui.log` exists.
- `message_bus.py:11-15` (logger handler) and `:487-489` (starts the thread).
- `supabase_manager.py:786` instantiates the singleton.
- `freezer_*.py:11-12` compute `FREEZER_DIR`.
- `helpers/widgets/__init__.py` and `helpers/ui/__init__.py` import every widget and the main frame.
- `gui.py:4-10` sets DPI awareness.

**Things that make "import as a library" painful**
- Top-level package names `helpers` and `version` need `src/` on `sys.path` and can collide with the host app's own packages. There are 69 function-level (lazy) `helpers` imports, used to dodge circular imports (`planning_docs/plan-import-refactor-circular-dependencies.md:12-17`: config_utils ↔ data_provider ↔ supabase_manager).
- `get_application_path()` is the directory of `sys.argv[0]` (`config_utils.py:85-97`), so `config.json` would be read and written next to the *host* script.
- Hard-coded names: registry `Software\SCLogAnalyzer\WindowInfo` (`main_frame.py:30`, `window_state_manager.py:9`), the startup Run entry "SCLogAnalyzer" (`gui_module.py:123-124`), the mutex, the GitHub repo URL, the "SC Log Analyzer" focus target (`hotkey_manager.py:57`), and Supabase channel `'general'` / event `'realtime-event'`. If the new app used the same Supabase project with these names, it would share presence and broadcast traffic with SCLogAnalyzer users.
- `__getattr__` config passthroughs hide bugs (`main_frame.py:468-487`, `log_analyzer.py:173-193`, `config_utils.py:856-871`). For example, `self.on_freeze` (`main_frame.py:342`) and `self.on_recording` (`main_frame.py:245`) are defined nowhere and silently resolve to `None`.
- The bridge blocks the bus thread (§3); wx is called from non-main threads; dead or leaked subscriptions (§6, §7).

**Config keys used in code:**
- Data/logging: `datasource`, `supabase_key`, `google_sheets_webhook`, `google_sheets_mapping`, `log_file_path`, `live_log_path`, `ptu_log_path`, `auto_environment_detection`, `regex_patterns`, `messages`, `colors`, `realtime`, `scraping`, `tabs`, `qr_threshold`, `username`, `version`, `process_all`, `process_once`.
- Discord: `discord`, `discord_webhook_url`, `live_discord_webhook`, `ac_discord_webhook`, `technical_webhook_url`, `use_discord`.
- Players/notifications: `important_players`, `console_key`, `notifications_enabled`, `notifications_events`, `notifications_duration`, `profile_cache_max_size`.
- Limits/realtime: `rate_limit_timeout`, `rate_limit_max_duplicates`, `auto_reconnection`, `active_users_update_interval`, `data_provider_max_retries`, `data_provider_retry_delay`.
- Nested: `hotkey_system.{enabled,game_focus_required,target_windows}`, `hotkeys.<event>`, `overlays.<id>`, `tournament.*`.

## 10. Tests and docs

**Tests**
- There is no `tests/` directory and no `pytest.ini`, `conftest.py`, `pyproject.toml`, `setup.cfg` or coverage config.
- `.pytest_cache/v/cache/nodeids` lists 10 tests in `tests/contract/test_tournament_contract.py`; that file no longer exists. Contract tests were deleted in `5136583`.
- `src/test_realtime_cli.py` is a manual multi-process presence and broadcast simulator (`--users N`) that runs without wx.
- `validate_overlay_system()` (`overlay_manager.py:424-455`) calls instance methods on the class, so it reports failure.
- `CLAUDE.md` describes manual quickstart testing only.

**Docs**
- `.context/` contains only a gitignored `.env`; not read.
- `.cursor/rules/memory-bank/`:
  - `11-dynamic-overlay-system.mdc` gives the overlay design plus claimed performance (~1 % CPU for key polling, ~3 % while mouse polling, ~2 MB per overlay). These figures are unverified and the doc has API inaccuracies.
  - `12-stalled-ttl-system.mdc` covers the stalled TTL design.
  - `02-core-architecture.mdc` and `architecture.mdc` give an overview.
  - `context.mdc:118-146` lists technical debt: profile-system complexity, Realtime connection stability, bus-history memory.
  - `05`, `07`, `08`, `09`, `10` are 7-line stubs.
- `.spec-workflow/steering/tech.md` covers the stack and Known Limitations (Windows-only, single instance, network dependency). `structure.md` is partly stale (wrong widget locations, nonexistent `utils/`). `specs/alarms-timers-widget` and `chat-dedicated-channels/requirements.md` hold feature specs; the chat dedicated channels are not implemented.
- `CLAUDEhandoffstarcitizen.md` and `STARCITIZEN_STRINGS_VERIFICATION.md` (both untracked) are the most decision-relevant docs. The second says the Actor Death line was removed from Game.log between 19 and 20 Nov 2025 (build `10591185` → `10733565`), lists the dead patterns from the top of this report, and says `[ActorState] Corpse` became `[ActorState] Dead` (local player only). `pl_corpse.debugLog=2` is an untested hypothesis for restoring remote deaths.
- `CLAUDE.md` is untracked; its claims about imports, Python 3.11 and the `active_users` table are wrong or unverified.

---

## Top 10 reuse-relevant files

| Rank | File | Lines | Why it matters |
|---|---|---|---|
| 1 | `src/helpers/overlay/overlay_base.py` | 773 | Overlay window, click-through, opacity, persistence |
| 2 | `src/helpers/core/realtime_bridge.py` | 901 | Presence, broadcast, heartbeat, reconnect |
| 3 | `src/helpers/core/message_bus.py` | 550 | Event bus everything hangs off |
| 4 | `src/helpers/core/supabase_manager.py` | 785 | Supabase clients, auth, dynamic DDL |
| 5 | `src/helpers/core/log_analyzer.py` | 1531 | Game.log tailing, regex dispatch, state |
| 6 | `src/helpers/overlay/overlay_manager.py` | 461 | Overlay factory, registry, hotkeys |
| 7 | `src/helpers/services/hotkey_manager.py` | 493 | Global hotkeys gated by game focus |
| 8 | `src/helpers/widgets/connected_users_panel.py` | 566 | Existing participants view |
| 9 | `src/helpers/core/config_utils.py` | 871 | Config singleton every module depends on |
| 10 | `src/helpers/widgets/stalled_widget.py` | 716 | Template for a well-behaved overlay widget |

Small helpers worth copying alongside them: `src/helpers/services/game_focus_detector.py` (185), `src/helpers/widgets/dark_listctrl.py` (358), `src/helpers/core/rate_limiter.py` (73), `src/config.json.template` (84, holds `regex_patterns`).
