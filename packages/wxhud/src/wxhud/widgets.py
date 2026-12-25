"""The simple widgets of the overlay's visual language.

Label, Note, StatusDot, Bar, Button, IconButton, Toggle and Segmented: the look the
approved mockups fix (slate pills and tracks, one 50 % CYAN border around a
segmented control with the selected segment tinted 20 %, 1 px borders and
bold captions), the constructors the plan fixes, the colours taken from the
painter's theme while painting and from the measuring painter's theme while
measuring, and a half-alpha look when the widget is not active. Every
change of look invalidates the widget's own rect; a change of natural
size lays the tree out again, so a text change that keeps its natural
size — a live value in the same width — repaints the widget's own rect
alone, and lays the tree out again only when the text needs room it did
not have. Nothing repaints on its own.
"""

import math

from .painter import measuring_painter
from .theme import DEFAULT_THEME, with_alpha
from .widget import Widget


def _baseline(rect, size):
    """A baseline that centres the text vertically in the rect."""
    return rect[1] + rect[3] / 2 + size * 0.35


def _slate(theme):
    """The mockups' slate (the pill #2a3a48, the track #1c2a36): DIM at a
    quarter over the window background, opaque so a disabled widget can
    halve it again."""
    dim, background = theme.dim, theme.background
    return tuple(round(dim[i] * 0.25 + background[i] * 0.75) for i in range(3))


def _text_room(painter, text, size, weight):
    """The room `text` needs at its natural size: the measured width
    rounded up, plus 1 px. Measuring runs on one renderer's painter and
    painting on another's (Direct2D measures some strings a fraction of a
    pixel wider than GDI+ does), so a widget laid out at its measured
    width must never be cut by the painter that paints it."""
    return math.ceil(painter.text_width(text, size, weight)) + 1


# The icon glyph's measured boxes, cached per glyph, size and renderer: every
# IconButton paint measured its glyph twice, glyph_box and icon (item 216).
_GLYPH_BOXES = {}


def _glyph_box(painter, glyph, size, colour, face):
    """The glyph's measured extent (width, height), cached per glyph, size
    and renderer — the colour only picks the font, the extent is its own."""
    key = (glyph, size, painter.renderer)
    box = _GLYPH_BOXES.get(key)
    if box is None:
        box = _GLYPH_BOXES[key] = painter.glyph_box(glyph, size, colour, face=face)
    return box


# The room a natural-size measurement runs at: wider than any text could
# ever need, so the measurement is the text's own and not the room's. A
# before/after comparison of two measurements shares this one room.
_NATURAL_ROOM = 1e9


