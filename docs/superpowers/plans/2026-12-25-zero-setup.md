# Zero setup — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app finds the game by itself (the exe's own folder, the running
game), switches the game's telemetry on in its `USER.cfg` with a passphrase both
know from the start, and tells the player in a tray balloon.

**Architecture:** two small core modules find installs (`game_finder`, pure
functions over folders; `game_process`, the one Win32 read) and a third,
`game_cfg`, keeps the app's lines in a `USER.cfg`. One service, `GameSetup`, runs
them on its own thread every 5 s and publishes what happened; the main window
turns those notices into balloons. `TelemetryService` picks the passphrase each
call uses, and hands the player's Regenerate back to SETTINGS.

**Tech Stack:** Python 3.12, standard library only (ctypes, re, secrets), wxPython
4.4, wxhud; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-zero-setup-design.md`

**History:** Tasks 2 and 3 were first built on the game's profile (bac8484,
5d19832). On 2026-12-25 the user moved the switches to `USER.cfg` and put the
passphrase in SETTINGS; the tasks below replace that code.

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\zero-setup`, branch `zero-setup`; absolute paths, `git -C`.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py` from the worktree; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir>`.
- Tests use invented files in temporary folders. They never read or write the real game folders or `src/config.json`, and never show a window or a balloon.
- Nothing reads the RSI Launcher's files: neither the app, nor a test, nor a probe (user, 2026-12-25).
- No new dependency (no psutil). The channel names come from the keys of `game.installs`, never from a second list.
- The passphrase never reaches a log, a notice, an exception text or a test's output.
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Rebase onto `main` after every commit.

## Review Focus

1. A first start with nothing known and the game open: the app learns the folder, writes the lines, and both the balloon and the overlay's hint say that the game has to be started again. (Tasks 3 and 5.)
2. A player whose other telemetry program already uses a passphrase, in the profile or on a `USER.cfg` line of their own: it goes on working. (Task 3.)
3. Regenerate in the game's Options, or a passphrase typed in SETTINGS with the game open: the overlay comes back or goes on by itself, and the next game start does not bring the old one back. (Tasks 3 and 4.)
4. A `USER.cfg` that is read-only, UTF-16, a symbolic link, empty, or without a final newline; a line of the player's after ours that switches telemetry off. (Task 2.)
5. Two copies of the app with different settings (the exe and the source): the second one takes the passphrase the game already has, instead of putting its own. (Task 3.)

---

### Task 1: Find the installs

Done: a2cdff3.

**Files:**
- Create: `src/helpers/core/game_process.py`, `src/helpers/core/game_finder.py`
- Modify: `src/config.json.template` (`game.installs.LIVE` and `.PTU` become `""`; `gamelog.enabled` becomes `true`)
- Test: create `tests/test_game_finder.py`; modify `tests/test_game_env.py`, `tests/test_settings_model.py` (all five template folders are empty; with them `GameEnvironment.installs()` is empty; Game.log is on by default)

**Interfaces — produces:**
- `game_process.process_paths(name: str) -> list[Path | None]`: one entry per running process of that name (case ignored); `None` when Windows gives no path for it; `OSError` when the process list cannot be read.
- `game_finder.GAME_EXE = "StarCitizen.exe"`
- `holds_game(folder: Path) -> bool`: `Bin64\StarCitizen.exe` is there.
- `installs_beside(exe_dir: Path | None, names) -> dict[str, Path]`
- `installs_running(paths, names) -> dict[str, Path]`
- `remember_installs(config, found: dict[str, Path]) -> list[str]`: saves into `game.installs.<NAME>` and returns the names it changed.

- [x] **Step 1: failing tests** in `tests/test_game_finder.py`. An invented install is a folder named after its channel with an empty `Bin64\StarCitizen.exe`.
  - beside: an exe folder `LIVE` holding the game gives LIVE plus the siblings that hold it (PTU), not an empty sibling (EPTU); `LIVE` with only a `Game.log` counts for itself; a folder named `Tools`, or `LIVE` with neither, gives `{}`; `None` gives `{}`; a folder named `live` gives the name `LIVE`.
  - running: `[<install>\Bin64\StarCitizen.exe, None]` gives that install; an exe outside a `Bin64` folder, or in an unknown channel folder, gives nothing.
  - remember: fills an empty and a missing entry; keeps a saved folder that holds the game; replaces a saved folder that holds only `Game.log`, one that is gone, and never touches channels not found; returns exactly the changed names; a second call returns `[]` and saves nothing.
  - process list: `process_paths(Path(sys._base_executable).name)` contains this process's own exe, in any letter case; an invented name gives `[]`.
