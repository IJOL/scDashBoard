# wxhud input widgets and window — implementation plan (plan 2 of 5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

> **Execution (as plan 1, user 2026-12-19: "que lo ejecute qwen4 y tú le corriges, guías y le pones tests"):** the coding agent (deepseek-harness on the local qwen4) implements each task. For every task the reviewer first writes that task's failing test file on a branch `wxhud2-tN-tests`, validates it against a throwaway implementation, and announces the task as a numbered item in `review-inbox.md`. The agent follows `REVIEW-PROTOCOL.md` ("Before coding a task item": its own `agent_<topic>.py` checks, subagents in parallel), never edits the reviewer's tests, keeps every test file green, and merges into `main` with `--ff-only`. The reviewer reviews every commit.

**Goal:** The input-heavy wxhud widgets and the window pieces the main window needs: icons and small buttons, TextField, PathField, Slider, Table with inline rename, the drawn window chrome (HudFrame and a confirm dialog), and a tray icon.

**Architecture:** Every new widget is a `Widget` driven by the `Surface` (plan 1), drawn with the `Painter`, and tested headless through synthetic events. Everything that would touch the user's desktop — the clipboard, the folder dialog, the native window drag, the tray icon — sits behind a small injectable seam (a constructor argument or a module function) so the tests never touch it. HudFrame and the confirm dialog share one `Chrome` widget that draws the window's own title row and border; Windows moves and resizes the borderless window natively (Aero Snap included).

**Tech Stack:** Python 3.12, wxPython 4.4 (`wx.adv.TaskBarIcon`, `wx.DirDialog`, `wx.TheClipboard`), ctypes for a few Win32 calls (`SendMessageW`, `ReleaseCapture`, `DwmSetWindowAttribute`, `GetWindowLongW` / `SetWindowLongW` / `SetWindowPos`).

**Spec:** `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md` (Part 1: "Widgets", "Window, dialogs, tray"), with the mockups in `docs/superpowers/specs/assets/2026-12-19-piece2/`. Plan 1: `docs/superpowers/plans/2026-12-19-wxhud-core.md`. Icon check: `_archive/spike/plan2-icons/icons.png` (main checkout).

## Global Constraints

- Everything in plan 1's Global Constraints still holds: palette, Segoe UI sizes in whole pixels (10, 11, 12, 13), cut corners, no timers or animation, English UI text, plain-script headless tests, no dependency besides wxPython.
- **No test touches the user's desktop:** never the real clipboard, a shown window, a tray icon, an OS dialog or a native drag. The seams: `TextField(clipboard=…)`, `PathField(choose=…)`, `wxhud.chrome.native_drag` (a module function tests replace), and `TrayIcon.show()` (tests never call it).
- Icons are glyphs of the "Segoe MDL2 Assets" font (Windows 10 and 11), by name, from `icons.ICONS` exactly: close E8BB, minimize E921, open-folder ED25, play E768, pause E769, stop E71A, record E7C8, rename E8AC, delete E74D, star E734, star-filled E735, eye E890, eye-off ED1A, paste E77F, refresh E72C, check E73E, chevron-right E76C, chevron-down E70D, lock E72E, search E721.
- The mockups fix the look: field text Consolas 11 px in TEXT on CYAN at 5 %, a 1 px bottom border CYAN at 45 % (`.field`); small buttons 10 px bold with a CYAN border at 60 % (`.mini`); table headers 9 px bold DIM upper case, cells 11 px, the selected row CYAN at 10 % (`.sel`); the time bar a 4 px track in the Bar's track colour with a CYAN fill and a 3×12 TEXT marker (`.track`); the window a 1 px border CYAN at 55 % with the 12 px cut corners and a title row (status dot, bold CYAN name, DIM subtitle such as "v0.1.2 · LIVE", minimize and close) above a 1 px line CYAN at 22 % (`.title`).
- Commit messages in English with no review-item numbers (HANDOVER rule 13).

## Review Focus

