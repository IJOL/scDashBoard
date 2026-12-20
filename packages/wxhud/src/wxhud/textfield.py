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
import unicodedata

from .painter import measuring_painter, measuring_painter_for
from .widgets import _Themed


def _blend(colour, alpha, under):
    """`colour` at `alpha` over `under`, as a flat RGB (no alpha channel)."""
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


# The shaped scripts: their letters take their forms from their neighbours,
# so per-character sums drift from the rendered ink (item 196).
_SHAPED_RANGES = ((0x0590, 0x08FF), (0x0900, 0x0DFF), (0x0E00, 0x0EFF),
                  (0x1000, 0x109F), (0x1780, 0x17FF))


def _is_shaped(code):
    """Whether a code point belongs to a shaped script."""
    return any(lo <= code <= hi for lo, hi in _SHAPED_RANGES)


def _cluster_end(text, start):
    """One past the cluster starting at `start`: the base code point plus
    its combining marks and format characters, variation selectors, skin-tone
    modifiers, ZWJ sequences and regional-indicator pairs."""
    i = start + 1
    after_zwj = False
    while i < len(text):
        code = ord(text[i])
        prev_code = ord(text[i - 1])
        if (after_zwj
                or unicodedata.category(text[i]) in ("Mn", "Me", "Mc", "Cf")
                or 0xFE00 <= code <= 0xFE0F       # variation selectors
                or 0x1F3FB <= code <= 0x1F3FF):  # skin-tone modifiers
            after_zwj = code == 0x200D
            i += 1
        elif code == 0x200D:
            after_zwj = True  # the ZWJ joins the character after it
            i += 1
        elif 0x1F1E6 <= code <= 0x1F1FF and 0x1F1E6 <= prev_code <= 0x1F1FF:
            i += 1  # a regional-indicator pair
        else:
            break
    return i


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
        self._width_cache = None  # (display, theme, renderer, advances, widths)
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
        self._press_caret = None  # a drag cannot extend from a caret the text no longer has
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
        self._press_caret = None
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
            self._press_caret = None
            self._ensure_scroll()
            self._changed()
            return
        if forward:
            if self._caret < len(self.text):
                self.text = self.text[:self._caret] + self.text[self._caret + 1:]
                self._anchor = None
                self._press_caret = None
                self._ensure_scroll()
                self._changed()
        elif self._caret > 0:
            self.text = self.text[:self._caret - 1] + self.text[self._caret:]
            self._caret -= 1
            self._anchor = None
            self._press_caret = None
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
        self._press_caret = None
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
            self._press_caret = None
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
            # select all, and scroll the caret into view — unless a press is
            # bringing the focus: that press maps its own x over the text as
            # it stands (item 161), and the surface sets `pressed` before it
            # focuses (item 195)
            self._anchor = 0
            self._caret = len(self.text)
            if not self.pressed:
                self._ensure_scroll()
        # the repaint before the commit: a raising on_commit must still leave
        # the field's caret and border repainted
        self.invalidate()
        if not gained:
            self._commit()  # losing the focus commits the edit

    # -- mouse ---------------------------------------------------------------------

    def on_mouse(self, event):
        if not self.is_active():
            return False
        theme = self._theme_of()
        renderer = self._renderer_of()
        kind = event.kind
        if kind == "down":
            self._caption_press = False
            if (self.masked and self._caption_has_room(theme)
                    and event.x >= self._caption_left(theme)):
                # a press on the caption toggles the reveal and starts no
                # drag: moves are ignored until the release, so a 1 px jitter
                # cannot move the caret or select from an earlier point. The
                # scroll re-fits: SHOW and HIDE differ in width, and the
                # text area's right edge moves with the caption. Without
                # room for its caption a masked field draws none: every
                # press is a text press (item 225 — a check that guessed
                # the caption from CYAN pixels misfired on the dots'
                # ClearType fringe; the behaviour bends to no check)
                self.revealed = not self.revealed
                self._caption_press = True
                self._ensure_scroll()
                self.invalidate()
                return True
            self._caret = self._caret_at_x(event.x, theme, renderer)
            self._anchor = None  # a press leaves no selection
            self._press_caret = self._caret
            self.invalidate()
            return True
        if kind == "move":
            if self.surface is not None and self.surface.captured is self:
                if not self._caption_press:
                    if self._press_caret is not None and self._anchor is None:
                        # a drag extends from the press, clamped to the text
                        # it may have replaced underneath
                        self._anchor = min(self._press_caret, len(self.text))
                    # a drag move takes the boundaries past the text area too:
                    # dragging out of it extends the selection and scrolls
                    # (item 194); only a press is clamped inside (item 162)
                    self._caret = self._caret_at_x(event.x, theme, renderer, inside=False)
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

    def _renderer_of(self):
        """The renderer that paints this field: widths are measured with it,
        so the caret follows the glyphs that get drawn (item 159)."""
        return self.surface.renderer if self.surface is not None else "default"

    def _prefix_widths(self, theme, renderer):
        """The measured width of every prefix of the displayed text — the
        dots of a hidden secret included — from one cached width per
        distinct cluster (a base code point with its combining marks,
        variation selectors, skin tones, ZWJ sequences and regional-indicator
        pairs; the cluster's width on its first code point, 0 on the rest)
        and running sums: Latin, CJK and plain emoji keep the O(n) path.
        Text with a shaped script measures its prefixes from the first such
        character on — shaping makes per-cluster sums drift. The cache
        follows the text, the theme and the renderer."""
        display = self._display()
        cache = self._width_cache
        same_face = (cache is not None and cache["theme"] is theme
                     and cache["renderer"] == renderer)
        if cache is not None and same_face and cache["display"] == display:
            return cache["widths"]
        clusters = cache["clusters"] if same_face else {}
        old = cache["display"] if same_face else ""
        # the common prefix's widths stand; the rest are rebuilt
        k = 0
        limit = min(len(old), len(display))
        while k < limit and old[k] == display[k]:
            k += 1
        widths = cache["widths"][:k + 1] if same_face else [0.0]
        mp = measuring_painter_for(theme, renderer)
        size = theme.size_small
        face = theme.font_mono

        def add_cluster(i):
            """The cluster starting at i: its width on its first code point,
            0 on the rest."""
            end = _cluster_end(display, i)
            cluster = display[i:end]
            width = clusters.get(cluster)
            if width is None:
                width = clusters[cluster] = mp.text_width(cluster, size, face=face)
            widths.append(widths[-1] + width)
            for _ in range(i + 2, end + 1):
                widths.append(widths[-1])  # the cluster's tail adds nothing
            return end

        shaped_at = None
        for i in range(k, len(display)):
            if _is_shaped(ord(display[i])):
                shaped_at = i
                break
        i = k
        if shaped_at is None:
            while i < len(display):
                i = add_cluster(i)
        else:
            # additive up to the shaped character, measured prefixes after
            while i < shaped_at:
                i = add_cluster(i)
            for j in range(shaped_at + 1, len(display) + 1):
                widths.append(mp.text_width(display[:j], size, face=face))
        self._width_cache = {"display": display, "theme": theme, "renderer": renderer,
                             "clusters": clusters, "widths": widths}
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
        """The text area's right edge: the caption's left edge when masked
        and the caption has room; without room, the rect's inner edge — a
        masked field too narrow for its caption still draws its dots."""
        if self.masked and self._caption_has_room(theme):
            return self._caption_left(theme)
        x, _y, w, _h = self.rect
        return x + w - self._PAD

    def _ensure_scroll(self):
        """Keep the scroll state within [0, text width - visible width] and
        move it by the smallest amount that keeps the caret inside the text
        area. A press never calls this: a press never changes the scroll."""
        theme = self._theme_of()
        widths = self._prefix_widths(theme, self._renderer_of())
        left = self._text_left()
        right = self._text_right(theme)
        caret_x = left + widths[self._caret] - self._scroll_x
        if caret_x > right:
            self._scroll_x += caret_x - right
        elif caret_x < left:
            self._scroll_x += caret_x - left
        max_scroll = max(0.0, widths[len(self.text)] - max(0.0, right - left))
        self._scroll_x = min(max(0.0, self._scroll_x), max_scroll)

    def _caret_at_x(self, x, theme, renderer, inside=True):
        """The character boundary nearest a press. A press (`inside`) is
        restricted to the boundaries inside the text area — a press at the
        very edge must not put the caret outside it (item 162); a drag move
        takes the boundaries past the area too, so dragging out of it extends
        the selection and scrolls (item 194). The scroll is state and a press
        never changes it."""
        widths = self._prefix_widths(theme, renderer)
        first = self._text_left() - self._scroll_x
        n = len(self.text)
        if inside:
            left = self._text_left()
            right = self._text_right(theme)
            # the boundaries whose screen position falls inside the text area
            lo = bisect.bisect_left(widths, left - first)
            hi = bisect.bisect_right(widths, right - first) - 1
            if lo > hi:
                # an area without boundaries of its own (a degenerate narrow
                # masked field): the first boundary past its left edge
                return min(lo, n)
        else:
            lo, hi = 0, n
        # the nearest boundary in [lo, hi] to x
        j = bisect.bisect_left(widths, x - first, lo, hi + 1)
        if j > hi:
            j = hi
        if j > lo and abs(first + widths[j - 1] - x) <= abs(first + widths[j] - x):
            j -= 1
        return j

    # -- paint ------------------------------------------------------------------------

    def _display(self):
        """What the field draws: the dots of a hidden secret, else the text."""
        return "\u2022" * len(self.text) if self._secret_hidden() else self.text

    def _visible_slice(self, theme, renderer):
        """(lo, hi): the characters whose glyphs can show in the text area,
        one character of margin on each side. A long text draws only its
        slice, placed at its measured x: Direct2D's width of a long string
        drifts, a slice's does not."""
        widths = self._prefix_widths(theme, renderer)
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
        renderer = self._renderer_of()
        widths = self._prefix_widths(theme, renderer)
        scroll = self._scroll_x
        text_left = x + self._PAD - scroll
        size = theme.size_small
        baseline = y + h / 2 + size * 0.35
        rng = self._sel_range()
        if self.masked:
            # the text and the selection stop at the text area's right edge —
            # the caption's left edge when it has room, the rect's inner edge
            # when it has none: nothing runs under the caption
            room = painter.clip(x, y, max(0.0, self._text_right(theme) - x), h)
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
                    lo, hi = self._visible_slice(theme, renderer)
                    if hi > lo:
                        painter.text(text_left + widths[lo], baseline, display[lo:hi], size,
                                     self._colour(theme.text), 400, "l", face=theme.font_mono)
        if self.focused:
            # the caret: a 1 px TEXT line on a whole pixel column, steady
            painter.rect(round(text_left + widths[self._caret]), y + 3, 1, h - 6,
                         fill=self._colour(theme.text))
        if self.masked and self._caption_has_room(theme):
            # a field without room for the caption draws no caption at all:
            # an unpressable SHOW would be a lie
            painter.text(x + w - self._PAD, baseline, self._caption_text(), theme.size_label,
                         self._colour(theme.cyan), 700, "r")
