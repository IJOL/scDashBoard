# Final review: the overlay's PVP mode

Branch `overlay-pvp` at 49714e1, base `main` 815a0f2. Reviewed on 2026-12-25, read-only.

**Verdict: ready to merge with fixes.** 0 Critical, 2 Important, 10 Minor.

PVE is untouched and nothing a peer sends can break the app. What needs work is what PVP says in the worst moment of a
fight: a shield that is gone is hard to see and can be told on the wrong side, and the DAMAGED column lists systems that
are not damaged. Both fixes are small. I tried them on a copy of the tree: `out/fixes.diff`.

Paths below are relative to the worktree. Probes, their output and the pictures are in this folder: `probes/`, `out/`, `pics/`.

## Strengths

- **PVE is exactly `main`'s.** 800 random drawings at scales 1, 1.25, 1.5 and 2, 400 heights, 3,000 redraw decisions and
  1,500 ticks of the overlay's own loop: no pixel and no decision differs, with `overlay.mode` at `pve`, missing or
  garbage. Grabbed, only the buttons' corner changes. (`p04`, `p15`)
- **A peer cannot hurt it.** 6,000 nonsense messages through JSON, the checks and both modes and layouts: no exception and
  nothing outside its column. The slowest took 0.7 ms to receive. Eight hostile peers cost less to draw in PVP than in PVE.
  (`p05`, `p22`)
- **The switch is right.** Every order in which Windows can deliver the message and the polls, for two presses in a row
  (387,504 pairs, both layouts, with and without live data): one press does its thing once, and the drag still works. (`p09`)
- **Mixed versions work both ways**, back to v0.1.1. (`p13`)
- **Nothing new leaves** at the menu, while loading, when down or during a replay. Messages grow by 87 bytes on average,
  152 at most. (`p12`)
- Seats, deaths and respawns are followed correctly, in the real capture and step by step. (`p18`)
- The tests read what is drawn instead of pixels, and one of them ties every key of the payload to a word in SETTINGS. The
  whole suite passes: 91 of 91 files.

## Issues

### Critical

None.

### Important

**1. A side of the shield that is gone is the faintest thing in the row, and the side said to be hit blinks off or is the wrong one.**
`src/helpers/overlay/pvp.py:87` and `118-123`; `src/helpers/realtime/payload.py:247`

What goes wrong, in three parts:

- **It is not marked.** A side with nothing left is drawn as a dim cyan trace. PVE paints that same side in pulsing red when
  the pilot is under fire (`panel.py:716-718`), and so does one's own compass. `_pilot` receives `alert` and `gone` from
  `_row_start` and throws them away. A ship whose only shield is gone looks like a ship without shields, only dimmer.
- **The red of "being hit" goes off every other second.** A side at zero has nothing left to lose, so the tracker marks it
  again only every 2 s (`state.py:506-509`), while the payload tells it only during the first second.
- **It can be the wrong side.** That mark is a guess: always the first gone side in the order front, rear, left, right. With
  the front already gone and the left going down, the group hears "left" while it drops and then "front", every other
  second, for as long as the left is being hit.

How I checked it:

- Drawn side by side: `pics/gone/gone-pvp.png` and `gone-pve.png`.
- In the real capture, with the shield gone, in SCM and under fire, 28 of 61 messages say that no side is being hit
  (`p03`). `pics/realrows/real-rows.png` shows consecutive seconds going red, grey, red, grey; `real-rows-pve.png` is steady red.
- The wrong side comes from an invented sequence through the bridge's own `_own_envelope` (`p20`).

Why it matters: "whose shield is gone on which side" is the first reason the design gives for this mode. When a friend most
needs help, PVP tells less than PVE.

Fix:

- Pass `alert or gone` to `_compass`, and draw in red a side at 0.02 or less, as PVE does.
- Send `hit` only for a side that still has shield. Check the index too: `hit_face` can outlive a change of ship.
- Leave `state.py` as it is, because one's own block in PVE uses it.

Tests to add: UNDER FIRE with faces (0, 1, 1, 1) and no `hit` has a red front, and the same with a single shield; FLYING in
NAV with every side at zero has no red; the front-then-left sequence never says "front".