1. Focus leaves an edited field in every way (Enter, Tab, a click elsewhere, a tab switch that hides it, the window hidden to the tray): the edit commits exactly once, and Enter followed by the blur does not commit twice. → Task 2.
2. A masked secret never leaks: copy and cut do nothing while it is hidden; the dots do not reveal the length of its characters' shapes (one dot per character, monospace); paste still works. → Task 2.
3. Live data arrives while the user acts: a time bar being dragged ignores `set_value`; `set_rows` while a row is hovered, selected or being renamed keeps the selection and the typed name by key; a row that disappears ends its rename. → Tasks 3 and 4.
4. A saved window geometry from a monitor that is gone, partly off-screen, or larger than the current screen: the window comes back fully on a display, at least at its minimum size. → Task 5.
5. Many rows at 5 Hz (the GROUP table): updating cells repaints only the rows that changed, and hovering rows lays nothing out again. → Task 4.

---

### Task 1: Fonts, icons and small buttons

**Files:** Create `packages/wxhud/src/wxhud/icons.py`; Modify `.../theme.py`, `.../painter.py`, `.../widgets.py`, `.../testing.py`, `.../__init__.py`; Test `packages/wxhud/tests/test_icons_buttons.py`.

**Interfaces — Consumes:** plan 1 (`Painter`, `Theme`, `Button`, `Surface`, `testing`).
**Interfaces — Produces:**

- `Theme` gains, after its existing fields: `font_mono: str = "Consolas"`, `font_icons: str = "Segoe MDL2 Assets"`, `size_tiny: float = 9`.
- `Painter.text`, `text_width` and `fit` take a keyword `face: str | None = None` (None = `theme.font_face`); fonts are cached per (face, size, weight, colour). `Painter.icon(cx: float, cy: float, name: str, size: float, color) -> None` draws `ICONS[name]` in `theme.font_icons` centred on (cx, cy); an unknown name raises `KeyError`.
- `icons.ICONS: dict[str, str]` — the names and code points of Global Constraints.
- `Button(text, on_click=None, kind="normal", small=False)` — `small=True` is the mockups' `.mini`: 10 px bold, 6 px padding each side.
- `IconButton(icon: str, on_click: Callable[[], None] | None = None, kind: str = "plain")` — focusable; kinds `"plain"` (a DIM glyph, no border, CYAN when hovered; for the title row), `"close"` (as plain, RED when hovered), `"normal"` (the `.mini` look: CYAN glyph in a CYAN 60 % border); natural size 22×22 for plain and close, (glyph + 12)×`row_h` for normal; glyph size 12; click, Space and Enter call back; disabled: half alpha, no callback.
- `testing.type_text(surface, text)` (one `KeyEvent("char", char=c)` per character) and `testing.shortcut(surface, char, *mods)` (`KeyEvent("char", frozenset(mods), char)`).

- [ ] **Step 1: Write the failing tests:** the three new theme fields; `text_width("iiii", 11, face="Consolas") == text_width("WWWW", 11, face="Consolas")` while Segoe UI measures them differently; every name in `ICONS` draws ink inside a 16×16 box around (cx, cy) and none outside it; `icon(..., "nope", ...)` raises `KeyError`; a small Button measures narrower than a normal one with the same caption and draws its caption at 10 px bold (record `Painter.text` calls); IconButton: plain is DIM and turns CYAN on hover, close turns RED, click / Space / Enter call back once, disabled calls nothing; `type_text` and `shortcut` deliver the events a focused recorder logs.
- [ ] **Step 2: Run** `test_icons_buttons.py` — Expected: ImportError.
- [ ] **Step 3: Implement** the changes above.
- [ ] **Step 4: Run** every wxhud test file — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add icon glyphs, small buttons and icon buttons to wxhud".

### Task 2: TextField

**Files:** Create `packages/wxhud/src/wxhud/clipboard.py`, `.../textfield.py`; Modify `.../__init__.py`; Test `packages/wxhud/tests/test_textfield.py`.

**Interfaces — Consumes:** Task 1 (`face=`, `type_text`, `shortcut`).
**Interfaces — Produces:**

- `clipboard.SystemClipboard` with `get_text() -> str` and `set_text(s: str) -> None` over `wx.TheClipboard` (open, read or write a `wx.TextDataObject`, close; a failure gives "" or does nothing). Any object with those two methods is a clipboard.
- `TextField(text: str = "", on_commit: Callable[[str], None] | None = None, on_change: Callable[[str], None] | None = None, masked: bool = False, placeholder: str = "", clipboard=None)` — focusable; `text`, `caret: int`, `selection -> tuple[int, int]` (start == end: none), `revealed: bool`; `set_text(text)` replaces the text and the committed value silently (caret at the end); `select_all()`. Natural size (120, `row_h`).

