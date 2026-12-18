# scDashBoard

Star Citizen desktop companion, successor of SCLogAnalyzer. It reads the
game's local gRPC telemetry service (~20 frames per second: shields per face,
hull, power, annunciators, speed, boost, triggerable actions…) plus the
planned Supabase realtime layer for other players, and shows it in a wx
main window with in-game overlays: ONE compact panel with own ship plus
every participant and their mission, no 3D (design decision of 2026-11-24).

Stack decision (2026-11-24, measured): Python + wxPython. The overlay plan
is a native Win32 layered window (per-pixel alpha, click-through, no focus
stealing) driven by the wx main loop, drawing with GDI+ called directly —
the cheapest of ten combinations measured in the November spike (3.1 % of
one core in combat, 0 % own GPU). Not built yet.

## Status

Scaffold (December 2026): telemetry client, message bus, configuration and
a main window showing live values and a raw frame log. Not yet: overlays,
Supabase realtime, participants view, Game.log parsing.

## Layout

```
src/gui.py                    entry point (DPI awareness, wx app, wiring)
src/version.py                VERSION
src/config.json.template      default configuration (config.json is gitignored)
src/helpers/core/             message bus, configuration, telemetry gRPC client
src/helpers/services/         telemetry service (client ↔ bus)
src/helpers/ui/               main window
src/sc/                       generated protobuf stubs (committed; see proto/)
proto/                        official telemetry schemas + regeneration docs
_archive/                     archived research and spikes (never committed)
```

## Run

1. Enable telemetry in the game (Options > Comms, FOIP, VR & Head Tracking,
   or `user.cfg`) and copy the **Game Telemetry Passphrase**.
2. `.venv\Scripts\pip install -r requirements.txt` (after `py -3 -m venv .venv`).
3. `$env:SCDASH_PASSPHRASE = "<passphrase>"`
4. `.venv\Scripts\python.exe src\gui.py`

Without a passphrase the client connects and reports `UNAUTHENTICATED` with
a hint; the game's service requires one on every call.

## Data and schemas

`proto/` holds the official telemetry schemas copied from the Star Citizen
SDK (see `proto/README.md` for provenance and the regeneration command).
Telemetry facts were verified live on 2026-11-22 and updated 2026-12-09:
the local API is dead on PTU builds from 13273298 up (CIG-side); the
official SDK (Alpha 5.0.0) documents the passphrase-authenticated service
that recent builds restore.

## Rules

- `_archive/` is never committed: the archived research and captures contain
  personal data derived from game logs.
- SCLogAnalyzer (`C:\Users\nacho\git\SCLogAnalyzer`): reuse its machinery,
  but trust its code only — its documents are known to be wrong.
- Only PTU 5.0 logs and data are in scope as evidence; LIVE and pre-5.0 are
  out.