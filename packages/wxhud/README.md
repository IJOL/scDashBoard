# wxhud

The scDashBoard drawn toolkit: the overlay's visual language (cut corners,
cyan accents, small uppercase labels, the overlay palette) as wxPython
widgets, so the main window never looks like a last-century Windows dialog.

Piece 2 of the design in `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md`.
The plans `docs/superpowers/plans/2026-12-19-wxhud-core.md` and
`docs/superpowers/plans/2026-12-20-wxhud-input-window.md` build it; the
package provides the theme, the painter and offscreen rendering, the icon
glyphs, the clipboard helpers, the widget tree and the surface, the stacks
and the scroll view, the widgets and the containers, the text field, the
path field, the slider, the table, the window chrome, the frame and the
dialog, the tray icon, and the window adapter.

## Layout

```text
packages/wxhud/
  pyproject.toml        name wxhud, version 0.1.0, wxPython only, Python 3.12+
  src/wxhud/
    theme.py            the palette, fonts and metrics in one place
    painter.py          the drawing vocabulary on a wx.GraphicsContext; fit() cuts a text to
                        one line with an ellipsis, wrap() takes the lines that it needs
    events.py           the synthetic mouse and key events
    widget.py           the widget base class: rect, children, input hooks
    surface.py          the widget tree: layout, hit-testing, focus, invalidation
    layout.py           the stacks (Column, Row) and the Spacer
    scroll.py           the vertical scroll view
    widgets.py          the simple widgets (the list below)
    containers.py       Tabs, Section and Group
    icons.py            the icon glyphs as Segoe MDL2 Assets glyph characters, by name
    clipboard.py        the clipboard helpers (paste, copy)
    textfield.py        TextField: caret, selection, masked mode
    pathfield.py        PathField: a text field with a folder button
    slider.py           Slider: the 0..1 press-drag-release bar
    table.py            Table and TableColumn: the capture table
    chrome.py           Chrome: the drawn window chrome around a tree
    frame.py            HudFrame: the borderless main-window frame
    dialog.py           ConfirmDialog and confirm(): the modal confirm
    tray.py             TrayIcon and MenuItem: the tray icon
    window.py           SurfaceWindow, the wx window adapter
    testing.py          headless helpers: offscreen render, pixel reads, input
  examples/
    gallery.py          every widget of the toolkit in one framed window
  tests/                plain-script tests, headless, never show a window
```

## The widgets

- `Label` — text, fitted to its room with an ellipsis.
- `Note` — a small green inline note ("✓ saved"); `show()` and `hide()`, the
  timing stays with the caller.
- `StatusDot` — one dot: ok, warn, error, busy or off.
- `Bar` — a small value bar, 0..1 (hull, health).
- `Button` — normal, primary or danger; click, Space and Enter call back. `small=True` is the
  mockups' `.mini`. `deliberate=True` is for what must not happen by accident: it takes neither
  the second half of a double click nor a click on it when a layout or a scroll has just slid it
  under a resting pointer.
- `IconButton` — a named icon glyph (icons.ICONS) as a click: plain, close or the `.mini` normal.
- `Toggle` — a switch; click and Space flip it.
- `Segmented` — a segmented choice; click and Left/Right select.
- `TextField` — a single-line editable field: caret, selection, paste, commit on Enter or focus
  loss, and a masked mode with a SHOW / HIDE toggle. `on_enter` and `on_escape` come after the
  field's own part, never on a loss of focus; `placeholder_stays` keeps the placeholder while it
  is focused and empty.
- `PathField` — a text field with a folder button: the button asks (a `wx.DirDialog` by default),
  and the chosen path becomes the field's committed value.
- `Slider` — a 0..1 bar you press, drag and release; the keys step it; the overlay's track and
  marker.
- `Table` — the capture table: header, rows, hover and selection tints, action icons at the
  row's end, and inline rename with a TextField; `TableColumn` gives a column its width,
  flex, kind (text, bar, dot) and alignment.
- `Tabs` — a header row of upper-case labels above the selected page.
- `Section` — a titled separator with a collapsible ADVANCED part.
- `Group` — a title row with a chevron and a note that opens and closes what is
  under it.
- `Column`, `Row` — the stacks; `Spacer` — fixed empty space between widgets.
- `ScrollView` — a vertical scroll view: wheel, thumb drag, track click. The
  wheel belongs to the view that moves: a notch that shifts the list — even
  only part of the way to its end — stays with the list, and a notch that
  moves nothing (the list is at its end that way) goes on to the parent, so
  a list inside a page that scrolls too lets the page scroll once the list
  is spent.
- `SurfaceWindow` — the wx window that hosts and paints a widget tree (below).
- `Chrome` — the drawn window chrome: cut corners, title row, status dot, icon buttons.
- `HudFrame` — the borderless main window: the chrome around a tree, the native caption stripped, drag to move.
- `ConfirmDialog` — the modal confirm: a message, Cancel and OK; `confirm()` builds one, shows it and returns the answer.
  `cancel=None` makes it a notice: OK alone, at the right and focused (also when danger). A message line wider
  than 480 px is cut in as many Labels as it needs (`Painter.wrap`); one that fits stays as it was written.
  `details=(title, things)` puts a list under the message, a point for each thing, that scrolls when it is long.
- `TrayIcon` — the tray icon: a tooltip, a menu built fresh from items, a left click, balloons. `destroy()` is final: call it once before exit.
- `MenuItem` — one tray-menu entry: label, callback, check state, enabled.

## Running the tests

From the repository root, with the project virtual environment:

```text
.venv\Scripts\python.exe -B packages\wxhud\tests\test_theme_painter.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_painter_contract.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_surface.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_layout_scroll.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_widgets.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_containers.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_window.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_window.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_final.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_followups.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_realpaint.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_final_review.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_followups.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_real_paint.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_icons_buttons.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_icons_buttons.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t1.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t1.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_textfield.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_textfield.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_pathfield_slider.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_pathfield_slider.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_table.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_table.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_frame_dialog.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_frame_dialog.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t3.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2b.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_exceptions.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t5.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2c.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2c.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_exceptions2.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4b.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_table2.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_tray_gallery.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_t6.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t2d.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_review_p2t2d.py
.venv\Scripts\python.exe -B packages\wxhud\tests\test_review_p2t4c.py
.venv\Scripts\python.exe -B packages\wxhud\tests\agent_table3.py
```

Each test inserts `packages/wxhud/src` on `sys.path`, so no install is needed
to run them; the app's editable install and CI come with plan 4 of the five.

## The window and the gallery

`wxhud.window.SurfaceWindow` is the toolkit's wx window adapter: a `wx.Window`
child that hosts a widget tree (a `Surface`) and paints it with the overlay's
look through the chosen renderer. It is the bridge between the drawn widget
tree and a real wx window. `HudFrame` and `ConfirmDialog` are the wx windows
built on it: each hosts its content in a `SurfaceWindow` and does the sizer
work itself.

The gallery lays every widget of the toolkit out in one framed window. Run it
from the repository root, with the project virtual environment:

```text
.venv\Scripts\python.exe packages\wxhud\examples\gallery.py
```

## Conventions

- One theme; the palette is exactly the overlay's, in RGB tuples.
- Tests compare RGB only (alpha is unreliable after `dc.Clear()`) and never
  hard-code a text width (the two renderers measure differently).
- A wx graphics context still alive at Python shutdown crashes the
  interpreter: painters release their context and font cache in an atexit
  handler, and offscreen rendering releases both in a `finally`.
