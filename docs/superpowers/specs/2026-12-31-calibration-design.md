# How each planet is turned, learnt once and shared: design

Date: 2026-12-31. Size: small, in the app, on the branch of the shared spots: both go in one version.

**Changed the same day, by the user, after v0.2.12:** the app has no calibrations of its own any more. The five that came with it are rows of
the table, so that they are in one place and are put right with no new version. Who never connects to the server has only what this PC measures.

**Why:** *Locate me*, the arrow to a saved spot and the map need how far a planet has turned. Today it is
known for four of the 29 bodies, that come with the app; the rest is learnt in each PC and stays there. The
user asked for a shared table of these calibrations, and says that the turns are the same in every shard.

## Where we are

- **By itself:** the first *Locate me* at a place that the telemetry names teaches how that planet
  turns, as "more or less". It never gets better, however many readings come after.
- **By hand:** `I AM HERE` on the map. It goes before all else, also when it is a mistake.
- **Kept** in `atlas\turns.json` of each PC. It does not say where it was measured, how good it is nor
  with which version of the game. If a patch changed a turn, the app would give wrong places and not know.

## Goals

- A planet that one player has measured is known to all.
- It gets better by itself: good readings take the place of poor ones, and never the other way round.
- When something does not fit, the app says so, and does not show a wrong place as if it were right.
- With no connection it works as today, with what this PC has.

## What one sees

- On a planet that somebody has measured, *Locate me* and the arrow work the first time.
- When a reading teaches something, the map says it for a moment: "Now it is known how Pyro IV turns, from
  Goner's Deal". `I AM HERE` is there as today.
- If what is known does not fit with where the game says that one is: "How Pyro IV turns does not fit any
  more: make another Locate me at a small place". Until then, places are "about", as with a poor turn.
- If in a system the planets themselves are not where the app has them, as happened in Pyro, it says that
  the map of that system does not fit. Stanton is the one to be seen.

## Approaches

- **A. A table of measurements (recommended).** One row for each body and place where somebody measured.
  Each app takes them all and works out the best. A bad one is outvoted and does no harm.
- B. One row for each body, the best one. A smaller table, but one mistake is everybody's until somebody
  puts it right.
- C. Only with each version of the app, as now. No risk, and always late.

## A measurement

`tables.py calibration key:text! body:text place:text degrees:number at:number error:number hand:bool build:text`

- **`key`** is the body and the place, and whether it was by hand: so there is one row for each place, and what
  the app measured by itself never takes the place of what somebody said. Of two alike, the one that agrees
  with other places stays, and then the one with the smallest error. No player's name
  nor id: whoever measured does not matter.
- **When it is made:** at each *Locate me* that the game itself places somewhere with a name, and at each
  `I AM HERE`. It needs the game's clock.
- **`error`**, in km, is how far from the middle of the place one may have been. It starts from what is
  seen without knowing the turn, how far north or south and how high:

| Reading | What it is taken for |
| --- | --- |
| Less than 300 m off to the north or south and in height, at a place that is not a city | that distance, twice, and 100 m at least |
| More than that, up to 10 km, or in a city | 10 km: poor, as "more or less" today |
| Farther off, near a pole, or by itself more than 1 km up | it is not a measurement |

- **`hand`** says whether somebody pressed `I AM HERE`. Being off to the east or the west is not seen in
  a reading: three kilometres east of an outpost it looks perfect. So one that the app made by itself,
  alone, is "more or less" for the player whatever its error, until another one from another place agrees
  with it. Two that were wrong would hardly be wrong by the same.
- **It is sent** when it is better than the row of that place, or that one is of another version of the
  game, or it is more than a week old. One that contradicts the row waits until another place agrees with it.
  The rest stays in this PC.

## Which one is believed

1. All those of a body, the app's own, this PC's and the table's, are taken to one same moment.
2. Two agree when the distance between them on the ground is less than their two errors.
3. The poor ones only count when there is nothing else. The ones that agree with most others win; between equals, the version of the game that is the newest, and
   then the smallest error. Of the winners, the one with the smallest error is used.
4. **When a patch changes a turn:** two good measurements of the version of now that agree beat any
   number of older ones. One alone against the older ones is not enough: it is when the app says that it
   does not fit, and on this PC takes its own.

`I AM HERE` stops going before all else: it is one more measurement. If it is alone against others, the
map says that it does not fit with them.

## How it is asked for

On connecting and every half hour: ten pilots day and night are 480 calls, of 100,000 a day. It goes in
the thread that the shared spots have already.

## Not in this piece

Finding out by itself how a whole system is turned; a page with the list of all that is measured; planets
with no named place in the telemetry (Nyx I has none, and is known already); other people's old
`turns.json`, that are read and used on their PC, and are not sent: they do not say where they were made. What
is learnt from now on goes in `atlas\calibration.json`, for v0.2.10 could not read the other with more in it.

## Done when

- With two apps against the relay on this PC: one measures and the other knows it, with no reading.
- One that the app made by itself is "more or less", and exact once another place agrees with it.
- A poor one is replaced by a good one, and a good one is not by a poor one.
- A wrong measurement in the table, against two that agree, changes nothing.
- Two good ones of a new version beat three of the old one; one alone makes the app say that it does not fit.
- The user's own readings of Pyro IV, Terminus, Fuego and Nyx I give what is known today.
- With no server, no table or no telemetry, all goes on as today, and the old `turns.json` is read.
- With the user: a planet that nobody had measured.
