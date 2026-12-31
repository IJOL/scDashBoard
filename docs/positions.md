# Exact positions

How the app turns a `/showlocation` into an exact place on a planet, how each planet's calibration is
learnt, and the tables that share it. The arrow back to a saved spot, how far it is, the player's mark on
the map and the shared spots all come from here. [The guide](GUIDE.md#the-map) says how to use them.

**There is one formula, the same for every planet.** What changes is a row of seven numbers: where the
planet's centre is (three), its radius, the length of its day, and how far it had turned at one known
moment (two). The first five are in the game's own files. The last two are not, and somebody has to
measure them: they are the planet's **calibration**. A planet is turned the same on every server of the
game, so one player's measurement serves everybody.

```mermaid
flowchart LR
    reading["/showlocation<br/>and its moment"] --> place["The formula<br/>on_body"]
    files["The game's files<br/>centre, radius, day, places"] --> place
    used["The calibration<br/>degrees, at"] --> place
    place --> shown["Map, arrow,<br/>distance, names"]
    reading -- "at a known place" --> measured["A measurement<br/>measure"]
    files --> measured
    measured --> kept["calibration.json<br/>on this PC"]
    kept <--> table[("calibration<br/>on the server")]
    kept -- "believed" --> used
```

A spot is saved and shared as the reading that it was, and its place is worked out each time. So a better
calibration also corrects the spots saved before it. The distance between two readings needs no
calibration, because a wrong angle moves both alike. The arrow does need it: the game's compass counts
from a point of the planet's equator, not from the north. Python does all of it, and the web panel's page
gets the result.

## 1. What `/showlocation` gives

`Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702` are **metres from the star of the
system**, on axes that stay still while the planets turn. `z` goes to the north.

**It does not say when it was**, and on the equator of Nyx I the ground moves 704 metres a second. So the
app looks at the clipboard every 10 milliseconds and notes when it changes
([point_watcher.py](../src/helpers/services/point_watcher.py)). It uses **the game's clock**, which is the
same for everybody and comes in each frame of the telemetry (`header.game_time_unix_ms`). If the frames
bring no time it uses the PC's, and that reading cannot be shared as a spot nor sent as a calibration.

**It does not say on which side of the planet the player is.** It shows how far north they are and how
high, because the turning does not change that. But the ground goes round under those still axes: two
readings made on Nyx I without moving, 55 seconds apart, are 22.7 km from each other. To know the
longitude, one has to know how far the planet had turned at that moment.

## 2. The formula

Count from the planet's centre, and turn the result back by as much as the planet has turned (`on_body`
in [turn.py](../src/helpers/atlas/turn.py), `angles` in [map_view.py](../src/helpers/overlay/map_view.py)):

```text
x, y, z   = (point - centre) / 1000                               km from the centre
angle     = turn.degrees + 360 * (at - turn.at) / (day * 3600)    degrees; with no day, turn.degrees alone

x'        = x * cos(angle) + y * sin(angle)                       km, on axes that turn with the planet
y'        = y * cos(angle) - x * sin(angle)
z'        = z

length    = sqrt(x'*x' + y'*y' + z'*z')
longitude = atan2(y', x')                                         0 to 360, to the east
latitude  = asin(z' / length)                                     over 0 to the north
height    = length - radius
```

- `point` and `at` are the reading and its moment; `turn.degrees` and `turn.at`, the calibration.
- `atan2(y, x)` is a direction seen from above the north pole, from the x axis towards the y axis.
- `(x', y', z')` is the `km` of the code. It never changes for a spot of the ground, and the game's files
  give their places like that.
- The planet is the one that the reading is near (`body_at`): up to 1.5 radii from its centre, or 20 km
  over its highest place if that is farther. Beyond that it is a reading in space.

And back, from a place to what `/showlocation` would say there. Only the tests need it: `reading`, in
`tests/test_whereabouts.py`, is the second half.

```text
x' = length * cos(latitude) * cos(longitude)        x = x' * cos(angle) - y' * sin(angle)
y' = length * cos(latitude) * sin(longitude)        y = x' * sin(angle) + y' * cos(angle)
z' = length * sin(latitude)                         point = centre + 1000 * (x, y, z')
```

## 3. An example: Pyro IV

Two real readings, made at Goner's Deal without moving, 79 seconds apart (`tests/test_turn.py`). The
calibration of Pyro IV comes from the second one. This is the first one, so its time counts backwards:

```text
centre                 -3704137173.571, -43071659033.470, 0 m        radius 321.4 km      day 4.09000015 h
turn                   224.174164 degrees at 1798668216.772
point, at              -3704316901.819, -43071616933.353, 265326.319 m at 1798668137.352
x, y, z                -179.728, 42.100, 265.326 km
turned since turn.at   360 * -79.420 / (4.09000015 * 3600) = -1.942 degrees
angle                  224.174 - 1.942 = 222.232 degrees
x', y', z'             104.778, -151.974, 265.326 km
the place              longitude 304.584, latitude 55.173 north, height 1.822 km
```

