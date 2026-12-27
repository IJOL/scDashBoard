# Review: branch `menu-state` (8f84c74..ebd6f0a)

Reviewed in four passes: state and payload; the panel; the overlay's grab and drag; the UI pages, gui.py, tests and README. I also ran probes. Every probe script and its output is in `scDashBoard\_archive\work\review-menu-state\`. Nothing in the repository was changed.

- Whole suite (`run-suite.sh`): **69/69 files, FAILURES none** (`suite\`).
- `probe_capture.py`: runs all 25,263 frames of `captures\session-02.jsonl` through the branch's `Tracker`, per frame and with the realtime bridge's 1 Hz sampling (`probe_capture.out.txt`).
- `probe_mode_button.py` and `probe_fix.py`: drive the drag with the fakes from `tests/test_overlay_grab.py` (`*.out.txt`).
- `render_menu_grab.py` → `menu-grab.png` and `render_peer_menu.py` → `peer-menu.png`: offscreen renders, written as PNG with zlib, no wx SaveFile.
- `probe_redraws.py`: redraw rate at the 96 ms interval vs the 15 ms tick, on capture frames (`probe_redraws.out.txt`).

### Strengths

- **Matches the plan.** All six tasks are in, one commit each. Commit messages are in English and carry the attribution line. The branch sits on `main` (8f84c74) and the worktree is clean.
- **The ledger rulings hold up:**
  - Comparing my own shard with the group's only in game fixes a real defect, caught from the render.
  - `NoKeys.button()` only touches a test double.
  - The empty track in STATUS > GROUP is accurate: wxhud's bar column always paints its track (`packages/wxhud/src/wxhud/table.py:892-900`).
- **The phase rule works on the whole 5.0 capture** (`probe_capture.out.txt`):
  - Main menu (1,656 + 13 + 386 frames) and loading (648 + 26 + 59 frames): never dead and never a red edge. They broadcast MENU or LOADING, draw no own block and show `PTU · MENU` / `PTU · LOADING`.
  - The 9 FRONT_END frames that still carry the actor (health 100) count as menu (Review Focus 2).
  - The real death (791 frames) is still PILOT DOWN with the red edge and DOWN. The 26 actor-less frames of the respawn gap stay dead.
  - With the 1 Hz bridge sampling the group sees MENU → LOADING → ON FOOT … DOWN → ON FOOT → LOADING → MENU.
- **The vitals cache follows the existing location cache.** It is cleared with the session on every `game.state` change, which closes Review Focus 3. It also keeps food, drink and on-foot/EVA through the respawn gap; before, these dropped to 0.
- **The polled drag needs no window message** (Review Focus 1). Start, follow and release come only from `button()`, `cursor()` and the window's own rect. One more benefit: per the SetCapture documentation, a window that is never in the foreground only gets captured mouse messages while the cursor is over it. The poll still follows a fast drag that outruns the window, whatever the real cause of the user's failure was.
- **Older peers keep working.** MENU and LOADING are plain strings, and a v0.1.2 client draws them DIM through its `STATUS_COLORS.get(status, DIM)` default without errors. The only cosmetic effects there are a repeated MENU tag and a health track.
- **Good tests.** A recording canvas with real GDI+ text widths checks what is drawn: texts with their colours, outline strokes, bar rectangles. The ledger has RED evidence for every task.
- **ME is removed cleanly.** No widgets, imports or constants are left behind (`Bar`, `overlay_tags`, `NO_DATA`, `mode_name` import).

### Issues

#### Critical (Must Fix)

None.

#### Important (Should Fix)

**1. A click on the mode button (½ / 1×) becomes a drag in the usual message order** (`src/helpers/overlay/overlay.py:406-407`, `:410-423`, `:445-448`).

- **What happens:**
  1. When the window's messages flow (desktop, VS Code, any app that does not keep the mouse), `WM_LBUTTONDOWN` is handled before the next `WM_TIMER`, because WM_TIMER is the lowest-priority message.
  2. `_on_mouse("down")` switches the layout. Nothing records that this press was handled.
  3. The next 15 ms poll sees the button down with `_pressed` still False, so it treats it as a new press and calls `_start_polled_drag()`.
  4. That function checks the cursor against the button rectangle of the **new** layout: full-layout x 794..828 vs compact 374..408. The click on the old button misses it, so a drag starts.
  5. Any hand movement during the click moves the panel and saves `overlay.position`.
- **Why it matters:** it contradicts Review Focus 5 ("the poll must never turn a click on it into a drag") and the spec ("the window messages keep working as today (the mode button click…)"). Before this branch, a mode click never moved the window. The plan's test (`tests/test_overlay_grab.py:467-472`) only covers the rare order where the poll sees the press first.
- **Evidence:** `probe_mode_button.out.txt`. In both layouts the click toggles the layout and then `dragging after the click's poll=True`. A 6 px / 3 px movement moves the window from `1000,600` to `1006,603` and saves `['1006,603']`. In the control case (poll first) the window does not drag.
- **Fix:** in `_on_mouse("down")`, mark the press as handled with `self._pressed = True`, at least right before `self._toggle_compact()`. `probe_fix.py` checked the variant that marks every "down" by monkeypatching:
  - the message-first mode click toggles with no drag and no save, in both layouts;
  - the polled drag with no message, the message drag followed by the poll, and "a late down keeps the polled drag's offset" still pass.

  Add the RED test first: a "down" message on the button, then `_on_tick()` with the button held and the cursor moved a few pixels, then expect no drag and no `overlay.position` saved.

**2. A friend at the menu shows `local_shard` in amber on everyone's overlay and in STATUS > GROUP** (`src/helpers/realtime/payload.py:117`, `src/helpers/overlay/panel.py:659-661`, `src/helpers/ui/status_page.py:419`).

- **What happens:** at the menu, and while loading back to it, the branch broadcasts `status: "MENU"` but still `shard: "local_shard"`. An in-game receiver compares it with its real shard and paints it amber, which means "on another shard". The compact row shows `local_sha...`.
- **Why it matters:** this is the signal the user asked to replace ("lo de local_shard (que es señal de que está en el menú)"). The README itself says (line 86) "the menu's `local_shard` is nobody's shard". The spec says nothing about a peer's shard, but someone at the menu showing as grey MENU next to an amber placeholder shard is not what a reasonable user expects, and the situation is common ("una situación habitual").
- **Why the tests miss it:** they model a menu peer with a real shard id (`tests/test_overlay.py:1096`, `tests/test_status_page.py:718`), not the shape the branch actually broadcasts.
- **Evidence:** `render_peer_menu.out.txt` shows `broadcast at the menu: {'status': 'MENU', 'shard': 'local_shard', …}` and `STATUS > GROUP shard cell: ('local_shard', 'AMBER')`. `peer-menu.png` shows the amber `local_shard` in the full and compact rows.
- **Fix:** do not draw a peer shard equal to `local_shard`, in `_row_end` and `_refresh_group`. This also covers v0.1.2 peers, which send DOWN + `local_shard`. Optionally also send `""` instead of `local_shard` in `player_state_payload`. Keep the real shard while loading into the PU: it says where the friend is going. Test it with the real round trip: `player_state_payload(Tracker().update(MENU_FRAME))` → `participant_from_envelope` → drawn with an in-game own state, expecting no `local_shard` text.

#### Minor (Nice to Have)

3. **While grabbed at the menu or loading, the mode button covers the phase tag** (`panel.py:815-827` vs `:604-609`).
   - With no own block, the button (x 794..828 / 374..408, y 6..26) sits over `· MENU` and hangs into the mission line, which starts at y 18.
   - `render_menu_grab.out.txt`: `LIVE · MENU` spans x 767..828. `menu-grab.png` shows "LIVE" and a fragment under the button.
   - It only happens while Ctrl+Alt is held. Fix: shift the tag left of the button while grabbed, or move the button when `own_block_height(S) == 0`.
4. **While grabbed, the 15 ms tick also drives the redraw path, so `overlay.refresh_hz` no longer caps redraws** (`overlay.py:309-353`, `:405`).
   - On a 23 s under-fire stretch of the capture: **10.2 redraws/s at the 96 ms interval vs 24.3/s at 15 ms**. On a nominal stretch: 3.3 vs 4.4.
   - It is transient (only while grabbed). Could be decoupled by redrawing only when `now - last_draw >= interval`.
5. **A refused SetCapture no longer stops a drag.** The next poll starts a polled drag (`probe_fix.out.txt`: `after the message=False, after the next poll=True`).
   - That behaviour is harmless now that the poll drives the drag. But the existing check "a drag that could not take the mouse never starts" (`tests/test_overlay_grab.py:397`) only passes because it looks before any tick.
   - Rename or extend that check. If item 1 is fixed by marking every "down", the old guarantee comes back.
6. **The AC tag is dropped next to LOADING too** (`panel.py:254`). A peer loading into Arena Commander shows LOADING without AC. The spec says "(the AC tag stays as it is)". The plan's test reads it as "AC stays with FLYING", so this is an ambiguity to settle, not a defect.
7. **Docs.**
   - README line 89 says the game "sends no player at all" at the menu and while loading. The capture has 9 FRONT_END and 26 LOADING frames with the actor, and the spec table's "absent" for loading has the same inaccuracy.
   - The README's GROUP paragraph (lines 133-135) no longer mentions the MENU tag that v0.1.2 peers still get.
   - The drag paragraph does not say that the ½ / 1× button still needs the window's click, so it may not respond over the game.
8. **`mode_name()` (`state.py:128`) and the full names in `GAME_MODES` are now unused by the app.** Only `tests/test_overlay.py:831-845` calls them. Keep them only if a planned view needs them.
9. **`Overlay._install_name` (`overlay.py:355-362`) is unguarded.**
   - It runs `GameEnvironment.active()`, which stats each install's Game.log, on the overlay's tick every 5 s. The window's tick already does the same.
   - A malformed `game.installs` would now raise on every live tick, before drawing, so the in-game overlay would freeze. A slow drive would stall the tick.
   - Low likelihood, because the config is app-managed. Consider a try/except, or one shared lookup.
10. **Unknown vitals are drawn as zeros in game** (`state.py:338`). An in-game frame without the actor before any actor was seen shows a red `0` health and amber FOOD/DRINK, with no PILOT DOWN. It is only reachable when the overlay starts inside the 1.3 s respawn gap, or with state-less frames, so it is rare.
11. **A press and the grab inside one un-grabbed poll interval (~96 ms) count as a new press** (`overlay.py:406`). This narrowly breaks "a button already held when the grab starts does not start a drag". Negligible.
12. **DRY: the phase → word mapping exists twice** (`panel.py:175` `PHASE_WORDS`, `payload.py:36` `PHASE_STATUS` with literal keys "menu"/"loading"). Harmless today, since the tests pin both.

### Declined to judge

- **Whether `GetAsyncKeyState(VK_LBUTTON)` reads the button while Star Citizen is in front with raw input.** Checking it needs the game. The spec's evidence (the grab cursor appeared) shows that the keys and the cursor read correctly, not the button. This is the user's check.
- **Whether a click on the grabbed overlay also reaches the game as raw input** (for example, firing). Needs the game, and this branch does not change it.
- **Whether the explicit AppUserModelID alone gives the taskbar button the app icon.** The spec leaves it to the user's check after the change.
- **Whether the first-close tray balloon still shows, and what its header says**, with an AUMID that no shortcut registers. Showing a balloon is not allowed here.
- **Pins of the frozen exe made before this change no longer grouping with the running window** (new AUMID). There is no evidence of such pins, and it is outside the spec.
- **The window subtitle (`game_mode`) and the overlay (`game.state`) disagreeing for seconds around transitions.** For example, during the 26 LOADING frames with SC_Default the title says "PU" while the overlay says `LIVE · LOADING`. The spec picked these sources on purpose.
- **Arena Commander and Star Marine phases and deaths.** There is no capture of them.
- **The empty bar track for MENU / LOADING rows in STATUS > GROUP.** It is the plan's ruling, and the user approved the plan with it.
- **The ACTIONS tab (triggers).** It is plan 5, out of scope by the spec.
- **Whether the user's first failure included a button press at all** ("muevo el ratón…"). This cannot be known from here; see the recommendations.

### Recommendations

1. **Fix items 1 and 2**, each RED → GREEN. Item 2's test should build the menu peer from the real broadcast, not from a hand-written row.
2. **When the user checks the drag over the game**, say explicitly: hold Ctrl+Alt, press the left button, drag. If it still fails, a debug log of the poll's transitions (grab, pressed, dragging) tells whether reading the button is the problem. The fallback then is a low-level mouse hook, which the spec rejected.
3. **When the user checks the taskbar icon**, also have them close the window once to see the tray balloon.
4. **Consider letting the poll handle the mode button too** (toggle on a polled press inside it that no message handled), so ½ / 1× works over the game like the drag. The "press handled" flag from item 1 is what would make that safe.

### Assessment

**Ready to merge?** With fixes

**Reasoning:** The six changes match the approved spec and plan. The full suite passes (69/69), and the phase logic behaves correctly on every frame of the 5.0 capture. Two small, testable issues remain:

- In the normal message order, a click on the mode button becomes a drag, which Review Focus 5 forbids.
- Friends at the menu show `local_shard` in amber, the very signal the user asked to replace.
