# Saved spots, and the way back to them — design

**Why:** the user, 2026-12-30: review how the current position is kept on the map, and make
something to go back to a marked spot. Asked for what: flying back, in a ship, to a site on a
planet that the game has no marker for.

**What they decided:** only on planets and moons. Points in space were considered and left out:
"solo tiene sentido en el planeta".

## What there is today

- `/showlocation`, typed or through *Locate me*, moves the player's own mark. It is one reading:
  the next replaces it, and a jump or another place in the telemetry drops it. Nothing is saved.
- `MEET HERE` keeps a spot, but needs a group, is shared with it, and there is one, for twelve hours.
- The game gives no position by itself. Each one costs a `/showlocation`.

## What it does

**Save.** A key asks the game where one is and saves the answer as a spot. It is named by
the nearest place ("2.3 km from Nam's Hub") when the turn of the planet is known, else "Spot 1".

**Go back.** With a saved spot chosen, the overlay has one line, in both layouts and both modes:

    ◆ Good cave   HEADING 214°   12 km   40 s ago

The player turns until the compass of their own HUD says that heading. A second key asks again and
renews the line. Its other states:

| When | The line says |
| --- | --- |
| No reading on this planet yet, or a jump since | `Good cave, Nyx I - press <key>` |
| The last reading is of another planet | `Good cave is on Nyx I` |
| Less than 100 m away | `Good cave - HERE` |
| The game did not answer | why not, for some seconds |

**On the map.** Saved spots of the planet are marks of their own, in the list with their distance.
Picking one with Ctrl+Alt gives `GO BACK` (or `STOP`) and `FORGET`.

**In the app's window,** STATUS has the list of all of them: rename, go back, forget. It is where
names are typed, and the only list on a planet whose turn is not known, where the map has no marks.

## How

- **What is saved is the reading,** the point and its moment, with the planet and the name. Its km on
  the ground are worked out when needed (`helpers.atlas.turn.on_body`), so a turn that is learnt
  later serves the spots saved before it.
- **The way back needs no `I AM HERE`.** Heading and distance compare two readings with the same
  turn: an error in its angle moves both alike and cancels. Checked with the two readings of
  2026-12-27, Nam's Hub to Martucci's: 154.494 km and 133.527 degrees with the measured angle and
  with two made-up ones. Only the length of the day is needed. Fuego's
  is 0 in the game's files because it does not turn (below).
- **Heading:** the great circle's, from north, 0 to 360. Distance: `surface_km`.
- **Kept in** `atlas/spots.json` beside `turns.json`, written whole and then put in place. The
  player's own: never sent to the group, nor logged.
- **Keys:** two more in SETTINGS > KEYS, Ctrl+Shift+Insert to save and Ctrl+Shift+Home to ask again.
  One press writes once (`helpers.services.locate`), and never by itself.
- With `overlay.point` off nothing is read, and the keys say so. If the game does not take what the
  app types, `/showlocation` by hand renews the line just the same.

## Approaches

- **A, by readings** (recommended to the user, and the one designed here): what is above.
- **B, continuous:** A, and between readings it estimates the advance with the telemetry's heading
  and speed. That heading stays still for minutes in both recordings while the ship flies in space,
  and there is no recording over a planet. It can be added once one shows that it works there.
- **C, only marks on the map:** the smallest, but the player works out the heading by eye.
- **Asking the game every few seconds:** rejected. The SDK's licence wants each action started by
  the player.

They answered with the scope and not with a letter; A is the author's reading of it.

## Not in this change

Points in space, on foot (it works, but there is no compass to follow), sharing saved spots,
routes with several spots, and turn-left or turn-right, which needs B's heading.

## Settled while building it

- The user, that day: *Locate me* from the overlay and with a key. So the key that asks again always asks: it moves
  the player's mark, says where that is, and puts the way back right when a spot is chosen. `LOCATE` is a button of
  the overlay too, which waits ten seconds for Ctrl+Alt to be let go.
- A `/showlocation` typed within 30 seconds of the key that saves is saved, so the chat not taking the words is no obstacle.
- `MEET HERE` is not offered on a saved spot: they are the player's own.
- On the map, only the spot one goes back to is framed and at the head of the list: there may be many.

## The arrow: approach B after all

The user, after trying it: "vaya coñazo de usabilidad". Asked how, they chose that saving a spot chooses it. And since
the telemetry's heading and speed were right over Fuego, B was built: an arrow with how much to turn, and a distance that
goes down between readings (`SavedSpots._on_frame`). Their recorded leg of 3.9 km ends 84 m from the game's own reading.
A drift to the side is not in the telemetry, so it adds up until the next reading.

## The game's compass does not count from the north

Measured with the user over Fuego that evening: 3.88 km between two readings, 3.89 by the telemetry's speed, with 299 on the
HUD and 299.1 in the telemetry, and it went to 212 from the north. Its zero was at 272.5, and the body's own y axis comes
out at 273.8 from there: so it is taken for the zero (`atlas.way.compass`). One leg, on a body that does not turn; another
direction, fixed in space, is only 4 degrees from it on Fuego. It has to be tried on a planet that turns. **So the heading
needs the angle of the planet after all, and the distance does not.** Over a planet the telemetry's heading does move.

## Pyro is turned

The user typed `/showlocation` at Fuego's only outpost that evening and saw no mark of theirs. The game has the
whole system 274.770066 degrees round its star from where its own files put it: with that, the reading falls 120 m
from the middle of the outpost, and another one near Terminus gives the same angle. Two readings 16 seconds apart
were the same to the millimetre: Fuego does not turn. `atlas.TURNED` has it, and is applied when the atlas is loaded.
Nyx is as its files say. Not known: whether Stanton is turned, and whether Pyro's angle is the same on another day or
server; if it is not, a reading there is taken for one in space, as before.

## To look at with the game open

1. Whether its chat takes what *Locate me* types: never tried.
2. Whether the HUD's compass has its north where the atlas has it. If not, every heading is off.
3. A spot saved one day and gone back to on another. The turn has only been checked over minutes.
4. Whether the game does anything of its own with the two keys.

## Done when

- Tests cover heading and distance with the real readings, over longitude 0 and with any
  angle; the file, missing and broken; each state of the line; and the marks and buttons.
- With the user: a spot is saved, they fly some 20 km away and the line brings them back.
