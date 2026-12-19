# wxhud

The scDashBoard drawn toolkit: the overlay's visual language (cut corners,
cyan accents, small uppercase labels, the overlay palette) as wxPython
widgets, so the main window never looks like a last-century Windows dialog.

Piece 2 of the design in `docs/superpowers/specs/2026-12-19-piece2-wxhud-design.md`.
This is task 1 of the plan `docs/superpowers/plans/2026-12-19-wxhud-core.md`:
the package, the theme, the painter and offscreen rendering.

## Layout

```text
packages/wxhud/
  pyproject.toml        name wxhud, version 0.1.0, wxPython only, Python 3.12+
  src/wxhud/
    theme.py            the palette, fonts and metrics in one place
    painter.py          the drawing vocabulary on a wx.GraphicsContext
    testing.py          headless helpers: offscreen render, pixel reads
  tests/                plain-script tests, headless, never show a window
```

## Running the tests

From the repository root, with the project virtual environment:

```text
.venv\Scripts\python.exe -B packages\wxhud\tests\test_theme_painter.py
```

Each test inserts `packages/wxhud/src` on `sys.path`; there is no install in
this plan (the editable install and CI come with plan 4 of the five).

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