The game's files have Goner's Deal at (104.786, -151.985, 265.305) km, 25 metres from there. The second
reading is 6.26 km from the first one as the game gives them, and 0.2 metres from it on the ground.

## 4. The numbers of each planet

| Number | Unit | Where it comes from |
| --- | --- | --- |
| `centre` | metres from the star, as `/showlocation` | The game's files, turned with its system |
| `radius`, `day` | km; hours, or none if it does not turn | The game's files |
| `km` of each place | km, on axes that turn with the planet | The game's files |
| `degrees`, `at` | degrees, 0 to 360; seconds since 1970, UTC | The calibration |

Each app reads the files of its own player's game, and keeps this in `atlas\LIVE.json`. In version 5.0.205
there are 29 planets and moons, and only Fuego does not turn.

**A whole system may be turned too.** The game has Pyro 274.770066252 degrees round its star from where
its files put it. That angle is in the code (`TURNED`, in [atlas.py](../src/helpers/atlas/atlas.py)). Nyx
and Stanton are where their files say.

**Five planets are measured so far.** Their calibrations are rows of the server's table. The app has none of
its own: it takes them the first time that it connects, and keeps them. One that never connects knows only
what is measured on its PC. `tests/known_turns.py` has a copy, for the tests:

| Planet | `body` | `degrees` | `at` | `error` | Where it was measured |
| --- | --- | --- | --- | --- | --- |
| Nyx I | `Nyx1` | 122.70731 | 1798385313.959 | 0.1 km | On the landing pad of Nam's Hub |
| Pyro IV | `Pyro4` | 224.174164 | 1798668216.7715647 | 0.1 km | Landed at Goner's Deal |
| Terminus | `Pyro6` | 19.588 | 1798659558.493 | 0.3 km | Twice at Ruin Station, in orbit |
| Fuego | `Pyro5e` | 274.770066252 | 1798654409.486 | 0.1 km | At its only outpost. The angle is Pyro's |
| Wala | `Stanton3b` | 107.394426 | 1798718434.179 | 0.1 km | Landed at ArcCorp Mining Area 056 |

All five count as made by hand, with version 5.0.205.51942 of the game. They are from before the app used
the game's clock (v0.2.11), so their `at` is by a PC's. Up to v0.2.12 they came in the code.

## 5. How a calibration is made

It takes a reading made at a place of the game's files. Seen from the planet's centre, the reading is in
one direction, `atan2(y, x)`, and the place is in another one in the files, `atan2(y', x')`. The difference
is how far the planet had turned (`measure`, in `turn.py`). For Pyro IV, with the second reading:
168.758 - (-55.416) = 224.174 degrees.

- **By itself:** each reading made standing still at a place that the telemetry names, no more than 1 km
  over or under it.
- **By hand:** the player says at which place the reading was made, with `I AM HERE` on the overlay's map or
  from the list in LOCATIONS, on the web panel.

**Its error** comes from how far the reading was from the middle of the place, north or south or in height,
whichever is more. Under 300 m, and not in a city, it is a good one: the error is twice that, and 0.1 km at
least. Up to 10 km, or in a city, it is a poor one: 10 km. Farther off, or too near a pole, it is refused.

East or west it cannot be seen: 3 km east of Goner's Deal a reading looks perfect, and gives a calibration
0.93 degrees wrong. So a good one that the app made by itself is **"more or less"** (`rough`) until another
place agrees with it. One made by hand is believed at once. A poor one is always more or less.

**Which one is used** (`believed`, in [calibration.py](../src/helpers/atlas/calibration.py)). They are not
averaged. They are counted, and the poor ones only when there is no good one:

1. Two agree when, taken to the same moment, they are no farther apart on the equator than their two
   errors together, and 20 m more for each day between them, up to 1 km.
2. Two places that agree, measured with the current version of the game, win over any number of older
   ones. Then the most places win; then one made by hand; then the current version; then the smallest error.
3. Of the ones that win, the one with the smallest error is used.

**When one stops being believed.** A new version of the game throws nothing away: the old ones serve until
new ones win, as two places that agree always do. If the last one that this PC made with the current
version does not fit with the rest (by over 10 km, when the app made it by itself), the app says so and
uses its own, as more or less, until another one settles it.

## 6. The tables

What is shared is in two tables of the group's server ([tables.js](../relay/src/tables.js)). Its owner
makes them once, with the commands in the designs of the
[calibration](superpowers/specs/2026-12-31-calibration-design.md) and of the
[shared spots](superpowers/specs/2026-12-31-locations-design.md). The app uses them while GROUP (REALTIME)
is on and connected. The server lets anybody who has the connection change or delete any row: the rules
below are the app's. It adds an `id` and an `updated_at` to each row. It takes 10,000 rows in a table and
64 KB in a call, and answers 1,000 rows and 1 MiB at most.

### `calibration`: a row for each planet, place and way of measuring

