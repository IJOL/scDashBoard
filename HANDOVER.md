# scDashBoard — responsibilities handover

- **To:** deepseek-harness (the agent taking over this project while it is in trial)
- **From:** the previous harness session (OpenCode, local model qwen4-35b-a3b), 2026-12-18
- **Repository:** `C:\Users\nacho\git\scDashBoard`, branch `main`, remote `origin` = https://github.com/IJOL/scDashBoard (public since 2026-12-19). **Never push or tag without being asked.** Releases: `docs/GUIDE.md`, "Releases" (`tools\build.py`, the build-on-tag workflow, the in-app updater).
- **Purpose:** everything needed to take over day-to-day work on scDashBoard. Read this first, then `docs/GUIDE.md`, then `revision.md`.

---

## 1. What this project is

scDashBoard is a Windows desktop companion app for Star Citizen, the successor
of the user's own SCLogAnalyzer (`C:\Users\nacho\git\SCLogAnalyzer`). It reads
the game's local gRPC telemetry service (~20 frames per second: shields per
face, hull, power, annunciators, speed, boost, triggerable actions), plans a
Supabase realtime layer for other players, and shows everything in a wx main
window plus in-game overlays.

**Status (2026-12-18): early scaffold plus development tooling. Not a full
app yet.** See §5 (current state) and §10 (next steps).

## 2. Constraints you must not violate

1. **The game cannot run at the same time as a local AI session.** The user
   runs local LLMs (qwen4) on this same machine; Star Citizen and a local AI
   are practically incompatible there. Consequences: day-to-day development
   runs against recorded captures (§6.2–6.3); live verification against the
   real game happens only in dedicated windows when the user says the game is
   available. Never assume the game is running; never ask the user to start it
   just for a test.
2. **Evidence scope:** only Star Citizen Alpha 5.0 logs and data count: LIVE
   since 5.0 reached it (2026-12-19, build 5.0.205.33738) and the earlier PTU
   5.0 builds. Never use pre-5.0 builds as evidence; check the build in a log
   backup's header before using it.
3. **Never commit `_archive/` or `captures/`** — they hold personal data
   derived from game logs. Both are gitignored; keep them that way.
4. **SCLogAnalyzer: trust its code, not its documents.** The owner says its
   docs and plans are false. The only authoritative map is
   `_archive/research/sclog-code-map.md` (code-derived, 2026-11-23).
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

## 3. Stack and key decisions (dated)

- **Language: Python 3.12** — user decision, 2026-11-24 ("será python aunque
  no estoy atado a wxpython").
- **GUI toolkit: wxPython** — user decision based on measurements: of ten
  technology × window combinations tested in the November spike, the wx main
  loop plus a native Win32 layered window (`UpdateLayeredWindow`, per-pixel
  alpha) plus GDI+ called directly through gdiplus.dll was the cheapest
  (3.1 % of one core in combat, 2.0 % calm flight, 0 % own GPU, 70 MB).
- **Overlay design** (user, 2026-11-24, after seeing ten oversized concepts):
  "mucho más sucinto, un solo panel para todo, nada de 3D y misiones de todos
  el que participe" → ONE compact panel (~372×241 px on his 2560×1440
  screen), own ship plus every participant with their mission, no 3D. The
  resulting panel design was approved ("este sí que mola").