class _Themed(Widget):
    """Shared look helpers: half alpha when not active, one text call."""

    def _colour(self, colour):
        """The colour at full strength, or half of it when disabled: an RGBA
        colour keeps its own alpha, halved."""
        if self.is_active():
            return colour
        if len(colour) == 4:
            return (*colour[:3], colour[3] // 2)
        return with_alpha(colour, 0.5)

    def _theme_of(self):
        """The surface's theme, or the default when not attached."""
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def _natural_size(self):
        """The widget's natural size right now, measured the way the
        layout measures it: a measuring painter on the surface's theme
        (the default theme when not attached), at a room wider than any
        text could need. Two of these compare equal exactly when the
        laid-out geometry does not change."""
        return self.measure(measuring_painter(self._theme_of()), _NATURAL_ROOM)

    def _natural_size_changed(self):
        """The natural size changed: when attached, the surface lays the
        whole tree out again — the room around the widget may have to
        follow — and repaints everything, as the Section's toggle does.
        An unattached widget has no surface to lay out or repaint."""
        if self.surface is not None:
            self.surface.relayout()
            self.surface.invalidate()

    def _replace_text(self, text):
        """The widget's text becomes `text`, and what repaints follows the
        natural size: only a change of it lays the whole tree out again —
        the room around the widget may have to follow — as
        `_natural_size_changed` does; a change that keeps the size, a live
        value in the same width, leaves the tree where it is and repaints
        the widget's own rect alone. An unattached widget has no surface to
        lay out or repaint: the text just changes."""
        if self.surface is None:
            self.text = text
            return
        before = self._natural_size()
        self.text = text
        if self._natural_size() != before:
            self._natural_size_changed()
        else:
            self.invalidate()

    def _draw_text(self, painter, text, size, colour, weight=400, align="l"):
        x, y, w, h = self.rect
        anchor = x if align == "l" else (x + w if align == "r" else x + w / 2)
        painter.text(anchor, _baseline(self.rect, size), text, size, colour, weight, align)


class Label(_Themed):
    """One line of text; too long for its rect, it ends in an ellipsis."""

    def __init__(self, text="", size=None, color=None, weight=400, upper=False, align="l"):
        super().__init__()
        self.text = text
        self.size = size  # None: the theme's body size
        self.color = color
        self.weight = weight
        self.upper = upper
        self.align = align

    def _size(self, theme):
        return self.size or theme.size_body

    def measure(self, painter, width):
        theme = painter.theme
        text = self.text.upper() if self.upper else self.text
        return (_text_room(painter, text, self._size(theme), self.weight), theme.row_h)

    def set_text(self, text):
        if text != self.text:
            self._replace_text(text)

    def paint(self, painter):
        theme = painter.theme
        size = self._size(theme)
        colour = self._colour(self.color or theme.text)
        text = self.text.upper() if self.upper else self.text
        fitted = painter.fit(text, size, self.rect[2], self.weight)
        self._draw_text(painter, fitted, size, colour, self.weight, self.align)


class Note(_Themed):
    """A short inline confirmation ("✓ saved"), shown and hidden by the app."""

    def __init__(self, text=""):
        super().__init__()
        self.text = text

    def show(self, text):
        self._replace_text(text)

    def hide(self):
        self._replace_text("")

    def measure(self, painter, width):
        theme = painter.theme
        # the same slack Label leaves: a natural-width Note must not cut on
        # Direct2D, which measures up to 0.34 px wider than GDI+
        return (math.ceil(painter.text_width(self.text, theme.size_small, 400)) + 1,
                theme.row_h)

    def paint(self, painter):
        if not self.text:
            return
        theme = painter.theme
        size = theme.size_small
        # fitted like a Label: a long Note ends in an ellipsis inside its
        # rect instead of running into its neighbours
        fitted = painter.fit(self.text, size, self.rect[2], 400)
        self._draw_text(painter, fitted, size, self._colour(theme.green))


class StatusDot(_Themed):
    """An 8 px dot: ok, warn, error, busy or off; off until its part reports."""

    STATES = {"ok": "green", "warn": "amber", "error": "red", "busy": "cyan", "off": "dim"}

    def __init__(self, state="off"):
        super().__init__()
        self.state = state

    def measure(self, painter, width):
        return (8.0, 8.0)

    def set_state(self, state):
        if state != self.state:
            self.state = state
            self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        colour = self._colour(getattr(theme, self.STATES.get(self.state, "dim")))
        x, y, w, h = self.rect
        # an 8 px dot at the start of the rect, centred vertically: a stretch
        # row must not centre it across the window (item 97)
        d = min(w, h, 8.0)
        painter.circle(x + d / 2, y + h / 2, d / 2, fill=colour)


class Bar(_Themed):
    """A small bar on a slate track: hull, health, any 0..1 value."""

    def __init__(self, value=0.0, color=None):
        super().__init__()
        self.color = color
        self.value = self._clamp(value)

    @staticmethod
    def _clamp(value):
        """Anything that is not a finite number (None from telemetry that
        does not have the value yet, NaN) draws empty."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return 0.0
        if value != value or value in (float("inf"), float("-inf")):
            return 0.0
        return min(max(0.0, value), 1.0)

    def measure(self, painter, width):
        return (40.0, 6.0)

    def set_value(self, value):
        value = self._clamp(value)
        if value != self.value:
            self.value = value
            self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        painter.rect(x, y, w, h, fill=self._colour(_slate(theme)))
        if self.value > 0:
            painter.rect(x, y, w * self.value, h, fill=self._colour(self.color or theme.cyan))


class Button(_Themed):
    """A click: normal (border and bold caption), primary (filled) or danger;
    `small` is the mockups' `.mini`: the 10 px bold caption with 6 px of
    padding each side. `deliberate` is for what must not happen by accident:
    it takes neither the second half of a double click nor a click on it when
    a layout or a scroll has just slid it under a resting pointer."""

    focusable = True

    def __init__(self, text="", on_click=None, kind="normal", small=False, deliberate=False):
        super().__init__()
        self.text = text
        self.on_click = on_click
        self.kind = kind
        self.small = small
        self.deliberate = deliberate
        self._stray = False  # the press under way was not meant for it

    def _bold_colour(self, theme):
        return theme.red if self.kind == "danger" else theme.cyan

    def _caption_size(self, theme):
        """The caption size: the `.mini` one is the theme's label size
        (10 px), the normal one the mockups' small size (11 px)."""
        return theme.size_label if self.small else theme.size_small

    def measure(self, painter, width):
        theme = painter.theme
        caption = painter.text_width(self.text, self._caption_size(theme), 700)
        if self.small:
            # `.mini`: the caption's own width rounded up — the layout snaps
            # widths to whole pixels and Direct2D measures a fraction wider
            # than GDI+ — plus 6 px each side. The fit then leaves a pixel of
            # each side's padding to absorb the rounding, so the caption is
            # never cut at the natural width.
            return (math.ceil(caption) + 12, theme.row_h)
        return (caption + 16, theme.row_h)

    def on_mouse(self, event):
        if event.kind in ("enter", "leave", "down", "up"):
            self.invalidate()
        elif event.kind == "move" and self.surface is not None and self.surface.captured is self:
            self.invalidate()
        if event.kind == "down":
            self._stray = self.deliberate and (event.double or self.surface.slid_under is self)
        if event.kind == "click" and self.is_active() and self.on_click is not None and not self._stray:
            self.on_click()
        return False

    def on_key(self, event):
        if event.key in ("space", "enter") and self.is_active() and self.on_click is not None:
            self.on_click()
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        size = self._caption_size(theme)  # the mockups' caption size
        bold = self._bold_colour(theme)
        # while the surface owns the pointer (a press captured), the look
        # follows `pressed` alone: the hover still names the widget during
        # a drag, and dragging out must show that releasing there does
        # nothing
        if self.surface is not None and self.surface.captured is self:
            hot = self.pressed
        else:
            hot = (self.hovered or self.pressed) and self.is_active()
        if self.kind == "primary":
            painter.rect(x, y, w, h, fill=self._colour(theme.cyan))
            if hot:
                # a translucent look over the fill, like the normal kind
                painter.rect(x, y, w, h, fill=with_alpha(theme.text, 0.12))
            colour = self._colour(theme.dark)
        else:
            if hot:
                painter.rect(x, y, w, h, fill=with_alpha(bold, 0.15))
            # the mockups' border: the caption colour at 60 %
            painter.rect(x, y, w - 1, h - 1, stroke=self._colour(with_alpha(bold, 0.6)), sw=1)
            colour = self._colour(bold)
        # the room the caption may take: `.mini` keeps its 6 px of padding
        # each side minus the pixel absorbed by the rounded-up measure, the
        # normal kind the mockups' slack
        fitted = painter.fit(self.text, size, w - (10 if self.small else 8), 700)
        self._draw_text(painter, fitted, size, colour, 700, "c")
        if self.focused:
            # on the CYAN fill of the primary kind a CYAN ring would vanish
            # into it: the dark one contrasts with the fill itself
            ring = theme.dark if self.kind == "primary" else theme.cyan
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=ring, sw=1)


