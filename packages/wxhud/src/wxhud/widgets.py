"""The simple widgets of the overlay's visual language.

Label, Note, StatusDot, Bar, Button, Toggle and Segmented: the look the
approved mockups fix (cut-free pills, 1 px borders, bold captions), the
colours taken from the painter's theme while painting and from the
measuring painter's theme while measuring, and a half-alpha look when the
widget is not active. Every change of look invalidates the widget's own
rect, so nothing repaints on its own.
"""

from .theme import with_alpha
from .widget import Widget


def _baseline(rect, size):
    """A baseline that centres the text vertically in the rect."""
    return rect[1] + rect[3] / 2 + size * 0.35


class _Themed(Widget):
    """Shared look helpers: half alpha when not active, one text call."""

    def _colour(self, colour):
        """The colour at full strength, or half of it when disabled."""
        return colour if self.is_active() else with_alpha(colour, 0.5)

    def _draw_text(self, painter, text, size, colour, weight=400, align="l"):
        x, y, w, h = self.rect
        anchor = x if align == "l" else (x + w if align == "r" else x + w / 2)
        painter.text(anchor, _baseline(self.rect, size), text, size, colour, weight, align)


class Label(_Themed):
    """One line of text; too long for its rect, it ends in an ellipsis."""

    def __init__(self, text="", color=None, weight=400, upper=False, align="l"):
        super().__init__()
        self.text = text
        self.color = color
        self.weight = weight
        self.upper = upper
        self.align = align

    def measure(self, painter, width):
        theme = painter.theme
        text = self.text.upper() if self.upper else self.text
        return (painter.text_width(text, theme.size_body, self.weight), theme.row_h)

    def set_text(self, text):
        if text != self.text:
            self.text = text
            self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        size = theme.size_body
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
        self.text = text
        self.invalidate()

    def hide(self):
        self.text = ""
        self.invalidate()

    def measure(self, painter, width):
        theme = painter.theme
        return (painter.text_width(self.text, theme.size_small, 400), theme.row_h)

    def paint(self, painter):
        if not self.text:
            return
        theme = painter.theme
        self._draw_text(painter, self.text, theme.size_small, self._colour(theme.green))


class StatusDot(_Themed):
    """An 8 px dot: ok, warn, error, busy or off."""

    STATES = {"ok": "green", "warn": "amber", "error": "red", "busy": "cyan", "off": "dim"}

    def __init__(self, state="ok"):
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
        painter.circle(x + w / 2, y + h / 2, min(w, h) / 2, fill=colour)


class Bar(_Themed):
    """A small bar on a dark track: hull, health, any 0..1 value."""

    def __init__(self, value=0.0, color=None):
        super().__init__()
        self.color = color
        self.value = self._clamp(value)

    @staticmethod
    def _clamp(value):
        value = float(value)
        if value != value:  # NaN draws an empty bar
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
        painter.rect(x, y, w, h, fill=self._colour(theme.dark))
        if self.value > 0:
            painter.rect(x, y, w * self.value, h, fill=self._colour(self.color or theme.cyan))


class Button(_Themed):
    """A click: normal (border and bold caption), primary (filled) or danger."""

    focusable = True

    def __init__(self, text="", kind="normal", on_click=None):
        super().__init__()
        self.text = text
        self.kind = kind
        self.on_click = on_click

    def _bold_colour(self, theme):
        return theme.red if self.kind == "danger" else theme.cyan

    def measure(self, painter, width):
        theme = painter.theme
        return (painter.text_width(self.text, theme.size_body, 700) + 16, theme.row_h)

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
        size = theme.size_body
        bold = self._bold_colour(theme)
        if self.kind == "primary":
            painter.rect(x, y, w, h, fill=self._colour(theme.cyan))
            colour = self._colour(theme.dark)
        else:
            if (self.hovered or self.pressed) and self.is_active():
                painter.rect(x, y, w, h, fill=with_alpha(bold, 0.15))
            painter.rect(x, y, w - 1, h - 1, stroke=self._colour(bold), sw=1)
            colour = self._colour(bold)
        fitted = painter.fit(self.text, size, w - 8, 700)
        self._draw_text(painter, fitted, size, colour, 700, "c")
        if self.focused:
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)


class Toggle(_Themed):
    """A 30 x 14 pill: CYAN with a dark knob on the right when on, dark with
    a DIM knob on the left when off."""

    focusable = True

    def __init__(self, on=False, on_change=None):
        super().__init__()
        self._value = bool(on)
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

    def on_mouse(self, event):
        if event.kind in ("enter", "leave", "down", "up"):
            self.invalidate()
        elif event.kind == "move" and self.surface is not None and self.surface.captured is self:
            self.invalidate()
        if event.kind == "click":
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
        x, y, w, h = self.rect
        radius = h / 2
        if self._value:
            painter.rect(x, y, w, h, fill=self._colour(theme.cyan), radius=radius)
            knob = self._colour(theme.dark)
            cx = x + w - radius
        else:
            painter.rect(x, y, w, h, fill=self._colour(theme.dark), radius=radius)
            knob = self._colour(theme.dim)
            cx = x + radius
        painter.circle(cx, y + h / 2, radius - 3, fill=knob)
        if self.focused:
            painter.rect(x + 1, y + 1, w - 2, h - 2, stroke=theme.cyan, sw=1)


class Segmented(_Themed):
    """A row of options inside one CYAN border; the selected one in CYAN
    text, the others DIM."""

    focusable = True

    def __init__(self, options, index=0, on_change=None):
        super().__init__()
        self.options = list(options)
        self._index = index
        self.on_change = on_change

    @property
    def index(self):
        return self._index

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
            x, y, w, h = self.rect
            per = w / len(self.options)
            self._select(int((event.x - x) / per), notify=True)
        return False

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
        total = sum(painter.text_width(option, theme.size_small, 400) for option in self.options)
        return (total + 8 * (len(self.options) + 1), theme.row_h)

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        per = w / len(self.options)
        size = theme.size_small
        # A border per segment in its own colour: a whole-control CYAN
        # border would drop CYAN pixels into every unselected third.
        for i, option in enumerate(self.options):
            colour = self._colour(theme.cyan if i == self._index else theme.dim)
            bx = x + per * i
            painter.rect(bx, y, per - 1, h - 1, stroke=colour, sw=1)
            fitted = painter.fit(option, size, per - 8, 400)
            painter.text(bx + per / 2, _baseline(self.rect, size), fitted, size,
                         colour, 400, "c")
        if self.focused:
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)
