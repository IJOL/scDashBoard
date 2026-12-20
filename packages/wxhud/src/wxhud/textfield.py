"""The text field: a single-line editable field with the mockup's `.field`
look — CYAN at 5 % inside, a 1 px bottom border (CYAN at 45 %, full CYAN
while focused), the text in the monospace face, a selection in CYAN at 30 %,
a 1 px TEXT caret only while focused, and the placeholder in DIM.

The caret sits on a whole pixel column. The sideways scroll is state: it
moves by the smallest amount that keeps the caret inside the text area and
stays within [0, text width - visible width]; a press never changes it.
Positions come from the measured widths of the text's prefixes, so wide
(CJK) and combining text line up with the caret, and a long text draws only
its visible slice. A masked text keeps its dots, its selection and its caret
left of the SHOW / HIDE caption. Typing never lays the tree out again — the
natural size is fixed — it only invalidates the field's rect.
"""

import bisect

from .painter import measuring_painter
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
        self._scroll_x = 0.0  # the sideways scroll: state, never derived
        self._prefix_cache = None  # (text, the measured prefix widths)
        self._press_caret = None  # the caret a press set; a drag extends from it
        self._caption_press = False  # a press on the caption starts no drag

    # -- state -------------------------------------------------------------------

    @property
    def caret(self):
        return self._caret

    @property
    def committed(self):
        """The last committed value: the text's committed twin."""
        return self._committed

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

    def layout(self, x, y, w, h):
        super().layout(x, y, w, h)
        self._ensure_scroll()  # the rect fixes the scroll's bounds

    def select_all(self):
        self._anchor = 0
        self._caret = len(self.text)
        self._ensure_scroll()
        self.invalidate()

    def set_text(self, text):
        """Replace the text and the committed value silently, the caret at
        the end and no selection; the scroll follows the new text."""
        self.text = text
        self._committed = text
        self._caret = len(text)
        self._anchor = None
        self._ensure_scroll()
        self.invalidate()

    # -- editing -------------------------------------------------------------------

    def _changed(self):
        # the repaint first: a raising on_change must still leave the edit painted
        self.invalidate()
        if self.on_change is not None:
            self.on_change(self.text)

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
        self._ensure_scroll()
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
            self._ensure_scroll()
            self._changed()
            return
        if forward:
            if self._caret < len(self.text):
                self.text = self.text[:self._caret] + self.text[self._caret + 1:]
                self._anchor = None
                self._ensure_scroll()
                self._changed()
        elif self._caret > 0:
            self.text = self.text[:self._caret - 1] + self.text[self._caret:]
            self._caret -= 1
            self._anchor = None
            self._ensure_scroll()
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
            else:
                self._caret = max(0, min(len(self.text), self._caret + delta))
            # a caret change that does not extend clears the anchor: a click
            # must not leave a stale one behind
            self._anchor = None
        self._ensure_scroll()
        self.invalidate()

    def _move_to(self, pos, extend):
        if extend:
            if self._anchor is None:
                self._anchor = self._caret
            self._caret = pos
        else:
            self._caret = pos
            self._anchor = None
        self._ensure_scroll()
        self.invalidate()

    def _restore(self):
        """Escape: back to the last committed text, no callbacks."""
        self.text = self._committed
        self._caret = len(self.text)
        self._anchor = None
        self._ensure_scroll()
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
            self._ensure_scroll()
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
        kind = event.kind
        if kind == "down":
            self._caption_press = False
            if (self.masked and self._caption_has_room(theme)
                    and event.x >= self._caption_left(theme)):
                # a press on the caption toggles the reveal and starts no
                # drag: moves are ignored until the release, so a 1 px jitter
                # cannot move the caret or select from an earlier point
                self.revealed = not self.revealed
                self._caption_press = True
                self.invalidate()
                return True
            self._caret = self._caret_at_x(event.x, theme)
            self._anchor = None  # a press leaves no selection
            self._press_caret = self._caret
            self.invalidate()
            return True
        if kind == "move":
            if self.surface is not None and self.surface.captured is self:
                if not self._caption_press:
                    if self._press_caret is not None and self._anchor is None:
                        self._anchor = self._press_caret  # a drag extends from the press
                    self._caret = self._caret_at_x(event.x, theme)
                    self._ensure_scroll()
                    self.invalidate()
            return True  # a plain move after the release changes nothing
        if kind == "up":
            self._caption_press = False
            self._press_caret = None
            return True
        return False

    def capture_lost(self):
        """The surface dropped the capture (hidden, disabled, removed): end
        the press state so it does not outlive the capture."""
        self._press_caret = None
        self._caption_press = False

    # -- geometry --------------------------------------------------------------------

    def _prefix_widths(self, theme):
        """The measured width of every prefix of the text, in the mono face,
        cached per text: an edit remeasures only the prefixes from the common
        prefix on, so typing at the end measures one prefix, never the text."""
        text = self.text
        cache = self._prefix_cache
        if cache is not None and cache[0] == text:
            return cache[1]
        old_text, old_widths = cache if cache is not None else ("", [0.0])
        k = 0
        limit = min(len(old_text), len(text))
        while k < limit and old_text[k] == text[k]:
            k += 1
        widths = old_widths[:k + 1] if cache is not None else [0.0]
        mp = measuring_painter(theme)
        size = theme.size_small
        face = theme.font_mono
        for i in range(k + 1, len(text) + 1):
            widths.append(mp.text_width(text[:i], size, face=face))
        self._prefix_cache = (text, widths)
        return widths

    def _text_left(self):
        x, _y, _w, _h = self.rect
        return x + self._PAD

    def _caption_text(self):
        return "HIDE" if self.revealed else "SHOW"

    def _caption_width(self, theme):
        return measuring_painter(theme).text_width(self._caption_text(), theme.size_label, 700)

    def _caption_left(self, theme):
        """The caption's left edge: never left of the text's first cell, so a
        narrow masked field gives the caption no room of its own."""
        x, _y, w, _h = self.rect
        return max(x + self._PAD, x + w - self._PAD - self._caption_width(theme))

    def _caption_has_room(self, theme):
        """True when the caption leaves room for the text: without room, a
        press is a text press, never a caption press."""
        x, _y, _w, _h = self.rect
        return self._caption_left(theme) > x + self._PAD

    def _text_right(self, theme):
        """The text area's right edge: the caption's left edge when masked."""
        if self.masked:
            return self._caption_left(theme)
        x, _y, w, _h = self.rect
        return x + w - self._PAD

    def _ensure_scroll(self):
        """Keep the scroll state within [0, text width - visible width] and
        move it by the smallest amount that keeps the caret inside the text
        area. A press never calls this: a press never changes the scroll."""
        theme = self._theme_of()
        widths = self._prefix_widths(theme)
        left = self._text_left()
        right = self._text_right(theme)
        caret_x = left + widths[self._caret] - self._scroll_x
        if caret_x > right:
            self._scroll_x += caret_x - right
        elif caret_x < left:
            self._scroll_x += caret_x - left
        max_scroll = max(0.0, widths[len(self.text)] - max(0.0, right - left))
        self._scroll_x = min(max(0.0, self._scroll_x), max_scroll)

    def _caret_at_x(self, x, theme):
        """The character boundary nearest a press, by bisection over the
        measured prefix widths; the scroll is state and a press never changes
        it."""
        widths = self._prefix_widths(theme)
        first = self._text_left() - self._scroll_x
        lo, hi = 0, len(self.text)
        while lo < hi:
            mid = (lo + hi) // 2
            if first + widths[mid] < x:
                lo = mid + 1
            else:
                hi = mid
        if lo > 0 and abs(first + widths[lo - 1] - x) <= abs(first + widths[lo] - x):
            lo -= 1
        return lo

    # -- paint ------------------------------------------------------------------------

    def _display(self):
        """What the field draws: the dots of a hidden secret, else the text."""
        return "\u2022" * len(self.text) if self._secret_hidden() else self.text

    def _visible_slice(self, theme):
        """(lo, hi): the characters whose glyphs can show in the text area,
        one character of margin on each side. A long text draws only its
        slice, placed at its measured x: Direct2D's width of a long string
        drifts, a slice's does not."""
        widths = self._prefix_widths(theme)
        scroll = self._scroll_x
        left = self._text_left()
        right = self._text_right(theme)
        n = len(self.text)
        # the first boundary right of the area's left edge: the character
        # before it ends there, so it is the first character worth drawing
        j = bisect.bisect_right(widths, scroll, 1)
        lo = max(0, j - 2)
        # the first character starting at or past the area's right edge
        hi = bisect.bisect_left(widths, right - left + scroll, lo)
        return lo, min(n, hi + 1)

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
        widths = self._prefix_widths(theme)
        scroll = self._scroll_x
        text_left = x + self._PAD - scroll
        size = theme.size_small
        baseline = y + h / 2 + size * 0.35
        rng = self._sel_range()
        if self.masked:
            # the text and the selection stop left of the caption: nothing
            # runs under it; the caret is a 1 px column on a whole pixel,
            # held by the full-rect clip paint() already applies
            room = painter.clip(x, y, max(0.0, self._caption_left(theme) - x), h)
        else:
            room = painter.clip(x, y, w, h)
        with room:
            if rng:
                lo, hi = rng
                # the selection: CYAN at 30 % over exactly the selected characters
                painter.rect(text_left + widths[lo], y + 2, widths[hi] - widths[lo], h - 4,
                             fill=self._colour(_blend(theme.cyan, 0.30,
                                                      _blend(theme.cyan, 0.05, theme.background))))
            if not self.text and not self.focused and self.placeholder:
                painter.text(text_left, baseline, self.placeholder, size, self._colour(theme.dim),
                             400, "l", face=theme.font_mono)
            else:
                display = self._display()
                if display:
                    lo, hi = self._visible_slice(theme)
                    if hi > lo:
                        painter.text(text_left + widths[lo], baseline, display[lo:hi], size,
                                     self._colour(theme.text), 400, "l", face=theme.font_mono)
        if self.focused:
            # the caret: a 1 px TEXT line on a whole pixel column, steady
            painter.rect(round(text_left + widths[self._caret]), y + 3, 1, h - 6,
                         fill=self._colour(theme.text))
        if self.masked:
            painter.text(x + w - self._PAD, baseline, self._caption_text(), theme.size_label,
                         self._colour(theme.cyan), 700, "r")
