"""The text field: a single-line editable field with the mockup's `.field`
look — CYAN at 5 % inside, a 1 px bottom border (CYAN at 45 %, full CYAN
while focused), the text in the monospace face, a selection in CYAN at 30 %,
a 1 px TEXT caret only while focused, and the placeholder in DIM, fitted to its room,
while it is empty and not focused (or focused too, with `placeholder_stays`).

The caret sits on a whole pixel column. The sideways scroll is state: it
moves by the smallest amount that keeps the caret inside the text area and
stays within [0, text width - visible width]; a press never changes it.
The caret stops only at cluster boundaries: clicks and drags map to them,
arrows step by cluster, Backspace and Delete remove a whole cluster, and
insertion and the drag anchor snap to them. Positions come from the measured
widths of the text's prefixes, so wide (CJK) and combining text line up with
the caret, and a long text draws only its visible slice, snapped to cluster
boundaries. A masked text keeps its dots, its selection and its caret left of
the SHOW / HIDE caption. Typing never lays the tree out again — the natural
size is fixed — it only invalidates the field's rect.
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
# Mongolian is shaped too: its letters take initial, medial and final forms
# from their neighbours (item 231).
_SHAPED_RANGES = ((0x0590, 0x08FF), (0x0900, 0x0DFF), (0x0E00, 0x0EFF),
                  (0x1000, 0x109F), (0x1780, 0x17FF), (0x1800, 0x18AF))


def _script_of(code):
    """The index of the shaped script's range group `code` belongs to, or
    None when it is not shaped. Shaped runs split where the group changes
    (item 227): Arabic and Hebrew share one group, the others have their
    own."""
    for index, (lo, hi) in enumerate(_SHAPED_RANGES):
        if lo <= code <= hi:
            return index
    return None


def _is_shaped(code):
    """Whether a code point belongs to a shaped script."""
    return _script_of(code) is not None


def _is_flag(code):
    """Whether a code point is a regional indicator (a flag's half)."""
    return 0x1F1E6 <= code <= 0x1F1FF


def _cluster_end(text, start):
    """One past the cluster starting at `start`: the base code point plus
    its combining marks and format characters, variation selectors, skin-tone
    modifiers, ZWJ sequences and regional-indicator pairs. Regional
    indicators pair two by two into one flag and a third indicator starts a
    new cluster: consecutive flags no longer merge into one (item 231)."""
    i = start + 1
    after_zwj = False
    flags = 1 if _is_flag(ord(text[start])) else 0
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
        elif _is_flag(code) and _is_flag(prev_code) and flags % 2 == 1:
            i += 1  # the flag's second regional indicator
            flags += 1
        else:
            break
    return i


def _cluster_start(text, i):
    """The start of the cluster containing index `i` (0 <= i < len(text)):
    `i` itself when it is a cluster start. The backward mirror of
    _cluster_end — the rules for the characters a forward scan absorbs."""
    if i <= 0:
        return 0
    if i >= len(text):
        i = len(text) - 1
    s = i
    while s > 0:
        code = ord(text[s])
        if (unicodedata.category(text[s]) in ("Mn", "Me", "Mc", "Cf")
                or 0xFE00 <= code <= 0xFE0F        # variation selectors
                or 0x1F3FB <= code <= 0x1F3FF      # skin-tone modifiers
                or ord(text[s - 1]) == 0x200D):   # the ZWJ joins what follows
            s -= 1
            continue
        if _is_flag(code):
            # an indicator joins the flag it completes: the run of indicators
            # ending at s has an even length when s is its second one
            run = 0
            j = s
            while j >= 0 and _is_flag(ord(text[j])):
                run += 1
                j -= 1
            if run % 2 == 0:
                s -= 1
                continue
        break
    return s


def _rebuild_start(old, new):
    """The index the width rebuild starts at: the common prefix's end moved
    back to the start of the cluster holding the character before the edit
    point, in both the old and the new text (item 226) — and further back
    to the start of the shaped run holding the edit (item 227). An edit
    inside a cluster — a VS16 pasted after a heart, a skin tone after a
    thumbs up — would otherwise reuse cache widths whose cluster ends
    before the edit; a shaped run measured from a fragment takes the wrong
    letter forms (Mongolian's initial and medial forms, Thai's conjuncts),
    so the run is re-measured from its own start."""
    k = 0
    limit = min(len(old), len(new))
    while k < limit and old[k] == new[k]:
        k += 1
    if k <= 0:
        return 0
    p = k - 1  # the character before the edit point: the same in both texts
    k = min(k, _cluster_start(old, p), _cluster_start(new, p))
    while k > 0 and k < len(new):
        here = _script_of(ord(new[k]))
        if here is None:
            break
        previous = _cluster_start(new, k - 1)
        if _script_of(ord(new[previous])) != here:
            break
        k = previous
    return k


class TextField(_Themed):
    """A single-line editable field. `clipboard` is any object with
    get_text() / set_text(s); None takes the system clipboard on first use,
    so the tests' fakes are never the real one."""

    focusable = True
    placeholder_stays = False  # True: it goes on saying what it is for while it is focused and empty

    _PAD = 2.0  # the text's inset inside the field

    def __init__(self, text="", on_commit=None, on_change=None, masked=False,
                 placeholder="", clipboard=None, on_enter=None, on_escape=None):
        super().__init__()
        self.text = text
        self.on_commit = on_commit
        self.on_change = on_change
        self.masked = masked
        self.placeholder = placeholder
        self._clipboard = clipboard
        self.on_enter = on_enter    # after the commit: a field that acts on Enter
        self.on_escape = on_escape  # after the restore: never on focus loss
        self.revealed = False
        self._caret = len(text)
        self._anchor = None  # the fixed end of a selection; None: no selection
        self._committed = text
        self._scroll_x = 0.0  # the sideways scroll: state, never derived
        # the width model (display, theme, renderer, clusters, runs, widths,
        # bounds) of the displayed text, rebuilt on every edit; None until built
        self._width_cache = None
        self._press_caret = None  # the caret a press set; a drag extends from it
        self._press_x = None  # the press's x: a motion at the same point starts no drag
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
        # the caret stops only at cluster boundaries (item 228): an inserted
        # ZWJ or a tail pasted before a base can leave it inside one
        if self._caret < len(self.text):
            self._caret = _cluster_start(self.text, self._caret)
        self._anchor = None
        self._press_caret = None
        self._ensure_scroll()
        self._changed()

    def _delete(self, forward):
        """Remove the selection, or the character cluster before (Backspace)
        / after (Delete) the caret: a multi-code-point cluster goes whole
        (item 228 — the caret never sits inside one, so an edit never leaves
        one behind). Nothing to remove: nothing changes, nothing is called."""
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
                end = _cluster_end(self.text, self._caret)
                self.text = self.text[:self._caret] + self.text[end:]
                self._anchor = None
                self._press_caret = None
                self._ensure_scroll()
                self._changed()
        elif self._caret > 0:
            start = _cluster_start(self.text, self._caret - 1)
            end = max(self._caret, _cluster_end(self.text, start))
            self.text = self.text[:start] + self.text[end:]
            self._caret = start
            self._anchor = None
            self._press_caret = None
            self._ensure_scroll()
            self._changed()

    def _step(self, delta):
        """One cluster step from the caret (item 228): Right to the next
        cluster's end, Left to the cluster holding the character before the
        caret."""
        if delta > 0:
            if self._caret >= len(self.text):
                return self._caret
            return _cluster_end(self.text, self._caret)
        if self._caret <= 0:
            return 0
        return _cluster_start(self.text, self._caret - 1)

    def _move(self, delta, extend):
        if extend:
            if self._anchor is None:
                self._anchor = self._caret
            self._caret = self._step(delta)
        else:
            rng = self._sel_range()
            if rng:
                # collapse a selection to the edge it moves toward
                lo, hi = rng
                self._caret = lo if delta < 0 else hi
            else:
                self._caret = self._step(delta)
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
            if self.on_enter is not None:
                self.on_enter(self.text)
            return True
        if key == "escape":
            self._restore()
            if self.on_escape is not None:
                self.on_escape(self.text)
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
            self._press_x = event.x
            self.invalidate()
            return True
        if kind == "move":
            if self.surface is not None and self.surface.captured is self:
                if not self._caption_press:
                    if (self._press_caret is not None and self._anchor is None
                            and event.x == self._press_x):
                        # a motion at the press's own point starts no drag:
                        # a press in the field's left padding followed by a
                        # motion at the same point must not select one
                        # character or scroll (item 231 — the press and the
                        # drag map a point differently, so the motion is
                        # the no-op, not the mapping)
                        pass
                    else:
                        # a drag extends from the press, clamped to the text
                        # it may have replaced underneath
                        if self._press_caret is not None and self._anchor is None:
                            self._anchor = min(self._press_caret, len(self.text))
                        # a drag move takes the boundaries past the text area too:
                        # dragging out of it extends the selection and scrolls
                        # (item 194); only a press is clamped inside (item 162)
                        caret = self._caret_at_x(event.x, theme, renderer, inside=False)
                        if caret != self._caret:
                            self._caret = caret
                            self._ensure_scroll()
                            self.invalidate()
            return True  # a plain move after the release changes nothing
        if kind == "up":
            self._caption_press = False
            self._press_caret = None
            self._press_x = None
            return True
        return False

    def capture_lost(self):
        """The surface dropped the capture (hidden, disabled, removed): end
        the press state so it does not outlive the capture."""
        self._press_caret = None
        self._press_x = None
        self._caption_press = False

    # -- geometry --------------------------------------------------------------------

    def _renderer_of(self):
        """The renderer that paints this field: widths are measured with it,
        so the caret follows the glyphs that get drawn (item 159)."""
        return self.surface.renderer if self.surface is not None else "default"

    def _model(self, theme, renderer):
        """The width model of the displayed text — the dots of a hidden
        secret included. `widths[i]` is the measured width of the text's
        first i characters, one cached width per distinct cluster (a base
        code point with its combining marks, variation selectors, skin
        tones, ZWJ sequences and regional-indicator pairs; the cluster's
        width on its first code point, 0 on the rest) and running sums:
        Latin, CJK and plain emoji keep the O(n) path. Text with a shaped
        script measures its runs' prefixes — shaping makes per-cluster sums
        drift — but only the run holding an edit is re-measured (item 227):
        runs are the maximal shaped stretches, split at spaces, at unshaped
        characters and at script changes, and stay additive across runs.
        `bounds` are the cluster boundaries and `bwidths` their widths; the
        caret stops only at them (item 228). The cache follows the text, the
        theme and the renderer; an edit's rebuild starts where the clusters
        agree in both texts (item 226)."""
        display = self._display()
        cache = self._width_cache
        same_face = (cache is not None and cache["theme"] is theme
                     and cache["renderer"] == renderer)
        if cache is not None and same_face and cache["display"] == display:
            return cache
        clusters = cache["clusters"] if same_face else {}
        runs = cache["runs"] if same_face else {}
        old = cache["display"] if same_face else ""
        # the edit point moves back to a cluster boundary in both texts; the
        # common prefix's widths and boundaries stand, the rest are rebuilt
        k = _rebuild_start(old, display)
        widths = cache["widths"][:k + 1] if same_face else [0.0]
        bounds = (cache["bounds"][:bisect.bisect_right(cache["bounds"], k)]
                  if same_face else [0])
        mp = measuring_painter_for(theme, renderer)
        size = theme.size_small
        face = theme.font_mono
        n = len(display)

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
            bounds.append(end)
            return end

        i = k
        while i < n:
            script = _script_of(ord(display[i]))
            if script is None:
                i = add_cluster(i)
                continue
            # a shaped run: this cluster and the ones after it of the same
            # script — spaces, unshaped characters and script changes split
            # runs (item 227). Its prefixes are measured cluster by cluster:
            # shaping makes the per-cluster sums drift (item 196)
            j = _cluster_end(display, i)
            while j < n:
                following = _script_of(ord(display[j]))
                if following is None or following != script:
                    break
                j = _cluster_end(display, j)
            ends = []
            b = i
            while b < j:
                e = _cluster_end(display, b)
                ends.append(e)
                b = e
            run = display[i:j]
            prefixes = runs.get(run)
            if prefixes is None:
                # each prefix is the run's width up to a cluster boundary,
                # measured from the run's start: shaping makes the sums
                # drift, so the run is measured, not added up (item 196)
                prefixes = [mp.text_width(display[i:e], size, face=face)
                            for e in ends]
                runs[run] = prefixes
            base = widths[i]  # the additive width before the run (item 227)
            b = i
            for width, end in zip(prefixes, ends):
                total = base + width
                widths.append(total)
                for _ in range(b + 2, end + 1):
                    widths.append(total)  # the cluster's tail adds nothing
                bounds.append(end)
                b = end
            i = j
        self._width_cache = {"display": display, "theme": theme, "renderer": renderer,
                             "clusters": clusters, "runs": runs, "widths": widths,
                             "bounds": bounds, "bwidths": [widths[b] for b in bounds]}
        return self._width_cache

    def _prefix_widths(self, theme, renderer):
        """The measured width of every character position of the displayed
        text: `widths[i]` is the width of its first i characters. See
        _model for the cache and the rebuild rules."""
        return self._model(theme, renderer)["widths"]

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
        press is a text press, never a caption press. The room must hold at
        least one dot's width: a masked field whose text area is thinner
        than a dot (35-40 px wide) would draw no dots at all behind its
        caption, so the caption yields and the dots take the rect's inner
        width (item 231). The drawn caption and the pressable zone stay the
        same thing — an unpressable SHOW or an invisible one would both be
        lies (item 225)."""
        x, _y, _w, _h = self.rect
        room = self._caption_left(theme) - (x + self._PAD)
        dot = measuring_painter_for(theme, self._renderer_of()).text_width(
            "\u2022", theme.size_small, face=theme.font_mono)
        return room >= dot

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
        """The cluster boundary nearest a press. The caret stops only at
        cluster boundaries (item 228): a press inside a cluster maps to its
        start or its end, never between them. A press (`inside`) is
        restricted to the boundaries inside the text area — a press at the
        very edge must not put the caret outside it (item 162); a drag move
        takes the boundaries past the area too, so dragging out of it extends
        the selection and scrolls (item 194). The scroll is state and a press
        never changes it."""
        model = self._model(theme, renderer)
        bounds = model["bounds"]
        bwidths = model["bwidths"]
        first = self._text_left() - self._scroll_x
        if inside:
            left = self._text_left()
            right = self._text_right(theme)
            # the boundaries whose screen position falls inside the text area
            lo = bisect.bisect_left(bwidths, left - first)
            hi = bisect.bisect_right(bwidths, right - first) - 1
            if lo > hi:
                # an area without boundaries of its own (a degenerate narrow
                # masked field): the first boundary past its left edge
                return bounds[lo] if lo < len(bounds) else bounds[-1]
        else:
            lo, hi = 0, len(bounds) - 1
        # the nearest boundary in [lo, hi] to x
        j = bisect.bisect_left(bwidths, x - first, lo, hi + 1)
        if j > hi:
            j = hi
        if j > lo and abs(bwidths[j - 1] - (x - first)) <= abs(bwidths[j] - (x - first)):
            j -= 1
        return bounds[j]

    # -- paint ------------------------------------------------------------------------

    def _display(self):
        """What the field draws: the dots of a hidden secret, else the text."""
        return "\u2022" * len(self.text) if self._secret_hidden() else self.text

    def _visible_slice(self, theme, renderer):
        """(lo, hi): the characters whose glyphs can show in the text area,
        one character of margin on each side, snapped to cluster boundaries
        (item 229 — a scrolled field never draws a cluster's lone tail: the
        start moves back to its cluster's start, the end forward to its
        cluster's end). A long text draws only its slice, placed at its
        measured x: Direct2D's width of a long string drifts, a slice's does
        not."""
        model = self._model(theme, renderer)
        widths = model["widths"]
        scroll = self._scroll_x
        left = self._text_left()
        right = self._text_right(theme)
        n = len(self.text)
        # the first boundary right of the area's left edge: the character
        # before it ends there, so it is the first character worth drawing —
        # the margin moves back to the cluster's start
        j = bisect.bisect_right(widths, scroll, 1)
        lo = _cluster_start(self.text, max(0, j - 2)) if n else 0
        # the first character starting at or past the area's right edge; the
        # margin moves forward to the last drawn character's cluster end
        hi = bisect.bisect_left(widths, right - left + scroll, lo)
        hi = min(n, hi + 1)
        if hi < n:
            hi = max(hi, _cluster_end(self.text, hi - 1))
        return lo, hi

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
            if not self.text and self.placeholder and (self.placeholder_stays or not self.focused):
                fitted = painter.fit(self.placeholder, size, max(0.0, self._text_right(theme) - text_left),
                                     400, theme.font_mono)
                painter.text(text_left, baseline, fitted, size, self._colour(theme.dim),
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