class IconButton(_Themed):
    """A named icon glyph (icons.ICONS) as a click. "plain" and "close" draw
    the glyph alone — DIM at rest, CYAN or RED when hovered — for the window
    title row; "normal" is the mockups' `.mini`: a CYAN glyph in a 1 px CYAN
    60 % border around the rect. The glyph is always drawn at 12 px, centred
    in the rect."""

    focusable = True

    _GLYPH_SIZE = 12.0  # every kind draws its glyph at 12 px

    def __init__(self, icon, on_click=None, kind="plain"):
        super().__init__()
        from .icons import ICONS  # local: icons has no imports of its own
        if icon not in ICONS:
            # an unknown name fails where the button is made, not at paint
            # time, where it would take the whole surface paint down
            raise KeyError(icon)
        self.icon = icon
        self.on_click = on_click
        self.kind = kind

    def _glyph_width(self, painter, theme):
        """The icon glyph's width at the drawing size in the icon face."""
        from .icons import ICONS  # local: icons has no imports of its own
        return painter.text_width(ICONS[self.icon], self._GLYPH_SIZE, 400,
                                  face=theme.font_icons)

    def measure(self, painter, width):
        theme = painter.theme
        if self.kind == "normal":
            # the `.mini` look: the glyph plus 6 px of padding each side,
            # one row tall
            return (self._glyph_width(painter, theme) + 12, theme.row_h)
        return (22.0, 22.0)  # plain and close: the title row's square

    def on_mouse(self, event):
        if event.kind in ("enter", "leave", "down", "up"):
            self.invalidate()
        elif event.kind == "move" and self.surface is not None and self.surface.captured is self:
            self.invalidate()
        if event.kind == "click" and self.is_active() and self.on_click is not None:
            self.on_click()
        return False

    def on_key(self, event):
        if event.key in ("space", "enter") and self.is_active() and self.on_click is not None:
            self.on_click()
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        # while the surface owns the pointer (a press captured), the look
        # follows `pressed` alone: the hover still names the widget during
        # a drag, and dragging out must show that releasing there does
        # nothing
        if self.surface is not None and self.surface.captured is self:
            hot = self.pressed
        else:
            hot = (self.hovered or self.pressed) and self.is_active()
        if self.kind == "normal":
            if hot:
                # the `.mini` hover and press tint, like the small Button's
                painter.rect(x, y, w, h, fill=with_alpha(theme.cyan, 0.15))
            # the mockups' border: the CYAN at 60 % around the rect, on
            # whole pixels like the Button's
            painter.rect(x, y, w - 1, h - 1, stroke=self._colour(with_alpha(theme.cyan, 0.6)), sw=1)
            colour = self._colour(theme.cyan)
        else:
            if hot and self.kind == "close":
                colour = theme.red
            elif hot:
                colour = theme.cyan
            else:
                colour = theme.dim
            colour = self._colour(colour)
        # clipped to the rect only when the rect is smaller than the glyph's
        # measured box (plus the antialiasing halo's room): a clip changes
        # Direct2D's glyph rendering (grayscale instead of ClearType), so
        # sizes that fit draw unclipped. The box is cached per glyph, size
        # and renderer: every paint measured the glyph twice (item 216)
        from .icons import ICONS  # local: icons has no imports of its own
        glyph_w, glyph_h = _glyph_box(painter, ICONS[self.icon], self._GLYPH_SIZE,
                                      colour, theme.font_icons)
        if w < glyph_w + 2 or h < glyph_h + 2:
            with painter.clip(x, y, w, h):
                painter.icon(x + w / 2, y + h / 2, self.icon, self._GLYPH_SIZE, colour)
        else:
            painter.icon(x + w / 2, y + h / 2, self.icon, self._GLYPH_SIZE, colour)
        if self.focused:
            # the focus ring Button draws, just inside the rect: for the
            # `.mini` kind it sits one pixel inside the border
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)


