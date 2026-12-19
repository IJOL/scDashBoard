# Record and play captures inside the app — design

## Intent

User, 2026-12-19: "la app tiene que tener un modo record y play igual que
la tool que has creado pero integrado en la app principal, grabar y
reproducir". Playing a capture still needs the external replay tool today;
both must live in the app. The tools in `tools\` stay for development.

## Decisions (user)

- Controls in the main window (they move to the drawn window, piece 2).
- Recording by hand: one file per recording, date and time in its name.
- Playback: speed (1×, 2×, 4×), skipping menus and loading, pause and a
  time bar. No loop.
- Realtime while playing: the own state is not broadcast; peers are still
  received.

## Design

### Recording

- `● Record` starts writing every frame the app receives (the bus
  `telemetry.frame` channel) to `captures\YYYYMMDD-HHMMSS.jsonl`, one line
  per frame, `{"t": <unix seconds>, "frame": {...}}` — the tools' format,
  so `tools\replay_server.py` plays app recordings and the app plays tool
  recordings. `■ Stop` closes the file. The main window shows the file
  name and the frame count. Recording is off while a capture plays.
- `captures\` is the repo's folder when running from source, and the
  folder next to the exe when frozen (where `config.json` also lives).

### Playing

- `▶ Play…` picks a capture (a file dialog opened on `captures\`). The live
  telemetry client stops, and a player thread publishes the recorded
  frames on the same bus channel with their recorded timing divided by the
  speed. Everything downstream (overlay, main window, mission view,
  realtime receive) works unchanged.
- It starts at the first in-game frame, skipping menus and loading. The
  first published frame is seeded with the last contract details seen
  before it — the tool's start-offset rule (review item 41) — so the
  mission shows at once.
- Pause and resume; speed 1×/2×/4×; a time bar showing position and
  duration, dragged to seek (a seek seeds the contract details the same
  way).
- At the end the player pauses on the last frame. `■ Stop` returns to live
  telemetry, restarted if it was running before.
- Replayed frames carry a private `"_replay": true` key. The overlay shows a
  `REPLAY` tag (with the speed when it is not 1×). The realtime bridge does
  not broadcast the own player state while the latest frame is a replay; it
  keeps presence and pings, so the group is still seen and still sees the
  player online.
- The playback state reaches the main window on the status channel: file,
  position / duration, paused, speed.

### Shared code

The capture logic (loading a capture, seeding the contract details at a
cut) moves from `tools\replay_server.py` into
`src/helpers/services/capture.py`; the tool imports it from there.

## Non-goals

Loop; recording Game.log events (a capture holds telemetry frames only, so
a replay does not bring back the Game.log event line); controls in the
overlay; the drawn main window (piece 2).

## Left to the builder

The control layout and labels in the main window, where the `REPLAY` tag
sits, and the test names.
