# scDashBoard — responsibilities handover

- **For:** the coding agent (deepseek-harness with the local model qwen4-35b-a3b), and anybody who takes over the day-to-day work.
- **Up to date on:** 2027-01-01. Whoever changes something this document tells puts it right here in the same change.
- **Repository:** `C:\Users\nacho\git\scDashBoard`, branch `main`, remote `origin` = https://github.com/IJOL/scDashBoard (public). **Never push or tag without being asked.** Releases: `docs/GUIDE.md`, "Releases".
- **Reading order:** this document, then `REVIEW-PROTOCOL.md`, then the sections of `docs/GUIDE.md` about what you are going to touch. `revision.md` is the review log: search it, do not read it whole.

---

## 1. What this project is

scDashBoard is a Windows desktop companion for Star Citizen, the successor of
the user's own SCLogAnalyzer (`C:\Users\nacho\git\SCLogAnalyzer`). It reads the
game's local gRPC telemetry (about 20 frames a second), the few things only
`Game.log` tells, and the state of the other players of a group, and shows them on
an overlay over the game and in a window of its own — and, in the group, on the web
panel of a phone, a tablet or a touch screen. It also asks the game for
actions: one press of the player, one action, except in a group made for orders,
where its creator's press is done in the game of everybody who has accepted it.

It is a released app that people use, not a prototype. Three things follow: a
setting that exists keeps working, an older version in the same group must not
break, and what another player's app sends is never trusted.

## 2. Constraints you must not violate

1. **The game cannot run at the same time as a local AI session.** The user
   runs local LLMs (qwen4) on this same machine; Star Citizen and a local AI
   are practically incompatible there. Day-to-day development runs against
   recorded captures (§6); the real game is only for the sessions the user
   sets aside for it. Never assume the game is running; never ask the user to
   start it just for a test.
2. **Evidence scope:** only Star Citizen Alpha 5.0 logs and data count: LIVE
   since 5.0 reached it (2026-12-19, build 5.0.205.33738) and the earlier PTU
   5.0 builds. Never use pre-5.0 builds as evidence; check the build in a log
   backup's header before using it.
3. **Never commit `captures/`** — they hold personal data derived from the game.
   It is gitignored; keep it that way. What may be useful later is committed:
   there is no folder aside for it (`_archive/` was one, until 2026-12-27; the
   reviews and plans of before then speak of it).
4. **SCLogAnalyzer: trust its code, not its documents.** The owner says its
   docs and plans are false. The only authoritative map is
   `docs/sclog-code-map.md` (code-derived, 2026-11-23).
5. **Language:** conversation with the user in Spanish (Peninsular: tú,
   vosotros). Every artifact in the repository in English: code, comments,
   docstrings, commit messages, docs. Commit messages are never in Spanish;
   if one slips, rewrite it before pushing on.
6. **Git flow:** implementation work happens in a git worktree on a feature
   branch (`git worktree add`, absolute paths, never the user's main
   checkout). Commit freely on the feature branch; rebase onto main almost
   every commit; when green: `git rebase main`, `git merge --ff-only` into
   main, `git worktree remove`. Never `--no-ff`.
7. **Python on this machine is `py`, never `python`** (a Store stub shadows
   `python`). Never pip-install into global Python — use the project `.venv`,
   or a dedicated venv for scratch tooling.
8. **Do exactly what is asked** — no extra steps, and nothing destructive to
   live state (configuration, a running scene, unsaved work) without asking
   first. If a step that touches live state seems necessary, stop and ask.
9. **"para" (stop) means stop:** halt immediately and end the turn; no long
   save routines.
10. **Questions:** surface decisions explicitly (structured question mechanism
    if your harness has one); never open questions in reply text.
11. The user dislikes inline output-trimming pipes (head/tail/grep/jq…): run
    commands fully and filter the complete output afterwards.
