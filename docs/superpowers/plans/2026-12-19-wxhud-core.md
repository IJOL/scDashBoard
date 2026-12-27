# wxhud core — implementation plan (plan 1 of 5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (the user chose inline execution). Steps use checkbox (`- [ ]`) syntax.

> **Execution (user, 2026-12-19: "que lo ejecute qwen4 y tú le corriges, guías y le pones tests"):** the coding agent (deepseek-harness on the local qwen4) implements each task. For every task the reviewer first writes that task's failing test file on a branch `wxhud-tN-tests` and announces the task in `review-inbox.md`. The agent branches its worktree from that branch, implements until the test file prints `FAILURES: none` and the app's suite stays green, **never weakens or edits the reviewer's tests** (if a test looks wrong, it says so in `revision.md` and waits), and merges into `main` with `--ff-only`. The reviewer reviews every commit and guides through the inbox.

**Goal:** The wxhud subproject with its core — theme, painter, widget tree, surface (layout, hit-testing, hover, capture, focus, invalidation), stacks and a scroll view, the simple widgets, the window adapter and headless testing helpers — so later plans can build the main window on it.

**Architecture:** `Surface` is pure logic (no wx window): it owns a widget tree, lays it out, routes synthetic mouse and key events and tracks the dirty region. A `Painter` wraps a `wx.GraphicsContext` with the overlay's drawing vocabulary. `SurfaceWindow` is the only wx window: it paints the surface through a buffered DC and turns wx events into the surface's events, scaling by the monitor DPI. Tests drive `Surface` directly and render offscreen into a `wx.Bitmap`.

**Tech Stack:** Python 3.12, wxPython 4.4 (wxWidgets 3.4), `wx.GraphicsContext` (Direct2D renderer when available, else the default GDI+).

**Spec:** `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md` (Part 1). Spike that fixed some facts below: `_archive/spike/wxhud-spike/probe_wx_drawing.py` / `.out` (main checkout).

## Global Constraints

