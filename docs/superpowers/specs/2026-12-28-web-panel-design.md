# The web panel — design

**Why:** gutiforall forked the app and made a touch panel for his Xeneon Edge, a wide touch
screen under the monitor (pull request #2). The user liked it: they want it in the app, for that
screen and for any phone or tablet of the house, with the game's own drawings in it.

**What the user decided, 2026-12-28**

- Reproduce Guty's panel as closely as possible, buttons that act on the game included. Guty has
  given his word, in person, that his code can be used. It is made for a screen **on its side**.
- Its indicators, above all the ship's hull in % and whether the suit's helmet is on.
- Its warnings over the whole window, with its three names.
- Only what Guty's has: Actions and Mission. Our overlay is **not** shown in the web.
- Icons and drawings from the player's own `Data.p4k` for everything that has one; the silhouette
  of the ship that is really being flown; on foot, the game's figure of the body.
- Controlled from SETTINGS. Security that is friendly: a short address, nothing long to type
  ("hazlo seguro pa tontos, no complicao pa listos").

The user has seen it and approved the look in a mockup made of Guty's page, with the real icons.
It is not kept here: its drawings are the game's, and this repository is public.

## Goals

1. Switch it on in SETTINGS, scan a QR code with the phone, and the panel is there.
2. In a ship, on foot and in a jump, what matters can be read at arm's length.
3. A touch does in the game what the button says, once.

**Not goals:** the group, the chat, the map or the orders in the web; use from outside the house;
encryption; a page that people arrange themselves; Spanish.

**It would be a failure if** the panel took the keyboard or the mouse from the game, if it said
that something is so when it is not known, or if a web page of the internet could press a button.

## Approaches

| | What | For and against |
| --- | --- | --- |
| **A** (chosen) | Guty's page, served by our app from our own telemetry, log reader and settings | One connection to the game and one place that says what a figure means. His look, kept |
| B | Merge the pull request as it is | At once, but two programs to maintain, two connections, a passphrase in a text file, and no check of who presses |
| C | A page of our own that repeats the overlay's strokes | Shows group and map too, but it is not the panel that they want on that screen |

The user first chose a mixture of C and new pages, and then, having seen Guty's, A.

## 1. The page

Guty's `source/panel.html`, with its three layouts: **touch bar** (from 2.9 times as wide as high),
**on its side** (tablet, phone) and **upright** (phone). The first two are the ones to polish.

```
┌ touch bar ───────────────────────┬──────────────────────────────────────┬─────────┐
│ Hull        ▲        Cutlass     │ [SCM] [NAV] [Power][Engines][Shields] │ Actions │
│ 86%        ███       Everus H.   │ [Gear][Lights][VTOL][Quantum][ATC]…   ├─────────┤
│ Altitude  █████                  │ [Decoupled][G-safe][Limiter][Doors]…  │ Mission │
│ 240 m      ███                   │                                       │         │
│ SCM NAV Lights Gear  H2 QT …     │                                       │         │
└──────────────────────────────────┴──────────────────────────────────────┴─────────┘
```

- **In a ship:** hull %, height over the ground and how fast it changes, SCM or NAV, lights, gear,
  hydrogen, quantum fuel, decoys and noise. In a jump, where to, the time and the distance left
  stand where the height was.
- **On foot:** the same arrangement. Health where the hull is, oxygen where the height is, and the
  body where the ship is, filled from the feet up to its health and with the helmet on its head
  when it is on. Below: air, zone, crimes, food, drink, heart, temperature outside.
- **Actions in a ship (18):** SCM, NAV, power, engines, shields, weapons, gear, lights, VTOL,
  quantum, ATC, docking, decoupled, G-safe, limiter, doors, locks, ping. Each one says how it is
  when the telemetry knows it. Power, engines, shields and weapons are switched off only by holding
  0.6 s.
- **Actions on foot (20):** helmet, flashlight, visor, inventory and 16 gestures.
- **Mission:** the tracked contract with its objective and its time, all its objectives, and the
  other accepted contracts.
- **Warnings over the whole window**, whichever page is open; the buttons stay usable:

| Name | When | How |
| --- | --- | --- |
| TARGETED | RADR major for a quarter of a second | amber, 2 s; then only a frame |
| LOCKED | MISL on in any other way | red, steady |
| MISSILE | MISL major, blinking | red, blinking |

  RADR was red in 63 % of the one recorded fight, so TARGETED takes the whole window again only
  after 10 s without it; until then it is the frame. LOCKED takes in MISL's minor states too,
  because the overlay warns of them today and no warning must be lost.

- **Colours of the figures:** hull and health amber under 50 and red under 25, as Guty's. Food and
  drink by the game's own figures: amber from 15 down, red from 5. (The overlay says 30 today;
  it is not changed here.)
