# Overlay compact layout and mouse move — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (the user chose inline execution). Steps use checkbox (`- [ ]`) syntax.

**Goal:** A 420 px compact layout with the same font sizes, toggled by a button on the overlay, and moving the overlay by dragging it while Ctrl+Alt is held over it.

**Architecture:** panel.py gains the compact layout and the grab drawing (highlighted edge, mode button); a new pure module grab.py decides grab mode, drag positions and button hits; layered_window.py gains click-through toggling, moving, variable-width presenting and mouse dispatch; overlay.py polls Ctrl+Alt and the cursor on its tick and wires it all, saving `overlay.position` and `overlay.compact`.

**Tech Stack:** Python, ctypes Win32 (user32), GDI+ canvas, wx main loop.

**Spec:** `docs/superpowers/specs/2026-12-19-overlay-compact-move-design.md`

## Global Constraints

- `CW = 420`; compact fonts equal the full panel's (no scaling, no smaller sizes).
- Grab: Ctrl and Alt held (`GetAsyncKeyState` high bit) and the cursor inside the presented window rect; a drag keeps grab mode until the button is released.
- The window never takes focus: `WS_EX_NOACTIVATE` stays; only `WS_EX_TRANSPARENT` toggles.
- Positions are physical pixels, clamped to the virtual screen (`SM_XVIRTUALSCREEN`..`SM_CYVIRTUALSCREEN`), saved as `overlay.position` = `"x,y"` when a drag ends; `"x,y"` read at startup is clamped too.
- `overlay.compact` (bool, default false) in the template; the app writes it on every toggle.
- The window keeps its top-left when the mode changes.

## Review Focus

1. AltGr on a Spanish keyboard is Ctrl+Alt: typing `@`, `#` or `€` with the cursor over the overlay enters grab mode for that moment; without a click nothing moves and click-through returns on release.
2. Dragging past a screen edge, or a saved position from another monitor layout: the panel stays on the virtual screen.
3. Capture lost mid-drag (Alt-Tab, the game grabbing the mouse): the drag ends, the position is saved, grab mode releases.
4. Every state in compact mode (participants, event line, status panel, grab highlight) draws nothing beyond 420 px and presents the right width and height.
5. An exception in the window procedure must not break the message loop: logged, then `DefWindowProcW`.

---

### Task 1: Compact layout and grab drawing (panel.py)

**Files:** Modify `src/helpers/overlay/panel.py`; Test `tests/test_overlay.py` (new section 10).

**Interfaces — Produces:** `CW = 420`, `COMPACT_OWN_H = 48`, `compact_height(S) -> int`, `compact_panel(c, S, grab=False)`, `panel(c, S, region=None, grab=False)`, `status_panel(c, status, width=W, grab=False)`, `mode_button_rect(width) -> (x, y, w, h)`.

- [ ] Step 1: failing tests — `CW == 420`; `compact_height(S) == COMPACT_OWN_H + LOCATION_H + MISSION_H + ROW_H * len(S.participants) + (EVENT_H or 3)`; the tallest compact state fits HMAX; `compact_panel` and `status_panel(width=CW)` draw nothing at x >= CW + 2 (eight participants, long texts, an event line); `grab=True` changes the pixels inside `mode_button_rect(width)` for both widths; the full panel with `grab=False` draws the same bytes as before the change.
- [ ] Step 2: run — Expected: ImportError for `CW`.
- [ ] Step 3: implement — width parameters for the location, mission and event lines and the frame; the compact own block (line 1 at baseline 21: hull or health number, name, mini-bars at 200..270, mode badge and speed on the right; line 2 at baseline 41: `status_line`); compact rows (dot 14, handle 25/92, status 122/70, location 197/96, tags 298, shard right-aligned at CW-12 fitted to 56); grab = edge in CYAN at full alpha plus the mode button (`½` full, `1×` compact).
- [ ] Step 4: run every test file — Expected: `FAILURES: none` everywhere.
- [ ] Step 5: commit "Draw a 420 px compact layout and the grab highlight with its mode button".

### Task 2: Grab logic and the window's input (grab.py, layered_window.py)

**Files:** Create `src/helpers/overlay/grab.py`; Modify `src/helpers/overlay/layered_window.py`; Test `tests/test_overlay_grab.py` (new).

**Interfaces — Produces:** `wants_grab(ctrl, alt, cursor, rect, dragging) -> bool`; `drag_position(cursor, offset, size, bounds) -> (x, y)`; `clamp_position(x, y, size, bounds) -> (x, y)`; `hit(rect, x, y) -> bool`; `Win32Input` with `keys() -> (ctrl, alt)`, `cursor() -> (x, y)`, `bounds() -> (x, y, w, h)`. LayeredWindow: `on_mouse(kind, x, y)` callback ("down", "move", "up", "lost"), `set_click_through(enabled)`, `move(x, y)`, `rect() -> (x, y, w, h)`, `capture(on)`, `present(height=None, width=None)`, `grab_cursor` flag.

- [ ] Step 1: failing tests for the pure functions (inside/outside, one key only, dragging keeps it, offset kept, clamped on every edge, button hit).
- [ ] Step 2: run — Expected: ImportError for `helpers.overlay.grab`.
- [ ] Step 3: implement; the window procedure dispatches by hwnd to the instance (WM_LBUTTONDOWN/MOUSEMOVE/LBUTTONUP, WM_CAPTURECHANGED → "lost", WM_SETCURSOR → move arrows while `grab_cursor`, WM_MOUSEACTIVATE → MA_NOACTIVATE), every handler wrapped so an exception is logged and DefWindowProcW answers.
- [ ] Step 4: run every test file. Step 5: commit "Add grab logic and mouse input to the overlay window".

### Task 3: Wire grab, drag and the mode toggle into the overlay

**Files:** Modify `src/helpers/overlay/overlay.py`, `src/config.json.template`, `README.md`; Test `tests/test_overlay_grab.py`.

**Interfaces — Consumes:** Tasks 1 and 2.

- [ ] Step 1: failing tests with a fake window, input and config — Ctrl+Alt over the window turns click-through off and draws the highlight; releasing turns it back on; a down/move/up drag moves the window by the cursor delta, clamped, and saves `overlay.position`; a click on the button flips `overlay.compact`, saves it and presents width CW; capture lost ends the drag and saves; compact live and status drawing present `(height, CW)`; startup reads `overlay.compact` and clamps a saved `"x,y"`.
- [ ] Step 2: run — Expected: failures/AttributeError.
- [ ] Step 3: implement; template key `overlay.compact: false`; README overlay paragraph (compact view, moving).
- [ ] Step 4: run every test file. Step 5: commit "Move the overlay with Ctrl+Alt and drag, and switch it to the compact layout".

### Finish

Final review by a fresh reviewer; fix what matters; merge `--ff-only` into main; remove the worktree. No push without the user's OK.