- **Overlay location, shard and combat tags** (user, 2026-12-19): show the
  shard and the logical location ("el nombre está en la API") for the
  player and for every participant, plus armistice, CrimeStat and missile
  lock; each participant on ONE line ("que las líneas de participantes no
  tengan el texto en 2 líneas"), and a bigger overlay is fine ("si tienes
  que hacer el overlay más grande, así sea"). The own block keeps its
  approved look. The panel is now 840 px wide and up to 307 px tall with
  eight participants. Design:
  `docs/superpowers/specs/2026-12-19-overlay-location-shard-design.md`.
- **Overlay rendering requirement** (reviewer, revision.md "for later"):
  coalesce — redraw from the latest frame at a fixed rate, and only when the
  drawn values change (as measured in the archived spike: `panel.Changes`,
  lazy redraw). One MessageToDict + json.dumps + wx.CallAfter per frame is
  fine for the debug window, not for the overlay.
- **Realtime: Supabase only, Google Sheets never.** The realtime layer is
  "solved" in SCLogAnalyzer — port its bridge design (realtime_bridge.py /
  supabase_manager.py patterns; code map §3) in our own style. User-confirmed
  2026-12-18.
- **Game.log patterns must be written new for 5.0** — none of SCLogAnalyzer's
  regexes match current builds (user-confirmed).
- **Roadmap** (user, 2026-12-18): import the rest of SCLogAnalyzer's
  functionality into the new UI, later.

## 4. Repository map

```
src/gui.py                     entry point (DPI awareness, wx app, wiring)
src/version.py                 VERSION (v0.1.0)
src/config.json.template       default configuration; config.json is gitignored
src/helpers/core/              message_bus.py, config_utils.py, telemetry_client.py
src/helpers/services/          telemetry_service.py (client ↔ bus)
src/helpers/ui/                main_window.py + the STATUS, SETTINGS and CAPTURES pages (drawn with wxhud)
src/sc/                        generated protobuf stubs (committed; app runs without protoc)
proto/                         official telemetry schemas + regeneration docs
tools/record_telemetry.py      record the live game stream to a JSONL capture
tools/replay_server.py         serve a capture as a fake GameTelemetryService
tests/test_capture_roundtrip.py  dependency-free regression test (no pytest by design)
REVIEW-PROTOCOL.md             how review findings travel between agents (see §9)
revision.md                    the review log (see §9)
_archive/                      archived research + spikes (gitignored, never commit)
captures/                      recorded sessions (gitignored, never commit)
.claude/                       Claude Code settings of the previous harness (ignore)
```

Conventions deliberately diverging from SCLogAnalyzer: empty `__init__.py`
files (no import-time side effects), bus callbacks marshalled with
`wx.CallAfter`, no `__getattr__` config passthrough magic, no singletons
beyond `ConfigManager.get_instance()`.

## 5. Current state (2026-12-18)

- Branch `main`, history from `3c1d1c5` (scaffold); `5379a60` added this
  handover document. Clean tree, no remote.
- **Works and verified:** telemetry client (passphrase metadata, backoff
  reconnects, stream cancel on stop), message bus, config with template
  fallback, main window (live values + raw frame log), record/replay tools,
  replay float clamping.
- **Tests:** `tests/test_capture_roundtrip.py` is in the repo. Throwaway
  smoke tests ran during development (bus round trip, config, UI labels,
  stop-during-stream, stop-with-no-frames); they are not committed — the
  project keeps dependencies minimal (no pytest).
- **Review:** items 1–6 fixed, marked in `revision.md` with their commits.
  The reviewer may prepend new findings at any time (§9).
- **Live verification: done.** The local telemetry API was dead on PTU
  builds ≥ 13273298 (CIG-side; verified through build 13381898 on
  2026-12-09). It works again on PTU 5.0.205.26720 (live window of
  2026-12-18, capture `captures/session-02.jsonl`) and on LIVE 5.0.205.33738
  (2026-12-19: the recorder connected with the passphrase read from the LIVE
  profile and streamed at 19.3 frames/s).

## 6. How to run

### 6.1 The app

```powershell
.venv\Scripts\python.exe src\gui.py
```

The app connects to `telemetry.target` (default `127.0.0.1:2942`). Since
2026-12-25 it finds the game, switches its telemetry on and knows its
passphrase by itself (`docs/GUIDE.md`, "Run"); `SCDASH_PASSPHRASE` still goes
before the one it knows.

### 6.2 Record (game running and loaded)

```powershell
.venv\Scripts\python.exe tools\record_telemetry.py --out captures\session-XX.jsonl
```

### 6.3 Replay (game closed)

```powershell
.venv\Scripts\python.exe tools\replay_server.py --capture captures\session-XX.jsonl
```

Listens on port 2942 (the game's port) by default, so the app connects
without config changes. While the game runs, use `--port` and point
`telemetry.target` in `src/config.json` at it. Loop by default; `--no-loop`,
`--speed 2.0`. Actions the app sends are answered OK and logged to
`<capture>.sent.jsonl`.

### 6.4 Tests

```powershell
.venv\Scripts\python.exe tests\test_capture_roundtrip.py
```

Dependencies: `requirements.txt` (wxPython 4.4.0, grpcio 1.86.1, protobuf
7.37.0, pinned on Python 3.12.10). Schema regeneration: `proto/README.md`.

## 7. Telemetry domain knowledge (verified)

- **Service:** `sc.game.telemetry.v1.GameTelemetryService` over gRPC on
  `127.0.0.1:2942` (`grpc.client.server.port`), ~20 frames/s
  (`stream.interval.ms = 50`).
- **Auth:** every call must send metadata `authorization: Bearer <passphrase>`
  ("Bearer " is case-sensitive). Passphrase: **Options > Comms, FOIP, VR &
  Head Tracking > Game Telemetry Passphrase**; empty when telemetry is
  enabled → the game generates one and saves it in the profile; **Regenerate**
  invalidates the old one and closes open streams. One in the game's
  `USER.cfg` wins over it at the next start, and the game does not copy it to
  the profile (LIVE, 2026-12-25). Environment variable: `SCDASH_PASSPHRASE`.
- **Error codes:** `UNAUTHENTICATED` (missing/wrong passphrase),
  `RESOURCE_EXHAUSTED` (~1 s lockout after a burst of wrong passphrases),
  `UNAVAILABLE` (game/service unreachable).
- **Frames:** `header` (always; `sequence` uint64), `game` (always; state,
  menu_open, game_mode, debug info), `vehicle` (while controlling), `weapons`,
  `turret`, `actor` (vitals, state, environment), `events` (discrete events
  since the last frame), `force_feedback`. Sub-frames are present only while
  their data applies; proto3 omits defaults, so a missing field means
  0/false. Some data is revision-gated (`ActorContract.details` only when
  `revision` changes) — cache the last value received.
- **proto3 JSON traps** (they bite parsers): `MessageToDict` renders enums as
  names (`"GAME_STATE_IN_GAME"`), uint64 as strings (`"1"`), and floats with
  the shortest text that round-trips to float32 — the game's no-data `FLT_MAX`
  is recorded as `3.4028235e+38`, which as a double exceeds float32 max and
  makes `ParseDict` raise "Float value too large". The replay server clamps
  (`replay_server.clamp_floats`); the UI treats |float| ≥ 1e38 as missing
  (`overlay.state.real`). Review item 6.
- **Verified live facts** (2026-11-22 flight, build 13248297): ~19.3 frames/s;
  shield faces count varies by ship (Avenger Titan 1, Constellation Taurus 4);
  official face order is Front/Back/Left/Right, and the user's combat
  observation puts Taurus index 1 at the rear (order hypothesis "likely, not
  rigorously tested"); NAV master mode switches shields off (not an attack);
  quantum travel reads speed 0 (signature: `thr` annunciator MAJOR_ON);
  `hit` annunciator = under fire (MAJOR_FLASHING, clears ~2.5 s after the last
  hit); `shld` annunciator meaning varies per ship — use the level instead;
  the only event ever observed was `ACTOR_DOWNED` (death/respawn then inferred
  from health 0→100; the newer schema adds `GAME_EVENT_TYPE_ACTOR_DEAD` /
  `_RESPAWN`, untested live); 112 triggerable actions; no position, no
  attacker, no power levels (only on/off).
- **Game.log complements telemetry:** HUD notifications (hangar, contracts,
  zones), `Vehicle Destroyed` with killer and ship class, mission end, mission
  marker coordinates.
- **Supabase:** a project of its own, prepared and updated only by
  `tools/supabase_setup.py` (`docs/GUIDE.md`, "Group settings (Supabase)"). App users
  never authenticate: they use the publishable key as `anon`, which can only
  read `public.config`.
- **Machine setup:** LIVE on `C:\Roberts Space Industries\StarCitizen\LIVE`
  (the install in use since 2026-12-19), PTU on
  `E:\Roberts Space Industries\StarCitizen\PTU`. These paths live only in
  `game.installs` of this machine's configuration, which the app fills by
  itself; `game.environment: "auto"` follows the install whose `Game.log` was
  written last. On a fresh install Game Telemetry is off, and the app switches
  it on in `USER.cfg` (what was tried live is in
  `docs/superpowers/specs/2026-12-25-zero-setup-design.md`). It can be done in the game too
  (Options > Comms, FOIP, VR & Head Tracking). The official console
  variables — verified against the SDK docs
  on 2026-12-18: `server.game.telemetry.enabled`,
  `server.game.telemetry.passphrase`, `server.game.telemetry.trigger.actions.enabled`,
  `server.game.telemetry.debug.displayinfo`, `grpc.client.server.port`,
  `grpc.client.server.external`, `server.game.telemetry.stream.interval.ms`.
  A passphrase set in `user.cfg` can be read back from
  `server.game.telemetry.passphrase`; one the game generates (UI path with
  an empty field) is saved in the profile instead. The PTU `user.cfg` holds
  only official CVars since 2026-12-19, when the user had the workarounds
  from the broken builds removed. Back up a game file before editing it,
  but keep only one backup per file — the state before the latest change —
  and delete the older ones. The current one is `user.cfg.bak-2026-12-19`.
- **Official SDK:** https://github.com/cig-oss/starcitizen-sdk (Alpha 5.0.0,
  published 2026-12-18). `docs/telemetry-service.md` is the API contract;
  `SCHEMAS.md`: schemas can change between game patches and each SDK release
  matches one game version. License: source-available, **non-commercial Star
  Citizen projects only**; tools connecting to the game must comply with its
  sections 4 and 5 (player control of each action; player data and security);
  collecting or aggregating other players' data is governed by the game's
  Terms of Service, not the SDK license.

## 8. SCLogAnalyzer (the porting reference)

- Path: `C:\Users\nacho\git\SCLogAnalyzer` (the user's own app, wxPython).
- **Read `_archive/research/sclog-code-map.md` before porting anything** —
  the authoritative code-only map (entry/startup, overlay system, realtime
  layer, log analysis, data layer, MessageBus, widgets, packaging, coupling).
- Worth porting (patterns, in our own style): the realtime bridge design
  (Supabase broadcast + presence on one channel, heartbeat/reconnect), the
  overlay/layered-window mechanics, widget ideas (participants list, shared
  logs), config handling.
- Dead on arrival: its Game.log regex patterns (none match current builds).
- Known traps it fell into (do not repeat): import-time side effects via
  package `__init__.py`, singleton sprawl, wx calls from non-main threads,
  the realtime bridge blocking the bus thread, `__getattr__` config
  passthroughs hiding bugs (`self.on_freeze` resolving to None silently).

## 9. Review workflow (revision.md)

- The full protocol — roles, file ownership, finding format, escalation —
  is in `REVIEW-PROTOCOL.md`.
- A reviewer reads the repository and never edits it. New findings land
  first in `review-inbox.md` (untracked, gitignored, so it can never block
  a merge); when you take one, move it into `revision.md` under the next
  free number and delete it from the inbox. Otherwise new findings are
  prepended at the top of `revision.md`.
- **Your job when fixing one:** mark the item `[x]` and give the commit hash
  (inline in the item's header line, as items 1–6 were marked in `f1a033d`).
- Current: items 1–6 and 9–13 fixed; 7–8 open (in `review-inbox.md`).
- Open "for later" notes: overlay coalescing (§3); keep the `UNAVAILABLE`
  hint aligned with the official SDK docs (`grpc.client.server.enabled` is
  NOT in the official CVar table — it was a workaround for the broken PTU
  builds).

## 10. Suggested next steps (not commitments — the user decides)

1. **First real capture:** record a session with the game running. This also
   verifies whether the live API works on build 5.0.205.26720 (§5).
2. **Overlay:** Win32 layered window + direct GDI+ on the wx loop, with
   coalescing; design = the approved single compact panel (§3).
3. **Supabase realtime port** from the SCLogAnalyzer patterns (§8).
4. **Game.log analyzer** — reduced by user decision (2026-12-18) and
   implemented in `src/helpers/gamelog/`: only the patterns the telemetry
   API does not cover (kills with killer and class, own ship destroyed,
   hangar queue/completed, mission markers with coordinates), each
   verified against 5.0 PTU logs. Payments do not appear in any 5.0 log
   available on this machine, so no pattern was written for them.
5. **Participants view** and mission tracking (the panel's other half) —
   implemented (December 2026) in the main window: mission tracker from
   the tracked contract (shared `MissionCache` with the overlay tracker)
   and a participants list fed by the realtime layer.

## 11. Pointers

- `README.md` — the front page on GitHub: what the app is, getting started, controls.
- `docs/GUIDE.md` — run instructions, every feature in detail and the project rules.
- `revision.md` — the review log (§9).
- `proto/README.md` — schema provenance and regeneration command.
- `_archive/research/sclog-code-map.md` — SCLogAnalyzer code map (§8).
- `_archive/research/opencode/` — model research answers on GUI toolkits
  (Qt-leaning; superseded by the measured wx decision in §3).
- `_archive/spike/overlays/` — the November HUD spike: ten technology ×
  window combinations, measurements, panel variants (`hud/`), live overlay
  runner (`try-overlays.cmd`).
- `_archive/spike/captures/` — the 2026-11-22 flight capture (308 MB) was
  deleted on 2026-12-18 by user decision: its bare frames do not replay in
  the current `load_capture` and nothing will be migrated; new captures will
  be recorded into `captures/`.
- `_archive/spike/zoomphoto-telemetry/` — the community telemetry reader this
  project's client replaced (kept for history; its git remote points to a
  third party).
- The previous session's distilled memories live in
  `C:\Users\nacho\.claude\projects\c--Users-nacho-git-scDashBoard\memory\`
  (Claude Code format, not portable to you); their relevant content is baked
  into §2, §3 and §7 of this document.