- `packages/wxhud/` with `pyproject.toml` (name `wxhud`, version `0.1.0`, `requires-python = ">=3.12"`, dependencies `["wxPython>=4.2"]`), `src/wxhud/`, `tests/`, `examples/`, `README.md`.
- wxhud never imports scDashBoard code (`helpers.*`, `version`, …) and adds no dependency besides wxPython.
- Palette, exactly (RGB): CYAN (53, 224, 255), AMBER (255, 176, 0), RED (255, 59, 48), GREEN (60, 230, 138), TEXT (224, 238, 245), DIM (126, 152, 166), DARK (7, 11, 17); window background (11, 17, 25) (mockup C).
- Font face "Segoe UI"; sizes in pixels (`wx.FontInfo(wx.Size(0, px))`), as the overlay: 10 (section labels, 700, upper case), 11, 12, 12.5.
- Cut corners as the overlay and the mockups: top-right and bottom-left cut.
- All UI text English. No timers, no animation, no redraw unless invalidated.
- Tests are plain scripts with `check()` and a final `FAILURES:` line, never show a window, compare RGB (alpha is unreliable after `dc.Clear()`), and never hard-code a text width (the two renderers measure "STATUS" as 43.0 and 44.6 px).
- Run a wxhud test from the worktree root: `C:\Users\nacho\git\scDashBoard\.venv\Scripts\python.exe -B packages\wxhud\tests\<file>.py`; each test inserts `packages/wxhud/src` on `sys.path` (no install in this plan; the app's editable install and CI come with plan 4).
- Commits in English, on branch `piece2-wxhud` in `C:\Users\nacho\git\scDashBoard-worktrees\piece2-wxhud`; rebase onto `main` after each commit.

## Review Focus

1. A monitor at 150 %: a physical click at (x·1.5, y·1.5) must reach the widget drawn at logical (x, y), and an invalidated logical rect must refresh the whole physical area it covers (rounded outward). → Task 6.
2. A widget hidden or removed while it is hovered, pressed or focused (a Section collapsing around the focused toggle, a tab switch): hover, capture and focus are dropped; Space no longer reaches it. → Task 2.
3. Press on a button, drag out, release outside: no click; drag back in before releasing: click. → Task 2 (Surface) and Task 4 (Button).
4. Disabled widgets: no hover look, skipped by Tab, no callbacks, drawn dimmed. → Task 4.
5. Text longer than its room (long tab names, labels, button captions): ellipsis, and no pixel drawn outside the widget's rect. → Task 1 (`fit`) and Task 4 (Label).

---

### Task 1: Package, theme, painter and offscreen rendering

**Files:**

- Create: `packages/wxhud/pyproject.toml`, `packages/wxhud/README.md` (what wxhud is, how to run its tests), `packages/wxhud/src/wxhud/__init__.py`, `.../theme.py`, `.../painter.py`, `.../testing.py`
- Test: `packages/wxhud/tests/test_theme_painter.py`

**Interfaces — Produces:**

- `theme.py`: `RGB = tuple[int, int, int]`; `with_alpha(color: RGB, alpha: float) -> tuple[int, int, int, int]` (alpha 0..1 → 0..255); frozen dataclass `Theme` with fields `background, cyan, amber, red, green, text, dim, dark` (RGB), `font_face="Segoe UI"`, `size_label=10, size_small=11, size_body=12, size_name=12.5`, `pad=10, gap=8, row_h=22, cut=12`; `DEFAULT_THEME = Theme()`.
- `painter.py`: `class Painter(gc: wx.GraphicsContext, theme: Theme)` with `rect(x, y, w, h, fill=None, stroke=None, sw=1.0, radius=0.0)`, `line(x1, y1, x2, y2, color, sw=1.0)`, `circle(cx, cy, r, fill=None, stroke=None, sw=1.0)`, `poly(points, fill=None, stroke=None, sw=1.0, closed=True)`, `cut_frame(x, y, w, h, cut, fill=None, stroke=None, sw=1.0)` (`sw` is the stroke width, the overlay's name for it — ruling of the item-75 review: the plan first said `width`), `text(x, y, s, size, color, weight=400, align="l")` (`y` is the baseline, as in the overlay), `text_width(s, size, weight=400) -> float`, `fit(s, size, width, weight=400) -> str` (trailing "…"), context managers `clip(x, y, w, h)` and `translate(dx, dy)` (nest via `PushState`/`PopState`); colours are RGB or RGBA tuples; fonts cached per (size, weight, colour). `measuring_painter(theme=DEFAULT_THEME) -> Painter` (offscreen, cached per theme). The toolkit keeps no strong reference to a painter: only painters someone still holds at exit are released by the `atexit` handler (item 74).
- `testing.py`: `ensure_app() -> wx.App`; `render(draw: Callable[[Painter], None], size: tuple[int, int], theme=DEFAULT_THEME, renderer: str = "default") -> wx.Bitmap` (clears to `theme.background`; renderer "default" or "direct2d"); `pixel(bmp, x, y) -> RGB`; `differs(a, b, rect) -> bool`; `count(bmp, rect, color, tol=24) -> int`.

- [ ] **Step 1: Write the failing tests** in `test_theme_painter.py`:
  - `DEFAULT_THEME` has exactly the palette and background of Global Constraints; `with_alpha((53,224,255), 0.5) == (53,224,255,128)`.
  - `render(lambda p: p.rect(10, 10, 20, 20, fill=DEFAULT_THEME.cyan), (60, 40))`: `pixel(...,15,15) == cyan`, `pixel(...,5,5) == background` — for both renderers.
  - `cut_frame(0, 0, 40, 40, 12, fill=cyan)`: the top-right and bottom-left corner pixels (38, 1) and (1, 38) are background, the other two corners are cyan.
  - `text`: "STATUS" (size 12, weight 700) at x 4, baseline 20 paints pixels in rows 8–20 and none in rows 0–5 or 24–39 (it has no descenders); `text_width("STATUS", 12, 700) > text_width("STA", 12, 700) > 0`.
  - `fit("A long tab name that does not fit", 12, 60)` ends with "…" and `text_width(result) <= 60`; a short string comes back unchanged.
  - `clip(0, 0, 10, 10)`: a rect drawn at (0, 0, 40, 40) inside it leaves (20, 20) background.
  - `translate(5, 5)`: a 1×1 rect at (0, 0) lands at (5, 5).
- [ ] **Step 2: Run** `…python.exe -B packages\wxhud\tests\test_theme_painter.py` — Expected: `ModuleNotFoundError: wxhud`.
- [ ] **Step 3: Implement** the files above. `with_alpha` rounds (`round(a * 255)`). `render` draws into a 32-bit `wx.Bitmap` through `wx.MemoryDC` and the chosen renderer's `CreateContext`. `text` turns the baseline into the context's top-left with `GetFullTextExtent` (top = baseline − (height − descent)).
- [ ] **Step 4: Run** the test — Expected: `FAILURES: none`.
- [ ] **Step 5: Commit** "Add the wxhud package: theme, painter and offscreen rendering".

### Task 2: Widget tree and Surface (hit-testing, hover, capture, focus, keys, invalidation)

**Files:**

- Create: `packages/wxhud/src/wxhud/events.py`, `.../widget.py`, `.../surface.py`; Modify: `.../testing.py` (input helpers)
- Test: `packages/wxhud/tests/test_surface.py`

**Interfaces — Consumes:** Task 1 (`Painter`, `measuring_painter`, `Theme`).
**Interfaces — Produces:**

- `events.py`: frozen dataclasses `MouseEvent(kind: str, x: float, y: float, button: int = 1, wheel: int = 0, mods: frozenset = frozenset())` with kinds `"enter" "leave" "move" "down" "up" "click" "wheel"`; `KeyEvent(key: str, mods: frozenset = frozenset(), char: str = "")` with keys `"tab" "enter" "space" "escape" "left" "right" "up" "down" "home" "end" "pageup" "pagedown" "backspace" "delete"` or `"char"`; mods from `{"ctrl", "shift", "alt"}`.
- `widget.py`: `class Widget` — attrs `rect: tuple[float, float, float, float]`, `children: list`, `parent`, `visible=True`, `enabled=True`, `flex=0`, `focusable` (class attr, False), `hovered`, `pressed`, `focused` (set by the surface), `surface`; methods `add(*widgets) -> Widget`, `remove(widget)`, `measure(painter, width) -> tuple[float, float]`, `layout(x, y, w, h)`, `paint(painter)` (paints visible children), `hit(x, y) -> Widget | None` (deepest visible child containing the point, else self), `on_mouse(event) -> bool`, `on_key(event) -> bool`, `on_focus(gained: bool)`, `invalidate()`, `relayout()`, `set_visible(bool)`, `set_enabled(bool)`; `is_shown()` (self and every ancestor visible) and `is_active()` (shown and enabled up the chain).
- `surface.py`: `class Surface(root: Widget, theme: Theme = DEFAULT_THEME, on_invalidate: Callable | None = None)` — `size`, `resize(w, h)`, `relayout()`, `paint(painter, region=None)` (background, then the root; with a `region` rect, subtrees whose rect does not intersect it are skipped; clears `dirty`), `invalidate(rect=None)` (None = all; `dirty` becomes the union; calls `on_invalidate(rect)`), `dirty`, `dispatch_mouse(event)`, `dispatch_key(event)`, `focus(widget | None)`, `focus_next(backwards=False)`, read-only `hovered`, `captured`, `focused`.
- `testing.py` adds `move(surface, x, y)`, `click(surface, x, y)`, `drag(surface, start, end)`, `wheel(surface, x, y, notches)`, `press(surface, key, *mods)`, `paint(surface) -> wx.Bitmap`.

Rules the tests pin: hover goes to the deepest *active* widget under the cursor (a disabled widget gets no events and hovers nothing); `"down"` captures that widget, marks it `pressed` and focuses it when focusable; while captured, `pressed` follows inside/outside; `"up"` releases and sends `"click"` only when the pointer is inside the captured widget; `"wheel"` goes to the nearest ancestor whose `on_mouse` returns True for it; Tab / Shift+Tab walk active focusable widgets in tree order and wrap; other keys go to the focused widget and bubble to its parents until one returns True; hiding, disabling or removing a widget that holds or contains the hover, capture or focus clears them.

- [ ] **Step 1: Write the failing tests** with small recorder widgets (fixed size, log every event): hit-testing of nested rects; enter/leave on move; down → capture → move out (`pressed` False) → up outside → no click; down → out → back in → up → click; wheel reaches a handler two levels up; Tab order over five widgets with one hidden and one disabled skips both and wraps; Shift+Tab reverses; Space goes to the focused widget, an unhandled key bubbles to the parent; hiding the focused widget's parent clears `focused` and Space reaches nothing; `invalidate((10,10,5,5))` then `invalidate((20,20,5,5))` leaves `dirty == (10,10,15,15)` and calls `on_invalidate` twice; `paint` clears `dirty`; `paint(painter, region=(0,0,10,10))` does not call `paint` of a recorder laid out at (50,50); `resize` lays out the root at the full size.
- [ ] **Step 2: Run** `test_surface.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `events.py`, `widget.py`, `surface.py` and the input helpers.
- [ ] **Step 4: Run** `test_surface.py` and `test_theme_painter.py` — Expected: `FAILURES: none` in both.
- [ ] **Step 5: Commit** "Add the wxhud widget tree and surface: hit-testing, hover, capture, focus and invalidation".

### Task 3: Stacks and the scroll view

**Files:** Create `packages/wxhud/src/wxhud/layout.py`, `.../scroll.py`; Modify `.../surface.py` (the `ensure_visible` hook in `focus`); Test `packages/wxhud/tests/test_layout_scroll.py`.

**Interfaces — Consumes:** Task 2 (`Widget`, `Surface`, events, testing helpers).
**Interfaces — Produces:** `Column(*children, gap=0, padding=0, align="stretch")`, `Row(*children, gap=0, padding=0, align="center")` (`padding` int or `(top, right, bottom, left)`; `align` "start" | "center" | "end" | "stretch" across the main axis), `Spacer(w=0, h=0)`; `ScrollView(child: Widget, step: float | None = None)` with `offset`, `content_height`, `scroll_to(y)` (clamped to `0..max(0, content_height − viewport)`), `ensure_visible(rect)`; `Surface.focus` calls `ensure_visible` on every `ScrollView` ancestor of the newly focused widget.

Rules: hidden children take no space; extra main-axis space goes to children with `flex > 0` in proportion to `flex`; a Column measures each child at its inner width; the scroll view paints its child shifted by `−offset` and clipped to its rect, hit-tests through the offset, draws a 6 px thumb only when the content is taller than the viewport, scrolls `3 × theme.row_h` per wheel notch (or `step`), pages on a track click and follows a thumb drag.

- [ ] **Step 1: Write the failing tests:** a Column of three 20 px children with gap 8 and padding 10 lays them at y 10, 38, 66; one hidden → two at 10, 38; a `flex=1` child takes the remaining height; a Row with `align="center"` centres a 10 px child in a 30 px row; nested Row in Column measure; a ScrollView of a 1,000 px Column in a 200 px viewport: wheel down one notch → `offset == 66`, clamped at the end, no thumb when the content is 150 px, a click on a child at viewport y 50 hits the child at content y `50 + offset`, nothing is painted outside the viewport (rows below it), focusing a widget at content y 600 scrolls it into view.
- [ ] **Step 2: Run** `test_layout_scroll.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `layout.py` and `scroll.py` (and the `ensure_visible` hook in `Surface.focus`).
- [ ] **Step 4: Run** all three wxhud test files — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add wxhud stacks and the scroll view".

### Task 4: Simple widgets

**Files:** Create `packages/wxhud/src/wxhud/widgets.py`; Modify `.../__init__.py` (exports); Test `packages/wxhud/tests/test_widgets.py`.

**Interfaces — Consumes:** Tasks 1–3.
**Interfaces — Produces:**

- `Label(text: str, size: float | None = None, color: RGB | None = None, weight: int = 400, upper: bool = False, align: str = "l")` with `set_text(text)`; draws `fit(text)` inside its rect.
- `Note(text: str = "")` (small GREEN text) with `show(text)` and `hide()` — timing stays with the caller.
- `StatusDot(state: str = "off")` states `"ok"` GREEN, `"warn"` AMBER, `"error"` RED, `"busy"` CYAN, `"off"` DIM; `set_state(state)`.
- `Bar(value: float = 0.0, color: RGB | None = None)` value clamped to 0..1 (NaN → 0); `set_value(v)`.
- `Button(text: str, on_click: Callable[[], None] | None = None, kind: str = "normal")` kinds `"normal"` (cyan), `"primary"` (filled cyan), `"danger"` (red); focusable; click, Space and Enter call `on_click`.
- `Toggle(value: bool = False, on_change: Callable[[bool], None] | None = None)` focusable; click and Space flip and call `on_change(new)`; `set_value(v)` never calls back.
- `Segmented(options: list[str], index: int = 0, on_change: Callable[[int], None] | None = None)` focusable; a click on a segment or Left/Right selects and calls back only when the index changes; `set_index(i)` never calls back.

Rules: every widget invalidates itself when its look changes (hover, press, focus, value); a disabled widget draws its colours at half alpha, ignores input and never calls back; focused widgets draw a 1 px CYAN focus ring.

- [ ] **Step 1: Write the failing tests:** each widget's natural `measure` grows with its text; a Label in a 50 px rect with long text ends in "…" and draws no pixel right of its rect; a Toggle draws a CYAN knob area when on and none when off (`count(...)`), click flips it and calls back once, Space flips it when focused, `set_value` does not call back; Button: hover changes its pixels (`differs`), click and Enter call back, press–drag out–release outside does not, disabled: no callback, no hover change, skipped by Tab; Segmented: a click on the third option calls back with 2, Right from the last does not call back, `set_index` silent; StatusDot colours per state; Bar at 0.5 fills about half its width with its colour; Note shows and hides; changing a Toggle invalidates only its own rect.
- [ ] **Step 2: Run** `test_widgets.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `widgets.py` and the exports.
- [ ] **Step 4: Run** all wxhud test files — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add the simple wxhud widgets".

### Task 5: Tabs and Section

**Files:** Create `packages/wxhud/src/wxhud/containers.py`; Modify `.../__init__.py`; Test `packages/wxhud/tests/test_containers.py`.

**Interfaces — Consumes:** Tasks 1–4.
**Interfaces — Produces:**

- `Tabs(pages: list[tuple[str, Widget]], index: int = 0, on_change: Callable[[int], None] | None = None)`: a header row (upper-case 11 px labels, the current one CYAN with a 2 px underline, the rest DIM) above the current page; only the current page is visible; `select(i)` (calls back), `index`; the header is focusable and takes Left/Right.
- `Section(title: str, *children: Widget, advanced: tuple[Widget, ...] = ())`: a 1 px separator (CYAN at 0.12 alpha), the title (10 px, 700, upper case, DIM) and a Column of the children; with `advanced`, an "ADVANCED ▸" / "ADVANCED ▾" link at the right of the title row toggles a second Column, collapsed by default; `expanded`.

- [ ] **Step 1: Write the failing tests:** Tabs shows only the selected page (others `is_shown()` False), a click on the second label selects it and calls back with 1, Right from the last label stays and does not call back, switching tabs while a widget of the old page is focused clears the focus; Section: no ADVANCED link without advanced children, the advanced part starts hidden, a click on the link shows it and the section grows by its height (relayout), collapsing again while one of its toggles is focused clears the focus.
- [ ] **Step 2: Run** `test_containers.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `containers.py` and the exports.
- [ ] **Step 4: Run** all wxhud test files — Expected: `FAILURES: none` in each.
- [ ] **Step 5: Commit** "Add wxhud tabs and sections".

### Task 6: The window adapter and a gallery

**Files:** Create `packages/wxhud/src/wxhud/window.py`, `packages/wxhud/examples/gallery.py`; Modify `.../__init__.py`, `packages/wxhud/README.md` (widget list, how to run the gallery and the tests); Test `packages/wxhud/tests/test_window.py`.

**Interfaces — Consumes:** Tasks 1–5.
**Interfaces — Produces:** `SurfaceWindow(parent: wx.Window, root: Widget, theme: Theme = DEFAULT_THEME, renderer: str = "auto")` — a `wx.Window` with `wx.BG_STYLE_PAINT`, `surface: Surface`, `scale: float` (from `GetDPIScaleFactor()`; settable for tests), `render_to_bitmap() -> wx.Bitmap` (the same paint path, offscreen); `"auto"` picks Direct2D when `wx.GraphicsRenderer.GetDirect2DRenderer()` exists, else the default renderer.

Rules: paint with `wx.AutoBufferedPaintDC` and the chosen renderer's context scaled by `scale`, passing the update region's bounding box (in logical coordinates) to `Surface.paint` as `region`; logical size = physical size / `scale`; wx mouse events (left down/up, motion, leave window, mouse wheel) and key events (key down for named keys and Ctrl/Shift/Alt, char for text) become `MouseEvent`/`KeyEvent` in logical coordinates; `on_invalidate` calls `RefreshRect` on the physical rect rounded outward; the window takes keyboard focus on click.

- [ ] **Step 1: Write the failing tests** (a frame that is never shown, `wx.Frame(None)` + `SurfaceWindow`): `render_to_bitmap()` equals `testing.paint(window.surface)` pixel for pixel at scale 1; at `scale = 1.5` a synthetic `wx.EVT_LEFT_DOWN`/`UP` at physical (75, 45) (sent with `ProcessEvent`) clicks the Button laid out at logical (50, 30); an invalidated logical rect (10, 10, 5, 5) at scale 1.5 refreshes a physical rect covering (15, 15)–(23, 23) (record `RefreshRect` calls); a synthetic Tab key event moves the surface focus; the chosen renderer is "direct2d" on this machine with `"auto"`.
- [ ] **Step 2: Run** `test_window.py` — Expected: ImportError.
- [ ] **Step 3: Implement** `window.py`, and `examples/gallery.py`: a plain, framed `wx.Frame` (the borderless HudFrame comes in plan 2) holding a `SurfaceWindow` with Tabs → a Section per widget kind (Label, Note, StatusDot states, Bars, Buttons of each kind plus a disabled one, Toggle, Segmented, a long ScrollView) — run by hand with `…python.exe packages\wxhud\examples\gallery.py`.
- [ ] **Step 4: Run** every wxhud test file and the app's suite (`for f in tests/test_*.py …`) — Expected: `FAILURES: none` everywhere (the app is untouched).
- [ ] **Step 5: Commit** "Add the wxhud window adapter and a widget gallery".

### Finish

Final review by a fresh reviewer on the most capable model (package from `review-package`, this plan, the spec, the Review Focus, the ledger's rulings), one fix pass for Critical/Important with tests that fail first, then rebase, `merge --ff-only` into main, and keep the worktree and branch (plans 2–5 continue on them) — **no push, no release**. The gallery is the user's first look at wxhud; offer to launch it.
