# Final review: the overlay's zoom (`overlay-zoom`, 40bbdb2..8ec2f7f)

**Verdict: not ready yet; ready with fixes.** 1 Critical, 5 Important, 8 Minor.

The part that could have been dangerous, the window, its bitmap and the drawing, is solid. What is wrong is around it: the SETTINGS page, the places saved by older versions, and what happens when a monitor changes or a click does not move the mouse.

Everything was checked on copies under this folder (`tree` = the branch, `main-tree` = 40bbdb2). Probes are in `probes/`, their output in `out/`. Line numbers are the branch's. I also tried a fix for most findings on a third copy (`fixed`, diff in `notes/fixes.diff`): the probes then pass, and so does the whole suite except `tests/test_overlay_grab.py`, where one check pins finding 3a and finding 11 is still there. It is a sketch without tests of its own, not something to merge.

## Strengths

- **1× is what `main` draws.** The same scripted session through both trees' whole `Overlay` (two layouts, two modes, menu, loading, status panel, up to eight pilots, events): 1766 redraws, the same ticks, sizes and pixels, at scales 1, 1.25 and 1.5 (`p06`).
- **No leak and no drawing in freed memory.** 3000 changes of zoom and layout on a real window that is never shown: GDI objects, handles and memory flat; the old bitmap's memory is free and the canvas is on the new one (`p07`).
- **Every step is whole.** Eight pilots and an event, 8 steps × 2 layouts × 2 modes × 3 scales: the same words in the same places, nothing cut (`p19`).
- **No flicker.** 7500 random sessions with clicks, drags, monitors that come and go, and changes from SETTINGS: with nothing changing it is neither redrawn nor moved, it is always the size that fits, and the next start has it in the same place (`p14`; at each change of monitor I forced the redraw that finding 4 is about).
- **Drags are steady** while pilots join, the data comes and goes, a capture plays and SETTINGS changes the zoom, by message and by poll (`p16`).
- `place.py` holds the rules with no window in it, and size and place reach Windows in one call. The code is easy to follow.
- A quiet tick costs 7 to 10 µs instead of 3 to 4: nothing (`p12`). The GUIDE's figures for the cost are right (`p13`). The exe will carry `helpers.overlay.place` and the self-test passes (`p18`).

## Issues

### Critical

**1. SETTINGS grows a second zoom selector in the GAME section, and the real Zoom row stops following.**
`src/helpers/ui/settings_page.py:472` (`_show_choice`), against `:291` (`_segmented`).

- *What happens:* `_segmented` writes the unit after each choice (`2×`); `_show_choice` compares the control's options with labels without it (`2`). For the zoom they never match, so it takes the path that rebuilds a control, and that path always uses the slot of *Game in use* (`:479`).
- *When:* at every `refresh()`, which the window calls each time the SETTINGS tab is shown. Every player sees it the first time they open SETTINGS: `Game in use  AUTO LIVE PTU | 1× 1.25× … 4×`.
- *Also:* the Zoom row under OVERLAY keeps the value it was made with. With the overlay at 2× it says 1×, and clicking that 1× does nothing, because the control believes it is there already. So "SETTINGS follows the buttons" is false for the zoom.
- *Checked:* `p22`, and `p23` with the real `MainWindow._tab_changed`. See `out/settings-3-after-plus.png`.
- *Why the tests pass:* they ask `row.control`, which now points at the stray selector (`tests/test_settings_page.py:548`), not what is in the OVERLAY section.
- *Fix:* build the labels in one function used by both. Test it by walking the page: one selector in *Game in use*, and the one inside the OVERLAY section follows.

### Important

**2. A place saved by an older version jumps to the other monitor at the first start.**
`src/helpers/overlay/overlay.py:271` (`_monitor`), through `Hold.inside`.

- *What happens:* for a place saved as `x,y`, the monitor is the one that has the top left *pixel*, and the overlay is then pushed whole into it. `main` only kept it on the virtual screen, so an overlay dropped at the left edge of the second monitor can easily start a few pixels over the first.
- *Checked:* `p02`, with this PC's two monitors and three other arrangements, and `p26` on this PC's. Saved at `2559,300`, with all but one column on the second monitor, it starts at `1720,300`, on the first one, over the game. On a single monitor nothing moves (3922 places tried).
- *Why it matters:* it is the jump that the design promises not to make, and this PC has two monitors.
- *Fix:* for a hold without a corner, ask for the monitor that has the middle of the panel, as a drop already does. It then moves by the few pixels that were over the edge.

**3. An old place gets its corner at the wrong moment, and the original is overwritten.**
`src/helpers/overlay/overlay.py:283-288`, called from `:341` and `:606`.