- **What is not known is said so:** a dash, or a button with no state. No figure stays on after its
  data is 3 s old. Without the game the page says that it is waiting for it; without the app, that
  it cannot reach the PC, and it comes back by itself.
- All its words are in English and its comments and names in the code too.

## 2. Where its data comes from

A new part of the app, `web`, beside telemetry, group, Game.log and overlay: it starts and stops
with its switch and POWER says why when it cannot. It needs none of the others to be on except
the telemetry.

- It listens to the frames that the app already publishes. **No second connection to the game.**
- Python turns each frame into the few values that the page shows; the page only draws them. What
  already has a meaning in `overlay/state.py` is asked there, not worked out again. But that
  tracker turns what is missing into zero and keeps the last vitals, so whether a figure is
  there, and how old it is, the part works out from the frame. In a message that is there, a value
  left out is a zero or a false; a message left out is not known.
- Sent as Server-Sent Events, at most ten times a second and only when something shown changed.
- The page gets only what it shows: never the balance, the player's name nor the passphrase.
- While a capture is played, the page shows it with a REPLAY mark and its buttons do nothing.

**From Game.log, two things** that the telemetry does not give: the helmet, and every accepted
contract with its objectives. On 2026-12-27 the user wanted nothing new from the log; this is the
exception they made the day after. Our `GameLogService` reads the file once and follows it, as
today; the two readers are Guty's, inside it. With the log switched off, or after a patch that
changes its lines, the helmet has no state and Mission shows the tracked contract alone.

How a contract ends in the log is known from one contract only: in the LIVE 5.0 logs of this PC
since 2026-12-19 there is one accepted, and its end is there twice (`MissionEnded` and
`EndMission`). Guty's evidence is mostly of 4.10. So the list of the others is cleared as well at the
main menu and when the game starts again, and the tracked contract is always the telemetry's.

## 3. The drawings, from the player's own game

The atlas already finds files inside `Data.p4k` and reads them when they are needed. It learns three
more, and none is ever written to git or sent anywhere but to the page:

- **The ships:** `UI/Textures/EA/VehicleIcons/VehicleIcon_<it>.dds`, joined with the longest name
  that the telemetry's `class_name` begins with. Their nose is at the right, and they are turned to look up; what goes on the ground is drawn from its side, and stays so. There is
  one for 186 of the 250 ships; the others get Guty's ship, which is drawn by him.
- **The icons:** vector drawings, for the 19 buttons that have one (the table below). SCM, NAV and
  the 16 gestures are words, as in Guty's; the visor keeps his icon.
- **The body:** the six `BodyFill_*` pieces of `Visor/Status`, which fit together as they are. The
  helmet on it is drawn by us.

The page paints them all in its own colours, as masks. Whatever is missing (no atlas yet, a patch, a
drawing without a match) shows Guty's own icon, and nothing waits for it.

| Button | Drawing | Button | Drawing |
| --- | --- | --- | --- |
| Power | `Engineering_Icon_ItemPowerPlant` | Decoupled | `icon_common_CPLD` |
| Engines | `Engineering_Icon_ItemThrusters` | G-safe | `icon_common_gforce_limiter` |
| Shields | `Engineering_Icon_ItemShieldGenerator` | Limiter | `icon_common_velocity_limiter` |
| Weapons | `icon_common_Weapons` | Doors | `icon_common_Doors` |
| Gear | `icon_common_landing_gear` | Locks | `icon_common_door_locked` |
| Lights | `icon_common_ship_headlight` | Ping | `icon_common_radar` |
| VTOL | `icon_common_VTOL` | Helmet | `icon_common_helmet` |
| Quantum | `icon_common_quantum` | Flashlight | `icon_common_light_normal` |
| ATC | `icon_services_ship_landing` | Inventory | `icon_common_backpack_small` |
| Docking | `icon-ship-to-ship` | | |

