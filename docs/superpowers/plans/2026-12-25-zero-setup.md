# Zero setup — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the app finds the game by itself (the exe's own folder, the running
game) and switches the game's telemetry on by itself with the game closed,
telling the player in a tray balloon.

**Architecture:** two small core modules find installs (`game_finder`, pure
functions over folders; `game_process`, the one Win32 read), and
`game_profile` learns to switch telemetry on in a profile file. One service,
`GameSetup`, runs them on its own thread every 5 s and publishes what happened;
the main window turns those notices into balloons.

**Tech Stack:** Python 3.12, standard library only (ctypes, xml.etree), wxPython
4.4, wxhud; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-zero-setup-design.md`

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\zero-setup`, branch `zero-setup`; absolute paths, `git -C`.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py` from the worktree; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite.sh <worktree> <out dir>`.
- Tests use invented files in temporary folders. They never read or write the real game folders or `src/config.json`, and never show a window or a balloon.
- Nothing reads the RSI Launcher's files: neither the app, nor a test, nor a probe (user, 2026-12-25).
- No new dependency (no psutil). The channel names come from the keys of `game.installs`, never from a second list.
- The passphrase never reaches a log, a notice, an exception text or a test's output.
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Rebase onto `main` after every commit.

## Review Focus

1. A first start with nothing known (exe on the Desktop, game closed): the app says so, learns the folder when the game opens, says telemetry is off, and switches it on after the game closes. (Task 3, "the whole first session".)
2. A profile that is read-only or in use: untouched, told once, no retry every 5 s, nothing left behind in the game's folder. (Tasks 2 and 3.)
3. The game starts between the last lookup and the write: nothing is written. (Task 3.)
4. A game moved to another disk that left logs or an empty folder behind: the folder that holds the game replaces the old one. (Task 1.)
5. A profile that is empty, cut short, or has a switch twice or inside a comment: left alone byte for byte. (Task 2.)

---

### Task 1: Find the installs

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

- [ ] **Step 1: failing tests** in `tests/test_game_finder.py`. An invented install is a folder named after its channel with an empty `Bin64\StarCitizen.exe`.
  - beside: an exe folder `LIVE` holding the game gives LIVE plus the siblings that hold it (PTU), not an empty sibling (EPTU); `LIVE` with only a `Game.log` counts for itself; a folder named `Tools`, or `LIVE` with neither, gives `{}`; `None` gives `{}`; a folder named `live` gives the name `LIVE`.
  - running: `[<install>\Bin64\StarCitizen.exe, None]` gives that install; an exe outside a `Bin64` folder, or in an unknown channel folder, gives nothing.
  - remember: fills an empty and a missing entry; keeps a saved folder that holds the game; replaces a saved folder that holds only `Game.log`, one that is gone, and never touches channels not found; returns exactly the changed names; a second call returns `[]` and saves nothing.
  - process list: `process_paths(Path(sys._base_executable).name)` contains this process's own exe, in any letter case; an invented name gives `[]`.
- [ ] **Step 2: run** `tests/test_game_finder.py`, `test_game_env.py`, `test_settings_model.py` — Expected: FAIL (no module `game_finder`; the template still has two folders and Game.log off).
- [ ] **Step 3: implement.**
  - The process list: Toolhelp snapshot, then `QueryFullProcessImageNameW` with `PROCESS_QUERY_LIMITED_INFORMATION`, on a `ctypes.WinDLL` of its own (never the shared `ctypes.windll`); `INVALID_HANDLE_VALUE`, or a walk that ends with anything but `ERROR_NO_MORE_FILES`, raises `OSError`; every handle is closed.
- [ ] **Step 4: run** the three files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Find the game from the exe's folder and the running game".

### Task 2: Switch telemetry on in a profile

**Files:**
- Modify: `src/helpers/core/game_profile.py`
- Test: `tests/test_game_profile.py`

**Interfaces — produces:**
- `SWITCHES = ("GameTelemetryEnabled", "GameTelemetryDebugInfo", "GameTelemetryTriggerActions")`
- `class ProfileError(Exception)`; its text is one of `UNREADABLE = "its profile could not be read"`, `UNEXPECTED = "its profile is not laid out as expected"`, `UNWRITABLE = "its profile could not be written: read-only, or in use"`.
- `switches_off(profile_path) -> tuple[str, ...] | None`: the switches missing or not `1`, in SWITCHES order; `None` when there is no profile; raises `ProfileError`.
- `turn_on_telemetry(profile_path) -> tuple[str, ...]`: writes them and returns the ones it changed (`()` when all were on); raises `ProfileError`, and never `OSError`.

