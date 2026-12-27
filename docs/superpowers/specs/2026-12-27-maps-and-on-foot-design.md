# Maps in the overlay, and the pilot on foot — design

**Why:** the user, 2026-12-27, after seeing what another dashboard does with the
game's maps: they want to know where a contract is, see a jump drawn, have a map of
the planet and tell the group where to meet. And, looking at the drawings: "los datos
que se ven on foot ahora mismo son muy pobres, revísalos".

**What they decided the same day**

- All four things: where the contract is, the jump drawn, the map, a place to meet.
- The maps and the list of places come **from the game itself**, and each app reads
  them from its own player's game. Neither goes to our server nor to git.
- The map is **part of the overlay**, not a tab of the window ("es muy poco usable").
- Nothing here depends on the Game.log: "no me gusta depender del log […] por ahora
  solo lo que venga en telemetría". What the app already takes from the log stays.
- Standing since November: one compact panel, no 3D.

Every picture is drawn with the app's own painter. The names of the places are the
game's; the pilots, the figures and the planet in the pictures are invented.

## 1. The pilot on foot

Today: health, food, drink, NO AIR, and half of the block empty. The telemetry gives
much more, and all of this is in it already:

![On foot](assets/2026-12-27-maps/foot.webp)

- **Eight cells** in the empty half: OUTSIDE (the apparent temperature outside the
  suit), PRESSURE, GRAVITY, RADIATION, BODY (core temperature), HEART, LAW (whose law
  applies here) and BALANCE (the player's money).
- **The health's ceiling.** The game sends a maximum with the health. Below 100, the
  part out of reach is red in the ring and in the bar, and the status line says
  `ON FOOT - MAX HEALTH 88`. Seen once so far, at 95.2 and with the pilot down: once it
  has been seen with an injury, the words can be WOUNDED.
- **The player's own name** goes where the word PILOT is now (the user, on approving the
  design: "pon ahí el nick que nos da la telemetría"). The state (ON FOOT, EVA, SEATED)
  stays in the status line.
- **Colours:** OUTSIDE, PRESSURE and GRAVITY never alarm by themselves, for the
  telemetry does not say what the suit bears. BODY is amber under 35.5 or over 38.5 °C
  and red under 34 or over 40. RADIATION is amber over 0. LAW is amber where nobody's
  law applies. HEART keeps its colour.
- **Chips** beside NO AIR, only when they matter: `O2 64` (blood oxygen under 95),
  `INTOXICATED` (level 1 amber, 2 and 3 red). The oxygen gets no cell: it reads 100
  nearly always, and the user has already said that it told them little.
- **BALANCE is the player's own business:** it is never sent to the group, and
  SETTINGS > OVERLAY has a switch for it (`overlay.balance`, on). With it off the cell
  is left out.

Compact: the name, the state in the second line, and the three figures of outside.

![On foot, compact](assets/2026-12-27-maps/foot-compact.webp)

**In a ship too,** the mission line gets the time that the contract has left, when it
has a limit: `42:10`, amber under ten minutes and red under two.

## 2. The atlas: what the game knows of its planets

The player's `Data.p4k` holds everything, none of it encrypted, and it can be read
while the game runs. [tools/atlas/read_game.py](../../../tools/atlas/read_game.py) reads
it, and its first lines say what is where. On LIVE 5.0.205, 2026-12-27:

| What | Result |
| --- | --- |
| A flat map of every planet and moon, from the game's own star map | 31 pictures of 4096 × 2048, ready to use; 29 are of bodies one can go to |
| Places with their names and their exact spot on each body | 1,406 on 28 bodies |
| The radius and the length of the day of each body | all but one day, Fuego's, which reads 0 |
| Time for all of it, without the pictures | 4.8 s in Python, at the lowest priority |

Against the other dashboard's list, name by name and place by place: the 735 of Nyx I,
and 517 of the other 535; the 18 that are missing are in orbit and not on a body.

- **Who makes it:** the app itself, in a process of its own at the lowest priority
  (the exe with `--atlas <install> <file>`, as the updater and the self-test do), so
  its half gigabyte of memory goes away with it. It adds one library, `zstandard`, half
  a megabyte; Windows opens the game's pictures by itself (WIC, 17 ms each).
- **When:** whenever the install in use has no atlas of its own, or its `Data.p4k` is
  another one (size and date). The installs are also learned while the game runs, and
  AUTO changes the one in use: so it is looked at then too, not only at start.