12. Commits the agent makes carry the model as author (user decision,
    2026-12-19): `git commit --author="deepseek-harness (qwen4-35b-a3b)
    <deepseek-harness@localhost>"`; the committer stays the user's git
    config. History before that decision keeps its old authorship.
13. Commit messages carry no task or review-item numbers (user decision,
    2026-12-19): describe the change, not the ticket. The numbers live in
    `revision.md`, where they belong.
14. **Stop only the programs you started, by their process id**, never by name
    (`REVIEW-PROTOCOL.md`, coding agent workflow, 7). The user's app, the game,
    the model's server and the reviewer's checks run on this same PC.
15. **Show nothing on the user's screen.** No window, dialog, balloon nor tray
    icon from a test or a trial: every call that can show something is replaced
    (`Restore`, `Maximize`, `Iconize(False)`, `ShowFullScreen` and `Raise` show a
    hidden frame too), and `wx.Log.SetActiveTarget(wx.LogStderr())` runs right
    after `wx.App`, or a wx log error becomes a message box.
16. **What is outside this PC is the user's to decide:** the group's server on
    their Cloudflare, GitHub. Nothing is deployed nor published without their
    word, and the server's address is in no file of the repository: it is public.
17. **Secrets:** the game's passphrase, the project's keys and what
    `src/config.json` holds are never printed, logged, committed nor sent. The
    RSI Launcher's files are not read at all, neither by the app nor by us (user,
    2026-12-25).

## 3. Stack and key decisions (dated)

- **Language: Python 3.12** — user decision, 2026-11-24.
- **GUI toolkit: wxPython**, by measurement: of ten technology × window
  combinations, the wx main loop plus a native Win32 layered window
  (`UpdateLayeredWindow`, per-pixel alpha) plus GDI+ called directly through
  gdiplus.dll was the cheapest (3.1 % of one core in combat, 0 % own GPU).
