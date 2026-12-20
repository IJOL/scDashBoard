"""The text field: a single-line editable field with the mockup's `.field`
look — CYAN at 5 % inside, a 1 px bottom border (CYAN at 45 %, full CYAN
while focused), the text in the monospace face, a selection in CYAN at 30 %,
a 1 px TEXT caret only while focused, and the placeholder in DIM.

The caret sits on a whole pixel column and the text scrolls sideways so the
caret stays inside; a long masked text keeps its caret left of the SHOW /
HIDE caption. Typing never lays the tree out again — the natural size is
fixed — it only invalidates the field's rect.
"""

from .painter import measuring_painter
from .theme import with_alpha
from .widgets import _Themed


def _blend(colour, alpha, under):
    """`colour` at `alpha` over `under`, as a flat RGB (no alpha channel)."""
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


class TextField(_Themed):
    """A single-line editable field. `clipboard` is any object with
    get_text() / set_text(s); None takes the system clipboard on first use,
    so the tests' fakes are never the real one."""

    focusable = True

    _PAD = 2.0  # the text's inset inside the field

    def __init__(self, text="", on_commit=None, on_change=None, masked=False,
                 placeholder="", clipboard=None):
        super().__init__()
        self.text = text
        self.on_commit = on_commit
        self.on_change = on_change
        self.masked = masked
        self.placeholder = placeholder
        self._clipboard = clipboard
        self.revealed = False
        self._caret = len(text)
        self._anchor = None  # the fixed end of a selection; None: no selection
        self._committed = text

    # -- state -------------------------------------------------------------------

    @property
    def caret(self):
        return self._caret

    @property
    def selection(self):
        if self._anchor is None:
            return (self._caret, self._caret)
        return (self._anchor, self._caret)

    def _sel_range(self):
        """The selection as (lo, hi), or None when there is none."""
        if self._anchor is None or self._anchor == self._caret:
            return None
        return (min(self._anchor, self._caret), max(self._anchor, self._caret))

    def measure(self, painter, width):
        return (120.0, painter.theme.row_h)

    def select_all(self):
        self._anchor = 0
        self._caret = len(self.text)
        self.invalidate()

    def set_text(self, text):
        """Replace the text and the committed value silently, the caret at
        the end and no selection."""
        self.text = text
        self._committed = text
        self._caret = len(text)
        self._anchor = None
        self.invalidate()

    # -- editing -------------------------------------------------------------------

    def _changed(self):
        if self.on_change is not None:
            self.on_change(self.text)
        self.invalidate()

    def _commit(self):
        """Enter or focus loss: commit only when the text differs from the
        last committed value, which it then becomes."""
        if self.text != self._committed:
            self._committed = self.text
            if self.on_commit is not None:
                self.on_commit(self.text)

    def _insert_text(self, text):
        if not text:
            return
        rng = self._sel_range()
        if rng:
            lo, hi = rng
            self.text = self.text[:lo] + text + self.text[hi:]
            self._caret = lo + len(text)
        else:
            self.text = self.text[:self._caret] + text + self.text[self._caret:]
            self._caret += len(text)
        self._anchor = None
        self._changed()

    def _delete(self, forward):
        """Remove the selection, or the character before (Backspace) / after
        (Delete) the caret. Nothing to remove: nothing changes, nothing is
        called."""
        rng = self._sel_range()
        if rng:
            lo, hi = rng
            self.text = self.text[:lo] + self.text[hi:]
            self._caret = lo
            self._anchor = None
            self._changed()
            return
        if forward:
            if self._caret < len(self.text):
                self.text = self.text[:self._caret] + self.text[self._caret + 1:]
                self._changed()
        elif self._caret > 0:
            self.text = self.text[:self._caret - 1] + self.text[self._caret:]
            self._caret -= 1
            self._changed()

    def _move(self, delta, extend):
        if extend:
            if self._anchor is None:
                self._anchor = self._caret
            self._caret = max(0, min(len(self.text), self._caret + delta))
        else:
            rng = self._sel_range()
            if rng:
                # collapse a selection to the edge it moves toward
                lo, hi = rng
                self._caret = lo if delta < 0 else hi
                self._anchor = None
            else:
                self._caret = max(0, min(len(self.text), self._caret + delta))
        self.invalidate()

    def _move_to(self, pos, extend):
        if extend:
            if self._anchor is None:
                self._anchor = self._caret
            self._caret = pos
        else:
            self._caret = pos
            self._anchor = None
        self.invalidate()

    def _restore(self):
        """Escape: back to the last committed text, no callbacks."""
        self.text = self._committed
        self._caret = len(self.text)
        self._anchor = None
        self.invalidate()

    # -- clipboard -----------------------------------------------------------------

    def _clip(self):
        if self._clipboard is None:
            from .clipboard import SystemClipboard  # lazy: never at import
            self._clipboard = SystemClipboard()
        return self._clipboard

    def _secret_hidden(self):
        return self.masked and not self.revealed

    def _copy(self):
        rng = self._sel_range()
        if rng and not self._secret_hidden():
            lo, hi = rng
            self._clip().set_text(self.text[lo:hi])

    def _cut(self):
        rng = self._sel_range()
        if rng and not self._secret_hidden():
            lo, hi = rng
            self._clip().set_text(self.text[lo:hi])
            self.text = self.text[:lo] + self.text[hi:]
            self._caret = lo
            self._anchor = None
            self._changed()

    def _paste(self):
        # line breaks at the ends dropped, inner ones become one space
        text = self._clip().get_text()
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = text.lstrip("\n").rstrip("\n").replace("\n", " ")
        if text:
            self._insert_text(text)

    # -- keys ----------------------------------------------------------------------

    def on_key(self, event):
        if not self.is_active():
            return False
        key = event.key
        mods = event.mods
        if key == "char":
            char = event.char
            if "ctrl" in mods:
                if char == "a":
                    self.select_all()
                elif char == "c":
                    self._copy()
                elif char == "x":
                    self._cut()
                elif char == "v":
                    self._paste()
                return True  # taken, whatever it does
            if "alt" in mods:
                return True  # taken, inserts nothing
            self._insert_text(char)  # Shift allowed, IME text included
            return True
        if key == "space":
            # the window sends the space bar as the named key, never a char
            if "ctrl" not in mods and "alt" not in mods:
                self._insert_text(" ")
            return True
        if key == "left":
            self._move(-1, "shift" in mods)
            return True
        if key == "right":
            self._move(1, "shift" in mods)
            return True
        if key == "home":
            self._move_to(0, "shift" in mods)
            return True
        if key == "end":
            self._move_to(len(self.text), "shift" in mods)
            return True
        if key == "backspace":
            self._delete(forward=False)
            return True
        if key == "delete":
            self._delete(forward=True)
            return True
        if key == "enter":
            self._commit()
            return True
        if key == "escape":
            self._restore()
            return True
        return False  # Tab, Up, Down and the rest reach the surface and the parents

    def on_focus(self, gained):
        if gained:
            self.select_all()  # Tab into the field selects all
        else:
            self._commit()  # losing the focus commits the edit
        self.invalidate()

    # -- mouse ---------------------------------------------------------------------

    def on_mouse(self, event):
        if not self.is_active():
            return False
        theme = self._theme_of()
        if event.kind == "down":
            if self.masked and event.x >= self._caption_left(theme):
                self.revealed = not self.revealed
                self.invalidate()
                return True
            self._caret = self._caret_at_x(event.x, theme)
            self._anchor = self._caret  # a drag extends from here
            self.invalidate()
            return True
        if event.kind == "move":
            if self.surface is not None and self.surface.captured is self:
                self._caret = self._caret_at_x(event.x, theme)
                self.invalidate()
            return True  # a plain move after the release changes nothing
        return False

    # -- geometry --------------------------------------------------------------------

    def _char_width(self, theme):
        """One monospace character at the field's size, in the mono face."""
        return measuring_painter(theme).text_width(".", theme.size_small, face=theme.font_mono)

    def _display(self):
        """What the field draws: the dots of a hidden secret, else the text."""
        return "\u2022" * len(self.text) if self._secret_hidden() else self.text

    def _caption_text(self):
        return "HIDE" if self.revealed else "SHOW"

    def _caption_width(self, theme):
        return measuring_painter(theme).text_width(self._caption_text(), theme.size_label, 700)

    def _caption_left(self, theme):
        x, _y, w, _h = self.rect
        return x + w - self._PAD - self._caption_width(theme)

    def _scroll(self, theme):
        """How far the text shifts left so the caret stays inside: past the
        right limit — the caption's left edge when masked — it scrolls."""
        x, _y, w, _h = self.rect
        caret_x = x + self._PAD + self._caret * self._char_width(theme)
        right_limit = self._caption_left(theme) if self.masked else (x + w - self._PAD)
        return max(0.0, caret_x - right_limit)

    def _caret_at_x(self, x, theme):
        """The character boundary nearest to a press, the scroll included."""
        x0, _y, _w, _h = self.rect
        cw = self._char_width(theme)
        index = round((x - (x0 + self._PAD) + self._scroll(theme)) / cw)
        return max(0, min(len(self.text), index))

    # -- paint ------------------------------------------------------------------------

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        field_bg = _blend(theme.cyan, 0.05, theme.background)
        painter.rect(x, y, w, h, fill=self._colour(field_bg))
        # the bottom border: the last row, CYAN at 45 % — full CYAN focused
        border = theme.cyan if self.focused else _blend(theme.cyan, 0.45, field_bg)
        painter.rect(x, y + h - 1, w, 1, fill=self._colour(border))
        with painter.clip(x, y, w, h):  # nothing is drawn outside the rect
            self._paint_body(painter, theme)

    def _paint_body(self, painter, theme):
        x, y, w, h = self.rect
        cw = self._char_width(theme)
        scroll = self._scroll(theme)
        text_x = x + self._PAD - scroll
        size = theme.size_small
        baseline = y + h / 2 + size * 0.35
        rng = self._sel_range()
        if rng:
            lo, hi = rng
            # the selection: CYAN at 30 % over exactly the selected characters
            painter.rect(text_x + lo * cw, y + 2, (hi - lo) * cw, h - 4,
                         fill=self._colour(_blend(theme.cyan, 0.30,
                                                  _blend(theme.cyan, 0.05, theme.background))))
        if not self.text and not self.focused and self.placeholder:
            painter.text(text_x, baseline, self.placeholder, size, self._colour(theme.dim), 400, "l")
        else:
            display = self._display()
            if display:
                painter.text(text_x, baseline, display, size, self._colour(theme.text), 400, "l",
                             face=theme.font_mono)
        if self.focused:
            # the caret: a 1 px TEXT line on a whole pixel column, steady
            caret_x = round(text_x + self._caret * cw)
            painter.rect(caret_x, y + 3, 1, h - 6, fill=self._colour(theme.text))
        if self.masked:
            painter.text(x + w - self._PAD, baseline, self._caption_text(), theme.size_label,
                         self._colour(theme.cyan), 700, "r")
