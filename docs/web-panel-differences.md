# What the web panel does not say alike

The same thing was written several times in the web panel, and its copies had drifted apart. When it was put in one place
(2026-12-31, `superpowers/specs/2026-12-31-web-templates-design.md`) nothing was to look otherwise, so **these stayed as they
were**. Each one is a decision to take: which of the two is right. In the code they are where the table says, by a name.

| | What | Here | And there | In the code |
| --- | --- | --- | --- | --- |
| 1 | Hydrogen and quantum fuel under 5 % | amber, on the first page | red, on MY PANEL and on a monitor | `hydrogen`, `quantum`, with `plain` (`facts/ship.js`) |
| 2 | One's own decoys, with none left | amber, on the first page | red, on MY PANEL and on a monitor | `decoys`, with `plain` (`facts/ship.js`) |
| 3 | The decoys and the health of another pilot, when there is next to nothing | amber, on a phone's card | red, on a monitor | `decoys`, `health`, with `plain` (`facts/group.js`) |
| 4 | The noises of another pilot, when they run out | nothing, on a phone's card | amber, on a monitor | `card` (`parts/pilots.js`) |
| 5 | One's own decoys are low | under 6 | those of another pilot, under 9 | `decoys` in both |
| 6 | Being hurt | "Max 88 %", of oneself and in a line of the group | "Max health 88 %", on a card | `ceiling`, `body` |
| 7 | Nobody in the game | "Waiting for the game. Nobody is flying nor walking: a menu, or it is loading", on the first page | "Nobody in the game. A menu, or it is loading", on MY PANEL and on a monitor | `nobody` (`facts/words.js`) |
| 8 | No crimes | "None" | "No crimes", on a monitor | `ofPilot` (`pages/board.js`) |
| 9 | A gear of which nothing is known | a dash | "Moving", on the piece Flight | `flight` (`parts/pieces.js`) |
| 10 | No air to breathe, with the helmet off | "No helmet", on the first page | "No air", on MY PANEL and on a monitor | `ofPilot` (`pages/first.js`) |
| 11 | How bright a side of a shield is | a little less, on a phone's card | a little more, round the ship and in a monitor's list | `parts/shield.js` |
| 12 | The page that is open when one comes back | is remembered | LOCATIONS is not: one is on the first page | `REMEMBERED` (`parts/frame.js`) |
| 13 | An iPad lying down | 1180 wide or more: the page of a monitor | an iPad of 1080, or a mini: the page of a phone, enlarged | `DESK_W` (`parts/frame.js`) |

## What did change, for it was a fault

- On a phone, on foot, two thirds of the HELMET button did not answer.
- MY PANEL asked the PC for its layout without rest when the PC refused it.
- The clock of the contract on MY PANEL stood still until something else changed, and the pilot's drawing there was one state behind.
- On a phone, the row of squads jumped back when one of them was touched.
- On a monitor, oneself and what is said stood still while one organized the squads or looked at the groups; and the names in what is
  said kept the colour of the squad where each one had been.
- What LOCATIONS says took a state to show, and "Max 62 %" could stay in English after a jump.
- When the PC was lost while a button was held to switch something off, letting go of it could switch it on.
- The button that lets the mouse in says so when the PC does not take it. It said nothing.

It opens a little later than before, for it is 46 small files and not 12: a tenth of a second on a home network.