class Toggle(_Themed):
    """A 30 x 14 pill: CYAN with a dark knob on the right when on, slate
    with a DIM knob on the left when off."""

    focusable = True

    def __init__(self, value=False, on_change=None):
        super().__init__()
        self._value = bool(value)
        self.on_change = on_change

    @property
    def value(self):
        return self._value

    def measure(self, painter, width):
        return (30.0, 14.0)  # the mockup's pill

    def set_value(self, on):
        self._set_value(bool(on), notify=False)

    def _set_value(self, on, notify):
        on = bool(on)
        if on == self._value:
            return
        self._value = on
        self.invalidate()
        if notify and self.on_change is not None:
            self.on_change(on)

    def _pill(self):
        """The pill's rect: 30 x 14 at the start of the widget's rect,
        centred vertically. It is the whole of the widget's hit area: the
        surface hits the full rect, so the widget itself refuses a click
        outside the pill (a stretched row must not flip it)."""
        x, y, w, h = self.rect
        pw, ph = min(w, 30.0), min(h, 14.0)
        return (x, y + (h - ph) / 2, pw, ph)

    def on_mouse(self, event):
        if event.kind in ("enter", "leave", "down", "up"):
            self.invalidate()
        elif event.kind == "move" and self.surface is not None and self.surface.captured is self:
            self.invalidate()
        if event.kind == "click":
            px, py, pw, ph = self._pill()
            if px <= event.x < px + pw and py <= event.y < py + ph:
                self._set_value(not self._value, notify=True)
        return False

    def on_key(self, event):
        if event.key == "space":
            self._set_value(not self._value, notify=True)
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, py, pw, ph = self._pill()
        radius = ph / 2
        if self._value:
            painter.rect(x, py, pw, ph, fill=self._colour(theme.cyan), radius=radius)
            knob = self._colour(theme.dark)
            cx = x + pw - radius
        else:
            painter.rect(x, py, pw, ph, fill=self._colour(_slate(theme)), radius=radius)
            knob = self._colour(theme.dim)
            cx = x + radius
        painter.circle(cx, py + ph / 2, radius - 3, fill=knob)
        if self.focused:
            # the ring follows the pill just inside its edge: a square ring
            # at the rect's edge would show only at the corners of the
            # round pill, and a CYAN one would vanish on the CYAN fill
            # when the Toggle is on
            ring = theme.dark if self._value else theme.cyan
            painter.rect(x + 1, py + 1, pw - 2, ph - 2, stroke=ring, sw=1,
                         radius=max(radius - 1, 0.0))