## 4. Who may come in

- **Off** until it is switched on in SETTINGS. The first time, Windows asks whether to let it through
  its firewall; SETTINGS says beforehand that the answer is yes, for private networks.
- **The address:** `http://192.168.1.20:8765`. SETTINGS shows it with a **QR code that has the code
  in it**: scanned, one is in.
- **A code of four digits**, made by the app and shown in SETTINGS, for whoever types the address.
  Each device is asked **once** and remembered. After five wrong ones nobody can try for 30 s.
- **NEW CODE** in SETTINGS changes it and puts every device out.
- **Without anybody noticing:** a press is taken only from our own page (its origin and its host are
  looked at), so another web page open in the same browser can neither press nor read. The server
  takes only the 38 buttons of the page. What cannot be undone (eject, self-destruct, emergency exit,
  jettison) is not among them.
- It is not encrypted. SETTINGS says so in one line: for the network at home, not for a public one.
- One touch is one action, never repeated: the developer terms of the game, §4.

## 5. SETTINGS

A section of its own, WEB PANEL:

| Setting | At first |
| --- | --- |
| Web panel | off |
| Address, QR code, code, NEW CODE | shown while it is on |
| Buttons act on the game | on; off, the panel only shows |
| Port (advanced) | 8765 |
| Touch screen | none; or one of this PC's screens |
| Keep the mouse out of it | off |

## 6. The touch screen of this PC

Guty's `ventana_edge.py`, which is what makes the panel usable on an Edge: the page opens in full
screen on the chosen screen, in Chrome or Edge, under a window of ours that is nearly invisible,
takes the touches and hands them to the page. So a touch never takes the focus from the game. With
"keep the mouse out", the pointer cannot enter that screen; Ctrl+Alt+B changes it.

Opening it does take the focus for a second or two. So it opens with the app when the game is not
running, or when the player clicks OPEN in SETTINGS; never by itself over a running game. If the
browser closes, SETTINGS says so and it stays closed.

Changed from his: the app opens and closes it, there are no black console windows, and Ctrl+Alt+B is
looked at in a poll, as the overlay's keys are, because the game does not let other programs'
hotkeys through. When the app ends, however it ends, the mouse is free.

## 7. The same words in the overlay

Today the overlay writes LOCK when somebody has one targeted, and MISSILE LOCK for anything of MISL.
Beside a panel that says LOCKED for a missile, that would mislead. So the overlay's status line says
LOCKED or MISSILE, as in section 1, and TGT takes the place of LOCK, in one's own block and in the
rows of the group in PVP. What the apps of a group tell each other does not change, so an older
version still understands it: a friend's row goes on saying MISSILE for both.

## 8. In what order

Each one is joined to main and can be used by itself.

1. The server, the page with its data and buttons, the code and SETTINGS; the overlay's words.
2. The drawings of the game.
3. The helmet and the contracts, from Game.log.
4. The touch screen.

## Checks

- With invented frames: every figure, every state of a button, the three warnings, the jump, on foot,
  old data, no data.
- The door: without the code, with wrong ones, from another origin, with another host name, an action
  that is not on the page, a press during a replay: all refused.
- The page in a real browser at 1280 x 360, 844 x 390 and 390 x 750, with pictures to look at.
- The packaged exe carries the page and serves it.
- **Only the game can say:** what RADR, and MISL steady and blinking, mean; that a touch does not
  take the focus; the helmet's lines, and how contracts end in the log. They go to `docs/live-session.md`.

## Left to the builder

How the modules are cut; how a device is remembered; how the QR code is made (a small pinned library will do); how the touches
get from the window to the page.

## Thanks

The page, the ship, the readers of the log and the touch window are gutiforall's. The commits that
bring them name him as co-author, the README thanks him, and the typeface goes with its licence
(Saira Extra Condensed, SIL OFL 1.1).