- [ ] **Step 1: failing tests.** The invented profile is `<Attributes Version="38">` with three indented `<Attr name="…" value="…"/>` lines, CRLF, one value with `&gt;`, one with `ñ`, and `GameTelemetryPassphrase` = `secret-words-here`.
  - no file → `None`; without switches → all three; with `GameTelemetryEnabled` = 1 only → the other two.
  - a write on the profile without switches: the new bytes are exactly the old ones with the three lines, in SWITCHES order, same indentation and CRLF, before `</Attributes>`; the return value is SWITCHES.
  - a switch at `0` becomes `1` in place and nothing else changes; with all three on: returns `()`, the bytes and the modification time stay, and no backup appears.
  - LF files, a UTF-8 BOM, no final newline, and a one-line file: every other byte stays.
  - the backup `attributes.xml.scdashboard-bak` holds the bytes from before the write; a second write replaces it; the folder holds only the profile and its backup.
  - refused with `UNEXPECTED` or `UNREADABLE`, the file unchanged and nothing else left in the folder: an empty file, one cut before `</Attributes>`, another root, a switch twice, a switch only inside a comment, a switch written with single quotes.
  - a read-only profile: `ProfileError(UNWRITABLE)`, unchanged, no temporary file left; once writable again it is written, even with a backup already there.
  - no `ProfileError` text contains `secret-words-here`.
- [ ] **Step 2: run** `tests/test_game_profile.py` — Expected: FAIL (ImportError for `turn_on_telemetry`); the old checks pass.
- [ ] **Step 3: implement** on bytes. The XML parser is the truth and the text must agree with it: for each switch the values the parser finds equal the ones `<Attr name="<switch>" value="…"/>` finds in the text, at most one, or it is `UNEXPECTED`. A switch present gets its value replaced; the missing ones go on lines of their own before the last `</Attributes>`. Before writing, the new bytes are parsed: same root and attributes, every other `Attr` equal and in order, the three switches `1`. Then the backup (content only, so a read-only mode is not copied), a temporary `attributes.xml.scdashboard-new` in the same folder, flushed to disk, and `os.replace`; the temporary file goes on any failure.
- [ ] **Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Switch the game's telemetry on in its profile, touching nothing else".

### Task 3: The watcher