class Segmented(_Themed):
    """A row of options inside one 50 % CYAN border; the selected segment is
    tinted 20 % CYAN with CYAN text, the others DIM text. Each segment gets
    its natural share of the width, so a long option is never cut."""

    focusable = True

    def __init__(self, options, index=0, on_change=None):
        super().__init__()
        self.options = list(options)
        self._index = index
        self.on_change = on_change

    @property
    def index(self):
        return self._index

    def _shares(self, painter, theme):
        """Each option's natural share of the width: its text at the size
        and weight it is drawn with, plus padding."""
        return [painter.text_width(option, theme.size_label, 700) + 16 for option in self.options]

    def _bounds(self, theme):
        """The segment edges inside the rect, in surface coordinates: each
        segment takes its natural share, so a long option is never cut."""
        shares = self._shares(measuring_painter(theme), theme)
        total = sum(shares)
        x, y, w, h = self.rect
        edges = [x]
        for share in shares:
            edges.append(edges[-1] + w * share / total)
        return edges

    def set_index(self, index):
        self._select(index, notify=False)

    def _select(self, index, notify):
        if not 0 <= index < len(self.options) or index == self._index:
            return
        self._index = index
        self.invalidate()
        if notify and self.on_change is not None:
            self.on_change(index)

    def on_mouse(self, event):
        if event.kind in ("enter", "leave", "down", "up"):
            self.invalidate()
        elif event.kind == "move" and self.surface is not None and self.surface.captured is self:
            self.invalidate()
        if event.kind == "click":
            self._select(self._segment_at(event.x), notify=True)
        return False

    def _segment_at(self, x):
        edges = self._bounds(self._theme_of())
        for i in range(len(self.options) - 1):
            if x < edges[i + 1]:
                return i
        return len(self.options) - 1

    def on_key(self, event):
        if event.key == "right":
            self._select(self._index + 1, notify=True)
            return True
        if event.key == "left":
            self._select(self._index - 1, notify=True)
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def measure(self, painter, width):
        theme = painter.theme
        total = sum(self._shares(painter, theme))
        return (total + 2, theme.row_h)

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        size = theme.size_label  # the mockups' option size
        edges = self._bounds(painter.theme)
        for i, option in enumerate(self.options):
            bx, bw = edges[i], edges[i + 1] - edges[i]
            if i == self._index:
                # through _colour, so a disabled control halves it too (94)
                painter.rect(bx, y, bw, h, fill=self._colour(with_alpha(theme.cyan, 0.2)))
                colour = self._colour(theme.cyan)
            else:
                colour = self._colour(theme.dim)
            fitted = painter.fit(option, size, bw - 8, 700)
            painter.text(bx + bw / 2, _baseline(self.rect, size), fitted, size,
                         colour, 700, "c")
        # one border at half CYAN around the whole control: a full-strength
        # one would count as CYAN in every third of the control; through
        # _colour so the disabled look halves it too (94)
        painter.rect(x, y, w - 1, h - 1, stroke=self._colour(with_alpha(theme.cyan, 0.5)), sw=1)
        if self.focused:
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)
