# The overlay's PVP mode — short design

**Why:** the user, 2026-12-25: "un modo al overlay con valores pve o pvp; el overlay
actual es pve; pvp quita lo de las misiones y añade más información sobre el estado
de las naves o los personajes del grupo". In a fight the mission is noise, and what
matters is who needs help: whose shield is gone on which side, who is out of
countermeasures, whose thrusters are hit, who is outside without air.

**Approved by the user on 2026-12-25**, with one line for each pilot, and knowing that
each app sends its group more of the player's telemetry than before.

## What it looks like

Drawn with the overlay's own code; every pilot is invented. The full layout, one
line for each pilot, 5 px shorter than today's overlay with the same pilots:

![PVP, one line for each pilot](assets/2026-12-25-overlay-pvp/pvp-one-line.png)

The compact layout:

![PVP, compact](assets/2026-12-25-overlay-pvp/pvp-compact.png)

## What changes from PVE

- **Out:** your mission line, the mission column, and the mission lines among the
  events at the bottom (accepted, new, done, paid). Kills, lost ships, hangars and
  "pilot down" stay.
- **In, for a pilot in a ship:**
  - the shield by sides, as in your own compass (front up, rear down); the side
    being hit turns red;
  - the hull as a number;
  - SCM or NAV: in NAV the shields are down;
  - speed, boost left, and countermeasures (decoys/noise), amber when they run low;
  - the systems in trouble, up to two: THR, WPN, PWR, SHLD, COOL, QDRV, with
    the same rule as your own alarms.
- **In, for a person:** health as a ring and a number; NO AIR; EVA; and, for who
  sits without flying, SEATED with what they do there (Gunner, Crew), where today it
  says ON FOOT.
- **A thin line of column names** above the pilots: a bare "6/2" says little.
- Your own block, the location line, the pilots' place, tags and shard stay. The
  compact layout has no room for those last three: it leaves them out.

## Switching

- `overlay.mode`: `pve` (today's overlay, the default) or `pvp`; in SETTINGS >
  OVERLAY as **Mode**, two buttons.
- While playing: hold Ctrl+Alt over the overlay, and beside the ½ / 1× button there
  is another one with the mode it changes to. Both layouts have both modes.

## The data has to travel

Today each app sends the group: ship, shields by side, hull, health, status, mission,
place, tags and shard. Mode, speed, boost, countermeasures, damaged systems, air and
seat stay on the player's PC. So:

- every app sends them too, once a second with the rest, whatever mode its own
  overlay is in: who reads decides. About 120 bytes more for each message;
- a pilot with an older version shows what there is, and the new columns empty; an
  older version ignores what it does not know;
- numbers and names from others are checked and cut as the rest of what they send.

This shares more of each player's telemetry. The SDK's terms (§5) ask to keep telemetry
on the player's device; on 2026-12-19 the user read that and chose to keep the group as
it is, and on 2026-12-25 confirmed that this piece adds to what is shared.

## Calls I made

- One line for each pilot, in the same order as now: rows that jump when somebody is
  hit are hard to read.
- The names and order of the columns; two damaged systems at most (four travel).
- Whoever is hit shows it for a second: that is how often the group hears.
- The STATUS tab of the window stays as it is, with the missions.

## Approaches considered

- **One line for each pilot (recommended)** or **two lines**, with the numbers of each
  side of the shield. Two lines read better one by one, but six pilots take 350 px
  instead of 260:

  ![PVP, two lines for each pilot](assets/2026-12-25-overlay-pvp/pvp-two-lines.png)

- **Without sending anything new:** only shields, hull, health and status, larger. No
  question of terms, and little more than today.
- **Changing by itself** when a fight starts: the overlay would change under the
  player's eyes in the worst moment. Not proposed.

## Not in this piece

Anything about the enemy: the game's telemetry says nothing of other ships. Distances
between pilots: it gives no positions. Weapons and ammunition on foot.

## Done when

Tests cover what is sent and what is accepted, both modes in both layouts, the switch
from SETTINGS and from the overlay, and a group with an older version. Then the user
sees it in a real fight, or with the realtime tester's invented pilots.

## Changed while building

Seen in the one real fight there is on record (2026-12-18) and in the final review:

- The column the drawings call DAMAGED is **ALARMS**: the game's lights are warnings,
  and SHLD is on whenever the shield is down.
- RADR is left out, as PROX: it was red on a ship that nobody had hit, and all through
  the fight it would have hidden the thrusters, which were damaged.
- RADR is not a damage light, though (2026-12-25, the user): it goes red when somebody
  has the ship targeted, and it stays red for the whole fight. So it travels on its
  own, as the combat part's **lock**, and the row says it: in PVP, the pilot they have
  targeted says **LOCK** in red where the status goes, while the status is one that says
  nothing worse — FLYING, LANDED or QUANTUM; any other status says more than that and
  stays, and nothing else of the row changes. On one's own block the light is written
  LOCK in both halves of its flash, and the others keep their names. In PVE the rows
  of the others stay as they are. An older version sends none of it: nobody has them
  targeted, that one knows.
- A side of the shield that is gone while its pilot is under fire is red and in pieces,
  as in one's own compass. Drawn faint, it was what one saw last.