Rules the tests pin:

- Look: the mockup's `.field`; the bottom border turns full CYAN while focused; the selection is drawn CYAN at 30 % behind its characters; a 1 px TEXT caret shows only while focused (no blinking); the placeholder in DIM when empty and not focused; nothing drawn outside the rect, the text scrolled sideways so the caret stays inside.
- Keys while focused: a "char" without ctrl or alt inserts it, replacing the selection, and so does the named key "space" (the window sends the space bar as "space", never as a char); Left / Right / Home / End move the caret, with Shift they extend the selection (Left/Right without Shift first collapse a selection to its edge); Backspace / Delete remove the selection or one character; Ctrl+A selects all; Ctrl+C copies the selection, Ctrl+X cuts it, Ctrl+V pastes (line breaks at the ends dropped, inner ones become one space); Enter commits; Escape restores the last committed text without a callback. Tab, Up and Down are not taken (they reach the surface and the parents).
- Mouse: a press places the caret at the nearest character boundary (scroll included), a drag extends the selection.
- Focus: gaining focus selects all (Tab); the press that brings the focus then places the caret (the surface focuses before it delivers the press). Losing focus commits. A press on something that is not focusable leaves the focus where it is (plan 1's rule, kept): a field commits on Enter, Tab, a press on another focusable widget, its page hidden, or its window hidden (task 5).
- Commit: `on_commit(text)` runs on Enter or focus loss only when the text differs from the last committed value, which it then becomes. `on_change(text)` runs after every edit that changes the text.
- Masked: one "•" per character in the monospace face; a "SHOW" / "HIDE" small text button inside the right end toggles `revealed`; copy and cut do nothing unless revealed; paste works.
- Committed IME text arrives as ordinary "char" events and inserts like typing.

- [ ] **Step 1: Write the failing tests** with a fake clipboard: typing, insertion mid-text, Shift selection, replace-on-type, Backspace/Delete, Home/End, Ctrl+A/C/X/V (paste "a\r\nb\n" gives "a b"), Enter commits once then blur does not commit again, Escape restores, blur after an edit commits once, a hidden ancestor (focus cleared) commits, Tab into the field selects all and a click places the caret, a press at a character's middle lands on the nearer boundary, a drag selects, a long text keeps the caret's pixel inside the rect and draws no ink outside it, masked: dots only, copy/cut leave the fake clipboard untouched until SHOW is clicked, placeholder drawn only while empty and unfocused, disabled takes no keys.
- [ ] **Step 2: Run** `test_textfield.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `clipboard.py`, `textfield.py` and the export.
- [ ] **Step 4: Run** every wxhud test file — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add the wxhud text field".

### Task 3: PathField and Slider

**Files:** Create `packages/wxhud/src/wxhud/pathfield.py`, `.../slider.py`; Modify `.../__init__.py`; Test `packages/wxhud/tests/test_pathfield_slider.py`.

**Interfaces — Consumes:** Tasks 1–2.
**Interfaces — Produces:**

- `PathField(text: str = "", on_commit: Callable[[str], None] | None = None, choose: Callable[[str], str | None] | None = None, title: str = "Choose a folder", placeholder: str = "")` — a Row of a TextField (flex) and an `IconButton("open-folder", kind="normal")`; `field` and `button` attributes; `set_text(text)` silent. The button calls `choose(current_text)`; a non-empty result goes into the field and commits (one `on_commit` when it differs). The default `choose` opens `wx.DirDialog(None, title, defaultPath=current if it is a folder, style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST)` modally and destroys it. Typing commits through the field's own rules.
- `Slider(value: float = 0.0, on_commit: Callable[[float], None] | None = None, on_drag: Callable[[float], None] | None = None, step: float = 0.01)` — focusable; `value` in 0..1 (NaN → 0, clamped); `held: bool`; `set_value(v)`. Natural size (120, `row_h`).

Slider rules (the current window's time bar): a press anywhere on it holds it and moves the value to the pointer (a track click); moves while held follow the pointer and call `on_drag(value)`; the release calls `on_commit(value)` once with the value of the last press or move (the release's own position never moves it: the window delivers a lost OS capture as an "up" at (-1, -1)); a lost capture while held ends the hold and commits too; while held, `set_value` changes nothing; keys while focused: Left / Right ±`step`, PageUp / PageDown ±0.1, Home / End 0 / 1, each committing at once; disabled takes nothing. Look: the 4 px track across the inner width, CYAN fill up to the value, the 3×12 TEXT marker at the value, a 1 px CYAN focus ring.

- [ ] **Step 1: Write the failing tests:** PathField with a fake `choose`: the button passes the current text, a returned path lands in the field and commits once, None changes nothing, typing + Enter commits; Slider: a press at 25 % of the track gives value ≈ 0.25 and no commit until release, a drag to 75 % calls `on_drag` and the release commits 0.75 once, `set_value(0.1)` while held is ignored and works after release, capture loss while held commits, keys move by the steps and clamp at 0 and 1, NaN → 0, the marker's pixels sit at the value's x.
- [ ] **Step 2: Run** `test_pathfield_slider.py` — Expected: ImportError.
- [ ] **Step 3: Implement** both widgets and the exports.
- [ ] **Step 4: Run** every wxhud test file — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add the wxhud path field and slider".

### Task 4: Table

**Files:** Create `packages/wxhud/src/wxhud/table.py`; Modify `.../__init__.py`; Test `packages/wxhud/tests/test_table.py`.

**Interfaces — Consumes:** Tasks 1–2, plan 1 (`ScrollView`, `StatusDot`, `Bar`).
**Interfaces — Produces:**

- `TableColumn(title: str, width: float | None = None, flex: int = 1, kind: str = "text", align: str = "l")` — a fixed `width` or a `flex` share; kinds `"text"` (a cell is `str` or `(str, RGB)`), `"bar"` (`float` or `(float, RGB)`, drawn as a 40×6 bar), `"dot"` (a StatusDot state).
- `Table(columns: list[TableColumn], rows=(), on_select: Callable[[str | None], None] | None = None, on_activate: Callable[[str], None] | None = None, actions: tuple[tuple[str, Callable[[str], None]], ...] = (), on_rename: Callable[[str, str], None] | None = None, rename_column: int = 0, max_rows: int | None = None, empty: str = "")` — rows are `(key: str, cells: list)`; `set_rows(rows)`, `selected -> str | None`, `select(key)` (silent), `start_rename(key)`, `renaming -> str | None`. Focusable.

Rules: a header row then 20 px rows; natural height = header + `min(len(rows), max_rows)` rows (all rows when `max_rows` is None) and the rows scroll inside when there are more; with no rows and an `empty` text, header + one row, where `empty` is drawn in DIM. Hover tints a row CYAN at 5 %, the selected row CYAN at 10 %. A click selects (`on_select(key)`) and activates (`on_activate(key)`); Up / Down / Home / End move the selection (`on_select` only) and keep it visible; Enter activates the selected row. `actions` are plain IconButtons at the right end of the hovered row and of the selected row; a click on one calls it with the row's key and neither selects nor activates. `set_rows` keeps the selection by key (cleared silently when the key is gone), repaints only rows whose cells changed, and lays out again only when the number of rows changes; showing a row's actions on hover lays nothing out. Rename: a TextField over the `rename_column` cell holding its text, all selected and focused; Enter or focus loss calls `on_rename(key, new)` when the stripped text is non-empty and differs; Escape cancels; `set_rows` keeps the field and its typed text while the key exists and ends the rename when it does not.

- [ ] **Step 1: Write the failing tests:** header and cell text and colours, a bar cell's fill width, a dot cell's colour; click → `on_select` and `on_activate` once; Down/Up/Home/End with a 30-row table in `max_rows=5` keep the selected row inside the viewport; Enter activates; an action click calls back with the key only; the action icons draw on the hovered row and not on others; `set_rows` with one changed cell invalidates only that row's rect and relayouts nothing (record `Surface.relayout`); hovering rows relayouts nothing; selection survives a reorder; rename: Enter renames once, Escape cancels, blank or unchanged text renames nothing, `set_rows` mid-rename keeps the typed text, a removed key ends the rename; empty text shows with no rows.
- [ ] **Step 2: Run** `test_table.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `table.py` and the exports.
- [ ] **Step 4: Run** every wxhud test file — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add the wxhud table with inline rename".

### Task 5: Window chrome, HudFrame and the confirm dialog

**Files:** Create `packages/wxhud/src/wxhud/chrome.py`, `.../frame.py`, `.../dialog.py`; Modify `.../__init__.py`; Test `packages/wxhud/tests/test_frame_dialog.py`.

**Interfaces — Consumes:** Tasks 1–4, plan 1 (`SurfaceWindow`).
**Interfaces — Produces:**

- `chrome.HTCAPTION = 2`, `chrome.HTBOTTOMRIGHT = 17`; `chrome.native_drag(hwnd: int, hit: int) -> None` (`ReleaseCapture()` then `SendMessageW(hwnd, WM_NCLBUTTONDOWN = 0x00A1, hit, 0)`: Windows runs its own move or size loop and returns at the release); `chrome.set_square_corners(hwnd: int) -> int` (`DwmSetWindowAttribute(hwnd, 33, DWMWCP_DONOTROUND = 1)`, the HRESULT; a failure is ignored by callers).
- `chrome.Chrome(title: str, body: Widget, subtitle: str = "", buttons: tuple[str, ...] = ("minimize", "close"), resizable: bool = True)` — a widget: the window border (1 px CYAN 55 % with the cut corners), a 32 px title row (StatusDot, the title 12 px bold CYAN, the subtitle 12 px DIM, then a plain minimize IconButton and a close-kind close IconButton at the right), the body below it, and a 12×12 resize grip (three short DIM diagonals) at the bottom-right when resizable; callbacks `on_move`, `on_resize`, `on_minimize`, `on_close` (attributes, None by default); `set_subtitle(text)`, `set_status(state)`. A press on the title row outside its buttons calls `on_move()`; a press on the grip calls `on_resize()`.
- `frame.fit_geometry(geometry: tuple | None, size: tuple[int, int], min_size: tuple[int, int], displays: list[tuple[int, int, int, int]]) -> tuple[int, int, int, int]` — pure: None → `size` centred on the first display; else width and height clamped to at least `min_size` and at most the display; when the point (x + w / 2, y + 16) lies on no display, centred on the first; else shifted fully inside the display that holds it.
- `frame.HudFrame(title: str, root: Widget, subtitle: str = "", size=(720, 560), min_size=(480, 360), geometry=None, on_geometry: Callable[[tuple], None] | None = None, on_close: Callable[[], None] | None = None, theme=DEFAULT_THEME, renderer="auto")` — a `wx.Frame` with style `wx.BORDER_NONE | wx.MINIMIZE_BOX | wx.CLIP_CHILDREN` holding one SurfaceWindow whose root is `Chrome(title, root, subtitle)`; attributes `chrome`, `window`; placed with `fit_geometry` over the displays' client areas; `set_square_corners` at creation; `SetMinSize(min_size)`. **wx 3.4 adds the native `WS_CAPTION` to a frame with `wx.MINIMIZE_BOX`** (a 720 × 560 frame gets a 704 × 521 client area): after creation the frame takes `WS_CAPTION` out of its native style (`GetWindowLongW` / `SetWindowLongW`, then `SetWindowPos` with `SWP_FRAMECHANGED`), keeping `WS_MINIMIZEBOX` so the taskbar can still minimize it; its client area is then the whole window. `on_move` / `on_resize` schedule (with `wx.CallAfter`) a native drag: release the wx capture, end the surface's press with an "up" outside it (no click), call `chrome.native_drag(hwnd, HTCAPTION or HTBOTTOMRIGHT)`, then call `on_geometry(tuple(GetRect()))`. Minimize → `Iconize(True)`. Close → `on_close()` when given, else `Close()`. Hiding the frame (`Hide()`, `Show(False)`) or iconizing it clears its surface's focus (`surface.focus(None)`), so an edited field commits before the window goes to the tray.
- `dialog.ConfirmDialog(parent: wx.Window | None, title: str, message: str, ok: str = "OK", cancel: str = "Cancel", danger: bool = False)` — a `wx.Dialog` with `wx.BORDER_NONE` holding a SurfaceWindow with `Chrome(title, body, buttons=("close",), resizable=False)`; the body is the message (one Label per line) and a right-aligned Row of `Button(cancel)` and `Button(ok, kind="danger" if danger else "primary")`; `result: bool | None`; `show_modal() -> bool`. OK → True; Cancel, Escape and the close icon → False; each ends the modal loop when it runs (`IsModal()`), otherwise only sets `result`. The first focus is Cancel when `danger`, else OK. Title drag as HudFrame. `dialog.confirm(parent, title, message, ok="OK", cancel="Cancel", danger=False) -> bool` creates, shows modally, destroys, returns.

- [ ] **Step 1: Write the failing tests** (frames and dialogs built, never shown; `chrome.native_drag` replaced by a recorder; pending `CallAfter`s run with `wx.GetApp().ProcessPendingEvents()`): `fit_geometry` with no geometry, a remembered rect on the second of two displays, a rect whose display is gone, one hanging off the right edge, one larger than the display, one under `min_size`; Chrome draws the border colour on its edge and background outside the cut corners, the title and subtitle text, the grip; a press on the title row calls the recorder with `HTCAPTION` and then `on_geometry` with the frame's rect, the surface no longer captured or pressed afterwards; a press on the grip calls it with `HTBOTTOMRIGHT`; a press on the close icon calls `on_close` and never the recorder; minimize iconizes; `set_square_corners` returns 0 on this machine; ConfirmDialog: OK → True, Cancel → False, Escape → False, close icon → False, danger focuses Cancel first, the message lines are drawn.
- [ ] **Step 2: Run** `test_frame_dialog.py` — Expected: ImportError.
- [ ] **Step 3: Implement** the three modules and the exports.
- [ ] **Step 4: Run** every wxhud test file — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add the wxhud window chrome, HudFrame and confirm dialog".

### Task 6: Tray icon, the gallery in a HudFrame, README

**Files:** Create `packages/wxhud/src/wxhud/tray.py`; Modify `.../__init__.py`, `packages/wxhud/examples/gallery.py`, `packages/wxhud/README.md`; Test `packages/wxhud/tests/test_tray_gallery.py`.

**Interfaces — Consumes:** Tasks 1–5.
**Interfaces — Produces:**

- `tray.MenuItem(label: str, callback: Callable[[], None], checked: bool | None = None, enabled: bool = True)` (dataclass); `None` in a list is a separator.
- `tray.TrayIcon(tooltip: str, items: Callable[[], list[MenuItem | None]], on_activate: Callable[[], None] | None = None)` — a `wx.adv.TaskBarIcon`; `build_menu() -> wx.Menu` (fresh each time from `items()`; `CreatePopupMenu` returns it; checkable items for `checked` not None; each item's `EVT_MENU` calls its callback); a left click calls `on_activate`; `show(icon: wx.Icon)`, `hide()`, `balloon(title: str, text: str)`, `destroy()` (removes the icon, then destroys).
- `examples/gallery.py`: `make_frame() -> HudFrame` holding the plan 1 tabs plus the new widgets (TextField, a masked field, PathField, Slider as a time bar, a Table of sample captures with play / rename / delete actions where delete asks through `confirm`); run by hand.

- [ ] **Step 1: Write the failing tests** (never `show`): `build_menu` gives the labels in order, separators where `None` is, check marks for `checked=True`, disabled items; an `EVT_MENU` with an item's id calls that callback once; a fresh `build_menu` reflects changed `items()`; a `wxEVT_TASKBAR_LEFT_UP` event calls `on_activate`; the gallery's `make_frame()` returns a HudFrame (not shown) whose tree holds a TextField, a PathField, a Slider and a Table; the README lists every new widget and module.
- [ ] **Step 2: Run** `test_tray_gallery.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `tray.py`, the gallery and the README.
- [ ] **Step 4: Run** every wxhud test file and the app's suite — Expected: `FAILURES: none` everywhere.
- [ ] **Step 5: Commit** "Add the wxhud tray icon and show every widget in a HudFrame gallery".

### Finish

Final review by a fresh reviewer on the most capable model (this plan, the spec, the Review Focus), one fix pass for Critical/Important with tests that fail first, then the gallery from `main` shown to the user (with their OK) — **no push, no release**.