- **What stays on disk:** `atlas/<channel>.json` beside config.json: the bodies and the
  places, a few hundred KB. **The maps are not copied:** the file says where each one is
  inside `Data.p4k`, and the app reads the one it needs, in some 50 ms, whenever it needs
  it. The game being open does not matter. It is turned as it is read, so that its left
  edge is longitude 0: the game's begin at 90, checked against the real relief and climate
  of 26 of the 31.
- **A place** has its name, a kind, the area it is in, its body, its kilometres from the
  body's centre on axes that turn with it, and, when the game has one, its id: the same
  that the telemetry gives with every place, in any language. By id first, then by name.
- **Left out:** the "Unoccupied Territory" of Nyx I, the names that the makers have not
  filled ("<= UNINITIALIZED =>"), and the parts of a site that repeat
  its name within 2 km.
- **A patch that renames something:** a planet that comes out with less than half of its
  places keeps the ones it had, and the map says of which game build they are. When
  nothing can be read the atlas there was serves, without its maps, which are where the
  old file had them. Either is said once in the log. With no atlas at all the overlay is
  today's, and the map says why.
- The names are read in the game's language in use (`g_language`), and in English.

## 3. Where the contract is

The telemetry carries the words of the objective: "Go to Padre's Storage". The atlas
knows that name, and with it the planet and, when it is known where the player is, the
distance:

    ◆ Put a Stop to Tango Oram  >  Go to Padre's Storage          ◎ Nyx I  918 km   0/2

- **The rule:** the longest name of the atlas found as whole words in the current
  objective; if there is none, in the contract's title. Letter case and the two kinds
  of apostrophe do not matter. The names of the bodies count too: "above Euterpe" gives
  the moon, without a spot.
- **A name on several bodies** ("Derelict Outpost") counts only on the one where the
  player is; if it is not there, nothing is shown. A name at several places of one body
  gives the body and no spot. Better no place than a wrong one.
- **It stays while the contract does:** "Neutralize Tango Oram" names no place, and the
  last one named is still where it happens.
- When the objective already says the place, the mark adds the planet; when it does
  not, the mark says both: `◎ Padre's Storage, Nyx I`.
- **Everybody's:** each app works out its own and sends it, so the group's rows show the
  place where the objective was: `Put a Stop to… ◎ Padre's Storage, Nyx I`.

The only contract of these days in 5.0 names its place. One that says "Go to Asteroid
Mining Base" will show none.

## 4. The jump, drawn

Only while the ship is travelling, in the free space of the own block: where from, where
to, and the ship between the two.

![In a jump, with the map open](assets/2026-12-27-maps/map-ship.webp)

- How far along: one minus the distance left over the greatest one seen in this jump.
  The telemetry gives it several times a second.
- From: the last named place before the jump, or nothing. To: the destination, which
  the telemetry gives with its id.
- The disc is the destination's planet (its own, or that of the place): the flat map
  wrapped once on a circle and kept as a picture. For stations and gates, no disc.
- The status line stays as it is. Compact: the line alone, at the right of it.

The overlay's painter has no call for pictures nor for clipping: both are new, and the
map needs them too.

## 5. The map

`Ctrl+Alt+PageDown` opens and closes it (`overlay.map_key`), and so does a MAP button
beside CHAT. The overlay remembers whether it was open.

![The map](assets/2026-12-27-maps/map.webp)

- **It chooses the planet by itself:** the newest meeting's; if there is none, my
  contract's; then the one where I am; then the last jump's destination; then the last
  one shown.
- **It frames itself:** all the marks of that planet with some air around them, up to
  8 times nearer; a mark alone, 3 times. It goes round the back of the map when that is
  shorter.
- **What is on it:** every place of the atlas as a dot; my contract (amber diamond);
  the group's pilots; the meetings (green rings); and me.
- **The list at its right** says what each mark is and how far from me, over the
  surface. Pilots elsewhere are named under it. Compact: the three nearest, under the
  map.

![The map, compact](assets/2026-12-27-maps/map-compact.webp)

**Where it goes:** under the pilots and the orders, and **above** the messages, the line
being written and the event, which come and go: otherwise each message would push it.

