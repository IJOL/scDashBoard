# scDashBoard guide

Everything in detail: what each part shows and why, running from source,
developing without the game, the group's server, releases and the
project's rules. The [README](../README.md) is the short tour.

Stack decision (2026-11-24, measured): Python + wxPython. The overlay is a
native Win32 layered window (per-pixel alpha, click-through, no focus
stealing) driven by the wx main loop, drawing with GDI+ called directly —
the cheapest of ten combinations measured in the November spike (3.1 % of
one core in combat, 0 % own GPU).

## Status

Built (December 2026): telemetry client, message bus, configuration, the
main window and the overlay, plus the record and replay tools below for
development without the game. The main window is drawn with wxhud, the
project's own toolkit on wxPython (`packages/wxhud`), in the overlay's look:
see "The main window" below.

The realtime layer is built (December 2026), ported from
SCLogAnalyzer's bridge design in this project's style: one channel with
broadcast + presence, own player state broadcast when it changes, once a second at
most (handle, shard, ship
class, shield faces, hull, health, status, current mission and its place, location, CrimeStat,
armistice, game mode and what the PVP mode shows, see "PVE and PVP" below),
heartbeat and peer-silence reconnect, all network work on its own thread so the
message bus is never stalled. The shard rides on GameDebugInfo, so it only
arrives with the game's "Game Telemetry Debug Info" option on. Participant rows
in the panel come from it. Nothing another client sends is trusted: texts become
one line of at most 120 characters (200 in the chat) with two accents at most on
a letter, numbers are clamped to the range their bar draws, and a malformed
broadcast or presence message is dropped (and logged at most once a minute)
instead of stopping reception. It is off by default and needs the address of the
group's server and its key; channel, event and rates come from the settings that
server shares (see "The group's server"), with `scdashboard` /
`scdashboard-event` as defaults.

The Game.log analyzer is built (December 2026), reduced by user decision
to what the telemetry API does not cover: vehicle kills (victim class and
killer), own ship destroyed (class and killer), hangar queue and hangar
request completed, and mission objective markers (contract and position,
attributed to the local player). Every pattern was verified against 5.0
PTU logs (builds 13359551 and 13371922/13381898); payments do not appear
in any 5.0 log available on this machine, so no pattern was written for
them. Per user decision (2026-12-18) those logs are not to be used as a
basis for decisions: the final patch's log will differ, so re-verify every
pattern — and re-check the absence of payments — against it before relying
on the analyzer; the kill path has never been seen on a real log.

Mission notifications (contract accepted, new objective, objective
complete) are parsed with dedup against the game's re-notification dumps;
the STATUS tab's mission shows the log objective list — every real
text with its done mark — when present, falling back to the telemetry
contract, and mission end is detected by telemetry (the contract
disappearing), since no verifiable mission-end line exists in the
available 5.0 logs. Events reach the panel's event line over the bus; marker events are
published for future UI. On by default (`gamelog.enabled`,
`gamelog.poll_interval_s`); the file is the `Game.log` of the install in
use (see "Game installs" below).

The in-game overlay is built (December 2026): one compact panel, no 3D, in
a native Win32 layered window (per-pixel alpha, click-through, never takes
focus), drawn with GDI+ called directly inside the wx main loop, with the
coalescing required by revision.md (fixed-rate redraw, only when the drawn
values change). Top to bottom:

