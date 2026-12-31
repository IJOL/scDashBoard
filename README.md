<div align="center">

<img src="docs/images/logo.png" width="112" alt="scDashBoard logo: a cyan ring around an amber dot">

# scDashBoard

**A live HUD for Star Citizen: your ship, your crew and your missions in one compact overlay.**

[![Latest release](https://img.shields.io/github/v/release/IJOL/scDashBoard?style=for-the-badge&label=release&color=35e0ff&labelColor=070b11)](https://github.com/IJOL/scDashBoard/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/IJOL/scDashBoard/build-on-tag.yml?style=for-the-badge&label=build&labelColor=070b11)](https://github.com/IJOL/scDashBoard/actions/workflows/build-on-tag.yml)
[![Windows](https://img.shields.io/badge/platform-Windows-35e0ff?style=for-the-badge&labelColor=070b11)](#getting-started)
[![Star Citizen 5.0+](https://img.shields.io/badge/Star%20Citizen-5.0%2B-ffb000?style=for-the-badge&labelColor=070b11)](#how-it-works)
[![Python 3.12](https://img.shields.io/badge/python-3.12-35e0ff?style=for-the-badge&logo=python&logoColor=white&labelColor=070b11)](#run-from-source)

[Download](https://github.com/IJOL/scDashBoard/releases/latest) ·
[Getting started](#getting-started) ·
[How it works](#how-it-works) ·
[Full guide](docs/GUIDE.md)

<br>

<img src="docs/images/overlay.png" alt="The overlay in flight: shield compass, hull, boost and hydrogen, a blinking warning of a missile, the tracked mission and five pilots of the group, one of them under fire">

</div>

<br>

scDashBoard reads the game's **official local telemetry** (about 20 frames a
second) and its `Game.log`, shares a slim summary of your state with your
group in **real time**, and draws it all in a click-through overlay that
leaves the game its focus. It is the successor of
[SCLogAnalyzer](https://github.com/IJOL/SCLogAnalyzer).

## Highlights

<table>
<tr>
<td width="50%" valign="top">

**Your ship at a glance**<br>
Shield compass per face, hull, flight mode, speed, boost, hydrogen, G-load
and countermeasures. `LOCKED` and `MISSILE` blink red. In a jump: where from, how far
along, and the planet at its end. On foot: health, food, drink
and pulse, what is outside your suit, whose law applies, your money, and a
`NO AIR` chip where the helmet is needed.

</td>
<td width="50%" valign="top">

**Your crew, one line each**<br>
Every pilot of yours shows ship, shields and hull, status
(`UNDER FIRE`, `QUANTUM`, `TUNNEL`, `LANDED`, `MENU`…), mission, location, CrimeStat
and armistice tags, and their shard, in amber when it is not yours. In
**PVP** mode the missions make room for how each one is holding up: every
side of the shield, SCM or NAV, speed, boost, countermeasures and the ship's
alarms.

</td>
</tr>
<tr>
<td valign="top">

**Your group, in real time**<br>
Create groups at will, public or private with a password, and switch
between them; no account, no login, just the two lines the group's owner
posts on Discord.

</td>
<td valign="top">

**Talk without leaving the game**<br>
The last messages show on the overlay, under the pilots,
<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Insert</kbd> opens a line there to answer,
and the whole conversation is in the window.

</td>
</tr>
<tr>
<td valign="top">

**The game's own actions**<br>
Every action the game offers, by category, with a search and your
favourites on top. PRESS sends one and HOLD holds it, and the game's answer
shows beside it. One click, one action, and self destruct or eject ask first.

</td>
<td valign="top">

**One press, everybody's game**<br>
In a group made for orders, whoever created it presses once and the game of
everybody who follows does it at the same moment, or one after another:
salutes in time, and lights that blink or run along a formation.

</td>
</tr>
<tr>
<td valign="top">

**Missions and events**<br>
The tracked contract with every objective and its done mark, the time it has
left and where it takes place: the app knows the places of the game's own files,
and says the planet, and how far when the game names the place where you are. Plus kills, lost ships, hangar requests and
contract notices read from `Game.log`.

</td>
<td valign="top">

**Out of your way**<br>
A native layered window: per-pixel alpha, click-through, and it takes the
keyboard only while you write to your group.
Hold <kbd>Alt</kbd>+<kbd>Shift</kbd> over it to drag it, to draw it up to four
times larger, to switch to the compact layout, or to go from PVE to PVP.

</td>
</tr>
<tr>
<td valign="top">

**A map of the planet, over the game**<br>
<kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Page Down</kbd> opens it: your contract, your
group and every place the game has, with how far each one is. Type
`/showlocation` in the game and your exact spot is on it. Save a spot with a key, and
the overlay tells you the heading and the distance to go back to it.

</td>
<td valign="top">

**"Meet here"**<br>
Click a place on the map and tell your group: everybody sees where, on which
planet and how far from them, and it stays on their maps.

</td>
</tr>
<tr>
<td valign="top">

**A proper desktop app**<br>
STATUS, GROUPS, ACTIONS, SETTINGS and CAPTURES tabs, lives in the tray, one
copy per Windows session, and updates itself from the GitHub releases (it
asks first).

</td>
<td valign="top">

**Record and replay**<br>
Record a session while you play and play it back later at 1×, 2× or 4×:
the overlay and the window show it, marked `REPLAY`.

</td>
</tr>
</table>

## A closer look

<table>
<tr>
<td align="center" valign="top">
<img src="docs/images/overlay-compact.png" width="300" alt="The compact overlay layout, 420 px wide"><br>
<sub><b>Compact layout</b>: half the width, the same font sizes.</sub>
</td>
<td align="center" valign="top">
<img src="docs/images/overlay-on-foot.png" width="560" alt="The overlay on foot: health, food and drink bars, a NO AIR chip, eight figures and a CrimeStat tag"><br>
<sub><b>On foot</b>: your body, what is outside the suit, the law and your money.</sub>
</td>
</tr>
<tr>
<td colspan="2" align="center" valign="top">
<img src="docs/images/overlay-jump.png" width="880" alt="The overlay in a quantum jump: a line from Pyro Gateway to Nyx I with the ship two thirds along it and the planet at its end; under it, the planet of the contract, and on the pilots' rows the place of theirs"><br>
<sub><b>In a jump</b>: the way and the planet at its end; and where your contract is, and everybody else's.</sub>
</td>
</tr>
<tr>
<td colspan="2" align="center" valign="top">
<img src="docs/images/overlay-map.png" width="880" alt="The overlay with its map open: an invented planet with a dot for each place, the contract as an amber diamond, two pilots, a meeting as a green ring and the player as an arrow; beside it, the list of them with how far each one is, and under it the line that says where to meet"><br>
<sub><b>The map</b>: your contract, your group and the places, and where to meet. The planet of the picture is invented; the app shows the game's own.</sub>
</td>
</tr>
<tr>
<td colspan="2" align="center" valign="top">
<img src="docs/images/overlay-pvp.png" width="880" alt="The overlay in PVP mode: for each pilot the four sides of the shield, the hull, SCM or NAV, speed, boost, countermeasures and alarms; somebody floating in space without air, and a gunner in another pilot's ship"><br>
<sub><b>PVP mode</b>: no missions, but how every ship and every pilot of the group is holding up.</sub>
</td>
</tr>
</table>

<table>
<tr>
<td width="50%" align="center" valign="top">
<img src="docs/images/window-status.png" alt="The STATUS tab: power switches, the tracked mission with its objectives, the latest events and the group table"><br>
<sub><b>STATUS</b>: every part's live state, the mission, the events and the group.</sub>
</td>
<td width="50%" align="center" valign="top">
<img src="docs/images/window-groups.png" alt="The GROUPS tab: the group you are in and its chat, every other group with its pilots, and a new one"><br>
<sub><b>GROUPS</b>: yours with its chat, everybody else's and a new one, public or private.</sub>
</td>
</tr>
<tr>
<td width="50%" align="center" valign="top">
<img src="docs/images/window-actions.png" alt="The ACTIONS tab: favourites, the game's actions by category with PRESS and HOLD, and the last ones sent"><br>
<sub><b>ACTIONS</b>: what the game lets you do, and what it answered.</sub>
</td>
<td width="50%" align="center" valign="top">
<img src="docs/images/window-settings.png" alt="The SETTINGS tab: the game installs per channel and the overlay options"><br>
<sub><b>SETTINGS</b>: generated from the template, saved the moment you change them.</sub>
</td>
</tr>
</table>

<sub>Every pilot, ship and mission in these pictures is invented; they are
drawn by the app's own code from made-up data.</sub>

## Getting started

1. **Download** `scDashBoard-<version>.zip` from the
   [latest release](https://github.com/IJOL/scDashBoard/releases/latest) and
   put the exe in the game's `LIVE` folder, beside `Game.log`. No Python
   needed. Anywhere else works too: it then learns where the game is the
   first time it sees it running.
2. **Run `scDashBoard.exe`.** It switches the game's telemetry on by itself
   and says so in a balloon: **it works from your next game start**, with
   nothing to set in the game. Only the overlay shows, bottom-right on the
   primary display. The window waits in the tray: click its icon to open it
   (Windows may keep a new icon behind the ^ arrow until you pin it). ✕
   sends the window back to the tray, and the tray menu quits.
3. **Fly with your group** (optional): copy the two lines your group's
   owner posts on Discord (the server, then the key) and press
   **PASTE CONNECTION** in *SETTINGS › GROUP (REALTIME)*: it saves both and
   switches the group on. No account, no login. **COPY CONNECTION**, beside
   it, puts your two lines back on the clipboard to share them. Then, in
   **GROUPS**, join a group or create your own; everyone starts in
   *Everyone*.

Every setting lives in SETTINGS, is saved at once and applies live:
`config.json` is never edited by hand. LIVE, PTU, EPTU, TECH-PREVIEW and
HOTFIX installs are all supported, and AUTO follows whichever one you played
last.

### What it writes in the game's folder

Telemetry is switched on with four lines at the end of the game's `USER.cfg`,
the way the official SDK documents: the data, the shard, the actions and the
passphrase that protects them. A comment above them says whose they are, the
rest of the file stays as it was, and a copy from before is kept beside it
(`USER.cfg.scdashboard-bak`). To take them out, switch off *Turn the game's
telemetry on* in *SETTINGS › TELEMETRY AND GAME.LOG*.

The passphrase is in that same section, for any other telemetry program you
use. Do not share it, nor a `USER.cfg` that has it.

### Controls

| To | Do |
| --- | --- |
| Move the overlay | Hold <kbd>Alt</kbd>+<kbd>Shift</kbd> with the cursor over it and drag; it stays where you drop it, held by the nearest corner of the screen |
| Make the overlay larger or smaller | Hold <kbd>Alt</kbd>+<kbd>Shift</kbd> and click `+` or `−`, or SETTINGS › OVERLAY › Zoom |
| Switch full / compact | Hold <kbd>Alt</kbd>+<kbd>Shift</kbd> and click `COMPACT` or `FULL`, or SETTINGS › OVERLAY › Compact layout |
| Switch PVE / PVP | Hold <kbd>Alt</kbd>+<kbd>Shift</kbd> and click `PVP` or `PVE`, or SETTINGS › OVERLAY › Mode |
| Turn a part on or off | STATUS › POWER: telemetry, group, Game.log, overlay and web panel each have a switch |
| Open the panel on a phone, a tablet or a touch screen | Tray icon menu › Web panel, or SETTINGS › WEB PANEL; then scan its QR code |
| Join or create a group | GROUPS: JOIN beside a group (with its password if it is private), or NEW GROUP › CREATE |
| Write to your group from the game | <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Insert</kbd>, or `CHAT` on the overlay held with <kbd>Alt</kbd>+<kbd>Shift</kbd>: write, Enter sends, Esc closes. SETTINGS › OVERLAY › Chat key changes the key |
| Write to your group from the window | GROUPS › CHAT: write and press Enter |
| Send a game action | ACTIONS: PRESS sends it once; HOLD holds the ones that can be held |
| Direct your group | Create it with the ORDERS switch on (GROUPS › NEW GROUP); then ACTIONS has EVERYBODY, ONE BY ONE and the rhythms of the lights |
| Stop or follow the orders of your group | <kbd>Alt</kbd>+<kbd>Shift</kbd>+<kbd>Delete</kbd>, or the button in GROUPS › YOUR GROUP. SETTINGS › OVERLAY › Orders key changes the key |
| Start it with Windows | SETTINGS › APPLICATION › Start with Windows (the packaged exe only) |
| Show the window | Click the tray icon |
| Bring back a window that is not in sight | Tray icon menu › Reset window position |
| Look for a newer version | Tray icon menu › Check for updates (the packaged exe only; it also looks when it starts) |
| See which version it is, and what is new in it | Tray icon menu › About |
| Quit | Tray icon menu › Quit |

## How it works

```mermaid
flowchart LR
    game["Star Citizen<br/>telemetry · gRPC 127.0.0.1:2942"] --> bus(("message<br/>bus"))
    log["Game.log"] --> bus
    bus --> overlay["In-game overlay<br/>GDI+ layered window"]
    bus --> window["Main window<br/>STATUS · GROUPS · ACTIONS · SETTINGS · CAPTURES"]
    bus <--> realtime["Your group's server<br/>a Cloudflare Worker of its own"]
    realtime <--> peers["The rest of<br/>your group"]
```

- **Telemetry** comes from the game's own gRPC service, with the official
  schemas of the Star Citizen SDK (`proto/`).
- **`Game.log`** adds what telemetry does not cover: kills, lost ships,
  hangar requests and the mission's objective list.
- **The game's own files** say what planets and places there are. The app reads them
  from your `Data.p4k`, in a process apart and at the lowest priority, once for each
  patch, and keeps the names and where each one is beside its settings. The list goes
  nowhere: of it your group gets the place of your contract, yours and where you call
  a meeting.
- **Each group** has its own channel on the group's server: when something
  changes, once a second at most, each pilot broadcasts handle, ship, shields, hull, health, status,
  mission and its place, location, shard and tags, and what the PVP mode shows of them:
  flight mode, speed, boost, countermeasures and alarms, or without a ship of
  their own the air, oxygen, injuries, EVA and seat. What you write in the chat goes the same way
  and is stored nowhere. Nothing a peer sends is trusted: texts are cut to one
  line, numbers clamped, malformed messages dropped. The groups themselves live
  in that server too, which is part of this repository (`relay/`) and fits
  Cloudflare's free plan; a private group's password is kept only as a salted hash,
  and its channel is handed out only after the right password.
- **The orders** of whoever directs a group are signed with a key that never
  leaves their PC, and say a moment by the server's clock, so that every game
  does it at once.
- **The overlay** draws with GDI+ straight into a per-pixel-alpha window and
  redraws only when something it shows has changed. It was the cheapest of
  ten setups measured: about 3 % of one CPU core in combat and no GPU of its
  own.

### Fair play

scDashBoard reads the telemetry the game offers, the log the game writes and, in
its files, the planets and their places; all it changes there are the lines above,
which switch that telemetry on.
Nothing is sent to the game without a click: yours on the ACTIONS tab or, only
while you choose to follow them, one of whoever directs your group. Your state
goes to your group only while the group switch is on.

## Run from source

```powershell
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python.exe src\gui.py
```

No game at hand? Record a session once with `tools\record_telemetry.py`, then
serve it with `tools\replay_server.py` on the game's port: the app shows it
as if the game were running. `tools\realtime_tester.py` fills a private
channel with fake pilots to try the group view alone. The tests are plain
scripts with no test framework: `.venv\Scripts\python.exe tests\test_overlay.py`.

Details: [developing without the game](docs/GUIDE.md#developing-without-the-game),
[the group's server](docs/GUIDE.md#the-groups-server) and
[releases](docs/GUIDE.md#releases).

<details>
<summary><b>Project layout</b></summary>

```text
src/gui.py              entry point: DPI awareness, the wx app, the wiring
src/helpers/core/       message bus, configuration, telemetry gRPC client
src/helpers/services/   telemetry, Game.log and capture services on the bus
src/helpers/overlay/    the in-game overlay: layered window, GDI+ canvas, panel
src/helpers/realtime/   the group: channels, chat, orders (broadcast + presence)
src/helpers/gamelog/    Game.log patterns and tailing
src/helpers/atlas/      the game's planets, places and maps, from its own files
src/helpers/ui/         the main window: STATUS, GROUPS, ACTIONS, SETTINGS and CAPTURES
packages/wxhud/         wxhud, the project's own drawn toolkit on wxPython
proto/                  official telemetry schemas from the Star Citizen SDK
relay/                  the group's server, for Cloudflare
tools/                  record, replay, realtime tester, build
tests/                  dependency-free regression tests
```

</details>

## Built with

[Python 3.12](https://www.python.org/) ·
[wxPython 4.4](https://wxpython.org/) ·
GDI+ through `ctypes` ·
[gRPC](https://grpc.io/) and [protobuf](https://protobuf.dev/) ·
[Cloudflare Workers](https://workers.cloudflare.com/) for the group's server ·
[realtime-py](https://github.com/supabase/supabase-py) for its channels ·
[Segno](https://github.com/heuer/segno) for the QR code ·
[PyInstaller](https://pyinstaller.org/) and GitHub Actions for the releases

The web panel is the work of [gutiforall](https://github.com/gutiforall), who made it for his own touch
screen and let us bring it in. The silhouettes of the newer ships come from the views of
[FleetYards](https://fleetyards.net); the ships are Cloud Imperium's designs. Its typeface is Saira Extra Condensed (SIL Open Font License 1.1).

## Roadmap

- [x] Live telemetry, the overlay and the group view
- [x] `Game.log` events and missions
- [x] Main window drawn with wxhud, tray, self-update
- [x] Record and replay inside the app
- [x] Groups: public or private with a password, created by anyone
- [x] PVE and PVP modes on the overlay
- [x] Group chat: on the overlay, and whole in the window
- [x] Answer in the chat from the game, with a key
- [x] ACTIONS tab: game actions you trigger yourself, one deliberate press each
- [x] Groups for orders: one press, done in everybody's game at the same moment
- [ ] Voice commands
- [ ] The rest of SCLogAnalyzer's tools

---

<sub>scDashBoard is an unofficial fan project, not affiliated with or endorsed
by Cloud Imperium Games. Star Citizen® is a registered trademark of Cloud
Imperium Rights LLC.</sub>