**Files:**
- Create: `src/helpers/services/game_setup.py`
- Modify: `src/helpers/core/channels.py` (`GAME_SETUP_CHANNEL = "game.setup"`), `src/config.json.template` (`"auto_enable": true` last in `telemetry`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_page.py` (RESTARTS), `src/gui.py`
- Test: create `tests/test_game_setup.py`; modify `tests/test_settings_page.py`, `tests/test_app_services.py` (gui wiring)

**Interfaces:**
- Consumes: everything Tasks 1 and 2 produce; `GameEnvironment(config).installs()`; `game_env.PROFILE`.
- Produces: `GameSetup(bus, config, exe_dir=None, processes=process_paths, every=5.0)` with `find()` (the exe's folder), `step()` (one lookup), `start()` (`find()`, a few file checks, then a daemon thread running `step()` every `every` seconds) and `stop()` (ends the thread, letting a write finish; a second call does nothing).
- Notices on `GAME_SETUP_CHANNEL`: `{"kind": "installs", "names": [...]}`, `{"kind": "on", "names": [...]}`, `{"kind": "open"}`, `{"kind": "failed", "name": str, "reason": str}`.

- [ ] **Step 1: failing tests** in `tests/test_game_setup.py` (a dict config, a bus that records, a process list the test sets, invented installs with profiles)
  - `find()`: with the exe in an invented `LIVE` beside a `PTU`, both are saved and one `installs` notice names them; without an exe folder it does nothing.
  - game closed: the first `step()` writes nothing; the second switches on LIVE and PTU and publishes one `on` notice with both names; ten more publish nothing.
  - game open (any channel): twenty steps write nothing in any install; after it closes, the second step writes.
  - open and off: one `open` notice per run, also across two games; none when `GameTelemetryEnabled` is on and only another switch is missing (it is written after closing).
  - "the game starts between the last lookup and the write": a process list that is empty twice and then not → nothing written; closed again → written.
  - a process list that raises `OSError`, and a running game whose path is `None`: nothing is written, nothing learned, no `open` notice.
  - a read-only profile: one `failed` notice with the name and `UNWRITABLE`; twenty more steps publish nothing and leave the folder as it was; made writable, it is written only after another game opened and closed.
  - an install without a profile is skipped, and written once a profile appears after a game.
  - `telemetry.auto_enable` off: installs are still learned, nothing is written or said; switched on with the game closed → written at the next step. A folder set by hand in SETTINGS with the game closed → written at the next step.
  - "the whole first session": nothing known; the game opens → `installs` then `open`; it closes → `on`.
  - `start()` and `stop()` with `every=0.01`: steps run, a process list raising `RuntimeError` is logged once and does not end the thread, and no step runs after `stop()`.
  - settings: the row `Turn the game's telemetry on` is in TELEMETRY AND GAME.LOG, on by default; flipping it saves the key and restarts nothing.
  - gui.py: `GameSetup` is started after `MainWindow(` is built and before `start_configured()` (the parts start knowing the install), stopped after `window.quit()` and before `bus.stop()`; the self-test imports `helpers.services.game_setup`.
- [ ] **Step 2: run** the three files — Expected: FAIL (no module `game_setup`; no such setting; no wiring).
- [ ] **Step 3: implement.** `step()` keeps how many lookups in a row found no game and which folders it has already looked at; both go back to zero when a game is open, and a failed process list only resets the count. With two in a row and the setting on, each folder not looked at yet gets one look: if `switches_off` names any, the process list is read again right before `turn_on_telemetry` (a failure there counts as open). gui.py passes `app_dir()` as `exe_dir` when frozen, else `None`. Help line: `With the game closed, switches on what the app reads from it (data, shard, actions); it works from the next game start.` RESTARTS gets `"telemetry.auto_enable": ()`, looked up by the whole key before its group.
- [ ] **Step 4: run** the three files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Set the game up by itself: watch for it and turn its telemetry on".

### Task 4: Tell the player

**Files:**
- Modify: `src/helpers/ui/view_text.py` (`setup_balloon`), `src/helpers/ui/main_window.py`, `src/helpers/ui/status_page.py` (the no-install line), `src/helpers/core/telemetry_client.py` (two hints), `README.md`, `docs/GUIDE.md`, `HANDOVER.md:243`
- Test: `tests/test_view_text.py`, `tests/test_main_window.py`, `tests/test_status_page.py`, `tests/test_overlay.py`

**Interfaces:**
- Consumes: the four notices of Task 3.
- Produces: `setup_balloon(notice: dict) -> tuple[str, str] | None`.

- [ ] **Step 1: failing tests**
  - `setup_balloon`, exact copy: on → `("Game telemetry is on", "LIVE, PTU: it works from your next game start.")`; open → `("Game telemetry is off", "Close the game once and scDashBoard turns it on.")`; failed → `("Game telemetry is still off", "LIVE: its profile could not be written: read-only, or in use. Switch it on in the game: Options > Comms, FOIP, VR & Head Tracking > Game Telemetry.")`; installs, an unknown kind and `{}` → `None`. Every text is at most 255 characters with the longest channel name (Windows cuts there).
  - window: each notice on the bus shows its balloon through the recorded tray, with the window hidden; an `installs` notice shows none, refreshes SETTINGS (the LIVE field shows the new folder) and the subtitle names the install at once; after `quit()` a notice reaches nothing and the subscription is gone.
  - STATUS, Game.log on and no install: `Game not found yet: open it once, or set its folder (SETTINGS > GAME)`.
  - hints: UNAVAILABLE is `The game is not reachable: is it running and loaded? scDashBoard connects by itself once it is.` (the existing checks: one line in the full layout, two in the compact one); UNAUTHENTICATED is `The game refused the passphrase, or its telemetry is off. scDashBoard reads the passphrase by itself and turns telemetry on when the game closes.`; neither names a CVar.
- [ ] **Step 2: run** the four files — Expected: FAIL on the new checks.
- [ ] **Step 3: implement**, and the docs: README's Getting started drops "Switch telemetry on in the game" and says instead to put the exe in the game's LIVE folder (or anywhere: then it learns the folder the first time the game is open), that it turns telemetry on with the game closed (balloon, backup beside the profile, the switch in SETTINGS that stops it); GUIDE's "Run" and "Game installs" say where installs come from, what is written, when, and how to undo it, and no longer list this machine's folders, and its Game.log paragraph says on by default; HANDOVER's line on `game.installs` says who fills it.
- [ ] **Step 4: run** the four files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Tell the player when the app turns the game's telemetry on".

### Finish

- [ ] Whole suite with `run-suite.sh` — Expected: `N/N files: FAILURES none`.
- [ ] One fresh reviewer on the whole branch (spec, plan, Review Focus), read-only and never near the real game files; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only zero-setup` from the main checkout, `git worktree remove`, `git branch -d zero-setup`. No push, no release.
- [ ] Live, with the user and their OK: the three switches out of LIVE's profile (`_archive/work/zero-setup/telemetry_switch.py strip`, after a fresh backup), the app started from main with the game closed. Expected: running from source LIVE is not known until the game opens once (`installs`, then the balloon that telemetry is off); after closing it, the balloon says it is on, and the next game start streams with the shard.