**Its size:** a band of 252 px at 1×, or 262 in the compact layout. At a zoom that leaves
no room for it on the screen, the whole overlay is drawn as large as fits while the map is
open, by the rule there is for the zoom, and goes back when it closes. With eight pilots,
it happens above 2.5× on a screen of 1440 lines, and above 1.75× on one of 1080.

**Where I am,** the first of these that is known:

1. what `/showlocation` said last (section 6): the exact spot, with how long ago it was.
   It counts until a jump starts or the telemetry gives another place or planet;
2. the last name of the telemetry's location, when the atlas has it: a station, a landing
   zone. A named place, and not a position;
3. after a jump to a place, "near" it;
4. only the planet: the list says "somewhere on Nyx I" and the map has no mark of me.

On the ground of Nyx I it is nearly always the first or the last: standing on the landing
pad of Nam's Hub, the telemetry said "Nyx I" and nothing more (2026-12-27).

**The group's pilots** are where their own apps say, by the same rule; one who is
somewhere on this planet is in the list with those words, and not under "Not here".

**With Ctrl+Alt held** the map takes the mouse:

![The map, grabbed](assets/2026-12-27-maps/map-grab.webp)

- its own − and +, and the wheel where the game lets it through;
- a drag on the map moves the map; anywhere else, the overlay, as today;
- ‹ and › change the planet, a click on the name goes back to the automatic one;
- a click takes the nearest place, within 12 px: its name, its kind and its distance
  head the list, and `MEET HERE` appears.

Letting go keeps what one has chosen until something new happens: another contract
place, another meeting, or arriving on another planet. **Opened while Ctrl+Alt is held,**
the overlay's corner decides again there and then, as when it is dropped: today a held
overlay keeps its top, and the map would open below the edge of the screen.

## 6. A place to meet

`MEET HERE` tells the group. They see it in the overlay, as they see the chat, and it
stays on their maps:

![A meeting](assets/2026-12-27-maps/meet.webp)

- Anybody in a group can, one each; a new one replaces one's own. Pressing it again on
  the same place takes it away, and so does leaving the group.
- **Not in Everyone,** as with the orders: the button says so.
- It travels inside its author's own state with the time it was set: it goes at once,
  and again with every state after it, at most ten seconds apart. Whoever arrives late
  sees it, the newest is known, and one that comes back is not taken for a new one. The
  server needs nothing new.
- **It lasts as long as its author's row:** two minutes after their game closes it goes
  with it, and after twelve hours in any case.
- **Whoever hears one is on guard** (added after its review, 2026-12-27): one that comes in
  Everyone is dropped, and another one of the same pilot counts ten seconds after the last.

### Exactly where I am: `/showlocation`

The user asked for it: typing `/showlocation` in the game's chat puts them on the map to
the metre. The app notices by itself, my mark goes to that spot with the time beside it,
and `MEET HERE` on my own mark sends it. The group gets it only by that press.

- **What the game does,** tried with the user on 2026-12-27: it leaves
  `Coordinates: x:6448258183.142506 y:-3813503950.390166 z:5890.061702` on the clipboard,
  in metres from the system's star. Inside a station, that reading was 2 m from where the
  game's files put one of its people.
- **The clipboard is the player's own.** The app looks at it only when it changes, takes
  only a text that begins with `Coordinates:`, and neither keeps nor logs any other.
- **On a planet the turn has to come off.** The ground of Nyx I goes at 700 m a second at
  its equator, so what counts is the moment at which the reading reached the clipboard,
  looked at every 10 ms and taken from this PC's clock. Two readings made without moving,
  55 seconds and 22 km of turn apart, fell on the same spot, to less than a metre. The
  clock that the telemetry gives was 0.4 s off, which is 170 m: it is not used.
- **The day comes from the game's files; the angle at one known instant does not,** and has
  to be measured once for each planet. Nyx I's is: 122.7073 degrees at unix time
  1798385313.959, from a ship on a landing pad, so within 50 m. The one the other dashboard
  has was a kilometre off.
- **Tried blind:** the user flew 154 km to another site without saying which, and with
  that angle the reading fell 29 m from the centre of the landing pad of Martucci's Main
  Site. It was there.
- **The app ships with the angles that have been measured and learns the rest:** a reading
  at a place that the telemetry names, or that the player picks on the map with
  `I AM HERE`, gives it for that planet, for good. Until then the map says it, and a
  reading there gives the height and the latitude, which do not depend on the turn.