- [x] **Step 2: run** `tests/test_game_finder.py`, `test_game_env.py`, `test_settings_model.py` — Expected: FAIL (no module `game_finder`; the template still has two folders and Game.log off).
- [x] **Step 3: implement.**
  - The process list: Toolhelp snapshot, then `QueryFullProcessImageNameW` with `PROCESS_QUERY_LIMITED_INFORMATION`, on a `ctypes.WinDLL` of its own (never the shared `ctypes.windll`); `INVALID_HANDLE_VALUE`, or a walk that ends with anything but `ERROR_NO_MORE_FILES`, raises `OSError`; every handle is closed.
- [x] **Step 4: run** the three files — Expected: `FAILURES: none`.
- [x] **Step 5: commit** "Find the game from the exe's folder and the running game".

### Task 2: The lines in USER.cfg

**Files:**
- Create: `src/helpers/core/game_cfg.py`
- Modify: `src/helpers/core/game_profile.py` (only `read_passphrase` stays: `git show a2cdff3:src/helpers/core/game_profile.py`, with its docstring brought up to date)
- Test: create `tests/test_game_cfg.py`; `tests/test_game_profile.py` goes back to a2cdff3's

**Interfaces — produces:**
- `SWITCHES = ("server.game.telemetry.enabled", "server.game.telemetry.debug.displayinfo", "server.game.telemetry.trigger.actions.enabled")`, `PASSPHRASE = "server.game.telemetry.passphrase"`, `COMMENT = "; scDashBoard put these lines here for its overlay; its SETTINGS take them out. Do not share the passphrase."`
- `class CfgError(Exception)`; its text is one of `UNREADABLE = "its USER.cfg could not be read"`, `NOT_TEXT = "its USER.cfg is not plain text"`, `UNWRITABLE = "its USER.cfg could not be written: read-only, or in use"`.
- `usable_passphrase(text) -> bool`: letters and digits, single hyphens between them, 1 to 128 characters.
- `new_passphrase() -> str`: `scdash-` and 32 random hex digits.
- `cfg_passphrase(install) -> str | None`: the last one in the install's `USER.cfg`, without surrounding quotes; `None` when there is none or the file cannot be read.
- `turn_on_telemetry(install, passphrase) -> bool`: makes the file say it; `True` when a switch was missing or off there (a change of passphrase alone gives `False`). Raises `CfgError`, never `OSError`.
- `take_out(install) -> bool`: removes the app's own lines; `True` when there were any. Raises `CfgError`.

- [ ] **Step 1: failing tests** in `tests/test_game_cfg.py`
  - passphrases: `one-two-three`, `MySecret123` and 128 letters are usable; `""`, `None`, 129 letters, `a b`, `a;b`, `a--b`, `-a`, `a-`, `a=b`, `ñ` and `a` with a newline are not; two new ones differ, are usable and match `scdash-[0-9a-f]{32}`.
  - no `USER.cfg`: the file is created with exactly the five lines, CRLF; returns `True`; no backup.
  - `g_language = english` without a final newline: a newline, then the block; LF files get LF; an empty file gets no blank line; a UTF-8 BOM and a `0xF1` byte stay; the backup `USER.cfg.scdashboard-bak` holds the bytes from before, and the folder holds nothing else.
  - the same call again: `False`, same bytes and modification time, no new backup. The player's own four lines in another order, letter case and spacing, the passphrase in quotes: left alone, `False`.
  - only the passphrase differs: rewritten with the new one, the old one nowhere in the file, `False`.
  - a line of the player's after ours, `… .enabled = 0`: ours go to the end, once, `True`, and the player's line stays. A commented line does not count.
  - `cfg_passphrase`: the last line wins; quotes go; `None` without a file, without a line, with an empty value.
  - `take_out`: gives the file back as it was before the block, also after a passphrase change; the player's own telemetry lines before and right after the block stay; no block or no file: `False` and nothing written.
  - refused, with the file unchanged and nothing left beside it: read-only → `UNWRITABLE`; UTF-16 → `NOT_TEXT`; a folder named `USER.cfg` → `UNREADABLE`. No `CfgError` text contains the passphrase.
  - a symbolic link stays a link and its target gets the lines (skipped with a word when Windows does not let the test make one).
- [ ] **Step 2: run** `tests/test_game_cfg.py` — Expected: FAIL (no module `game_cfg`).
- [ ] **Step 3: implement** on bytes. A line sets a variable when it is `name = value` once trimmed, names compared without case; the last one counts. The app's block is a line starting with `; scDashBoard put these lines` and the lines right after it that are its own: each switch at `1` and the passphrase, once each. Writing drops the block and puts it at the end. The write itself is `game_profile._replace` of bac8484 (`os.access`, backup by content, a `USER.cfg.scdashboard-new` flushed to disk, `os.replace`, the new file removed on any failure), on the path `os.path.realpath` gives.
- [ ] **Step 4: run** `tests/test_game_cfg.py`, `tests/test_game_profile.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Keep the game's telemetry lines in its USER.cfg".

### Task 3: The setup writes them

**Files:**
- Modify: `src/helpers/services/game_setup.py`, `src/config.json.template` (`"passphrase": ""` after `auto_enable`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_model.py`, `src/helpers/ui/settings_page.py` (RESTARTS), `src/gui.py` (its comment)
- Test: `tests/test_game_setup.py`, `tests/test_settings_model.py`, `tests/test_settings_page.py`