- *a) The first zoom or change of layout with the game closed.* The corner is taken from the short status panel (44 px). In the lower half of the screen that is its bottom, and the live panel later hangs from there. Placed at `1720,1132`, it is saved as `2560,1176,br` instead of `2560,1313,br`: with two pilots the overlay is 137 px higher in the game than where the player had it. Trying the new buttons on the desktop before playing is the natural thing to do.
- *b) A monitor that sleeps or changes for a moment.* If the zoom has to shrink, that counts as a zoom too. With `1500,900` at 2×, if Windows sees the monitor as 1024 × 768 for a moment, `1024,768,br` is saved and the overlay ends at the left of the screen for good. It needs an `x,y` place with a zoom above 1×: typed in SETTINGS › Position, or a zoom chosen while the overlay was off.
- *Checked:* `p15`.
- *Why it matters:* the old place is lost the first time, so a later version cannot repair it.
- *Fix:* convert only when the player's own choice changed, not when the monitor did, and only while the live panel shows; until then keep the top left. The check "and saves the corner that holds it from now on" (`tests/test_overlay_grab.py`) pins the conversion on the status panel and would change.

**4. A still panel stays off the screen when its monitor goes or shrinks.**
`src/helpers/overlay/overlay.py:436` and `:468` (the two early returns).

- *What happens:* the place is only worked out when something is redrawn. With the game closed, at the main menu, or standing still, nothing is. Unplug the monitor, or let the game change the resolution, and the overlay is left outside every screen; Ctrl+Alt cannot reach it either.
- *Checked:* `p01`: 0 % of it on a screen after 50 ticks, in all eight cases. It comes back at the next redraw, whatever causes it. Whether Windows moves the window itself in the meantime I could not test.
- *Why it matters:* with the game closed the status may not change for hours. It is not a regression: `main` never brings it back (read only).
- *Fix:* keep the monitor of the last `_present`, and forget `_drawn` when `_monitor()` gives another one. The tick already asks for the monitor.

**5. A click without moving the mouse drags the overlay and saves a new place.**
`src/helpers/overlay/overlay.py:556` (`_follow_cursor`) and `:597` (`_end_drag`).

- *What happens:* after `+` the overlay is held under the mouse, partly outside the screen. A click beside the buttons starts a drag; the first poll pushes the window inside the screen, and as the *window* moved, the drop saves it.
- *When:* at the default place in the full layout, after one click on `+` with one monitor, and after two on this PC. `auto` is replaced by a place at the edge, `2560,1440,br` from 1.5× on: the 24 px margin is gone and the overlay sits over the taskbar, also after letting go.
- *Also* without the buttons: the mouse button held still while the panel grows at the bottom of the screen.
- *Checked:* `p05`, `p25`, and `p14` (11 times in 2000 sessions).
- *Why it matters:* it is a drag that the player did not make, and it undoes review item 45 ("a click without moving still writes `overlay.position`").
- *Fix:* remember the cursor at the press; until it moves, neither move the window, nor save, nor let go of the button's pin.

**6. Windows' own scale never reaches the overlay.**
`src/helpers/overlay/overlay.py:254`.

- *What happens:* `wx.Display` has no `GetContentScaleFactor` in wxPython 4.4.0, the version that is pinned; it is `GetScaleFactor`. The `except Exception: pass` hides the error, so the scale is always 1. It has been so since the first overlay (b0a5efc), in `main` too.
- *Checked:* `p03` (the real `wx.Display`) and `p04`: with a display at 150 % that has only wx's real names, the overlay is 840 px wide, not 1260. The tests' display has the method that wx lacks (`tests/test_overlay_place.py:144`).
- *Why it matters:* the design, the GUIDE ("over Windows' own scale") and the plan's focus 4 rest on it. What fits is still right, because it is counted in real pixels, and the player can raise the zoom. Nothing changes on this PC: both monitors are at 100 %.
- *Fix:* it needs a decision from the user. With the right name, whoever has Windows at 125 % or more will see a larger overlay at 1× after the update. Otherwise, take the promise out of the texts. Either way, make the test's display refuse names that wx does not have.

### Minor

**7. Before the first click, the buttons can slide from under the mouse.** `overlay.py:290-303`. Held by a bottom corner, the overlay's top moves when a pilot leaves (21 px × zoom) or the data stops (176 px at 1× with three pilots). The mouse is then outside, the grab ends and the click goes to the game (`p10`). In `main` the top never moved. It has to happen in the second between reaching the button and clicking, hence Minor. Fix: hold the top where it is from the moment Ctrl+Alt grabs it, as the pin does after a click.

**8. The outermost pixel of a button loses it.** `overlay.py:318`. By rounding, after a click on a button's edge the mouse may be one pixel outside: 1142 of 132,953 clicks, most of them aimed at the edges on purpose (`p09`). The next click then starts a drag, or does nothing. Fix: keep the point inside the button's pixels.