- **As good as the place is small** (added after its review, 2026-12-27): a reading made 5 km
  from the middle of a landing zone puts the later ones up to 8 km off. What was learnt from
  a name of the telemetry, or at a landing zone, counts as rough: the map says "near" and
  "about" until the player presses `I AM HERE` at a small place, and the button stays for what
  was learnt on that PC. A place whose latitude is not the reading's is refused.
- **Only what is copied in the game** (the same day): with another program in front the
  clipboard is not opened, and the same figures again are an old reading.

The readings, for the tests; the centre of Nyx I is at (6469339219.763, -3794425469.167, 0)
metres, and its day is 2.48 hours:

| unix time | x | y | z | where |
| --- | --- | --- | --- | --- |
| 1798385313.959 | 6469915591.204 | -3794306578.906 | 808551.425 | the pad of Nam's Hub |
| 1798385368.786 | 6469910576.000 | -3794284433.775 | 808551.425 | the same, without moving |
| 1798385897.585 | 6469820168.500 | -3793949821.840 | 736529.665 | the pad of Martucci's Main Site |

## 7. What travels to the group

Three more keys in the state that each app already sends: `spot` (where I am), `goal` (my
contract's place) and `meet`, each `{"body", "name", "km": [x, y, z]}` or absent, and
`meet` with its time, `at`. `km` may be missing: somewhere on that body. Some 200 bytes.

- Coordinates and not only names, for each player has the game in their own language.
- What others send is checked: a body of the atlas, three finite numbers within twice
  its radius, a name of one bounded line, a time that is not in the future. Anything else
  is as if it were not there.
- They count as news for the pace of the states, as the location does today.
- An older version ignores them; a pilot with one has no mark.
- The two texts of SETTINGS that tell the player what is sent say it: the one of "Share
  with the group" and the one at the foot (`SENDS`).

## Approaches considered

- **Where the maps come from:** the other dashboard's files, whose licence forbids
  sharing them; or the game's own (chosen by the user). The second is also better: six
  of the other's maps are older than the terrain they show.
- **Who reads them:** each app from its own game (chosen by the user), or once on this PC
  and then our server, which would mean doing it again at each patch and 25 MB for each
  player. The price is that a change of format in a patch reaches every app at once,
  hence keeping the last atlas that worked.
- **Where the contract is:** from the objective markers of the Game.log, which give the
  exact spot for more contracts; or from the words in the telemetry (the user: not the
  log). The log's stay as an idea for later, and so do the weapons, magazines and armour
  that it also tells.
- **Where the map goes:** a tab of the window, drawn first and rejected by the user; a
  small map always there, without names; or a band that opens with a key (chosen).

## Calls I made

- The key, the priorities of the automatic planet, the framing, one meeting each, no
  meetings in Everyone, and that a meeting goes with its author.
- The thresholds of BODY: they are the human ones, and may move once a recording shows
  the figure changing. In the two there are it is always 36.5.
- In PVP the map leaves the contracts out, as the rest of the overlay does.
- BALANCE is on by default and has a switch.
- Distances are over the surface, between two places of the same body only.
- The planet in these pictures is invented, for the repository is public.

## Not in this change

The map of a whole star system, the time that a jump will take, meetings with an hour,
anything of 3D, and the equipment that the pilot wears.

## Order, each piece merged by itself

1. The pilot on foot, and the contract's time left. It needs nothing else.
2. The atlas: the reader of `tools/atlas` becomes the app's, with its tests, its process
   and its files. Nothing shows yet.
3. Where the contract is, and the jump.
4. The map, with `/showlocation`: without it there is seldom a mark of oneself.
5. The meeting.

## To look at with the game open

- What the telemetry calls an outpost of Stanton when one is standing in it.
- The angle of the other planets, one reading in each.
- An injury: what the maximum health does. Radiation and a real cold: the figures.

## Done when

- Tests cover the readers on small files made by the tests themselves, never the
  player's game; the rule of the names; the framing, over the back of the map too; what
  is sent and what is taken from others; and the drawing of each picture above.
- The atlas made from the real game gives the figures of the table in section 2, and
  Padre's Storage at (-559.61, -829.85, -33.59) km of Nyx I's centre.
- With the user: a contract shows its planet, a jump is drawn, the map opens with its
  key in the game without taking the mouse, and a meeting set by an invented pilot
  shows on it.
- Closed, the map costs nothing; open and still, nothing is drawn again.
