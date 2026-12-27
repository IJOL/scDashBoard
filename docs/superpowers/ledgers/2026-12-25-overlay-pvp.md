# SDD ledger — plan: docs/superpowers/plans/2026-12-25-overlay-pvp.md
Pre-flight: T1 gives S.seated, S.crew and the participant's "combat" (mode, speed, boost, cm, alarms, hit / eva, air, crew); T2 draws exactly those keys — match.
Pre-flight: T2 reads S.view with getattr(S, "view", "pve"); T3 sets it on the state before drawing — match.
Pre-flight: T2 and T3 both change panel.py: T2 the panels, heights and Changes, T3 only _grab_marks and view_button_rect — no shared lines.
Pre-flight: T1 gives payload.combat_payload and STATUS_SEATED; T4's invented pilots send that shape — match.
Task 1: Ruling: its checks live in a file of their own, tests/test_combat.py, instead of two old ones — one arbiter to hand to the harness agent — cost if wrong: none.
Task 1: Ruling: the alarms that travel are the seven systems' (pwr, wpn, thr, shld, cool, qdrv, radr), without hit, misl and prox — the status already says UNDER FIRE and MISSILE, and only two chips show — cost if wrong: a proximity alarm is not seen by the group.
Task 1: Ruling: implemented by the harness agent (qwen4) against my checks, as the user wants; proved satisfiable with a throwaway version — cost if wrong: a round of review.
Task 2: complete (commits d31dc27..b434697, tests: bash -c 'export PYTHONDONTWRITEBYTECODE=1; for f in test_overlay_pvp test_overlay test_overlay_grab; do l=$(scDashBoard/.venv/Scripts/python.exe -B tests/$f.py 2>/dev/null | tail -1); echo "$f: $l"; [ "$l" = "FAILURES: none" ] || exit 1; done' → test_overlay_grab: FAILURES: none)
Task 2: Ruling: STATUS begins at 268 in the full layout, not at 256 as in the approved drawing, whose header had to dodge "SHIELDS · HULL" — now the name stands over its column — cost if wrong: none.
Task 2: Ruling: in quantum the speed is "--", as in one's own block — the game reads 0 there — cost if wrong: none.
Task 2: Ruling: the side being hit is red whatever is left of it, and events of payments go with the missions' — cost if wrong: none.
Task 2: mutants 34/35 (the one left is equivalent), drawn offscreen beside the approved drawings (_archive/work/pvp/real).
Task 1: complete (commits d31dc27..HEAD of the helper's two, cherry-picked behind the switch; tests: test_combat.py, agent_combat.py, test_realtime.py, test_status_page.py → FAILURES none); mutants 25/25, reviewed by me; I added a limit to what is read of a peer's list.
Task 3: Ruling: `overlay.mode` counts only written as the app writes it ("pvp"), not in any letter case — SETTINGS would show PVE for a "PVP" typed by hand while the overlay showed PVP — cost if wrong: a hand edit in capitals is PVE.
Task 3: Ruling: changing the mode in SETTINGS does not restart the overlay, unlike the other keys of its group; the overlay reads the config as it draws — a restart loses the mission — cost if wrong: none.
Task 3: Ruling: both buttons answer to the poll as well as to the window's message, the ½ / 1× one included, which the plan left as it was — with the game in front the message may never come — cost if wrong: none, one press does it once whoever sees it first.
Task 3: complete (commits b434697..c5d02c6, tests: test_overlay_grab.py, test_settings_model.py, test_settings_page.py, test_overlay.py, test_main_window.py → FAILURES none); mutants 9/9.
Task 3: also fixed after the drawing: the speed no longer peeks out behind the buttons; in a panel of one line (menu in PVP without a group: 21 px; no live data: 26 px) the buttons shrink to fit and the edge stays whole; mutants 9/9.
Task 4: Ruling: the invented pilots were written by the harness agent against my checks (two commits cherry-picked); I made its countermeasures be spent and come back at once, and the docs are mine — cost if wrong: none.
Task 4: Ruling: SETTINGS now says all that goes to the group, name, shields and health included, which it did not say before; a check ties every key of the payload to a word of that text — cost if wrong: none.
Task 4: complete (tests: test_realtime_tester.py, agent_tester.py, test_settings_page.py → FAILURES none), drawn with the tester's five pilots (_archive/work/pvp/tester).
Final review: fresh opus reviewer, 0 critical, 2 important, 10 minor; report in _archive/work/review-pvp/REPORT.md.
Final: fixed a side that is gone was the faintest thing in the row, and the side told as hit blinked or was a guess — test_overlay_pvp, test_combat RED→GREEN, suite 91/91.
Final: fixed DAMAGED listed lights that are no damage and RADR hid the damaged thrusters: the column is ALARMS, RADR is out — test_combat, test_overlay_pvp RED→GREEN.
Final: re-graded and fixed with them, all RED→GREEN: the hull's number behind by 2; the compact layout drawn for speeds it does not show (it costs more with a zoom); the health told as sent on foot only; the lines of what is sent cut in the smallest window; the mode in capitals; the invented pilots with shields in NAV; the self-test without pvp; the two README pictures.
Final: Ruling reversed: `overlay.mode` counts in any letter case, as the plan said and as SETTINGS reads it.
Final: Ruling: a gone side is drawn in pieces and not in plain red, as the reviewer tried — plain red is the same as a whole side being hit — cost if wrong: none.
Final: minor (deferred): SETTINGS does not follow the overlay's buttons while it is on screen (the layout's neither, in main) — goes with the zoom, which adds a third.
Final: minor (deferred): at the menu without a group, a click on the lower 4 px of PVP lets the overlay go, because the panel shrinks under it — the zoom's corner changes where it goes.
Final: Ruling: what the reviewer declined to judge stands: a gunner's real data, RADR's meaning and a ship in stealth are for the live session; the rest is main's behaviour, unchanged by this branch.
