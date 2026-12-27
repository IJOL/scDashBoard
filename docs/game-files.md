# What the game's own files know

The telemetry gives ids and bare numbers. The player's `Data.p4k` says what is behind each
of them. This is the map of it: what is where, how it joins with the telemetry, and what was
checked against real play. Read on LIVE 5.0.205.51942, 2026-12-27. No data of the game is
kept here: the tools below print it from the player's own copy.

## The tools

| What for | Command |
| --- | --- |
| What there is, by folder or by kind of file | `tools/pak/pak.py <install> folders 2`, `… types` |
| Find, read or take out any file | `… find <pattern>`, `… text <pattern>`, `… get <pattern> <folder>` |
| The kinds of record of the database, and any record whole | `tools/pak/datacore.py <install> kinds`, `… show <pattern>` |
| Everything worth looking at, in one page with a search | `tools/pak/review.py <install> <page.html>` |

The first two run with the app's own Python. `review.py` needs pillow too, in an environment
of its own, and takes half a minute. Its page is the game's: never in git nor on the internet.
Made again after a patch, it shows what the patch has changed.

`Data.p4k` is a ZIP64 of 1.4 million files, 155 GB. `Data/Game2.dcb`, the DataCore, is its
database: 122,846 records of 619 kinds, 357 MB unpacked, read in some three seconds.

## How it joins with the telemetry

| The telemetry gives | It is | And there one finds |
| --- | --- | --- |
| `tracked_contract.details.contract_id` | the `id` of a contract, or of one of its `subContracts`, in a `ContractGenerator` | reputation for each faction, the pool of blueprints and its chance, waves of ships and what they are, minutes planned, ranks, whether it is against the law |
| `vehicle.state.class_name` | an `EntityClassDefinition` | sides and points of the shield, decoys and noises it carries, fuel tanks, quantum drive, speeds, insurance: minutes and price |
| the start of that same `class_name` | `Data/UI/Textures/EA/VehicleIcons/VehicleIcon_<it>.dds` | a white silhouette seen from above: 186 of the 250 ships made for players |
| `weapons[].name`, without the number at its end | an `EntityClassDefinition` | its real name, size, damage, reach |
| `actor.state.location.hierarchy[].id` | a `StarMapObject` | its services (hospital, clinic, refinery, size of the hangars, shops), whose law it is under |
| the same, for a planet or a moon | `HarvestableProviderPreset.HPP_<id>` | what there is to mine, by ship, by vehicle and by hand, and how likely each one is |
| `jurisdiction.id` | a `Jurisdiction` | what it bans, its fines, for how long it takes a ship that is parked where it should not |
| `action_name` | an `<action>` of `Libs/Config/defaultProfile.xml` | its name in every language, what it does, the key it comes with |
| `vitals`, `environment` | `ActorStatusComponent.PlayerStatusPU` | at which figure the game itself calls it cold, hungry, poisoned or wounded |

### What was checked, and how

- **Contracts.** The five that the logs of 5.0 name were all found by their id, with the name
  that the game writes beside it. The id of the recorded telemetry is that of a sub-contract.
  The reputation and the blueprints are the same that a community list gives.
- **Ships.** Sides of the shield, decoys, noises and top speed are those of the two recorded.
- **Actions.** The 191 that the game offers to apps are all there with a name; 129 have it in
  Spanish too, and 51 come with a key.
- **The quantum fuel.** `quantum_fuel` is a share of the tank; the drive's
  `quantumFuelRequirement` is in SCU per Gm; the log's "fuel estimate" in millionths of an SCU.
  In the recorded jump the drive burnt 0.0211 SCU per Gm and the log's estimate was 0.0210.
- **The body's temperature, hunger, thirst and drugs** come from the table alone: not seen in
  play yet.

### What a lowered maximum of health means

A wound. Each one takes a share off the maximum: 5 % a light one, 10 to 13 a bad one, 13 to 20
a deadly one. They do not simply add up: with `p` their sum, what comes off is
`1.5 p / (1.5 + p)`. One light wound leaves 95.1613, and the recorded telemetry says 95.161285.
Backwards, `p = 1.5 q / (1.5 - q)`, where `q` is what is missing from the maximum.

### The ten warning lights

By the names of the sounds that the game's own screen plays for each
(`HC_HUD_Ship_Annunciator_Master_All`): PWR little power; WPN and THR guns and thrusters too
hot; SHLD shield down; COOL cooler failing; QDRV quantum drive failing; RADR radar warning;
PROX about to hit something; MISL a missile coming. HIT has no sound there.

## Where the app says otherwise today

- BODY on foot is amber under 35.5 or over 38.5 and red under 34 or over 40, which are human
  figures. The game's: cold under 35 and hot over 38, harm under 31 and over 42.
- INTOXICATED is one word for its three levels. The game has mild, intoxicated and overdosed,
  and with the third one passes out.
- FOOD and DRINK turn amber at 30 and never red. The game's: hungry and thirsty from 15 down,
  harm from 5.
- `ON FOOT - MAX HEALTH 95` can say WOUNDED.
- ACTIONS makes its names out of the ids.

## Mind these

- **A crafted part is not the one of the tables.** The quality of its materials moves its
  figures, by a fifth at most. The recorded drive goes at the speed of its model and burns 12 %
  less. So how far a tank takes one has to be learnt from the first jump.
- **The texts that the player sees may be others.** The game reads
  `<install>/Data/Localization/<language>/global.ini` before the archive's when it is there, and
  community lists that change titles are put in that place. Join by id, never by title.
- Some records are not in the game yet: `notForRelease` and `workInProgress` say it for the
  contracts. For the ships nothing says it.

## What is not there

- What a contract pays: nearly all say that the server works it out.
- The reputation that the player has, and what they wear.
- 4,387 files, all of `Data/Scripts`, are locked by their makers: what each shop sells, the
  equipment of the characters, the hulls part by part. They were left alone, and the tools do
  not open them.
- A silhouette of the newer ships. The voxels of each ship (`VehicleVoxel_*.vvg`) only have its
  body, without the wings, and do not serve for one.

## What the rest is

Models (100 GB, two thirds of it), textures, 122,792 sounds, 227 videos, the insides of ships
and stations (`.socpak`), missions and behaviours (`Libs/Subsumption`). And 4,088 drawings in
SVG: the marks of the map, the kinds of contract, the state of the body, the parts of a ship,
the ranks. `wx.svg` draws them as they are.