**Interfaces:**
- Consumes: Tasks 1 and 2; `game_profile.read_passphrase`; `GameEnvironment(config).installs()` and `.active()`.
- Produces: `GameSetup(bus, config, exe_dir=None, processes=process_paths, every=5.0)` with `find()`, `step()`, `start()` and `stop()` as today; the setting `telemetry.passphrase`; `Field.accepts` (a function of the text, or `None`) and `Field.refusal` (the message when it says no).
- Notices on `GAME_SETUP_CHANNEL`: `{"kind": "installs", "names": [...]}`, `{"kind": "on", "names": [...]}`, `{"kind": "passphrase"}` (SETTINGS holds another one; never which), `{"kind": "failed", "name": str, "reason": str}`. `open` goes.

- [ ] **Step 1: failing tests** in `tests/test_game_setup.py`
  - the game closed, and the game open: the first `step()` writes LIVE and PTU and publishes one `on` notice with both; ten more write and say nothing.
  - "the whole first session", nothing known: the game opens → `installs`, `on`. The exe in a LIVE that never ran (no profile, no `USER.cfg`): `find()` and one `step()` write it.
  - an install folder that holds only logs is not written; once the game is in it, it is.
  - which passphrase, at the first look of a run: the one in the `USER.cfg` of the install in use, over the setting; else the setting; else the one in its profile when it is usable; else a new one, saved in the setting before the file is written. Every install gets the same one. Later looks: the setting, so one changed there is written at the next `step()` without an `on` notice; emptied, the one in the file comes back.
  - two copies: a second config with another passphrase takes the file's and does not touch the file.
  - the switch off: the lines are taken out, nothing is said; off from the start, a file without them is not touched; on again → written at the next `step()`.
  - a read-only `USER.cfg`: one `failed` notice, the other install is written, twenty more steps leave it alone; a process list that raises `OSError`: the known installs are written all the same.
  - `stop()` writes a passphrase changed since the last look; the thread checks stay (a bug is logged once, no step after `stop()`, which waits for the one under way).
  - no notice and no log line of the whole file carries a passphrase.
- [ ] **Step 2: failing tests** for SETTINGS: `Telemetry passphrase` is in TELEMETRY AND GAME.LOG, hidden, right after `Turn the game's telemetry on`; `a b` is refused with `Letters and digits, with single hyphens between them; 128 at most.` and not saved; changing it, or the switch, restarts nothing.
- [ ] **Step 3: run** the three files — Expected: FAIL on the new checks.
- [ ] **Step 4: implement.** `step()` learns from the running game, then sees to every known install that holds the game and whose last look was with another switch or passphrase. Help lines: switch, `Keeps the game's telemetry lines (data, shard, actions) in its USER.cfg; they work from its next start. Off takes them out.`; passphrase, `The game and its telemetry programs share it; scDashBoard writes it in USER.cfg. A change works from the next game start.` RESTARTS gets `"telemetry.passphrase": ()`.
- [ ] **Step 5: run** the three files — Expected: `FAILURES: none`.
- [ ] **Step 6: commit** "Write the telemetry lines and their passphrase by itself, in USER.cfg".

### Task 4: Call the game with it

**Files:**
- Modify: `src/helpers/services/telemetry_service.py`, `src/helpers/core/telemetry_client.py`, `tools/record_telemetry.py`
- Test: create `tests/test_telemetry_passphrase.py` (with the service and recorder checks of `tests/test_game_profile.py`, which keeps the reading ones)

**Interfaces:**
- Consumes: `cfg_passphrase`, `usable_passphrase`, `read_passphrase`, `GameEnvironment.active()`, the setting `telemetry.passphrase`.
- Produces: `telemetry_client.FIRST_RETRY_S = 1.0`, `MAX_BACKOFF_S = 5.0`; `record_telemetry.resolve_passphrase(cli_passphrase, env_name, profile_path, install=None)`.