**9. With more than eight pilots it floats above its corner.** `overlay.py:295`. The bitmap has room for eight and `main` already cut the rest, but the place now counts them all: with 12 there are 85 px of air at 1× and 253 at 3× (`p16`). The open channel has no limit. Fix: cap both heights in `_present` at `HMAX`.

**10. If Windows refuses the large bitmap at the start, there is no overlay.** `overlay.py:195`. While it runs it stays at the size it had, as designed; at the start `show()` raises and the part stays off, and choosing a smaller zoom in SETTINGS does not start it (`p08`). Very unlikely. Fix: try 1× and log it.

**11. The suite is not green when its output goes to a file.** `tests/test_overlay_grab.py:16` and `:562`. The check prints the overlay's words, which now include `−`; without `PYTHONIOENCODING` that raises and the last 38 checks never run: 92/93, where `main` passes 91/91 in the same conditions (`out/suite.txt`, `out/suite-main.txt`). With UTF-8 it passes. The runner began to clear that variable while I was reviewing, which is probably why the author saw 93/93. No effect on the player. Fix: print it in ASCII, as the two new test files do.

**12. Changing the layout from SETTINGS does not give an old place its corner.** `overlay.py:259-265`. SETTINGS starts the overlay again and `x,y` stays, so the compact panel is at the left of where the button would leave it: `1500,900` against `1920,936` (`p24`). The design and the GUIDE say "or change the layout". Fix the sentence or the behaviour.

**13. A zoom written by hand shows wrong in SETTINGS.** `settings_page.py:154-160`. `1.4` is drawn at 1.25× and `100` at the largest, but SETTINGS shows 1×; the text `"2"` is drawn at 1× and shows 2×. `NaN` makes the page read everything again four times a second. Nothing raises (`p17`, `p20`). Fix: index by `zoom_of(value)`.

**14. A config write sits between freeing the old bitmap and giving the canvas the new one.** `overlay.py:336-342`. If it raised, the canvas would keep pointing at freed memory; today the next tick repairs it before drawing (`p24`). Fix: call `_hold_corner()` before `resize`.

## What the chat will meet

`place.top_left` does what its plan counts on: the window goes up just enough for the 91 px, comes back, and nothing is saved (`p21`). Four things to know:

- `_present` takes one height, and `_rows` gives the buttons their place. In a panel of one line with messages they would be drawn 2 px from the top and clicked at 6. Keep the panel's height apart from the chat's.
- `_held_rect` uses the window's place now. While the chat has pushed the overlay up, an old place would be saved too high (47 px in the probe).
- `_fitting` does not count the 91 px. In the fullest case the compact layout misses by 8 px at 4× on 1440 and by 6 at 3× on 1080. Counting them would take that zoom away from the player.
- `HMAX` is in `show` (twice), `_refit` and `_fitting`.

## Declined to judge

- **Monitors with different scales:** both are at 100 % here. The overlay uses one scale for all, as `main` does.
- **`auto` after the resolution changes for good:** its corner is worked out at the start only. It stays visible, as in `main`, and switching the overlay off and on fixes it.
- **15 px × zoom of air at the bottom edge:** the author's ruling, and the design says an event must move nothing.
- **Part of a large overlay outside the screen while adjusting:** the author's ruling. At 3× in the default corner that includes `COMPACT`, until Ctrl+Alt goes up.
- **At the very bottom edge, with the game closed, the status panel may be behind the taskbar:** approved ("down to the very edge"), and I could not look without showing a window.
- **The first tenth of a second:** the window waits at its corner's point, empty and click-through.
- **On a screen narrower than 840 px the buttons are outside:** as in `main`.
- **Redraws while grabbed go up to the poll's rate:** as in `main`; it costs more at 3×.
- **AltGr over a larger overlay grabs it more often:** the GUIDE says what happens.
- **A bit of the shield bars shows at the left of the compact buttons:** it is in the approved drawing.
- **GDI+ refusing a surface goes unnoticed:** as in `main`, and it only wraps memory that Windows has already given.
- **What Windows spends with it over the game:** left for the user, as the design says.

## The author's rulings

- **The first zoom of an `x,y` place saves its corner, "cost if wrong: none":** I disagree with the cost. The old place is overwritten and cannot be recovered: finding 3.
- **The clicked button stays under the mouse:** the right choice, better than the original text. Its cost is more than part of the overlay being outside for a moment: finding 5.
- The bitmap of the full layout for both, and the event's line always counted: I agree.

## Assessment

**Ready to merge? With fixes.** Finding 1 has to go in before anything else: it is a small fix, but every player would see it. Findings 2 to 5 should go in with it, because they decide where players' overlays end up after the update, and finding 3 cannot be undone later. Finding 6 needs a word from the user. The Minor ones can wait, except 11 if the suite is the gate. The rest of the branch is sound and I would not change its structure.