**2. DAMAGED lists systems that are not damaged, and RADR hides the one that is.**
`src/helpers/overlay/pvp.py:42` and `47`; `src/helpers/realtime/payload.py:216`, `240` and `282`

What goes wrong: the column shows the game's warning lights, and they do not mean damage. In the only real flight the
project has (`captures/session-02.jsonl`, one ship):

- RADR is red in 9,831 of the 15,539 frames in the ship (63 %). It first goes red 127 s before the first shot, with the hull
  at 100 %.
- SHLD is red whenever the shield is at zero, also for 8 s just after taking the pilot's seat, long before the fight.
- THR came on during the fight and stayed. In 1,847 of the 7,297 frames it was on (25 %), SHLD and RADR took the two places
  and THR was not shown.

The SDK calls them "the ten warning-panel systems". I do not know what the game means by RADR; it is not damage to the ship.

How I checked it: `p02` and `p03` over the capture, with counts only. `pics/realrows/real-rows.png` has the real rows.

Why it matters: in SCM nearly every friend would have a red chip under DAMAGED with the ship whole. The column stops meaning
anything, and it hides the alarm that matters. It is one flight and one ship, so look at it again in the live session.

Fix:

- Name the column ALARMS in both layouts, and change the same word in `README.md:53`, `128` and `231`, `docs/GUIDE.md:137`
  and `settings_page.py:59`. DAMAGED is in the drawing the user approved, so tell him.
- Put RADR after everything else, minor alarms included, in both sorts; or leave it out, as PROX is.

Test to add: SHLD red, RADR red and THR amber show SHLD and THR.

### Minor

**3. The hull's number can stay behind.** `panel.py:475`, `pvp.py:72`. PVP writes the hull as a number, but `Changes` still
rounds it to PVE's 42 steps. Going down one point a second, 58 of 101 values end with another number on screen, by 2 at most,
and 3 with another colour (75 shows as 77 in green). It happens only while nobody is under fire and nothing else redraws
(`p07`). Fix: add the hull as written, and its colour, to `signature`.

**4. The compact layout redraws for speeds it does not show.** `pvp.py:79`, `panel.py:491`. With eight pilots in flight and
the reader on foot, 472 of 473 redraws in a minute give the very same picture (`p06`). It costs 0.7 % of a core, so nobody
will notice, but it is point 5 of the plan's review focus and `README.md:238` says otherwise. Fix: tell `signature` the
layout, and leave speed and boost out in the compact one.

**5. The health is said to go only "on foot", and it always goes.** `settings_page.py:59`, `README.md:231`. A pilot in a ship
sends it too (`p22`). `main` already sent it, without saying so. The line under the switch itself (`settings_schema.py:114`)
says nothing of health, air, EVA or seat. Fix: move "health" to what is always sent, and name the person in the switch's line.

**6. The README's picture of SETTINGS shows the old sentence.** `docs/images/window-settings.png`, `README.md:151`. It still
reads "Sends to the group your ship, status, hull, mission, location, shard and tags", which is less than what goes now.
Fix: draw it again.

**7. In the smallest window the two lines about what is sent lose their end.** `settings_page.py:58-59`. At 560 px "shard and
tags" and "health, air, EVA and seat" are cut (`pics/settings/settings-558.png`). `main` cut its line too, but what it lost
was the condition, not the data. Fix: three shorter lines, of 514 px at most.

**8. A mode written in capitals shows PVP in SETTINGS and draws PVE.** `overlay.py:374`, `settings_page.py:146-152`. SETTINGS
matches in any letter case and the overlay does not (`p11`). Clicking PVP then does nothing, because it already looks chosen.
It takes a hand edit of `config.json`. Fix: compare in lower case, as the plan asked.

**9. SETTINGS does not follow the overlay's button while it is on screen.** `overlay.py:451`, `settings_page.py:480`. After
switching on the overlay, SETTINGS keeps the old choice, and a click on it does nothing until the tab is opened again
(`p19`). The layout's switch has the same gap in `main`. Fix: read `overlay.mode` and `overlay.compact` again on the window's tick.

