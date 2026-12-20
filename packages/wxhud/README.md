# wxhud

The scDashBoard drawn toolkit: the overlay's visual language (cut corners,
cyan accents, small uppercase labels, the overlay palette) as wxPython
widgets, so the main window never looks like a last-century Windows dialog.

Piece 2 of the design in `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md`.
The plan `docs/superpowers/plans/2026-12-19-wxhud-core.md` builds it in six
tasks; the package provides the theme, the painter and offscreen rendering,
the widget tree and the surface, the stacks and the scroll view, the widgets
and the containers, and the window adapter.

## Layout

```text
packages/wxhud/
  pyproject.toml        name wxhud, version 0.1.0, wxPython only, Python 3.12+
  src/wxhud/
    theme.py            the palette, fonts and metrics in one place
    painter.py          the drawing vocabulary on a wx.GraphicsContext
    events.py           the synthetic mouse and key events
    widget.py           the widget base class: rect, children, input hooks
    surface.py          the widget tree: layout, hit-testing, focus, invalidation
    layout.py           the stacks (Column, Row) and the Spacer
    scroll.py           the vertical scroll view
    widgets.py          the simple widgets (the list below)
    containers.py       Tabs and Section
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
  mockups' `.mini`.
- `IconButton` — a named icon glyph (icons.ICONS) as a click: plain, close or the `.mini` normal.
- `Toggle` — a switch; click and Space flip it.
- `Segmented` — a segmented choice; click and Left/Right select.
- `TextField` — a single-line editable field: caret, selection, paste, commit on Enter or focus
  loss, and a masked mode with a SHOW / HIDE toggle.
- `PathField` — a text field with a folder button: the button asks (a `wx.DirDialog` by default),
  and the chosen path becomes the field's committed value.
- `Slider` — a 0..1 bar you press, drag and release; the keys step it; the overlay's track and
  marker.
- `Table` — the capture table: header, rows, hover and selection tints, action icons at the
  row's end, and inline rename with a TextField; `TableColumn` gives a column its width,
  flex, kind (text, bar, dot) and alignment.
- `Tabs` — a header row of upper-case labels above the selected page.
- `Section` — a titled separator with a collapsible ADVANCED part.
- `Column`, `Row` — the stacks; `Spacer` — fixed empty space between widgets.
- `ScrollView` — a vertical scroll view: wheel, thumb drag, track click.
- `SurfaceWindow` — the wx window that hosts and paints a widget tree (below).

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
```

Each test inserts `packages/wxhud/src` on `sys.path`, so no install is needed
to run them; the app's editable install and CI come with plan 4 of the five.

## The window and the gallery

`wxhud.window.SurfaceWindow` is the toolkit's only wx window: a `wx.Window`
child that hosts a widget tree (a `Surface`) and paints it with the overlay's
look through the chosen renderer. It is the bridge between the drawn widget
tree and a real `wx.Frame`; give it a sizer slot inside a frame and call
`frame.Layout()`.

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
