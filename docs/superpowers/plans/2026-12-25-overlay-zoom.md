# The overlay's zoom — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the whole overlay at 1×, 1.25×, 1.5×, 1.75×, 2×, 2.5×, 3× or 4×, chosen on the
overlay itself or in SETTINGS, without leaving its corner of the screen.

**Architecture:** the overlay already draws at Windows' own scale; the zoom multiplies it.
The window keeps its handle and changes its bitmap. A new module, `place.py`, holds the pure
rules: which step, what fits a monitor, which corner holds the window and where that puts it.
The overlay reads the zoom as it draws, as it does with its mode.

**Tech Stack:** Python 3.12, GDI+ through the overlay's canvas, Win32 through ctypes, wxPython 4.4; plain-script tests.

**Spec:** `docs/superpowers/specs/2026-12-25-overlay-zoom-design.md`, approved by the user on 2026-12-25

## Global Constraints

- Worktree `C:\Users\nacho\git\scDashBoard-worktrees\overlay-zoom`, branch `overlay-zoom`; absolute paths, `git -C`. It starts once the PVP mode is in `main`; rebase onto `main` before starting and after every commit.
- Tests: `PYTHONDONTWRITEBYTECODE=1 C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B tests\<file>.py`; a file passes when its last line is `FAILURES: none`. Suite: `bash C:/Users/nacho/git/scDashBoard/_archive/work/scripts/run-suite-parallel.sh <worktree> <out dir>`.
- Tests never show a window, never move the real mouse and never read `src/config.json`.
- At 1×, what is drawn is what is drawn today, pixel for pixel, except the buttons.
- Every length on the screen is Windows' scale times the zoom; no other place multiplies.
- UI text in English, exactly as written here. Commit messages in English, no task numbers, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

1. A second click that lands on another button because the overlay grew under a still pointer. (Task 3.)
2. An overlay placed by hand before this version: it must not jump at the first start. (Task 2.)
3. Two monitors of different sizes, one unplugged, or a position saved outside all of them. (Task 2.)
4. Windows at 150 % and a zoom of 3× together: what fits counts both. (Task 1.)
5. Windows refuses the larger bitmap: the overlay stays at the size it had and the log says so. (Task 1.)

---

### Task 1: The size

**Files:**
- Create: `src/helpers/overlay/place.py`
- Modify: `src/helpers/overlay/layered_window.py`, `src/helpers/overlay/overlay.py`, `src/helpers/overlay/grab.py`, `src/config.json.template` (`"zoom": 1` after `mode` in `overlay`), `src/helpers/ui/settings_schema.py`, `src/helpers/ui/settings_page.py` (`RESTARTS["overlay.zoom"] = ()`)
- Test: create `tests/test_overlay_zoom.py`; `tests/test_settings_model.py`, `tests/test_settings_page.py`