- [ ] **Step 1: failing tests**, the service with a client the test drives
  - it starts with the environment variable's, else the one in the `USER.cfg` of the install in use, else the profile's; none at all: it starts all the same and takes the first that appears.
  - UNAUTHENTICATED: the next one known, each once, then round again; the same in two places counts once; read again each time, for the install in use then.
  - UNAVAILABLE (the game closed): the best one known again. RESOURCE_EXHAUSTED: stays.
  - the last one the game accepted is tried too, also after a stop and a start: a passphrase changed in `USER.cfg` with the game open does not cost the stream.
  - Regenerate: connected, then UNAUTHENTICATED, then connected with the profile's new one → the setting takes it. Not taken: a first call refused and the profile's accepted (changed in SETTINGS, app restarted), an unusable one, the game closed and opened between.
  - no log line carries a passphrase.
- [ ] **Step 2: failing tests**, the client over a stub that fails as told: no two tries are more than 5 s apart, and the first wait is 1 s; the same failure ten times is one warning, another code is another, and the same one after a connection is logged again; connecting is logged.
- [ ] **Step 3: failing tests**, the recorder: `--passphrase`, the variable, the install's `USER.cfg`, the profile, in that order.
- [ ] **Step 4: run** — Expected: FAIL.
- [ ] **Step 5: implement**, then run `tests/test_telemetry_passphrase.py`, `tests/test_game_profile.py`, `tests/test_app_services.py` — Expected: `FAILURES: none`.
- [ ] **Step 6: commit** "Call the game with the passphrase of its USER.cfg, and try again sooner".

### Task 5: Tell the player

**Files:**
- Modify: `src/helpers/ui/view_text.py` (`setup_balloon`), `src/helpers/ui/main_window.py`, `src/helpers/ui/status_page.py` (the no-install line), `src/helpers/core/telemetry_client.py` (two hints), `README.md`, `docs/GUIDE.md`, `HANDOVER.md`
- Test: `tests/test_view_text.py`, `tests/test_main_window.py`, `tests/test_status_page.py`, `tests/test_overlay.py`

**Interfaces:**
- Consumes: the notices of Task 3.
- Produces: `setup_balloon(notice: dict) -> tuple[str, str] | None`.

- [ ] **Step 1: failing tests**
  - `setup_balloon`, exact copy: on → `("Game telemetry is on", "LIVE, PTU: it works from your next game start (lines added to USER.cfg).")`; failed → `("Game telemetry could not be switched on", "LIVE: its USER.cfg could not be written: read-only, or in use. Switch it on in the game: Options > Comms, FOIP, VR & Head Tracking > Game Telemetry.")`; installs, passphrase, an unknown kind and `{}` → `None`. Every text is at most 255 characters with the longest channel name, every title at most 63 (Windows cuts there).
  - window: `on` and `failed` show their balloon through the recorded tray, with the window hidden; `installs`, `passphrase` and `on` refresh SETTINGS (the LIVE folder and the passphrase show at once); `installs` also names the install in the subtitle; after `quit()` a notice reaches nothing and the subscription is gone.
  - STATUS, Game.log on and no install: `Game not found yet: open it once, or set its folder (SETTINGS > GAME)`.
  - hints, whole in both layouts of the overlay and naming no CVar and no option of the game: UNAVAILABLE is `scDashBoard connects by itself once the game is loaded. If telemetry was just switched on, restart the game.`; UNAUTHENTICATED is `The game refused the passphrase. scDashBoard tries the others it knows; if this stays, restart the game.`
- [ ] **Step 2: run** the four files — Expected: FAIL on the new checks.
- [ ] **Step 3: implement**, and the docs: README's Getting started drops "Switch telemetry on in the game" and says instead to put the exe in the game's LIVE folder (or anywhere: then it learns the folder the first time the game is open), that it writes the telemetry lines in `USER.cfg` (balloon, backup beside it, the switch in SETTINGS that takes them out, the passphrase in SETTINGS for other programs); GUIDE's "Run" and "Game installs" say where installs come from, what is written, when, and how to undo it, and no longer list this machine's folders, and its Game.log paragraph says on by default; HANDOVER says who fills `game.installs` and `USER.cfg`.
- [ ] **Step 4: run** the four files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Tell the player when the app switches the game's telemetry on".

### Finish

- [ ] Whole suite with `run-suite-parallel.sh` — Expected: every file `FAILURES: none`.
- [ ] One fresh reviewer on the whole branch (spec, plan, Review Focus), read-only and never near the real game files; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only zero-setup` from the main checkout, `git worktree remove`, `git branch -d zero-setup`. No push, no release.
- [ ] Live, with the user and their OK, the app started from main:
  - with the game open once, SETTINGS shows LIVE's folder and a passphrase, `USER.cfg` has the block, and the balloon shows;
  - the next game start streams with the shard within seconds of the service (Game.log's `Local services server is running` and `Client connected`);
  - Regenerate in the game's Options: the overlay comes back by itself, and SETTINGS and `USER.cfg` hold the new one.
