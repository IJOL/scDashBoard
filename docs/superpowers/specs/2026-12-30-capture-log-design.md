# What the Game.log says, in the captures — design

**Why:** the user, 2026-12-30, about to record a flight: what the app takes from the Game.log, "the
helmet and so on", has to be recorded. Today a capture has the telemetry alone, so when it is played
the helmet, the contracts and the events of that flight are gone. Asked where: in the captures, and
not in a history file of its own.

## What is recorded

While a recording runs, in the same file, each with its moment:

| Line | When |
| --- | --- |
| `{"t": ..., "seen": {"helmet", "active", "ended"}}` | at the start, and whenever it changes |
| `{"t": ..., "log": {"kind", "text"}}` | each event: kills, ships destroyed, hangar, markers |
| `{"t": ..., "mission": {...}}` | at the start, and whenever it changes |
| `{"t": ..., "point": [x, y, z]}` | each `/showlocation`, at the moment of its reading |

`seen` and `mission` are states and not events: without the one of the start, nobody would know of
the helmet until it is taken off. The frames stay exactly as they are.

## How it is played

- The lines go out at their moment, at the capture's speed. After a jump along the time bar the last
  `seen` and `mission` before that moment count, and events that were jumped over are not said.
- While a capture plays, the live Game.log and clipboard say nothing to the screens, and
  come back with Stop. Today the live log goes on behind a capture.
- **What is played is only looked at.** It carries the replay mark, as its frames do: nothing of it
  goes to the group, and a played `/showlocation` teaches no planet's turn.

## What does not change

- Old captures play as they do now, without these.
- `load_capture` skips lines without a frame, so older versions and the tools in `tools/`
  open the new captures. They only log how many lines they skipped.
- With the Game.log reader or `overlay.point` off, those lines are not written.
- Captures stay on the player's PC. These lines may hold other players' names, as the log does.

## Approaches

- **Lines of their own in the capture** (chosen by the user): one file has it all and stays in step.
- **A history file, always on,** like `money.csv`: it does not depend on recording, but a replay
  would not have it.
- **A copy of the Game.log beside the capture:** the smallest, but megabytes of lines, and
  playing it would need the parsers to run on old text.

## Done when

- Tests cover each kind of line written and played; the state after a jump; an old capture; a new
  one in the old reader; and that nothing played reaches the group or `turns.json`.
- With the user: a recording in which the helmet comes off and goes on shows it when it is played.