**Interfaces — produces:**
- `place.STEPS = (1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4)`; `place.zoom_of(value) -> float`, the largest step that is not above it, 1 for what is no number; `place.step(zoom, up: bool) -> float`, the next one or the same at the end; `place.fitting(zoom, size, monitor) -> float`, the largest step up to `zoom` whose `size` (already at Windows' scale) is inside the monitor's `(x, y, w, h)`, 1 at least.
- `LayeredWindow.resize(width, height)`: another bitmap for the same window, with its own `bits` and `stride`; it raises `OSError` and keeps the old one when Windows refuses.
- `Win32Input.monitor(point) -> (x, y, w, h)`: the monitor that has it, or the nearest.
- `Overlay._scale` = Windows' scale × the zoom that fits; `Field.unit: str = ""`, written after each choice.

- [ ] **Step 1: failing tests**
  - `zoom_of`: each step is itself; 1.4 → 1.25; 0.5 → 1; 9 → 4; `None`, `"2"`, `True`, `NaN` → 1.
  - `fitting`: on 2560 × 1440, full 4 → 3 and compact 4 → 4; on 1920 × 1080, full 3 → 2 and compact 4 → 3; full at Windows' 150 % on 2560 × 1440, 3 → 2; on a screen narrower than the overlay, 1.
  - at every step, in both layouts and modes and without live data, the window presented is the panel's size times the zoom and the canvas draws the same words in the same places.
  - `overlay.zoom` changed in the config: the next tick has the new size, on the same window, with the mission, the pilots and the events still there, and it draws it once.
  - a real window, never shown, changes size fifty times and leaves no more GDI objects than it had; refused by a fake Windows, the overlay goes on as it was and says so once in the log.
  - SETTINGS › OVERLAY has **Zoom**, `1×` to `4×`, `How large the overlay is drawn. Ctrl+Alt over it shows − and + for it; what does not fit the screen is drawn as large as it does.`; it is saved as a number and restarts nothing.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** them with `tests\test_overlay.py`, `tests\test_overlay_grab.py` and `tests\test_overlay_pvp.py` — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Draw the overlay at the size the player chooses".

### Task 2: The corner

**Files:**
- Modify: `src/helpers/overlay/place.py`, `src/helpers/overlay/panel.py`, `src/helpers/overlay/layered_window.py`, `src/helpers/overlay/overlay.py`, `src/helpers/ui/settings_schema.py` (the help of `overlay.position`)
- Test: create `tests/test_overlay_place.py`; `tests/test_overlay_grab.py` (the checks that pin the room for eight pilots)

**Interfaces — produces:**
- `place.Hold(x, y, corner)`, with `corner` one of `"tl"`, `"tr"`, `"bl"`, `"br"` and `(x, y)` where that corner of the overlay is; `place.parse(text) -> Hold | None` and `Hold.text() -> str`: `"x,y"` is `tl`, `"x,y,corner"` any, anything else `None`, which is `auto`.
- `place.nearest(rect, monitor) -> Hold`: by the half of the monitor where the middle of `rect` is, across and down.
- `place.top_left(hold, size, drawn, monitor) -> (x, y)`: `size` is what the corner holds, `drawn` the height that shows now; all of it stays inside the monitor.
- `panel.settled_height(S, compact=False) -> int`: the panel's height with the event's line always counted.
- `LayeredWindow.present(height=None, width=None, at=None)`: size and place in one step.

- [ ] **Step 1: failing tests**
  - `parse` and `text`: `"10,20"`, `"10,20,br"`, `"-1900,300,tr"` go and come back; `"auto"`, `""`, `"x"`, `"1,2,zz"`, `"1,2,br,4"` → `None`.
  - `nearest`: the four quarters of a monitor, and those of a second one at (2560, 200).
  - `top_left`: with each corner, two sizes have that corner in the same point; what would leave the screen is pushed in; an event's line moves nothing.
  - `auto`: 24 px from the bottom right of the work area with none, two and eight pilots, at 1× and at 3×.
  - 1× → 3× → 1×, and full → compact → full, leave the window where it was and save no position.
  - a position saved as `x,y` puts the top left there, as today, with any number of pilots; the first drag, zoom or change of layout holds it by its nearest corner without a jump.
  - dragged with two pilots it reaches the bottom edge; dropped, it is saved with its corner; dropped on a smaller monitor it is as large as fits there, and back on the first one as large as chosen.
  - a saved point outside every monitor comes back to the nearest one.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** the overlay's files — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Hold the overlay by its nearest corner of the screen".

### Task 3: The buttons

**Files:**
- Modify: `src/helpers/overlay/panel.py`, `src/helpers/overlay/overlay.py`, `src/helpers/ui/settings_page.py`, `src/helpers/ui/main_window.py`
- Test: `tests/test_overlay_zoom.py`, `tests/test_overlay_grab.py`, `tests/test_settings_page.py`

**Interfaces — produces:** `panel.zoom_button_rects(width, height=HMAX) -> (minus, label, plus)`, left of `view_button_rect`; `mode_button_rect` is 66 px wide in the full layout (`COMPACT`) and 40 in the compact one (`FULL`); `_grab_marks(…, zoom, largest)`.

- [ ] **Step 1: failing tests**
  - in both layouts and modes, without live data, and in the panel of one line: from left to right `−`, `1.5×`, `+`, the mode and the layout, inside the panel, not touching, each word inside its own; nothing of what is under them shows around.
  - at 1×, 1.5× and 3×, a click on each one, by the window's message or by the poll, does its thing once and drags nothing; one on the number does nothing.
  - `+` clicked three times without moving the mouse is three steps, whatever is under the pointer then; `−` the same; with the mouse moved 4 px, or Ctrl+Alt let go in between, the click is for what is under it.
  - at the largest that fits `+` is dim and does nothing, and so does `−` at 1×.
  - each click saves `overlay.zoom` once.
  - with SETTINGS on the screen, its Zoom, Mode and Compact layout follow the overlay's buttons at the window's next tick, `SettingsPage.tick(visible)`, without saving nor restarting anything; a field being edited is left alone.
- [ ] **Step 2: run** — Expected: FAIL. **Step 3: implement. Step 4: run** — Expected: `FAILURES: none`.
- [ ] **Step 5: commit** "Change the overlay's zoom from the overlay".

### Task 4: The documents

**Files:**
- Modify: `README.md` (highlights, controls), `docs/GUIDE.md` (the overlay's section), `docs/images/window-settings.png`

- [ ] **Step 1:** write the zoom, its steps, what fits and the corner in both; the controls table gets `Make the overlay larger or smaller`; draw the picture of SETTINGS again. **Step 2: run** the whole suite — Expected: every file `FAILURES: none`.
- [ ] **Step 3: commit** "Document the overlay's zoom".

### Finish

- [ ] Whole suite; the overlay drawn offscreen at 1×, 1.5×, 2× and 3× beside the approved drawings; its cost measured again.
- [ ] One fresh reviewer on the whole branch, read-only; one fix pass, each fix RED → GREEN; suite again.
- [ ] `git rebase main`, `git merge --ff-only`, `git worktree remove`, `git branch -d`. No push, no release.
- [ ] The chat's plan (`2026-12-25-overlay-chat.md`, Task 2) puts its messages in this module's hands: `place.top_left` already keeps on the screen what grows.
- [ ] With the user: 1.5× and 2× over the game, the buttons with the game in front, and what Windows spends with it at 3×.
