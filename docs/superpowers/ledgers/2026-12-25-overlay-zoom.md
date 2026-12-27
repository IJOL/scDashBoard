# SDD ledger — plan: docs/superpowers/plans/2026-12-25-overlay-zoom.md
Pre-flight: T1 gives place.STEPS, zoom_of, step, fitting and Win32Input.monitor; T2 adds Hold, parse, nearest, top_left to the same module and uses monitor — match.
Pre-flight: T1 gives LayeredWindow.resize; T2 adds present(at=); both change that class, not the same lines — match.
Pre-flight: T1 makes Overlay._scale = Windows' scale x the zoom that fits; T3's clicks use _scale — match.
Pre-flight: T3 changes the width of mode_button_rect, which tests/test_overlay_grab.py reads through the function — match.
Task 1: complete (commits 3c366b5..8571dd9, tests: bash -c 'export PYTHONDONTWRITEBYTECODE=1; for f in test_overlay test_overlay_grab test_overlay_pvp test_settings_model test_settings_page test_overlay_zoom; do l=$(scDashBoard/.venv/Scripts/python.exe -B tests/$f.py 2>/dev/null | tail -1); echo "$f: $l"; [ "$l" = "FAILURES: none" ] || exit 1; done' → test_overlay_zoom: FAILURES: none)
Task 2: complete (commits 9492b7a..5398fb0, tests: bash -c 'export PYTHONDONTWRITEBYTECODE=1; for f in test_overlay test_overlay_grab test_overlay_pvp test_overlay_zoom test_overlay_place; do l=$(scDashBoard/.venv/Scripts/python.exe -B tests/$f.py 2>/dev/null | tail -1); echo "$f: $l"; [ "$l" = "FAILURES: none" ] || exit 1; done' → test_overlay_place: FAILURES: none)
Task 1: Ruling: the bitmap is always the full layout's, also in the compact one — changing the layout then needs no other bitmap — cost if wrong: 16 MB at 4x.
Task 2: Ruling: what the corner holds ends at the monitor's edge with the event's line counted, so without an event there are 15 px of air (times the zoom) — an event must move nothing — cost if wrong: a small gap at the very edge.
Task 2: Ruling: the first zoom or change of layout of a place saved as `x,y` saves its corner; with a place that has one, or auto, nothing is saved — cost if wrong: none.
Task 3: Ruling: instead of "a second click without moving the mouse repeats the step", the clicked button stays under the mouse till Ctrl+Alt goes up — with `−` the overlay shrank away from the mouse and the next click would have gone to the game — cost if wrong: while adjusting, part of a large overlay may be out of the screen for a moment.
Task 3: complete (commits 5398fb0..03bb8c4, tests: bash -c 'export PYTHONDONTWRITEBYTECODE=1; for f in test_overlay_zoom test_overlay_place test_overlay_grab test_settings_page test_main_window; do l=$(scDashBoard/.venv/Scripts/python.exe -B tests/$f.py 2>/dev/null | tail -1); echo "$f: $l"; [ "$l" = "FAILURES: none" ] || exit 1; done' → test_main_window: FAILURES: none)
Task 4: complete (commits 03bb8c4..8ec2f7f, tests: bash -c '[ "$(tail -1 scDashBoard/_archive/work/zoom/suite-2.txt | cut -c1-28)" = "93/93 files: FAILURES none (" ] && echo "whole suite 93/93"' → whole suite 93/93)
Final review: fresh reviewer (opus), report in _archive/work/review-zoom/REPORT.md: 1 critical, 5 important, 8 minor. Each checked against the code before touching it.
Final: fixed a second zoom selector in SETTINGS each time it is shown, and the real one not following — "shown again, each section has the selectors it had", "a 3 written 3.0 is the same", "on the screen, the mode, the zoom and the layout follow the overlay" RED→GREEN
Final: fixed an old `x,y` place going to the neighbouring screen — "an old place some pixels over the edge between two screens", "compact against the right edge of its screen..." RED→GREEN
Final: fixed an old place taking the corner of the status panel or of the main menu's (the reviewer saw the first; the second is mine) — "the first zoom ... holds an old place by the corner of the game's panel" RED→GREEN
Final: fixed a still panel left outside every screen — "its screen is unplugged under a panel that is still" RED→GREEN
Final: fixed a click beside the buttons that dragged and saved — "a click beside the buttons moves nothing and saves nothing" RED→GREEN
Final: fixed Windows' own scale never read — "Windows at 150% and 1x: both count" RED→GREEN
Final: fixed (it blocked the suite) the grab's checks in a plain console; suite 93/93 with no PYTHONIOENCODING.
Final: suite 93/93; mutants 19/20 and, after one more check, 22/22; the reviewer's 26 probes on the fixed tree: 7500 random sessions with no rule broken, at 1x the same pixels as main in its 1766 redraws at three scales, 3000 changes on a real window leave nothing; whole app: all good; exe built, self-test ok.
Final: Ruling: Windows' own scale is applied now (the reviewer asked for the user's word) — the design the user approved says that the overlay follows it — cost if wrong: players with Windows at 125 % or more get a larger overlay at 1x, and nothing smaller than that; it is one commit, easy to take out.
Final: Ruling: an old place is measured as the older version drew it, at 1x, in the game, with the pilots there are, whatever shows now — then it does not matter whether the game was closed when it was zoomed — cost if wrong: with the group not connected yet, 21 px for each pilot missing.
Final: Ruling: under 4 px a press is a click (Windows' own figure) — the hand moves a pixel or two — cost if wrong: a drag begins 4 px late.
Final: Ruling: the layout is read at each tick, so SETTINGS no longer restarts the overlay for it — without it an old place in the compact layout went to the other screen from SETTINGS — cost if wrong: none seen.
Final: Ruling (declined by the reviewer): monitors with different scales use the primary's for all, as before — cost if wrong: on the second one the overlay is larger or smaller than its windows.
Final: Ruling (declined): `auto` keeps the corner of the start when the resolution changes for good — it stays on the screen — cost if wrong: it is not 24 px from the corner till the next start.
Final: Ruling (declined): part of a large overlay may be outside the screen while Ctrl+Alt is down — the button stays under the mouse — cost if wrong: COMPACT out of reach until it is let go.
Final: minor (deferred): before the first click the buttons can slide from under the mouse when a pilot leaves or the data stops (held by the bottom).
Final: minor (deferred): after a click on the outermost pixel of a button the mouse may be one pixel outside it.
Final: minor (deferred): with more than eight pilots, held by the bottom, it floats above its corner (the bitmap has room for eight).
Final: minor (deferred): if Windows refuses the large bitmap at the very start there is no overlay.
Final: minor (deferred): a zoom written by hand that is no step (1.4) shows as 1x in SETTINGS.