- **The window is drawn by us** (user, 2026-12-19: no windows "del siglo
  pasado"): `packages/wxhud`, our own toolkit on wxPython, opaque and dark, in
  the overlay's language. No native controls in the app.
- **Overlay** (user, 2026-11-24): ONE compact panel, own ship plus every
  participant with their mission, no 3D. Each participant on ONE line
  (2026-12-19). Since then: a compact layout, PVE and PVP modes, a zoom by steps,
  the group's chat with a line to answer from the game, the orders' line. Each has
  its design in `docs/superpowers/specs/`.
- **It draws only when something it shows has changed**, at a fixed rate, from the
  latest frame (`panel.Changes`).
- **A server of our own for the group** (user, 2026-12-26: "la idea es no necesitar
  Supabase para nada"): `relay/`, on the user's Cloudflare, does all that Supabase did.
  Google Sheets never. App users never have to log in: the key is the whole door.
- **Zero setup** (user, 2026-12-25): the app finds the game and switches its
  telemetry on in `USER.cfg`; nobody edits `config.json` by hand, ever.
- **Start hidden** (user, 2026-12-22): only the overlay shows; the window waits in
  the tray, and quitting leaves the group.
- **Orders groups** (user, 2026-12-25): one press of the group's creator is done in
  the game of every member who accepted it on joining. Nothing else presses for a
  player: no orders in Everyone, nothing fired by the telemetry.
- **The web panel** (user, 2026-12-28: a panel for a phone, a tablet or a touch screen;
  gutiforall built it, in this project as `src/web/`; served by the app itself on the
  home network, lit-html templates, one colour and one figure per thing on every page,
  off until switched on in SETTINGS › WEB PANEL or the tray).
- **The tables in the server** (user, 2026-12-31, gutiforall): the group's server keeps
  rows in tables the owner makes for itself, with a little SQL for the owner's tools, so
  things like the calibrations of the planets live in one place and are shared by every
  app; published on the server on 2026-12-31, with an admin key.
- **Text is Spanish and English only**, and a player's name has no spaces nor
  emoji: no work for other scripts.
- **Game.log patterns were written new for 5.0**: none of SCLogAnalyzer's match
  current builds (user-confirmed).

## 4. Repository map

`docs/GUIDE.md`, "Layout", has the folders. Each module's docstring says what it is
for; these are the ones to know first:

```
src/gui.py                        entry point: wiring, the update question, the exe's self-test
src/helpers/core/app_services.py  owns the app's parts (telemetry, group, Game.log, overlay): the only way to start and stop one
src/helpers/core/channels.py      the bus's channels: how the parts talk to each other
src/helpers/overlay/state.py      what a frame means (Tracker); panel.py draws it; overlay.py is the window, the mouse and the keys
src/helpers/realtime/payload.py   what goes to the group, and the check of what comes from it
src/helpers/realtime/bridge.py    the channel's session, on its own thread
src/helpers/services/orders_desk.py  what this PC does in a group made for orders
src/helpers/ui/main_window.py     the window and its tray icon; one module for each tab
src/helpers/web/                   the web panel's data, door, buttons and server
src/web/                           the web panel's pages and templates (lit-html)
packages/wxhud/                   the drawn toolkit, with its own tests; put on the path, never installed
relay/                            the group's server, a Cloudflare Worker: src/index.js the door and the channels, src/groups.js the groups, src/tables.js the tables
tools/                            recorder, replay server, invented pilots, build and release
docs/superpowers/                 designs (specs/) and plans (plans/) of each piece: why something is as it is
```

Conventions: empty `__init__.py` files (no import-time side effects); bus callbacks
come on the bus's thread and hop to wx with `wx.CallAfter`; no network nor wait for
the game on the wx thread; no singletons beyond `ConfigManager.get_instance()`; no
`__getattr__` magic.

## 5. Current state (2027-01-01)

- **Released:** v0.3.1 (2026-12-31), with the web panel and its templates, the tables in the
  server, the shared spots, the calibrations of the planets, the map of the system and the
  shared locations. From v0.1.5 on the app knows only the server of
  our own; up to v0.1.4 it talked to a Supabase project. Nobody but the user has the app yet.
- **Tried in the game** by the user: telemetry, the overlay and dragging it, the zero
  setup, one action, a whole flight, the packaged exe in the game's folder, the saved spots
  and the way back, and the map of the system (2026-12-30). **Not yet:** a fight (`LOCK`),
  writing in the chat from the game, a held action, the orders with a friend, the web panel
  in the game, and the rest of `docs/live-session.md`.
- **Review:** nothing open. `revision.md` holds what was found and how it was fixed.

## 6. How to run

### 6.1 The app

`.venv\Scripts\python.exe src\gui.py`. **Not for a trial of yours:** it shows the
overlay on the user's screen, and only one can run. Use the tests.

### 6.2 Captures instead of the game

`tools\record_telemetry.py --out captures\x.jsonl` records a running game;
`tools\replay_server.py --capture captures\x.jsonl` serves a capture as the game
would, on its port (`--port` for another; `--speed`, `--no-loop`). The app records and
plays them itself in CAPTURES. `docs/GUIDE.md`, "Developing without the game".

### 6.3 Invented pilots

`tools\realtime_tester.py` puts them on the group's real server, on a test channel, or in
a group made for orders with `--group`. It is the user's server: ask first. To try things,
`relay/tests/local_server.py` starts one on this PC.

### 6.4 Tests

Every test is a plain script with no framework: `tests\test_*.py` and
`packages\wxhud\tests\test_*.py` (the reviewer's), `agent_*.py` beside them (the coding
agent's). Its last line is `FAILURES: none`, and its exit code 0.

- One: `.venv\Scripts\python.exe -B tests\test_overlay.py`, from the tree you work in,
  with the main checkout's interpreter.
- All, on this machine: `bash tools/dev/run-suite-parallel.sh <tree>
  <output folder> 6`, half a minute. Its last line is `FAILURES none`.
- The relay has its own, which starts a local server: `relay/README.md`.
- Tests use settings of their own: never `src\config.json`, never the game's files.

A change comes with a check that failed before it and passes after.

Dependencies: `requirements.txt` (pinned, Python 3.12). Schemas: `proto/README.md`.

## 7. Telemetry domain knowledge (verified)

- **Service:** `sc.game.telemetry.v1.GameTelemetryService` over gRPC on
  `127.0.0.1:2942` (`grpc.client.server.port`), ~20 frames/s
  (`stream.interval.ms = 50`).
- **Auth:** every call must send metadata `authorization: Bearer <passphrase>`
  ("Bearer " is case-sensitive). The app writes the passphrase in the game's
  `USER.cfg`, which the game reads when it starts and does not copy to the profile.
  In the game: **Options > Comms, FOIP, VR & Head Tracking > Game Telemetry
  Passphrase**; **Regenerate** there invalidates the old one and closes open
  streams.
- **Error codes:** `UNAUTHENTICATED` (missing/wrong passphrase),
  `RESOURCE_EXHAUSTED` (~1 s lockout after a burst of wrong passphrases),
  `UNAVAILABLE` (game/service unreachable).
- **Frames:** `header` (always; `sequence` uint64), `game` (always; state,
  menu_open, game_mode, debug info), `vehicle` (while controlling), `weapons`,
  `turret`, `actor` (vitals, state, environment), `events` (discrete events
  since the last frame), `force_feedback`. Sub-frames are present only while
  their data applies; proto3 omits defaults, so a missing field means
  0/false. Some data is revision-gated (`ActorContract.details` only when
  `revision` changes) — cache the last value received. In a respawn there are
  1.3 s in game with no `actor`: the last values stay.
- **proto3 JSON traps** (they bite parsers): `MessageToDict` renders enums as
  names (`"GAME_STATE_IN_GAME"`), uint64 as strings (`"1"`), and floats with
  the shortest text that round-trips to float32 — the game's no-data `FLT_MAX`
  is recorded as `3.4028235e+38`, which as a double exceeds float32 max and
  makes `ParseDict` raise "Float value too large". The replay server clamps
  (`replay_server.clamp_floats`); the UI treats |float| ≥ 1e38 as missing
  (`overlay.state.real`).
- **What the values mean** (flights and fights of 2026-11-22, 2026-12-18 and
  2026-12-25):
  - the number of shield faces varies by ship (Avenger Titan 1, Constellation
    Taurus 4). The order is Front/Back/Left/Right; that index 1 is the rear is seen
    in combat, the rest is likely and not rigorously tested;
  - NAV master mode switches the shields off: it is not an attack;
  - a quantum jump reads speed 0; inside a jump gate's tunnel too, and there only
    `quantum_fuel` going down with the drive idle tells it;
  - the `hit` light = under fire (it clears ~2.5 s after the last hit); `radr` = somebody
    has you targeted (the user, to be confirmed with a recorded fight); `shld` varies
    per ship: use the level instead;
  - no position, no attacker, no power levels (only on/off).
- **Actions:** the game lists what it lets a client trigger (191 on LIVE, 2026-12-25).
  Ask it, never hardcode the list. The same action again within 0.2 s is refused.
- **Keys:** the game lets no other program's hotkey through; reading the keys
  (`GetAsyncKeyState`) works.
- **Game.log complements telemetry:** HUD notifications (hangar, contracts,
  zones), `Vehicle Destroyed` with killer and ship class, mission end, mission
  marker coordinates.
- **The group's server:** `relay/README.md`, and `docs/GUIDE.md`, "The group's server".
  Cloudflare turns away with a 403 whoever says to be Python: every HTTP call of ours
  says `connection.WHO`.
- **Machine setup:** LIVE on `C:\Roberts Space Industries\StarCitizen\LIVE`
  (the install in use since 2026-12-19), PTU on
  `E:\Roberts Space Industries\StarCitizen\PTU`. These paths live only in
  `game.installs` of this machine's configuration, which the app fills by
  itself; `game.environment: "auto"` follows the install whose `Game.log` was
  written last. The official console variables of `USER.cfg`:
  `server.game.telemetry.enabled`, `server.game.telemetry.passphrase`,
  `server.game.telemetry.trigger.actions.enabled`,
  `server.game.telemetry.debug.displayinfo` (without it there is no shard). What was
  tried live is in `docs/superpowers/specs/2026-12-25-zero-setup-design.md`. Back up a
  game file before editing it, but keep only one backup per file — the state before
  the latest change — and delete the older ones.
- **Official SDK:** https://github.com/cig-oss/starcitizen-sdk (Alpha 5.0.0,
  published 2026-12-18). Look in its
  `docs/telemetry-service.md` before saying what the game cannot do. Schemas can
  change between game patches and each SDK release matches one game version.
  License: source-available, **non-commercial Star Citizen projects only**.

## 8. SCLogAnalyzer (the porting reference)

- Path: `C:\Users\nacho\git\SCLogAnalyzer` (the user's own app, wxPython).
- **Read `docs/sclog-code-map.md` before porting anything** —
  the authoritative code-only map.
- **Ported, in our own style:** the realtime bridge, groups instead of its filters,
  the chat, participants, Game.log following, config with its renewal, the updater
  and the release script.
- **Not ported:** the statistics of kills and deaths, tournaments, alarms and
  timers, the shared log of events, RSI profiles, VIP alerts, Discord messages. The
  user decides which come and when.
- Known traps it fell into (do not repeat): import-time side effects via
  package `__init__.py`, singleton sprawl, wx calls from non-main threads,
  the realtime bridge blocking the bus thread, `__getattr__` config
  passthroughs hiding bugs (`self.on_freeze` resolving to None silently).

## 9. Review workflow (revision.md)

The protocol — roles, file ownership, finding format, what to do before coding a
task — is `REVIEW-PROTOCOL.md`. In short: work and findings arrive as numbered items
in `review-inbox.md` (gitignored). Take one, move it to `revision.md`, work in your own
worktree against the reviewer's failing checks, say there what you did, and do not
merge when the item says so.

## 10. What is left (the user decides the order)

1. **A session with the game:** a recorded fight, the chat's line, a held action, the
   web panel in the game, the orders with a friend — the full list is
   `docs/live-session.md`.
2. **Voice commands** for the actions: a piece of its own, not designed yet.
3. **The rest of SCLogAnalyzer's tools** (§8).

## 11. Pointers

- `README.md` — the front page on GitHub: what the app is, getting started, controls.
- `docs/GUIDE.md` — run instructions, every feature in detail and the project rules.
- `docs/superpowers/specs/` and `plans/` — the design and the plan of each piece.
- `REVIEW-PROTOCOL.md`, `revision.md` — how reviews go, and their log.
- `REVIEWER-TASK.md` — the first live window, done; the procedure for others like it.
- `proto/README.md` — schema provenance and regeneration command.
- `relay/README.md` — the group's server: how to run it here and how to put it on Cloudflare.
- `docs/sclog-code-map.md` — SCLogAnalyzer code map (§8).
- `docs/TODO.md`, `docs/live-session.md` — everything that is left, and what to try in the game.
- `docs/superpowers/ledgers/` — how each piece was built, and its reviews.
- `tools/dev/` (the suite side by side, mutants, the whole app without a window, the README's
  pictures; `fuzz_overlay.py` and `fuzz_peers.py`, the held overlay and what a peer sends in any
  order; `play_overlay.py`, a recording through the overlay and what it costs; `before_push.py`,
  what must not be public), `tools/flight/` (reads a recording), `tools/helper/` (the local
  coding agent).