- the own block: shield compass, hull, mode, speed, bars, alarms and one
  status line, where `LOCKED` blinks red while a missile is locking on you, and
  `MISSILE` once it is on its way (only pilot down and ship disabled rank above it). In the tunnel of a
  jump gate it says `JUMP TUNNEL`, and neither the speed nor the G show: the game
  reads 0 m/s there and up to 200 G. It does not name the tunnel either; the app
  knows it by the quantum fuel, which goes down with the drive idle. Sitting
  without a ship of your own (in somebody else's, or while you take the seat) it
  says `SEATED`. In a quantum jump the free half shows the way, see "Where a contract
  is, and the jump" below. Out of your ship it is another block, see "On foot";
- a location line: the player's position as its two innermost levels
  (`Nyx › People's Service Station Alpha`), an `ARMISTICE` tag in green,
  a `CS n` CrimeStat tag (amber for 1-2, red for 3 or more), and the shard
  on the right, shortened from `pub_euw1b_13459838_230` to `euw1b-230`;
- the player's tracked mission, with the time it has left when it has a limit:
  `42:10`, amber under ten minutes and red under two. It is counted with this PC's
  clock, so there is none while a capture plays. Before it, after an amber ring, where
  it takes place;
- one line per participant: handle, ship, shield and hull bars, status
  (`MISSILE` blinks like `UNDER FIRE`; `TUNNEL` is a jump gate's; `MENU` or
  `LOADING` in grey, without bars, for one at the main menu or loading), mission, with
  the place where it is instead of the objective when the app knows it,
  location, `ARM` and `CS n` tags, and shard, in amber when it differs from the
  player's own (compared only in game);
- in a group made for orders, one line about them: whose you follow and which
  number you have, the one that is coming, and the keys that stop them (see
  "Orders" below);
- the group's last three messages, each for 15 s: who, in cyan, or in amber for
  yours, and the words, cut at the end of the line (see "Chat" below);
- the latest Game.log event.

At the main menu and on the loading screen the game sends no player (only
a few frames at the transitions still carry one), which is not a death: the
game state says where it is. The own block is left out (the panel starts at
the location line) and, where the shard goes, `LIVE · MENU` or
`LIVE · LOADING` shows in cyan (the install in use, as in the window's
subtitle). The shard id the game reports there, `local_shard`, is nobody's
shard: it is never shown, kept or sent to the group, and dropped when an
older version still sends it. Nothing turns red or blinks there;
`PILOT DOWN` and the red edge are for a death in game.

At 1×, with Windows at 100 %, the panel is 840 px wide and up to 307 px tall
(eight participants, the first ones of a larger group, and an event line), up to
61 px more while messages show, 30 more while you write and 21 in a group made
for orders. Own data comes from telemetry,
participants from the realtime layer, events from the Game.log analyzer. The
overlay ran against the live game on 2026-12-19; the location, shard and combat
tags are checked against the PTU capture so far.

Without live data (before the first frame, or 4 s after the last one) the
overlay shows the telemetry status instead, never the last frame as if it
were live: `CONNECTING TO 127.0.0.1:2942`, or the last error in red with
the client's hint, e.g. `GAME NOT REACHABLE (UNAVAILABLE)` or
`WRONG OR MISSING PASSPHRASE (UNAUTHENTICATED)`. A retry keeps the error on
screen; the first frame brings the live panel back.

### On foot

Out of your ship the own block is about you, and all of it comes from the
telemetry:

- your health in the ring, with your name beside it, and the bars of health, food
  and drink. When the game lowers the most that your health can reach, the part out
  of reach is red in the ring and in the bar, and the status line says so:
  `ON FOOT - MAX HEALTH 88`;
- chips: `NO AIR` where the air cannot be breathed, and the helmet, read from
  `Game.log`: `HELMET ON`, `HELMET OFF`, or `NO HELMET` in red where there is no air. It is
  not shown until the log has told it, nor in a replay. Only while they matter, `O2 64`
  when the oxygen in your blood is under 95, and `INTOXICATED`, in red from the second
  level;
- eight figures: the temperature outside your suit, the pressure, the gravity, the
  radiation (amber over 0), the temperature of your body (amber under 35.5 or over
  38.5 °C, red under 34 or over 40), your pulse, whose law applies where you are
  (amber where nobody's does) and your money. `--` is what the game did not send.

SETTINGS › OVERLAY › Show my balance (`overlay.balance`) leaves your money out. It is
never sent to the group, whatever that switch says. The compact layout keeps the
health, the name, the chips, the pulse and the three figures of outside.

### Where a contract is, and the jump

The telemetry says where a contract takes place only in the words of its objective, "Go
to Padre's Storage". The app knows the places of the game's own files (see "The game's
planets and places" below) and looks for them there:

- your line says what the objective does not: the planet, or the place and the planet,
  and how far it is over the ground when the game says where you are. It stays while the
  contract does, for "Neutralize Tango Oram" names nothing and is in the same place;
- a pilot's row says the place where the objective was. Each app works out its own and
  sends it to the group, with the position, for each player has the game in a language;
- better none than a wrong one: a name that is also a word, or a company's, counts only
  after "to", "at", "near"…, and one that the game has in many places ("Derelict Outpost")
  counts for nothing. A contract that says "Go to the marked location" has no mark.

While the ship travels, the own block shows the way: the place where the jump began, when it
had a name, how far along the ship is, and the destination with its planet, if it has one, from the game's own
map. How far along is what is left against the most that there has been in this jump. The
compact layout shows the way alone, after the words of the status line, when they leave
room for it.

Hold Alt+Shift with the cursor over the overlay to grab it: it takes the mouse
(it still never takes focus from the game), shows a bright edge and its buttons
at the top right, and lets clicks through again when you let go. While it is grabbed the overlay reads the mouse button and the cursor
itself every 15 ms, so neither a drag nor a click on a button depends on the
window receiving the mouse messages (the game in front may keep them).

- **Drag it** to move it.
- **`−` and `+`**, with the zoom between them, make it smaller or larger.
- **`PVP`** or **`PVE`** changes the mode, see below.
- **`CHAT`** opens a line to write to your group, see "Chat" below.
- **`MAP`** opens the map of the planet, and closes it, see "The map" below.
- **`COMPACT`** or **`FULL`** switches between the full panel and a compact one,
  half as wide with the same font sizes (`overlay.compact`): the own line and
  status, location, mission, one short line per participant (handle, status,
  location, tags, shard) and the event line.

While you hold it the overlay does not move by itself, though pilots come and
go, and the button you click stays under the mouse whatever size the overlay
takes, so it can be clicked again without aiming. Only opening the map moves it:
it goes at once where all of it fits. Let go, and the overlay goes to its place. SETTINGS › OVERLAY has the zoom, the mode and the layout too, and
follows the buttons while it is on the screen. None of them restarts the
overlay: the mission, the pilots and the events stay.

### The map

Alt+Shift+Page Down, or `MAP` on the overlay held with Alt+Shift, opens a map of the planet
under the pilots, and closes it; the next time that the app starts it is as you left it.
SETTINGS › OVERLAY › Map key (`overlay.map_key`) has another key, or none. With the map
open, a zoom that no longer fits the screen is drawn as large as it does, until it closes.

- **Which planet:** the one of the newest meeting; else your contract's; else the one where
  you are; else where your last jump went; else the last one it showed, or, in another system,
  the first of the one where you are.
- **What is on it:** a dot for every place that the game has there, your contract (an amber
  diamond), your group's pilots, the meetings (green rings) and you. It is seen from as near
  as shows them all, up to eight times.
- **The list** beside it says what each one is and how far from you over the ground. Who is
  on another planet, or in space, is at its foot. The compact layout has the three nearest
  under the map.

While you hold the overlay with Alt+Shift the map takes the mouse: drag it to move it, `−` and
`+` (or the wheel, when the game lets it through) go farther and nearer, up to 32 times, and
`‹` and `›` go to the next planet or moon; a click on the planet's name goes back to the one it
chooses by itself. A click takes your contract, a meeting or yourself, or the nearest place,
within 12 pixels: it gets a ring and heads the list. What you chose stays when you let go,
until your contract goes elsewhere, somebody calls a meeting or you arrive on another planet.

**Where you are** is what the telemetry says. On the ground of a planet that is often only its
name, and then the list says "somewhere on Nyx I"; after a jump to a place, "near" it. To say
exactly where, press Alt+Shift+Home (*Locate me*, in SETTINGS › KEYS), or `LOCATE` among the overlay's
buttons and let go of Alt+Shift, or *Locate me* on the web panel of a monitor; or type `/showlocation` in the game's chat: the game leaves your spot on the
clipboard, the app hears it, and your mark goes there, with how long ago that was. It holds
until you jump, or the game names another place. SETTINGS › OVERLAY › Find me with
/showlocation (`overlay.point`) turns it off.

- **The clipboard is yours.** The app looks at it only while the game's telemetry comes, only
  when it has changed, and only if the game is the window in front: what you copy in another
  program is not opened. Then it reads its first letters, and the rest only when they are
  those of a `/showlocation`. Nothing of it is logged or sent, and it is kept only in a capture, if
  you are recording one: the group sees that spot only if you make it a meeting.
- **A planet turns**, and `/showlocation` does not turn with it, so it has to be known how far each one
  has turned. It is learnt by whoever gets there first: **what one player measures, all know**, half an hour later at
  most. Wala, Nyx I, Pyro IV, Terminus and Fuego are measured already. The app brings none of its own: it takes them from the
  group's server the first time that it connects, and keeps them. With no connection ever, each planet has to be measured on your PC.
- **By itself:** a *Locate me* at a place that the telemetry names teaches how that planet turns, more or
  less, for you may be at one side of the place. The map says so, and until then it says "near Lorville" or
  "about 40 km from". Once somebody does it at another place of that planet, and both agree, it is
  exact. A city is kilometres wide and does not count for that: outposts do.
- **By hand, at once:** hold Alt+Shift, click the place where you are, best a small one, and press
  `I AM HERE`. A place too far north or south of where you typed it is refused, and the map says so.
- **When it does not fit:** "How Daymar turns does not fit any more" means that the game puts you
  somewhere and what was known puts you elsewhere, as after a patch. Make another *Locate me* at an outpost, best
  two, and it is right again for all. A mistake of somebody's harms nobody, for the measurements that agree are the
  ones that count. "The map of the Stanton system does not fit the game's" is another matter: tell who makes the app.
- **What is shared** of it is the planet, the place, the angle, the time and the version of the game, and
  nothing of who measured it. It is kept in `atlas\calibration.json`.

**A spot to go back to.** On the ground of a planet or a moon, or over it, Alt+Shift+End, or `SAVE`
among the overlay's buttons, saves where you are: the app writes `/showlocation` in the game's chat, once, and keeps the answer. If
the chat does not take it, type it yourself within half a minute and it is saved all the same.
Let go of the keys at once, for with Alt or Shift down it writes nothing.

- **Going back:** the spot that you save is the one to go back to, and the overlay has a line for it:
  an arrow with how many degrees to turn, green when you are pointing at it, and how far it is,
  which goes down as you fly. Under 300 m there is no arrow, and under 100 m it says `HERE`. For another
  spot, pick it on the map and press `GO BACK`, or click it in STATUS; `STOP` takes the line away.
- **`~` is an estimate:** the game says where you are only when it is asked, and between two times the
  app goes on with the heading and the speed of your ship. It was tried over Fuego, which does not turn,
  and over Pyro IV, which does. It is some 100 m off after 4 km in a
  straight line, and more if you fly sideways. Alt+Shift+Home puts it right, and after 30 km the
  line asks for it. After a jump, or a minute out of your ship, you have to press it. On foot there is no arrow: the line has the
  heading, for the compass, and how old the last reading is.
- **On a planet whose turn is not known** the spot is called "Spot 1", it has no place on the
  map, and the line says how far it is and no heading, until you press `I AM HERE` once.
- **They are yours:** in `atlas\spots.json`, and nobody else sees them until you share them. STATUS
  lists them all, to name them and to forget them; so does `FORGET` on the map.
- **Sharing one:** `SHARE`, on the map with the spot picked, or its icon in STATUS. In a group only that
  group sees it, and it goes a minute after the last of you leaves; in Everyone, everybody does.
  `UNSHARE` takes it back, a new name is new for all, and `FORGET` deletes it for all.
- **Those of others** are on your maps and in STATUS, two minutes after they are shared at most, with
  who shared them. `GO BACK` takes you there as to your own. `HIDE` and you see that one no more. If it is
  taken away while you are on your way, your line stays until `STOP`.
- **What the others get** of a spot is its name, its planet, the point and yours in the game. One that was
  saved with no telemetry has not the game's time, and cannot be shared: save it again.
- SETTINGS › KEYS changes the two keys.

**The map of the system.** In space the map is the system's, seen from above: the star, the planets
with their orbits, the jump points and the stations, and as you go nearer the moons, the Lagrange points,
the asteroid bases and the clusters, all from the game's own files. `PLANET` and `SYSTEM`, with Alt+Shift
held, go from one map to the other, and `PLANET` opens the one that you have clicked.

- **You** are where the last *Locate me* says; on a planet or at a station, there; and in a jump, along
  its line. The list has how far everything is from you, in a straight line.
- **Your group's pilots** are at their planet or station. In the middle of space their app does not know
  where they are: they are under "Not here".
- **Spots are saved in space too.** The line says how far the spot was at the last reading, and there is no
  arrow: in space the telemetry does not say where the ship points.

**A place to meet.** With a place picked, `MEET HERE` tells your group: it is a line under
their pilots for fifteen seconds and a green ring on their maps, with the planet and how far
from each one. One each: a new one takes the place of yours, and `CANCEL MEET` on it takes it
away, as leaving the group does; and it goes with your row when your game closes, or after
twelve hours. The others see a new one of the same pilot ten seconds after the last, at the
soonest. It needs a group: Everyone has no meetings.

### Size and place

The zoom (`overlay.zoom`) goes by steps: 1×, 1.25×, 1.5×, 1.75×, 2×, 2.5×, 3×
and 4×, over the scale that Windows has for the primary display: at 150 %, 1× is
1260 px wide. Everything grows together and is drawn again at each size, so the
letters stay sharp. It changes at once, in both layouts. A zoom that does not
fit the screen where the overlay is shows as the largest one that does, and
comes back on a larger screen: at Windows' 100 %, a 2560 × 1440 screen takes the
full layout up to 3× and the compact one up to 4×; a 1920 × 1080 one, up to 2×
and 3×. It costs more as it grows: redrawing ten times a second, the most it
does on its own, the full layout took about 2 % of one core at 1×, 4 to 5 % at 2× and 7 to
9 % at 3× on the PC where it was measured, and the compact one about half.

The overlay is held by one of its corners, the one nearest to a corner of the
screen, and grows away from it: at the bottom it grows upwards as pilots join,
at the right it grows to the left. The same corner holds it when the zoom or the
layout change, so going to 3× and back leaves it where it was. An event does not
move it: the line it shows in is always counted. Nor do the group's messages:
they show under what the corner holds, and only when they do not fit on the
screen does the overlay go up, until they are gone. `overlay.position` says which
corner and where it is, in screen pixels (`2536,1368,br`: `tl`, `tr`, `bl` or
`br`), or `auto`, the bottom right of the primary display. A place saved as
`x,y` by an older version is its top left corner at 1×, and stays so until you
drag it, zoom or change the layout. When its screen is unplugged the overlay
shows on the nearest one, and goes back to its place when the screen does.

### PVE and PVP

The overlay has two modes (`overlay.mode`). PVE, the one described above, shows
everybody's missions. PVP takes them out, yours and their events included, and
says how the group's ships and people are holding up instead: still one line
for each pilot, under a line with the names of the columns.

- **In a ship**: the four sides of the shield around a small compass, front up
  (one ring for a ship with a single shield, a dim one for a ship with none),
  red on the side that is being hit, and red and in pieces, as on your own
  compass, on a side that is gone while they are under fire; the hull; the
  status; `SCM`, `NAV` in amber, for its shields are down, or `QT`; the speed
  (`--` in quantum travel and in the tunnel of a jump gate, where the game reads
  0 and the mode here is `QT`); the boost, amber under
  35 %; decoys and noises, amber at 8 decoys or fewer; and up to two of the
  ship's warning lights, the red ones first (`PWR`, `WPN`, `THR`, `SHLD`,
  `COOL`, `QDRV`). `RADR` and `PROX` are left out of the alarms: `PROX` lights
  up on ships nobody has hit, and `RADR` is not a damage light — it goes red
  when somebody has the ship targeted, and stays red for the whole fight. It
  travels on its own instead, as `lock`, and the row says it below.
  On your own block, in both modes, that light is written `TGT` in both halves
  of its flash; the other lights keep their names.
- **Targeted**: a pilot whose ship is targeted (`lock`) has its row say `TGT`
  in red where the status goes — the same size, weight and place — while the
  status is one that says nothing worse, `FLYING`, `LANDED` or `QUANTUM`. Any
  other status says more than that and stays (`UNDER FIRE`, `MISSILE`,
  `DISABLED`, `DOWN`, ...). Nothing else of the row changes: neither its dot
  nor its background.
- **On foot or in somebody else's ship**: the health, `NO AIR` where the air
  cannot be breathed, `EVA`, and what they do in the seat they have taken
  (`Gunner`, `Crew` or `Pilot`), with the status `SEATED`.
- **With an app older than this mode**: shields, hull and status, which every
  version sends.

The compact layout has no room for the ship, the speed, the boost nor where
they are. Change the mode with the overlay's button or in SETTINGS › OVERLAY ›
Mode; nothing restarts.

Each app sends this in the `combat` part of its `player_state`, whichever mode
its own overlay is in: `mode`, `speed`, `boost`, `cm`, `alarms`, `hit` and
`lock` in a ship; `eva`, `air`, `crew`, `oxygen` (of the blood) and `ceiling`
(the most health they can have, when it is less than 100) without one; nothing at the main
menu, while loading or when down. What arrives is checked like the rest: only
those six lights, four at most, every number in the range its column draws,
and `lock` true only when the sender says so — an older version, which sends
none of it, has nobody targeting them.

### The main window

One dark window in the overlay's look (cut corners, cyan accents), drawn
with wxhud, with five tabs:

- **STATUS** — POWER: one switch per part (telemetry, group, Game.log,
  overlay) with its live state, e.g. `Connected to 127.0.0.1:2942 · 19 fps`,
  or the error code and its hint (a retry keeps the error on screen);
  MISSION + EVENTS: the tracked mission with its objectives and the latest
  events. Your own ship, hull, location and tags are on the overlay,
  not repeated here; the window's subtitle ends with where you are (`PU`,
  `AC`, `MENU`, from the API's `game.game_mode`).
- **GROUPS** — the group you are in and its pilots, every other group and a
  new one; see "Groups" below.
- **ACTIONS** — the actions the game itself offers, one deliberate press
  each; see "Actions" below.
- **SETTINGS** — every setting of the template, generated: switches,
  choices, install folders, the server's key (masked) and numbers, the rare
  ones under ADVANCED, the group's shared values shown locked. A change is
  saved at once and applied live, and a value that cannot be used is refused
  with the reason: config.json is never edited by hand. When the version
  changes, the app renews config.json at the start: the keys the template no
  longer has are dropped — each logged by name, never with its value — and
  every other one is kept.
- **CAPTURES** — record, the captures folder (play, rename, delete) and the
  player bar; see "Recording and playing in the app".

The window starts hidden in the tray at every start: only the overlay shows
until the tray icon opens the window. ✕ hides the window to the tray again,
and the first time a balloon says scDashBoard is still running. The tray
icon's menu shows the window, switches the overlay, records and quits; a
click on the icon shows the window. Minimize works as usual, and the window
remembers where it was. The SETTINGS › APPLICATION switch *Start with
Windows* makes scDashBoard start with your Windows session and sit in the
tray next to the clock; only the packaged exe can do this, and switching it
off in Windows' own Startup page counts here too.

**None of the app's keys has Ctrl:** in the game it takes the ship down, and a person on foot to the
ground. They go with the left Alt and Shift; the right one, AltGr, is another key, free for your own. If
you had chosen others for the windows, they stay; the chat's, the orders' and the map's begin anew, unless they were
off. With several languages in Windows, Alt+Shift alone goes from one to the next: if holding the overlay changes
yours, take that shortcut away in Windows (Settings › Time & language › Typing › Advanced keyboard settings).

**From the game**, two keys save a spot and find the way back to it (see the map, above), and three open the three windows, and put them away: Alt+Shift+Page Up
this one, over the game and with the keyboard, which goes back to the game when it closes;
Alt+Shift+Up the overlay; and Alt+Shift+Down the web panel, on the screen that you
chose for it, or else in your browser. SETTINGS › KEYS changes them: click one and press the
combination that you want, with Alt, AltGr, Shift or Ctrl, or a function key alone; NONE takes it away.
Two things of the app cannot have the same one. The game hears those keys too: choose some
that do nothing in it.

### Groups

Anyone with the project's key creates groups at will, public or private
with a password, and everyone sees every group. The GROUPS tab shows:

- **YOUR GROUP** — its name, `DEFAULT`, `PUBLIC` or `PRIVATE`, how many
  pilots are in it, LEAVE (back to Everyone) and, for a group you created,
  DELETE;
- **PILOTS** — who is in it, in a table, each one under their squad: the ship,
  what they are doing, the hull, the mission, the place, the shard, in amber when it
  is not yours, and an `AC` tag when they are in Arena Commander (also on their
  overlay line). In a group that you created you move them: click one or more, or a
  squad's title for all of it, and then the squad; YOU is for yourself, and NO SQUAD
  takes them out. A squad with nobody clicked asks for its name. Everybody sees it
  there and on the web panel. In a group of somebody else there is the list alone;
- **ALL GROUPS** — every other group with JOIN, and a password field beside
  a private one;
- **NEW GROUP** — a name (1 to 32 characters, unique whatever the case),
  PUBLIC or PRIVATE, a password for a private one (at least 6 characters), a
  switch that makes it a group for orders (see "Orders" below), CREATE.

You are in one group at a time and switch freely: JOIN and CREATE switch the
group on (a running group restarts once, into the new channel). The overlay and
GROUPS › PILOTS show the pilots of your group. On the overlay, a place that does
not fit its column shows its last name alone: *Port Tressler*, for *Stanton ›
Port Tressler*. **Everyone** is the default group, the shared `realtime.channel`,
and never goes away; apps older than groups keep meeting everyone who stays
there. The app joins with the game closed too, under the *Name in the group* of
SETTINGS, or as `Unknown` without one; when the game says your name, it joins
again with it.

What your app sends of you is your own state: handle, shard, ship, shield faces,
hull, health, status, mission and the place where it is, location, CrimeStat,
armistice, game mode, what the PVP mode shows and the place where you call to meet. It goes out when others would see
something new in it, once a second at most (*Broadcast interval (s)* in SETTINGS).
What cannot wait goes at
once: being under fire, a missile, disabled or down, and `TGT`; that it is over
waits for its turn, for in a fight it comes and goes all the time. With nothing new it
still goes every ten seconds, and with the game closed it does not go at all. Who
joins sees everybody within three seconds.

A group lives while somebody is in it: the last one out deletes it at once.
Quitting the app leaves your group, so the last one to quit deletes it.
Switching the group off only stops the 20 s heartbeat: after about 60 s you
count as out, and a quick off and on keeps you in. An app that crashed or
lost the network also counts as out after about 60 s, and coming back later
cannot revive a group that died meanwhile. Its creator can delete it with people in it, and they go back to
Everyone at their next heartbeat. At start the app re-enters its last group
when it still exists (it keeps a private group's password locally), else
Everyone. The heartbeat runs on its own thread, so a dropped realtime
connection does not take you out of your group. The list is read when the
tab is shown, after what you do there, and every 30 s while it stays on screen
(not while the window waits in the tray or is minimised); every server call runs
off the window's thread. DELETE stays on a group you created even after you switch away from
it, and a private group's channel is masked as `grp-<private>` in the log.

The groups live in the group's server, out of the clients' reach: the app only calls
eight functions (`groups_list`, `groups_create`, `groups_join`,
`groups_heartbeat`, `groups_leave`, `groups_delete` and, for the orders,
`groups_orders_key` and `groups_clock`) with the group's key. A private group's
password is kept only as a salted hash, and its realtime channel is a digest of the
group's id and of that hash, whose salt never leaves the server: nobody can work it
out from a guess, and it is handed out only after the right password. After ten wrong
ones in a minute the server makes that address wait a minute.

### Chat

**From the game**, Alt+Shift+Insert opens a line on the overlay, under the
messages; so does `CHAT` among the buttons of the overlay held with Alt+Shift.
It says for whom it is (`Write to Everyone`) until you write something.
**While it is open the game does not get your keys**: your ship goes on as it
was. Enter sends it and gives the keyboard back to the game, Esc forgets it and
does the same; the game gets it when you let that key go. If something else takes the keyboard (Alt+Tab, a click on the
game) the line closes, and keeps what you wrote for the next time in the same
group. When the group does not take it, the line stays and says why. SETTINGS ›
OVERLAY › Chat key (`overlay.chat_key`) has HOME, END, INSERT, DELETE, PAGEUP,
PAGEDOWN and OFF, all with Alt+Shift. It works where
the overlay does, with the game in borderless or windowed mode, and opens only
while the game's telemetry comes in. If that stops while you write, the line
stays: closed there, the rest of the sentence would go to the game.

Whoever is in a group can write to it, in Everyone too. GROUPS › CHAT has the
conversation since the app started, up to the last 200 messages, each with its
hour and whole, on as many lines as it needs, and a field to answer: Enter or
SEND. A line with a group's name marks where you changed to it. On the overlay
only the last three show, for 15 s each.

A message is one line of 200 characters at most. It goes on the group's realtime
channel, as another kind of event beside the pilots' states
(`{"type": "chat", "id": …, "text": …}`), and is stored nowhere, neither on the
server nor on disk nor in the log: who joins later does not see what was said
before. An app older than the chat ignores it.

Yours shows at once, and they leave one a second; when you quit the app, up to
three that were waiting go first. The library does not tell when one is lost,
but the server returns each app its own ones: one that has not come back in six
seconds shows again in red, as `not sent`, and once more as said if it does come
back later, when the network had only stopped for a while. One whose group was
deleted before it left shows in red too: it never goes to another group.

What you are writing is for the group that the field names (`Write to
Everyone`). When you go to another one, or the app does because yours is gone,
it shows as `not sent` as well and the field is left empty. With the group
switched off, or not connected, the field keeps what you wrote and says why.

What others write is cleaned like the rest of what they send: one line, no
control characters nor any that turn the text around. No more than one message a
second from the same pilot is listened to, with three at once let through, and no
more than five a second from everybody together.

Roadmap: the rest of SCLogAnalyzer's functionality will be imported into
the new UI later.

### Actions

The ACTIONS tab shows the actions the game itself offers. The app keeps no
list of its own: it asks the game (`ListTriggerableActions`) when telemetry
connects and on REFRESH. The actions show as words
(`v_toggle_landing_system` → `Toggle landing system`, `v_ifcs_toggle_esp` →
`IFCS toggle ESP`) in the game's categories, which open and close. The
search finds the game's own name too, and the star of an action pins it on
top, in FAVOURITES.

**PRESS** sends the action once. **HOLD**, on the actions the game says can
be held, holds it for the length chosen beside it (0.5, 1, 2, 5 or 10 s;
1 s to begin with, remembered for each action). The game's answer shows
beside the action for a few seconds, and the last three stay in LAST SENT:
sent, blocked by the game, too soon, not available now, not allowed, cannot
be held or failed. When actions cannot work the tab says what is missing:
telemetry is not connected, a capture is playing, the game's actions are off
(the app switches them on in `USER.cfg`, and they work from the next game
start), or the game gave none (it may still be loading: REFRESH).

Self destruct, eject, emergency exit and jettisoning the volatile cargo have a
red button and ask first ("Send it to the game? It cannot be undone."). The game does not say which
actions have no way back: the app knows them by name (`NO_WAY_BACK` in
`src/helpers/core/actions.py`).

An action goes out for a click on PRESS or HOLD, once for each click, or for an
order of whoever directs your group while you follow them (see "Orders" below),
and for nothing else: telemetry, a refresh and the app's timers never send one,
and a call that fails is not sent again. A
double click counts as one, and a button that the list brings under a resting
pointer, because a group was closed for example, takes no click until the
pointer moves. Those two buttons answer to the mouse only: a held Enter
repeats itself, and on a focused button it would send the action again and
again.

### The web panel

A panel for a phone, a tablet or a touch screen of your home network, by gutiforall. It is
off until you switch it on: tray icon menu › Web panel, or SETTINGS › WEB PANEL.

1. Switch it on. The first time, Windows asks whether to let it through its firewall: allow
   it on **private networks**.
2. Scan the QR code in SETTINGS with the phone and the panel opens. Or type the address in
   any browser, and then the code of four digits. Each device is asked once. A browser on
   the PC of the game is not asked: click `http://localhost:8765` in SETTINGS and it opens.

It has five pages, and on a touch bar the first two show together:

- **Ship** (Pilot, on foot): the hull and the height over the ground, or your health and
  oxygen; the height goes amber under 300 m or with ten seconds left to the ground at the speed
  you come down, and red under 100 m with the gear up, or with four seconds left; SCM or NAV, lights, gear, fuel and countermeasures. Fuel is amber
  under 20 % and red under 5 %, and the countermeasures amber under 9 and red with none left. Where there is no air it says so
  in amber, and in red with your helmet off. Each thing has the same colour on every page. In a jump, the time and the
  distance left. A dash is something that the game does not say. The ship is the one that
  you fly, and on foot there is the body, filled up to your health. In the corner, what you
  fly, where you are and your server (`euw1b-230`), which is also on your line of the group.
- **Actions**: 18 buttons in a ship and 20 on foot. A touch does in the game what the button
  says, once. Power, engines, shields and weapons are switched off only by holding them.
  What cannot be undone, such as ejecting, is not there.
- **Mission**: the contract that you track, its objectives and the time left; under it the
  others that you have accepted, and for two minutes the one that has just ended.
- **Group**: the pilots of the group you are in. ALL is everybody in short lines, under the name
  of their squad: what they fly or what they do, and the hull of their ship, or their health when
  they are on foot or in somebody's seat. Touch a squad at the top and its pilots have all that is
  known of them: the shields side by side of the ship, the speed, the boost, the decoys and the
  noises, the health, the place and the warning lights of the ship that are on. A light is a whole
  system (power, weapons, thrusters, shields, coolers, quantum drive) and not always damage: the
  game does not say the state of each component. In each squad whoever has a missile coming is
  first, with the name blinking, and there is a red mark on the squad and on the page's button from
  any other page; then disabled, down or under 25 %, and then under 50 %. Whoever is on another
  server comes after, dimmed. That somebody is being shot at is not said there.

  **Groups.** The button GROUPS there does what the GROUPS tab does, from the touch screen or the
  phone: the list, JOIN with its password, CREATE, LEAVE and, for one of yours, DELETE, which asks
  again. A group for orders is joined in the window only, where it asks whether you accept them.
  A password goes from the phone to the PC as all of the panel does, not encrypted.

  **Squads.** Whoever created the group has ORGANIZE there: touch the pilots, then one of the six
  squads or NO SQUAD, and DONE. NAMES gives them a name, a ready one or yours, for a squad may be
  the fighters, the people on foot or the capital ships; the names stay for your next group. Squads
  last as long as the group, also when who leads goes away or starts the app again. They do nothing
  in anybody's game. They travel as one more kind of event of the group's channel, `wings`, that an
  app older than this lets pass.

  **SIMULATE** shows the page alive with nobody there: sixteen made-up pilots in four squads who
  fight, lose their shields, die and come back all the time. You can move them and name the squads,
  and none of it leaves the PC. With you in the game the ship, the warnings and the buttons go on
  being the real ones; with nobody in the game there is a made-up ship too, a contract, and a
  missile now and then. The same button ends it, and so does starting the app again.

**On a monitor or a tablet lying down** (from 1024 x 640) the first page is the **Group**, with your own hull
beside it, large, and apart from the others, under your name and your server.

- **Everybody** is a list, a line for each pilot, under their squad. Touch a squad, its title or its button
  at the top, and its pilots have a card each, with all that is known of them. A red figure on a button says
  how many are in a bad way there.
- **PVE** shows what contract each one is at and where they are. **PVP**, where they are, their shields, the speed, the
  boost, the decoys and what is failing. It is the overlay's own switch, and the two change together.
  **Technical**, which only this page has, shows the server of each one, in amber when it is not yours, what they are doing,
  the mode of the game and how long ago they were heard.
- **Touch one or more pilots** and a row at the bottom says what you can do: move them to a squad, if you created the
  group; meet where one is; write to them.
- **The map** of the planet takes the room that is left, with each pilot in the colour of their squad, and the saved spots
  as squares, one's own and those that others share: the full one is where you are going. **Locate me** asks the
  game for your exact spot: it writes `/showlocation` in the game's chat for you, once, with the game in front. If it was not, the touch brings it there, and the next one asks.
- **What is said** in the group is under your hull, with a line to answer.

**My panel**, the other page there, has all the rest at once: the shields, the flight, the warning lights, the systems, the
aids and the guns, the quantum drive, the place and whose law it is, how the game and its server are doing, the 18 buttons
and the contracts. **Edit** changes what there is and where. With nobody in the game each one says why.

The helmet, the list of objectives and the other contracts come from the Game.log, for the
telemetry does not say them: with *Read the Game.log* off, or after a patch that changes its
lines, the helmet says nothing and Mission has the tracked contract alone. An objective that is
dimmed with no tick is one that was left behind and that the game never said was done.

A capture that you play in CAPTURES shows on the panel too, with a REPLAY mark: its buttons do
nothing, and the helmet and the lists are those of the capture. One recorded before 2026-12-30 has none.

A warning takes the whole window, whichever page is open:

| It says | The game's light |
| --- | --- |
| `TARGETED` | Somebody has selected you. It fills the window for two seconds and then leaves a frame |
| `LOCKED` | A missile is locking on you |
| `MISSILE` | One is on its way: it blinks |

*Buttons act on the game* off leaves the panel only to look at. **NEW CODE** puts every
device out until it has the new one. Five wrong codes stop everybody who is not in yet
for 30 seconds. The panel is not encrypted: use it on your network at home, not on a
public one. If the port is taken, POWER says so; another one is in SETTINGS › WEB PANEL ›
ADVANCED.

**Locations** has the saved spots (see the map, above) for a finger, on every device: *Save this location* and
*Update position* write `/showlocation` as the two keys do; a touch on one of the list, and the arrow and the distance
are its own; `⋯` names it or deletes it; one of the game's own places keeps its name, and only leaves the list. On a planet that nobody has measured there is the distance and no arrow: *Get the
arrow on this planet* lists the places as far north as your last reading, and you say at which one you were.
Standing still at a place that the telemetry names, a reading does that by itself, as in the overlay (see "By itself",
above): more or less with the first place, and exact once another one agrees; a button lets you put it right if it took
one place for another. Those that others share are in the list with their name, and `⋯` has *Share*, *Stop sharing* and *Hide*.
*Explore places* has the ones of the game's files: the system, the planet, its moons, and the places of each, with how far
they are when you are on it; *Search* finds one by a part of its name. Touch it, and the arrow goes there: on a planet
whose turn is a rough one it may be some kilometres off. The stations are not there, for they are in orbit.
While you are far from the spot that you go to, the page says from where to fly: the nearest place with a jump point, by
what the game's files say of each, and from it how far and with which heading.
*My panel* has the arrow as a piece. *Simulate*, in Group, shows it without the game.

**My panel** is the page that you arrange: on a touch bar it begins with the ship, the buttons and
the group together. EDIT, in the menu, and then touch a piece to choose it and touch where it goes;
+ and − change its size, and a + on an empty place adds another: the hull, the height, the fuel, the
drawing, any button, the whole group or your squad, the contract. AS AT FIRST goes back. Each
device has its own, one for the ship and one on foot, upright and on its side, and they are kept on
the PC. A warning fills this page too.

**On a touch screen of the PC where you play**, such as a Xeneon Edge, there is nothing to set:
switch the web panel on, and it opens on that screen; or press OPEN ON THE TOUCH SCREEN in
SETTINGS › WEB PANEL. The screen is the one that Windows
knows to be a touch one, or else one with the shape of a bar, and never the main one; SETTINGS ›
WEB PANEL says which it is, and in *Which screen* you can choose another, or NONE. If your
touches land on another screen, Windows has to be taught: Control Panel › Tablet PC Settings ›
Setup.

The panel fills the screen, in Chrome or Edge with no bars nor borders, and touching it does not take the keyboard from
the game. Opening it does take it for a second or two, and then it goes back to the window that
you had in front. It opens with the app, the game running or not; NONE in *Which screen* stops that.
That browser is not yours and knows nothing of you. It has a folder of its own among the temporary
files, `scDashBoard-screen`, which is deleted when the panel closes.

**So that the mouse does not leave the game for the panel**, lock it out: Alt+Shift+B, in the game
too, or *Lock mouse* on the panel, or *Lock the mouse out* in SETTINGS. The pointer cannot enter
that screen, and your fingers go on working. While it is locked, a strip along the bottom of the
panel says so and how to undo it: the same keys, or a touch on the strip.

The silhouettes, the icons and the body are the game's own, read from your `Data.p4k` when
they are needed: they are not in the app, and go nowhere but to your own devices. It has the
silhouette of 186 of its 250 ships. Those of the newer ones come with the app, in one picture
(`src/web/ships.png`), made from the views of [FleetYards](https://fleetyards.net) with
`tools/dev/ship_shapes.py`. A ship that is in neither has a plain mark, fainter, which looks like
none of the game's. The ship is full of its hull, as of a liquid that falls with it and goes from
steel to amber and to red.

#### How the page is written

`src/web/panel.html` has the frame and loads `main.js`; everything else are modules of the browser, that say what they take
from the others. Nothing is built, nothing comes from the internet and nothing is shared through `window`.

| Folder | What is there |
| --- | --- |
| `lib/` | what has no screen: talking to the PC, what the browser remembers, the stream, the fingers of the touch screen |
| `facts/` | what is said of a ship, a pilot, the group and a contract: the words, the unit, and when it is amber or red |
| `parts/` | what several pages draw: the ring of shields, the body, the contract, the map, the keyboard, the game's buttons, the pieces of MY PANEL |
| `pages/` | a file for each page, with `draw(state)` |
| `vendor/lit/` | [lit-html](https://lit.dev) 3.3.3 as it was published, with its licence (BSD) |

- A page is a template that is drawn again whole with each state; lit-html touches only what is not as before, so what is under a finger
  stays the same element. Only the page that is open is drawn.
- **A phrase goes whole in one `${}`**: `` <b>${`Hull ${n} %`}</b> `` and not `<b>Hull ${n} %</b>`. The Spanish (`es.js`) is put over whole
  texts, and a phrase in pieces would stay in English. `tests/test_web_page.py` looks for it. What a player wrote has the class `given`, and is not translated.
- What comes from the game or from others is only ever text.
- A limit, a unit or a colour's reason goes in `facts/`, once, and every page says the same. Where the overlay has a rule for it, it is
  that one.
- A new piece for MY PANEL is one line in `parts/pieces.js`: it shows by itself in the list of what can be put there.

`tools/dev/web_panel.py` serves it with invented figures, without the game. `tools/dev/web_shots.py` takes some forty screenshots of it in the
Edge that Windows brings, with no window, on a phone, a touch bar, a monitor and an iPad, and says what is not as in the ones of before:

    .venv\Scripts\python.exe tools\dev\web_shots.py take before
    .venv\Scripts\python.exe tools\dev\web_shots.py take after
    .venv\Scripts\python.exe tools\dev\web_shots.py compare before after

### Orders

A group can be made for orders: what its creator presses in ACTIONS is done, at the
same moment, in the game of everybody who follows them. It is for formations, and
for films with your friends: salutes in time, and lights that go along a line of
ships.

**Making one.** GROUPS › NEW GROUP has a switch for it. It is chosen when the group
is created and cannot be changed later, and the list marks those groups `ORDERS`.
Everyone never takes them.

**Following.** JOIN asks first in one of those groups. ACCEPT AND JOIN follows from
then on, and you press nothing more. Alt+Shift+Delete stops at any moment, from the game
and with the overlay off too, and follows again; so does the button in GROUPS › YOUR
GROUP. SETTINGS › OVERLAY › Orders key (`overlay.orders_key`) changes the key. Each
time the app starts it does not follow until you say so again; switching the group off
and on leaves it as it was. A line on the overlay
says whose orders you follow, your number, the one that is coming and what your game
answered.

**Directing.** In a group for orders that you created, ACTIONS has one section more:

![ACTIONS for whoever directs a group](images/window-orders.png)

- PRESS and HOLD are for EVERYBODY or for ONLY ME; ALL AT ONCE, or ONE BY ONE, 0.2,
  0.5 or 1 s apart.
- **Lights**: BLINK (all on, all off), ODD / EVEN (in turns) and RUN (one light that
  goes along the line), with a beat of 0.25, 0.5 or 1 s, for 5, 10 or 30 s. They are
  the lights of the ship, which need its pilot, or on foot the flashlight, which the
  game can only switch: everybody starts with it off. At the end the ships' lights
  are on and the flashlights off. STOP, or your Alt+Shift+Delete, ends them for everybody.
- Each one has a number, in the order in which they began to follow; yours is 1.
  Whoever stops or leaves keeps theirs, and their place is a silent beat until they
  are back. RENUMBER closes the gaps.
- LAST SENT says how many did it, as the answers come with everybody's state, and
  whose game could not, and why.

Self destruct, eject, emergency exit and jettisoning the volatile cargo are never
done by order, whatever comes: your PRESS on them is for your ship alone, and asks
first. Nor is anything done at the main menu, while loading or while a capture
plays. Four orders in two seconds are the most.

**How it works.** An order goes on the group's realtime channel, as one more kind of
event (`{"type": "order", "body": …, "sig": …}`), signed (Ed25519) with a key that
never leaves the PC that created the group: it can be directed only from there. The
server keeps the other half, which checks it. One with a wrong signature, for
another group, late or already seen is ignored. It says a moment, a second and a
half after the click, by the server's clock, for which each app asks a few times,
keeping the quickest answer. The creator's own game does it when the order comes
back from the server, which is the proof that it left.

Nine invented pilots on the real server, all on one PC, did each order within 6 ms
of its moment (2026-12-25). What each one sees of the others is up to the game: its
servers show it with a delay of their own, so the best place for the camera is a
player who is not in the scene.

## Developing without the game

The game cannot run at the same time as a local AI session, so live
verification happens in its own window and day-to-day development runs on
recorded data:

1. While the game is running and loaded, record a session (the recorder finds
   the passphrase as the app does):
   `.venv\Scripts\python.exe tools\record_telemetry.py --out captures\session-01.jsonl`
2. With the game closed, serve the capture as a fake game service:
   `.venv\Scripts\python.exe tools\replay_server.py --capture captures\session-01.jsonl`
   It listens on port 2942 (the game's port) by default; while the game is
   running, use `--port` and set SETTINGS > TELEMETRY AND GAME.LOG >
   ADVANCED > Telemetry address to it. The replay loops by default
   (`--no-loop` to stop, `--speed` to
   fast-forward).
   To try the ACTIONS tab, serve the list of `tools\actions-example.json`
   beside the capture (the 191 actions that LIVE gave on 2026-12-25):
   `.venv\Scripts\python.exe tools\replay_server.py --capture captures\session-01.jsonl --actions tools\actions-example.json`
3. Run the app as usual: it connects to the replay and shows the recorded
   frames. Actions the app sends are answered OK and logged to
   `<capture>.sent.jsonl`, so you can see exactly what it sends.

Captures live in `captures/` and are never committed (game data).

### Recording and playing in the app

The **CAPTURES** tab does the same without the tools:

- **Record** writes every frame the app receives to
  `captures\YYYYMMDD-HHMMSS.jsonl` (next to the exe when frozen), in the
  tools' format, so `tools\replay_server.py` plays app recordings and the
  app plays tool recordings. **Stop recording** closes the file; the line
  beside it shows the frame count, or why the disk stopped the recording.
- It also keeps what the telemetry does not have, on lines of their own: the helmet, the
  contracts, the mission and the events that the Game.log says, and each `/showlocation` with its
  moment. With *Read the Game.log* or *Find me with /showlocation* off, those are not there.
  They play back at their moment; meanwhile the live ones are not shown, and **Stop** brings
  them back. Nothing that is played goes to the group, nor teaches how a planet turns.
- **A capture is private.** It has your name, your money and where you were, and the log's
  lines may name other players. It never leaves this PC by itself: think of it before you share one.
- The list is the captures folder, newest first (the replay tool's
  `*.sent.jsonl` left out), with each capture's date, length and size. Play,
  rename or delete one from its row (delete asks, then sends the file to the
  Recycle Bin), click a row (or press Enter) to play it, or **Open…** any file. The live
  telemetry stops and the capture plays from its first in-game frame (menus
  and loading skipped), with the mission seeded as a client connected all
  along would see it. **Pause**, the speed (1×, 2×, 4×) and the time bar
  (drag, then release to seek) control it; at the end it pauses on the last
  frame. **Stop** brings the live telemetry back if it was running before
  Play.
- While a capture plays the overlay shows a **REPLAY** tag (with the speed
  and the pause), recording is off, and realtime does not broadcast your
  own state: you still see the group and the group still sees you online,
  but never a recording as if you were playing.

### Realtime without the group

`tools\realtime_tester.py` keeps fake pilots on the group's real server,
on a private channel, so the participants view can be checked without
involving anyone. Any number of pilots (`--pilots N`, default 2) sit on the
app's shard, on others, or both (`--shards same|different|mixed`), and
their status, shields, hull, mission, location, CrimeStat and armistice
keep changing; `--malformed` also sends broken broadcasts. With `--pilots 5`
there is one of each case of the overlay's PVP mode: a ship under fire, one in
NAV, somebody on foot who runs out of air, a gunner, and an app older than the
mode. With `--talk` each pilot also says something in the chat every 30 s. The
tester prints what the app broadcasts, so both directions are proven. With
`--places` they are somewhere on a planet, each with a contract at another place,
and one of them calls a meeting every minute: the map can be tried alone, your own
`MEET HERE` too. The places
are those of your own atlas (`src\atlas\LIVE.json`, or the file that you name), on the
planet that has most of them or on another (`--planet Stanton2b`).

1. With the game closed, give the app frames to broadcast:
   `.venv\Scripts\python.exe tools\replay_server.py --capture captures\session-02.jsonl`
2. Start the app on the test channel:
   `.venv\Scripts\python.exe src\gui.py --realtime-channel scdashboard-test`
3. `.venv\Scripts\python.exe tools\realtime_tester.py`

The tester refuses the group's channel and never writes the configuration;
the app must have its connection (PASTE CONNECTION), as usual.

To have somebody to direct, create a private group for orders in the app, started as
usual and not on the test channel, and give its name to the tester, which asks for
the password:
`.venv\Scripts\python.exe tools\realtime_tester.py --pilots 5 --group "Night Ops"`.
The pilots join it, follow you, and say for each order what they pressed and how far
from its moment. Any other group is refused.

## Layout

```
src/gui.py                    entry point (DPI awareness, wx app, wiring)
src/version.py                VERSION
src/config.json.template      default configuration (config.json is gitignored)
src/helpers/core/             message bus, configuration, telemetry gRPC client
src/helpers/services/         telemetry service (client ↔ bus)
src/helpers/overlay/          in-game overlay: layered window, GDI+ canvas,
                              panel design, state model, wx controller
src/helpers/realtime/         the group: its server, payload shaping and
                              the broadcast/presence session thread
src/helpers/gamelog/          Game.log residual patterns and tailing service
src/helpers/atlas/            the game's planets, places and maps, read from its Data.p4k
src/helpers/web/              the web panel: what it shows, who may come in, its server
src/web/                      its page, by gutiforall: lib, facts, parts and pages
src/helpers/ui/               main window: STATUS, GROUPS, ACTIONS, SETTINGS and CAPTURES
                              pages, the settings model and schema
packages/wxhud/               the drawn toolkit (put on the path, never installed)
src/sc/                       generated protobuf stubs (committed; see proto/)
proto/                        official telemetry schemas + regeneration docs
relay/                        the group's server, for Cloudflare (relay/README.md)
tools/                        record + replay dev tools (develop without the game)
tests/                        dependency-free regression tests (see file docstrings)
captures/                     recorded sessions (gitignored; never commit)
```

## Run

1. `.venv\Scripts\pip install -r requirements.txt` (after `py -3 -m venv .venv`).
2. `.venv\Scripts\python.exe src\gui.py`

Nothing has to be switched on in the game, nor typed in the app (zero setup,
2026-12-25). `helpers/services/game_setup.py` looks for the running game every
5 s, learns its folder (see "Game installs" below) and keeps these lines at the
end of its `USER.cfg`:

```ini
; scDashBoard put these lines here for its overlay; its SETTINGS take them out. Do not share the passphrase.
server.game.telemetry.enabled = 1
server.game.telemetry.debug.displayinfo = 1
server.game.telemetry.trigger.actions.enabled = 1
server.game.telemetry.passphrase = <passphrase>
```

They are the console variables the official SDK documents for that file: the
data, the shard, the actions and the passphrase. The game reads the file when
it starts, so they work from its next start, and a tray balloon says so. Every
known install that holds the game gets them, once per run, and again when the
switch or the passphrase changes in SETTINGS. The rest of the file stays byte
for byte, and the file from before is kept as `USER.cfg.scdashboard-bak`. One
that cannot be written is tried again at every lookup, in case it was only in
use; when the second try fails too, a balloon says why and how to do it by hand. SETTINGS > TELEMETRY AND GAME.LOG > Turn the game's telemetry
on, switched off, takes the lines out.

The passphrase is in that same section (`telemetry.passphrase`, hidden until
SHOW). The first time a run sees an install the app takes the one in its
`USER.cfg`; without one there, the one in SETTINGS; the first time, the one the game had
made for itself; and if there is none, a new random one. One typed in SETTINGS
goes to `USER.cfg` within seconds and works from the next game start.

Every call to the game carries one: `SCDASH_PASSPHRASE` (or the variable named
in `telemetry.passphrase_env`) when it is set, then the one in `USER.cfg`; after
a refusal, the last one the game accepted, the one in its profile (the
`GameTelemetryPassphrase` attribute), the one in SETTINGS and the one the app last
replaced, in turns. The profile counts for a game
that was open before the lines were there: the game does not copy the passphrase
of `USER.cfg` to it. Regenerate in the game's Options ends the running stream;
once the game accepts the new one, the app puts it in SETTINGS and `USER.cfg`,
or the old one would be back at the next start. With the app closed nobody
tells it, and the old one does come back: change it in SETTINGS instead. The value is a secret: it is
never logged and never broadcast. The client tries again every 5 s at most, and
without any passphrase it reports `UNAUTHENTICATED` with a hint.

Only one scDashBoard runs per Windows session, as in SCLogAnalyzer: a second
copy (source or exe) says scDashBoard is already running in the tray, and
how to open its window, and does not start, because two copies would run
two telemetry clients and two overlays.

### Game installs

Machine paths live only in the configuration (`game.installs`, shown in
SETTINGS > GAME): one folder for each channel, LIVE, PTU, EPTU, TECH-PREVIEW and
HOTFIX, empty while it is not found. The template has them all empty and the app
fills them (`helpers/core/game_finder.py`): with the packaged exe kept in an
install, that folder and the sibling channels that hold the game; and whenever
the game runs, the folder above its `Bin64`. A saved folder is replaced only when
it no longer holds the game, so one set by hand stays. The code only knows the
layout inside an install: `Game.log` and `USER.cfg` at its root,
`Bin64\StarCitizen.exe`, and the profile under
`user\client\0\Profiles\default\attributes.xml`.

Game in use (`game.environment`) picks the install: AUTO (default) uses the one whose
`Game.log` was written last — the running game writes it all the time, and
with the game closed it is the one played last (the rule SCLogAnalyzer
uses). It is resolved on every poll, so starting PTU after LIVE needs no
restart. A channel such as LIVE forces that install; the choices are AUTO
and the channels that have a folder.

The overlay shows by default, bottom-right of the primary display.
SETTINGS > OVERLAY switches it, picks the compact layout and sets its
position (`auto`, or `x,y` in physical pixels; dropping it after a Alt+Shift
drag saves it too), and ADVANCED holds its redraw cap (default 10 Hz). The
overlay is click-through and never takes focus, but for the line to write to your
group; it does not appear in the taskbar.

The realtime layer is off by default. To turn it on, copy the two lines the
group's owner posts on Discord (the server's address, then its key) and press
PASTE CONNECTION at the top of SETTINGS > GROUP (REALTIME): it finds both lines
in whatever was copied (either order, a greeting or a Discord code block around
them), saves both or neither, and switches the group on (restarting it once when
it ran). A clipboard without exactly one `https://` line and one key line saves
nothing and says why under the button. COPY CONNECTION, beside it, does the
reverse: the saved address and key go onto the clipboard as the same two lines,
ready to post; nothing is saved, and without both it copies nothing and says
which is missing. The two fields can still be typed by hand, and the group
switched on there or in STATUS > POWER; what is no address of a server, or no
whole key (`scd_` and 43 characters), is refused and says why. The presence key is
the telemetry player handle (fallback `realtime.username`). Status reaches the UI
on the `realtime.status` bus channel and participant rows on
`realtime.participants`.

### The game's planets and places

The names of the places, where each one is on its planet or moon and the flat maps are
all in the game's own `Data.p4k`, and none of it is encrypted. The app reads them there,
of the install in use. Nothing of the game is in this repository, and the list goes
nowhere: of it the group gets the place of your contract, the one that the telemetry says
you are at, and the one where you call a meeting: the name and where it is.

- **When:** when there is no list of that install yet, when its `Data.p4k` is another one
  (a minute after the launcher has finished writing it) and when the game's language
  changes. Another copy of the app does it, `scDashBoard.exe --atlas <install> <file>`, in
  some five seconds and half a gigabyte of memory that goes away with it; the processor and
  the disk serve it the last, and it ends with the app.
- **What it leaves:** `atlas\LIVE.json` beside `config.json`, one file for each channel,
  of less than 200 KB. The maps stay in the game's file and are read from there when one is
  needed, in some 50 ms.
- **After a patch** that renames something, a planet that would lose more than half of its
  places keeps the ones it had. When nothing can be read, the list there was still serves
  and the log says why; a file in use is tried again later. Deleting `atlas\LIVE.json` makes
  it start anew.

### The group's server

The groups, the chat, the pilots' states and the orders go through a server of our
own, `relay/`: one Cloudflare Worker with one Durable Object, on Cloudflare's free
plan. Whoever has a group of players puts one up in their own account, once;
[relay/README.md](../relay/README.md) has the commands. Its design is
`docs/superpowers/specs/2026-12-26-own-server-design.md`.

**App users never log in.** The owner posts two lines on Discord, the server's
address and its key (`scd_…`), and each one copies the message and presses PASTE
CONNECTION. The key is the whole door: whoever has it can enter, see the groups and
make one; a private group still asks for its password. To shut somebody out, the owner
changes the key and posts the new one: until they paste it, the others' STATUS and
GROUPS say that the server does not take their key any more, and what to do.

The settings that all must share are the server's too, in `relay/wrangler.jsonc`:
`realtime.channel`, `realtime.event`, `realtime.broadcast_interval_s`,
`realtime.heartbeat_interval_s` and `realtime.stale_after_s`. The app reads them at the
start of every session; for those five keys they win over local values, and the last
ones read are cached (`shared_cache` in `config.json`, written by the app) for offline
starts.

The free plan has 100,000 requests a day, where twenty messages count as one. Ten
pilots in flight spend some 88,000 in a whole day and night; with GROUPS on everybody's
screen, some 29,000 more. Past the limit the group stops until midnight UTC, the app says
so by the clock of each PC, and the rest of it goes on.

## Releases

Participants download `scDashBoard-<version>.zip` from the
[releases page](https://github.com/IJOL/scDashBoard/releases) and run the
`scDashBoard.exe` inside; no Python needed. `config.json` lives next to the
exe. At startup the exe checks the releases and, when there is a newer one,
asks before downloading it; Yes swaps the exe and restarts it.

Versions read `vMAJOR.MINOR.RELEASE-<commit>-<maturity>` (SCLogAnalyzer's
format; the maturity is a mineral per MINOR, starting with `quartz`). The
owner releases with:

    .venv\Scripts\python.exe tools\build.py --increment --push

which bumps RELEASE when there are non-`[chore]` commits since the last
tag, commits `[chore] Increment version to <v>`, tags it and pushes both;
`--minor <mineral>` starts a new MINOR, `--test` makes a `test-` tag that
only builds, `--dry-run` shows what would happen. The pushed tag runs
`.github/workflows/build-on-tag.yml`, which builds the exe with
`tools\build.py --build` (PyInstaller pinned in `requirements-build.txt`),
self-tests it, publishes it zipped and keeps the latest three releases.
`tools\build.py --build` alone builds `dist\scDashBoard.exe` locally;
`dist\scDashBoard.exe --self-test <file>` checks the bundle without opening
any window.

## Data and schemas

`proto/` holds the official telemetry schemas copied from the Star Citizen
SDK (see `proto/README.md` for provenance and the regeneration command).
Telemetry facts were verified live on 2026-11-22 and updated 2026-12-19:
the official SDK (Alpha 5.0.0) documents the passphrase-authenticated
service, and it works on LIVE 5.0 with Game Telemetry switched on, in the
game's options or, as the app does since 2026-12-25, in `USER.cfg`.

## Rules

- `captures/` is never committed: the recordings contain personal data.
- SCLogAnalyzer (`C:\Users\nacho\git\SCLogAnalyzer`): reuse its machinery,
  but trust its code only — its documents are known to be wrong.
- Only 5.0 logs and data are in scope as evidence: LIVE since 5.0 reached it
  (2026-12-19, build 5.0.205.33738), and the earlier PTU 5.0 builds.
  Pre-5.0 builds are out.
