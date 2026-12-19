# Overlay: shard, logical location and combat signals — design

## Intent

While playing, the user wants to see where they are, on which shard, and
the same for every participant (2026-12-19). Their words: "debería verse el
shard y la posición lógica"; overlay option "también en participantes" plus
"con shard de participantes"; "si tienes que hacer el overlay más grande,
así sea". Then: the top part stays as approved, and each participant fits
on one line ("solo me refería a los participantes"). They also asked for
the combat signals the API offers: missile lock, CrimeStat and armistice.

## What the API gives

- `actor.state.location` (`ActorLocation`): `hierarchy`, outermost first,
  each with `display_name`, plus `armistice_zone` and `jurisdiction`. It is
  in almost every in-game frame of the PTU capture, e.g. `Nyx System > Nyx
  > People's Service Station Alpha`.
- `actor.state.crime_stat`: the CrimeStat in the current jurisdiction, 0
  when none.
- The `misl` annunciator (incoming missile warning) is already in the
  overlay state (`S.ann["misl"]`).
- `game.debug.shard_name` / `shard_id`, with "Debug Info" on. The PTU
  capture only ever had `shard_id`: `ptu_use1b_13459838_010` in game
  (23,152 frames) and `local_shard` in the menus and loading screens
  (2,111 frames). `pub_euw1b_13459838_230`, used below, is a LIVE shard
  id as the LIVE Game.log wrote it on 2026-12-19 (`<Update Shard Id>`),
  not a value from the capture. The state
  already prefers the name and falls back to the id, and realtime already
  carries it, but nothing draws it.
- There is no "combat lock" field anywhere (proto or Game.log). Missile
  lock is the closest signal.

## Design

- **Top part, as approved:**
  - The own block stays.
  - A new line sits between the own block and the mission line. My
    location is on the left, then an `ARMISTICE` tag (green) while in an
    armistice zone and `CS n` (amber for 1-2, red for 3 or more) while
    CrimeStat is above 0. My shard is dimmed on the right.
  - The own status line shows `MISSILE LOCK` (red, blinking) while the
    `misl` annunciator is on, ranked just below disabled and dead.
- **Participants, one line each:** dot, handle, ship, shield and hull
  bars, status (`MISSILE` joins the vocabulary, ranked above `UNDER FIRE`),
  mission (`title > objective`, cut with an ellipsis), location, then the
  `ARM`/`CS n` tags, and the shard. The shard turns amber when it differs
  from mine. The overlay becomes wider to fit this, and each row is a
  single text line.
- **Location text:** the two innermost `display_name`s joined by ` › `.
  One level shows alone, and an unknown location shows `-`. The last known
  location is kept through actor-less frames and cleared when the game
  session changes, like the shard.
- **Shard text:** the name when sent. Otherwise the id is shortened to
  region and instance (`pub_euw1b_13459838_230` → `euw1b-230`), and any
  other form is shown as it comes. Realtime carries the full value; only
  drawing shortens it.
- **Realtime `player_state`:** gains `location` (text), `crime_stat` (int)
  and `armistice` (bool). `status` may be `MISSILE`. Missing fields
  default to `-`, 0 and false, so old and new clients mix.
- **Redraw:** the change signature includes the new own and participant
  values.

## Non-goals

Jurisdiction names; the quantum destination; the main window (piece 2).

## Left to the builder

The final width and column positions, the tag glyphs and font sizes, and
the test names.
