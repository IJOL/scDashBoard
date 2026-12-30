# The map of the system — design

**Why:** the user, 2026-12-30, after pressing *Locate me* in space and seeing nothing: "tenemos que tener mapas
estelares para poder usar el locate me, en el espacio".

**What they chose:** besides oneself, the planets, moons, stations and jump points with their distances: the group's
pilots, the jump under way, spots saved in space, and the mining bases and clusters.

## What there is

The game's own files have where each thing that goes round the star is, on the axes of `/showlocation` (once Pyro is
turned: `atlas.TURNED`): `<system>system.socpak`, one sheet each, with a name in the tables. LIVE 5.0.205: 175 in Pyro,
437 in Stanton (some 250 of them wrecks with no name) and 226 in Nyx. All of it lies within a million kilometres of one
plane, on a system of some 140 million across: seen from above little is lost.

## The data

A list more in the atlas, `space`: `[id, name, kind, system, x, y, z, english]` in metres from the star, as the files have it.

| Kind | What |
| --- | --- |
| `jump` | the jump points |
| `point` | the Lagrange points, where the rest stops are |
| `station` | what has a name of its own: Kareah, Covalex, Wikelo's, the transit points, Levski |
| `array` | the communication arrays |
| `base` | the mining and asteroid bases (RMB, RAB, QV...) |
| `cluster` | the asteroid clusters and the gas clouds |

The stations at the jump points and at the Lagrange points come by the game's own ids (`RR_JP_NyxPyro`, `RR_P2_L4`): what the
map says is Pyro Gateway and Checkmate, as the telemetry does. The ones that nobody keeps (`PYAM-...`) are left as their point.
A station may be far from its point, and the quantum drive leaves one at the point: Gaslight is 28,050 km from PYR5 L2, by the
file of the point and by the HUD of the user, who was there on 2026-12-30. So both are on the map.
The telemetry's places are found by id, and else by a name that only one has: there are seventy stations of two names in Nyx.

Planets and moons stay in `bodies`. What has no name is left out, but for Levski, whose sheet has none. An atlas without
the list serves as it is and is made again, as with the drawings.

## The map

- **The same band of the overlay.** On a planet it shows the planet; in space, the system. A button, `SYSTEM` or the
  planet's name, goes from one to the other.
- **Seen from above,** the star in its middle, with the planets' orbits as faint circles. Distances are in straight line.
- **It frames itself** round oneself and the jump's destination; else the whole system. The wheel, `−` and `+` and the drag
  are the planet map's, from the whole system down to a moon and its surroundings.
- **Names by steps,** so that it is not a wall of words: planets, jump points and stations always; Lagrange points and moons from
  nearer; bases, clusters and arrays are dots, with a name from nearer still or when picked.
- **Oneself:** the last `/showlocation`, with how old it is. On a planet, the planet. During a jump, along its line, by the distance
  that the telemetry gives.
- **The group's pilots,** where their own app says: at a body or at a place of the list. In the middle of nowhere nobody
  knows: they are in the list under "Not here", as today.
- **Spots saved in space:** the key saves there too, with the system. The line of the way says how far it is and gives no arrow:
  the telemetry's heading stays still in space, and a jump cannot be cut precisely enough to land there.
- **The system** is the telemetry's, for the same figures are a place in each of the three.

## Approaches

- **In the map there is** (chosen by the author for the user to see): one key, one place, one hand.
- **On the web panel alone:** more room, but it leaves out who has no second screen. It can come later, from the same data.
- **In three dimensions:** the user ruled 3D out in November, and the systems are flat.

## Not in this change

Routes, travel times and fuel; other systems than one's own; the web panel's map.

## To look at in the game

Whether Stanton is turned as Pyro is: one `/showlocation` there says it.