| Column | What it is |
| --- | --- |
| `key` | The key: `<body>:<place>`, and `:hand` when it was by hand: `Nyx1:Nam's Hub:hand` |
| `body` | The game's id of the planet or moon: `Pyro4` |
| `place` | The game's id of the place, or its name if it has none |
| `degrees` | How far the planet had turned: degrees, 0 to 360 |
| `at` | When: seconds since 1970, by the game's clock |
| `error` | How far off it may be: km, 0.1 to 0.6 |
| `hand` | Whether the player said where they were |
| `build` | The game's version: `5.0.205.51942` |

- **Who writes:** the app of whoever measured, within two minutes. It sends only good ones, of the current
  version and by the game's clock, 50 in a call at most. Each has to be better than the row that it
  replaces, or as good and a week newer or of another version. One that contradicts its row waits until
  another place agrees with it. Nothing says who measured it.
- **Who deletes:** the owner of the server (section 8). The app never does.
- **When it is asked for:** on connecting and every half hour. It asks for the 1,000 newest rows, and
  compares 200 for each planet at most.

### `locations`: a row for each shared spot

| Column | What it is |
| --- | --- |
| `key` | The key, that the app makes when the spot is first shared |
| `name` | The spot's name, 60 letters at most |
| `body` | The game's id of the planet; in space, the system: `nyx` |
| `planet` | Its name, for whoever looks at the table: the app does not read it |
| `at` | When it was read: seconds since 1970, by the game's clock |
| `point` | The reading: `[x, y, z]`, metres from the star |
| `group_id` | The group that sees it; empty for everybody |
| `owner` | Whose it is: a digest of that PC's member id, not the id |
| `handle` | The player's name in the game |

- **Who writes and deletes:** whoever shared it, at once. The spots of a group that is gone are deleted by
  the next app that shares one.
- **When it is asked for:** on entering a group, every two minutes, and after each change of the player's
  own. It asks for the 400 newest rows of the group and of everybody, and keeps 200 of other players.

### On each PC, in the folder `atlas` beside `config.json`

- `calibration.json` has `mine`, what was measured on this PC, and `others`, the table as it was last read,
  for when there is no connection. Each has the columns above without `key`, and two more: `mine`, and
  `game`, whether its `at` is by the game's clock. The older `turns.json` is only read.
- `spots.json` has the player's `spots`, with the reading (`at`, `point`, `game`) and where each is shared
  (`key`, `group`); the one to go back to (`chosen`, or `followed` for another player's, or `aim` for a
  place of the game); and the keys of the ones hidden (`hidden`) and deleted (`gone`).

## 7. What it cannot do

- **Near a pole** (nearer to the axis than 5 % of the radius, 50 km on Nyx I) no calibration is made,
  because a step there is many degrees. Positions are right all the same.
- **In a city**, kilometres wide, a calibration is always a poor one.
- **In orbit** (over 20 km high) a station teaches nothing by itself, because it may not turn with the
  ground. Ruin Station does.
- **Where the telemetry names no place**, as on Nyx I, a calibration can only be made by hand.
- **In space** there is no planet to turn with: a spot has a distance in a straight line, and no arrow.
- **If a patch turns a system**, as the game has Pyro, readings there fall on no planet. The app says that
  the map of that system does not fit, and only a new version of the app mends it.
- **With another server** the app has the table of that one and no other. If it is empty, or is not there,
  only what this PC measured is left.

**How large the errors are.** A good calibration may be 0.1 to 0.6 km off, and a poor one up to 10. Two of
the five were tried far from where they were measured: 29 m off on Nyx I, 154 km away, and less than 100 m
on Wala, 198 km away. A mistake is largest on the equator and nothing at the poles: on Nyx I's a degree is
17.5 km and a second 704 m, and on Pyro IV's 5.6 km and 137 m. Between two readings the app goes on by the
ship's heading and speed (the `~` of the line): over Fuego that ended 84 m off after 3.9 km.

## 8. Looking at the tables, and putting a row right

From the project's folder, on the PC that has `relay/connection.txt`. `tables.py` lists the tables. `sql.py`
takes any `SELECT`, and nothing can change. With `--run` it can, and that needs `relay/admin-key.txt`:

```text
.venv\Scripts\python.exe relay\tools\tables.py
.venv\Scripts\python.exe relay\tools\sql.py "select * from calibration order by key"
.venv\Scripts\python.exe relay\tools\sql.py "update calibration set degrees = 224.174164, at = 1798668216.772 where key = '...'" --run
.venv\Scripts\python.exe relay\tools\sql.py "delete from calibration where key = '...'" --run
```

- `degrees` is the turn at that `at`: take both from the same reading. In SQL, `hand` is 1 or 0.
- **A deleted row comes back** while the PC that measured it has it, because it sends it again. A corrected
  one stays, unless another place agrees with the wrong one. The other apps have the change in half an
  hour; the one that measured it goes on with its own.
- Often there is nothing to do: once two other places agree, a wrong row counts for nothing.
