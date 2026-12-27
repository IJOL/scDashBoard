# SDD ledger — plan: scDashBoard-worktrees\menu-state\docs\superpowers\plans\2026-12-21-menu-state-and-fixes.md
Spec: docs/superpowers/specs/2026-12-21-menu-state-and-fixes-design.md (approved by the user 2026-12-21)
Pre-flight: T3 -> T4: T3 produces PanelState.phase ("menu" | "loading" | "game"); T4's participant_status consumes S.phase — names match.
Pre-flight: T3 -> T4: T3's phases (lower case) and T4's status words MENU / LOADING (upper case, PHASE_STATUSES) are distinct names — no clash.
Pre-flight: T2 and T4 both edit status_page.py (T2 drops ME, T4 edits _refresh_group); T3 and T6 both edit overlay.py (_on_tick install vs _poll_grab) — separate functions, no interface shared.
Plan: Ruling: in STATUS > GROUP a MENU / LOADING row gets an empty hull track (0.0) — wxhud's bar column always draws its track and wxhud is not changed for this — cost if wrong: an empty bar reads as "hull 0" in the window's table for someone at the menu.
Task 1: complete (commits 4bd0495..23941f5, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_view_text.py tests/test_main_window.py tests/test_settings_page.py → all 3 files: FAILURES none)
Task 2: complete (commits 23941f5..cc76c50, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_status_page.py tests/test_main_window.py → all 2 files: FAILURES none)
Task 3: complete (commits cc76c50..bf007d8, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_overlay.py tests/test_overlay_grab.py tests/test_realtime.py tests/test_status_page.py → all 4 files: FAILURES none)
Task 4: Ruling: at the menu my shard is local_shard, so every peer shard showed amber ("not on my shard") in the overlay rows and in STATUS > GROUP (seen in the offscreen render after task 3) — my own shard counts for that comparison only in the game phase — cost if wrong: while loading into a shard the amber hint for a peer elsewhere shows only once in game.
Task 4: complete (commits bf007d8..f611a50, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_realtime.py tests/test_overlay.py tests/test_status_page.py → all 3 files: FAILURES none)
Task 5: complete (commits f611a50..d908c92, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_app_services.py tests/test_build.py tests/test_single_instance.py tests/test_updater.py → all 4 files: FAILURES none)
Task 6: Ruling: the NoKeys input fake in tests/test_overlay.py gains button() (always False) — the poll now reads the primary button on every tick, which the real Win32Input always offered — cost if wrong: none (test double only).
Task 6: complete (commits d908c92..ebd6f0a, tests: bash .superpowers/sdd/2026-12-21-menu-state-and-fixes/tf.sh tests/test_overlay_grab.py tests/test_overlay.py → all 2 files: FAILURES none)
Suite: 69/69 files: FAILURES none (run-suite.sh at ebd6f0a, before the final review)
Final: fixed a mode-button click became a drag on the next poll (and a refused capture dragged after a poll) — 'a click on the full/compact layout's mode button switches it and is not a drag' + 'a drag that could not take the mouse never starts, not even on the next poll' RED→GREEN (suite run after the fix pass)
Final: fixed a friend at the menu showed local_shard in amber (overlay full/compact, STATUS > GROUP) — 'at the menu no shard is broadcast', 'a v0.1.2 peer's local_shard is dropped on arrival', 'a friend at the menu (this version / v0.1.2) shows no local_shard on my full/compact overlay', 'a v0.1.2 friend at the menu has no local_shard in the GROUP table' RED→GREEN; README's menu paragraph made accurate (a few transition frames still carry the player)
Final: fixed (re-graded from minor: it contradicted the approved spec, 'the AC tag stays as it is') the AC tag was dropped next to LOADING — 'the AC tag stays next to LOADING too' RED→GREEN
Final: fixed (by the mode-button fix) a refused SetCapture no longer stops a drag on the next poll — 'a drag that could not take the mouse never starts, not even on the next poll' RED→GREEN
Final: minor (deferred): while grabbed at the menu or loading, the ½ / 1× button covers the end of LIVE · MENU (only while Ctrl+Alt is held)
Final: minor (deferred): while grabbed, the 15 ms tick also drives the redraw path, so overlay.refresh_hz no longer caps redraws during a grab (24 vs 10 redraws/s under fire, transient)
Final: minor (deferred): docs — the spec's table says the menu sends no actor (9 FRONT_END and 26 LOADING frames carry it); README's GROUP paragraph does not mention the MENU tag v0.1.2 peers still get; the drag paragraph does not say ½ / 1× still needs the window's click
Final: minor (deferred): mode_name() and GAME_MODES' full names are no longer used by the app (only tests)
Final: minor (deferred): Overlay._install_name is unguarded — a malformed game.installs would raise on every tick, a slow drive would stall the tick
Final: minor (deferred): unknown vitals are drawn as zeros in game (red 0, amber FOOD/DRINK) when the overlay starts inside the 1.3 s respawn gap
Final: minor (deferred): a press and the grab inside one un-grabbed poll interval (~96 ms) count as a new press
Final: minor (deferred): the phase → word mapping exists twice (panel PHASE_WORDS, payload PHASE_STATUS)
Final: Ruling: whether GetAsyncKeyState reads the button with Star Citizen in front is unverified — the user checks the drag over the game (Ctrl+Alt, press, drag); if it fails, log the poll's grab/pressed/dragging transitions next — cost if wrong: the drag still fails over the game
Final: Ruling: a click on the grabbed overlay may also reach the game as raw input — unchanged by this branch, out of scope — cost if wrong: a drag click can also click the game's menu under it
Final: Ruling: whether the explicit AppUserModelID alone gives the taskbar button the app icon — the user checks; a multi-size .ico is the next step if not — cost if wrong: the icon stays generic
Final: Ruling: the first-close tray balloon with an AUMID no shortcut registers is unchecked (showing a balloon is not allowed in tests) — the user checks by closing the window once — cost if wrong: the balloon may not show
Final: Ruling: a pin of the frozen exe made before may not group with the running window (new AUMID) — no pins known — cost if wrong: a pinned icon and a separate running button
Final: Ruling: the title (game_mode) and the overlay (game.state) can disagree for seconds around transitions (PU vs LIVE · LOADING) — the sources were chosen on purpose — cost if wrong: a brief mismatch
Final: Ruling: Arena Commander / Star Marine phases and deaths are unverified (no capture) — the phase follows game.state — cost if wrong: a wrong look in AC until a capture shows it
Final: Ruling: the empty bar track for MENU / LOADING rows in STATUS > GROUP stands (the plan's ruling, accepted by the user)
Final: Ruling: the ACTIONS tab (triggers) is plan 5, out of scope
Final: Ruling: whether the user's first failed drag included a button press is unknowable — the user checks again over the game
Suite after the fix pass: 69/69 files: FAILURES none