**10. The invented pilots in NAV have their shields up.** `tools/realtime_tester.py:121`, `docs/images/overlay-pvp.png`. In the
real capture the shield is at zero in 5,614 of 5,765 NAV frames. The README's NAV pilot also has an amber SHLD, which
`alarms()` never lets out (`panel.py:149`). The user will judge the mode with these pilots. Fix: faces at zero in NAV and in
quantum, and another alarm in the picture.

**11. At the menu without a group, a click on the lower 4 px of PVP lets the overlay go.** `panel.py:848-853`. The panel shrinks
from 40 to 21 px and the cursor is left outside (`p21`). Harmless. Fix, if any: draw the PVE button as high as PVP's in that case.

**12. Two loose ends** (read only). The list of settings at the top of `overlay.py` (43-50) has no `overlay.mode`, and lines
27-30 speak of one button. `gui.py:134`, the build's self-test, does not import `helpers.overlay.pvp`, which is only imported
when PVP is drawn. A module finder does find it (`p16`), so the exe should carry it. Fix: add both.

## The fixes I tried

`out/fixes.diff`, on my own copy, covers the code of issues 1 to 4, in four files (not the words in the documents). With it:

- 90 of 91 test files pass. The one left has two checks that pin the word DAMAGED.
- PVE is still identical to `main`.
- The hull is always right, and the compact layout redraws once instead of 473 times.
- The real rows read as they should: `pics/realrows-fix/real-rows.png`.

It is there to prove the fixes, not to be merged as it is.

## The author's rulings I disagree with

- **Task 3, `overlay.mode` only in lower case.** The reason given is wrong: SETTINGS shows PVP for a "PVP" typed by hand, not
  PVE. The ruling creates the disagreement it wanted to avoid (issue 8).
- **Task 1, the seven alarms that travel.** Leaving PROX out is right. RADR belongs with it, or last (issue 2).
- **Task 4, "SETTINGS now says all that goes to the group".** Nearly: the health is told as sent on foot only (issue 5). The
  test passes because it looks for the word, not for when it applies.

I agree with the others.

## Declined to judge

- What the game sends for a gunner, and whether a vehicle comes with it: no capture has one.
- What RADR means to the game: neither the SDK nor the capture says.
- A ship in STEALTH shows no mode: the tracker knows only SCM and NAV, in `main` too.
- A vehicle without a health source would show a hull of 0 in red: `main` sends 0 as well, and the capture has none.
- Shields with two sides (front and back): PVP draws them right. One's own compass shows only the front, as in `main`.
- AC, ARM and CS together touch the shard, and more than eight pilots do not fit: both are `main`'s, the same in PVE.
- The AC tag is not among what `Changes` watches: the same in `main`.
- A window message that arrives after the poll saw the release would switch twice: Windows delivers input before timers, so
  it should not happen. I did not try it with a real window, which would have to be shown.
- A speed of NaN or infinity from the game would raise in `payload.py:243` and make the group reconnect: none in 25,263 real
  frames, and `main`'s overlay fails on it too.
- With the game closed the last frame keeps being sent: `main`'s behaviour.
- Stacked accents that climb out of the row: other scripts are out of scope by the user's decision.
- Supabase's limits: the number of messages does not change and the largest is 708 bytes. I remember 256 KB as the free
  plan's limit and could not check it without the internet.
- The SDK's terms on sharing telemetry: the user decided.
- The ship column is empty on foot, where the approved drawing had a dash: PVE leaves it empty too.
- The boost turns amber at 35 % here and at 30 % in one's own block: the approved drawing says 35.
- Quantum guessed from NAV, a red THR and standing still: `main`'s rule, and the payload follows it.

## Assessment

**Ready to merge? With fixes.** The risky parts (PVE, hostile peers, the switch, mixed versions) hold under heavy testing.
Issues 1 and 2 should be fixed first, because they mislead in the fight this mode is made for. Issues 3 to 6 are a few lines
each and worth taking in the same pass; the rest can wait.
