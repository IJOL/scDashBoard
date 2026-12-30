# Saved spots: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** save where one is on a planet with a key, and be told the heading and the distance back to it.

**Architecture:** `SavedSpots` keeps the readings, the chosen one and the last live reading, and asks the game for a new one off the window's thread. The overlay asks it for a line and for the marks; STATUS lists them. Heading and distance are plain functions of the atlas.

**Tech Stack:** Python 3.12, wxPython, wxhud; the tests are plain scripts ending in `FAILURES: none`.

**Spec:** `docs/superpowers/specs/2026-12-30-saved-spots-design.md` (the user, 2026-12-30: "sigue con A")

## Global Constraints

- Only planets and moons. Nothing saved goes to the group or to the log.
- One press writes `/showlocation` once; the app never asks by itself.
- What is saved is the reading (point and moment); its km are worked out when needed.
- Saving is refused where the game has no day for the body, and it says why.
- `keys.save_spot` is `ctrl+shift+insert`; `keys.way_back` is `ctrl+shift+home`.
- UI text and commits in English. The game may be running: tests go through `tools/dev/quiet.py`.

## Review Focus

1. The turn is learnt between saving and going back: both readings use the same turn, always. (Task 1)
2. The game's chat does not take the words: typing `/showlocation` by hand still saves. (Task 1)
3. `spots.json` broken or half written: the app starts, and the broken file is not overwritten unseen. (Task 1)
4. A replay: its readings never save, nor move the way back. (Task 1, 2)
5. Many saved spots: they do not push the group or oneself out of the map's list, nor its frame. (Task 3)

---

### Task 1: The spots and the way

**Files:** create `src/helpers/atlas/way.py`, `src/helpers/services/saved_spots.py`; test `tests/test_saved_spots.py`

**Interfaces, produced:**
- `way.heading(here_km, there_km) -> float`, degrees from north, 0 to 360
- `Saved(ident: int, name: str, body: str, planet: str, at: float, point: tuple)`
- `SavedSpots(bus, config, places, turns, locate, file=None, clock=time.time)`: `start()`, `stop()`, `save()`, `ask()`, `go(ident)`, `halt()`, `rename(ident, name)`, `forget(ident)`; `all` (newest first), `chosen`, `note`, `version`
- `line(exact, body="") -> Line | None`: `Line(name, middle, right, tone)`, with tone `"way"`, `"here"`, `"wait"` or `"note"`; `exact` is the overlay's `Here` or None
- `marks(atlas) -> tuple[(Saved, Spot)]`, of the bodies whose turn is known

- [ ] Failing tests: Nam's Hub to Martucci's gives 154.494 km and 133.527 degrees with three different turns; headings 0, 90, 180, 270 and over longitude 0; save by key, by a reading typed within 30 s, and not after; refused in space, with no atlas, with no day, with `overlay.point` off; each state of the line; the last one saved is taken when none is chosen; the file kept, missing, broken; a reading with the replay's mark
- [ ] Implement, tests pass, commit `Keep the spots that the player saves, and tell the way back to one`

### Task 2: The line and the keys

**Files:** modify `panel.py`, `overlay.py`, `app_services.py`, `gui.py`, `main_window.py`, `settings_schema.py`, `settings_page.py`, `config.json.template`; create `src/helpers/overlay/way_line.py`; test `tests/test_way_line.py`, `test_settings_page.py`, `test_main_window.py`, `test_app_services.py`

- `S.way` is a `Line` or None; `way_height(S)`; `WAY_H = 21`, under the orders and above the map, in both layouts and both modes. None in a replay.
- `AppServices.spots`; `MainWindow.save_spot()` and `.way_back()`; `Overlay(..., spots=None)`
- [ ] Failing tests: the height with and without it; its words drawn in both layouts; a new second redraws in steps of five; nothing in a replay; SETTINGS shows five keys; `gui.py` wires five
- [ ] Implement, tests pass, commit `A line with the heading and the distance back to a saved spot, and two keys for it`

### Task 3: On the map

**Files:** modify `map_view.py`, `map_hand.py`, `map_panel.py`, `overlay.py`; test `test_map_view.py`, `test_map_hand.py`, `test_overlay_map.py`

- `S.saved` is `marks(atlas)`, `S.back` the ident of the chosen one; mark kind `"saved"`; buttons `map_back` (`GO BACK` / `STOP`) and `map_forget` (`FORGET`)
- [ ] Failing tests: the chosen one is at the head of the list and in the frame, the others at its end and out of the frame; the two buttons do what they say; a forgotten one is no longer picked
- [ ] Implement, tests pass, commit `The saved spots on the map, to go back to them or forget them`

### Task 4: In STATUS, and said

**Files:** modify `status_page.py`, `docs/GUIDE.md`, `README.md`, `docs/TODO.md`, `docs/live-session.md`; test `test_status_page.py`

- Section `SAVED SPOTS`: a table with name, planet and date; play goes back, rename, delete; hidden while there are none
- [ ] Failing tests: rows, the chosen one marked, rename, forget, hidden when empty
- [ ] Implement, the whole suite passes, commit `The saved spots in STATUS`

Then a fresh review, one pass of fixes, `git rebase main` and `git merge --ff-only`.
