"""The table: the mockup's capture table, with inline rename.

A header row of upper-case 9 px bold DIM titles over 20 px rows: fixed-width
and flex columns, text cells (str or (str, RGB)), 40 x 6 bar cells on the
slate track and 8 px StatusDot-state dots. Cells fit and clip to their
column. A click selects and activates on the release over what was pressed;
the keys move the selection and keep it visible; the rows scroll inside
under a header that stays put, and a paint draws only its region's rows. The
hover is the slot under the pointer, never a key a wheel or a reorder would
stale. The actions are icon glyphs at the right end of the hovered and the
selected row — the one under the pointer CYAN, the rest DIM — drawn in
paint and hit-tested by hand: a child IconButton would take the pointer
away from its own row. A focus never moves the rows under a press. Rename
puts a TextField over the rename column's cell, drawn only inside the rows'
viewport: it ends on Enter, Escape and focus loss whether or not the text
changed — Enter and Escape leave the keyboard on the table — and set_rows
keeps the same field over the key's new row while the key exists.
"""

import collections
import math
import wx

from .textfield import TextField
from .widgets import _Themed, StatusDot

ROW = 20.0      # a row's height
HEADER = 24.0   # the header row's height: room for the 9 px titles
PAD = 4.0       # the cell text's inset inside its column
ICON_SIZE = 12.0   # the action glyph's size
ICON_STEP = 20.0   # the action icons' spacing
ICON_EDGE = 8.0    # the last action icon's inset from the row's right edge


def _blend(colour, alpha, under):
    """`colour` at `alpha` over `under`, as a flat RGB (no alpha channel)."""
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


def _slate(theme):
    """The Bar's track colour: DIM at a quarter over the background."""
    dim, background = theme.dim, theme.background
    return tuple(round(dim[i] * 0.25 + background[i] * 0.75) for i in range(3))


def _clamp01(value):
    """A bar value as Bar takes it: 0..1; NaN, None and the infinities give
    0 (an inf bar draws no fill, as the Bar's clamp draws it)."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if value != value or value in (float("inf"), float("-inf")):
        return 0.0
    return min(max(0.0, value), 1.0)


def _cell_value(cell):
    """A cell's value and colour: a plain value, or a (value, RGB) pair."""
    if isinstance(cell, tuple):
        return (cell[0] if cell else None), (cell[1] if len(cell) > 1 else None)
    return cell, None


def _check_keys(rows):
    """Duplicate row keys break the selection: they are a ValueError."""
    keys = [key for key, _cells in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate row keys")


# The fitted cell texts, cached per text, room, size, renderer, weight and
# font face: every paint measured them again. The cache is an LRU of
# _FITTED_LIMIT entries, so a value changing at every update cycles it
# instead of growing it without bound. The face is part of the key because
# `Painter.fit` measures with the theme's font face: a theme that differs
# only in its face must not reuse the other face's fits.
_FITTED_LIMIT = 2048
_FITTED = collections.OrderedDict()


def _fitted_cell(painter, text, room, size, weight=400):
    """The text fitted to its room, cached: the fit is a pure function of
    text, room, size, renderer, weight and the theme's font face. The cache
    is an LRU: the least recently used entry goes first once it is full."""
    key = (text, room, size, painter.renderer, weight, painter.theme.font_face)
    fitted = _FITTED.get(key)
    if fitted is None:
        if len(_FITTED) >= _FITTED_LIMIT:
            _FITTED.popitem(last=False)
        fitted = _FITTED[key] = painter.fit(text, size, room, weight)
    else:
        _FITTED.move_to_end(key)
    return fitted


def _same_cell(a, b):
    """Cell equality: two NaNs are the same no-fill value, so an identical
    update of a NaN bar changes nothing — and a (value, colour) pair
    compares element by element, so a NaN bar in pair form still compares
    equal to itself (item 206)."""
    if isinstance(a, tuple) or isinstance(b, tuple):
        if not (isinstance(a, tuple) and isinstance(b, tuple)):
            return False
        return len(a) == len(b) and all(_same_cell(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float) and a != a and b != b:
        return True
    return a == b


def _same_row(a, b):
    return a[0] == b[0] and len(a[1]) == len(b[1]) and all(
        _same_cell(x, y) for x, y in zip(a[1], b[1]))


def _same_rows(a, b):
    return len(a) == len(b) and all(_same_row(x, y) for x, y in zip(a, b))


class TableColumn:
    """One column: a fixed width or a flex share; a kind and an alignment."""

    def __init__(self, title, width=None, flex=1, kind="text", align="l"):
        self.title = title
        self.width = width
        self.flex = flex
        self.kind = kind
        self.align = align


class _RenameField(TextField):
    """A TextField that ends the table's rename on Enter, Escape and focus
    loss, whether or not the text changed: the field's own on_commit fires
    only for changed text, but the rename always ends. Enter and Escape tell
    the table how it ended, so the keyboard can stay on the table."""

    def __init__(self, on_end, **kwargs):
        super().__init__(**kwargs)
        self._on_end = on_end

    def on_key(self, event):
        if event.key in ("enter", "escape"):
            try:
                return super().on_key(event)
            finally:
                # the rename ends on Enter and Escape whether or not the
                # commit raised: the field leaves, the keyboard stays on the
                # table, and a second Enter never throws a typed name away
                # (items 192, 211)
                self._on_end(event.key)
        return super().on_key(event)

    def on_focus(self, gained):
        try:
            super().on_focus(gained)
        finally:
            # the rename ends even when the commit raised: the field is
            # leaving, the rename must not stay open
            if not gained:
                self._on_end(None)


class Table(_Themed):
    """The table with inline rename (plan 2, task 4).

    `header=False` leaves the titles out, for a table that goes on from another one with
    the same columns. `multi` is a list to pick from: a click, or the space bar, puts a row
    in `picked` or takes it out, and any number of them stay there."""

    focusable = True

    def __init__(self, columns, rows=(), on_select=None, on_activate=None,
                 actions=(), on_rename=None, rename_column=0, max_rows=None, empty="", header=True, multi=False):
        super().__init__()
        self._head = HEADER if header else 0.0
        self.multi = multi
        self.picked = set()  # the keys of the rows that are picked, with `multi`
        self.columns = list(columns)
        self._rows = [(key, list(cells)) for key, cells in rows]
        _check_keys(self._rows)
        from .icons import ICONS  # local: icons has no imports of its own
        for name, _callback in actions:
            if name not in ICONS:
                # an unknown name fails where the table is made, not at paint
                # time, where it would take the whole surface paint down
                raise KeyError(name)
        self.on_select = on_select
        self.on_activate = on_activate
        self.actions = list(actions)
        self.on_rename = on_rename
        self.rename_column = rename_column
        self.max_rows = max_rows
        self.empty = empty
        self._selected = None
        self._hover_pos = None  # the pointer position while over the table
        self._last_hover = (None, None)  # (row index, icon index) last painted
        self._pressed = None  # what the press will do, fired on the release
        self._scroll_y = 0.0
        self._renaming = None
        self._rename_field = None
        self._rename_row_index = None  # the slot the current rename holds
        self._renamed_key = None       # the last rename's key and slot, recorded
        self._renamed_slot = None      # by _end_rename before it clears them
        # the renamed key while the focus is handed back to the table:
        # focus_rect answers with that row's rect for the walk's duration
        self._focus_back = None
        self._focus_back_slot = None  # the slot when the app re-keyed the row

    # -- state -------------------------------------------------------------------

    @property
    def selected(self):
        return self._selected

    @property
    def renaming(self):
        return self._renaming

    def select(self, key):
        """Select silently; an unknown key clears the selection."""
        keys = [row[0] for row in self._rows]
        self._selected = key if key in keys else None
        self.invalidate()

    @property
    def keys(self) -> list:
        """The rows' keys, in order."""
        return [key for key, _cells in self._rows]

    def set_header(self, on):
        """The titles of the columns, or none."""
        head = HEADER if on else 0.0
        if head != self._head:
            self._head = head
            self._natural_size_changed()

    def pick(self, keys):
        """Pick these rows and no others, silently; what is no row is left out."""
        picked = {key for key, _cells in self._rows} & set(keys)
        if picked != self.picked:
            self.picked = picked
            self.invalidate()

    def _toggle(self, key):
        self.picked = self.picked ^ {key}
        self._invalidate_row(self._index_of(key))

    def _index_of(self, key):
        for index, (row_key, _cells) in enumerate(self._rows):
            if row_key == key:
                return index
        return None

    def _visible_count(self):
        """The rows shown: every row, max_rows of them, or the empty one —
        only when there is an empty text to draw (the plan's rule conditions
        the row on it)."""
        if not self._rows:
            return 1 if self.empty else 0
        count = len(self._rows)
        if self.max_rows is not None:
            count = min(count, self.max_rows)
        return count

    def measure(self, painter, width):
        return (float(width), self._head + self._visible_count() * ROW)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        self._clamp_scroll()  # the rect fixes the scroll's bounds
        self._place_rename_field()  # the field over its row; no other children
        self._refresh_hover()  # the rows moved under a still pointer

    def focus_rect(self):
        """What a focus of this table wants brought into view: nothing while
        the press that brought it owns the pointer — the rows must not move
        under it; the renamed row's rect while the focus is handed back
        after a rename, so the walk brings that row in and no later scroll
        pulls it back out; the selected row's rect otherwise; with no
        selection, the header plus the first row — enough for an enclosing
        view to bring the table in, which the table's own ensure_visible
        leaves alone."""
        if self.pressed:
            return None
        if self._focus_back is not None:
            index = self._index_of(self._focus_back)
            if index is None:
                # the app re-keyed the row in its on_rename: the slot the
                # rename held is the row (item 284)
                index = self._focus_back_slot
            return self._row_rect(index) if index is not None else None
        index = self._index_of(self._selected)
        if index is None:
            x, y, w, _h = self.rect
            return (x, y, w, self._head + ROW)
        return self._row_rect(index)

    def hit(self, x, y):
        """The deepest shown widget containing the point. The rename field
        is hit only inside the rows' viewport: clipped out of it — over the
        header band — it takes no press (item 207)."""
        if not self.contains(x, y):
            return None
        field = self._rename_field
        if (field is not None and field.is_shown() and field.contains(x, y)
                and self._view_top() <= y < self._view_bottom()):
            return field
        return self

    # -- geometry ------------------------------------------------------------------

    def _column_spans(self):
        """Each column's (x, width) inside the rect: the fixed widths first,
        the flex columns sharing what they leave."""
        x, _y, w, _h = self.rect
        fixed = sum(col.width for col in self.columns if col.width is not None)
        flex_total = sum(col.flex for col in self.columns
                         if col.width is None and col.flex > 0)
        rest = max(0.0, w - fixed)
        spans = []
        cx = x
        for col in self.columns:
            if col.width is not None:
                cw = float(col.width)
            elif flex_total > 0 and col.flex > 0:
                cw = rest * col.flex / flex_total
            else:
                cw = 0.0
            spans.append((cx, cw))
            cx += cw
        return spans

    def _view_top(self):
        return self.rect[1] + self._head

    def _view_bottom(self):
        return self.rect[1] + self.rect[3]

    def _max_scroll(self):
        return max(0.0, len(self._rows) * ROW - max(0.0, self.rect[3] - self._head))

    def _clamp_scroll(self):
        self._scroll_y = min(max(0.0, self._scroll_y), self._max_scroll())

    def _set_scroll(self, value):
        """The one scroll setter: clamp, place the rename field, refresh the
        hover and invalidate the whole table. Every scroll goes through it,
        so the screen always matches the model — a scroll that changed
        nothing repaints nothing (items 198, 200)."""
        clamped = min(max(0.0, float(value)), self._max_scroll())
        if clamped == self._scroll_y:
            return
        self._scroll_y = clamped
        self._place_rename_field()
        self._refresh_hover()
        self.invalidate()

    def _row_rect(self, index):
        x, y, w, _h = self.rect
        return (x, y + self._head + index * ROW - self._scroll_y, w, ROW)

    def _row_at_y(self, y):
        """The row index under a y inside the table, or None: the header and
        the space below the last row have none."""
        if y < self._view_top():
            return None
        index = int((y - self._view_top() + self._scroll_y) // ROW)
        return index if 0 <= index < len(self._rows) else None

    def _row_in_view(self, index):
        """Whether row `index` intersects the rows' viewport."""
        _x, row_y, _w, rh = self._row_rect(index)
        return row_y < self._view_bottom() and row_y + rh > self._view_top()

    def _row_range(self, top, bottom):
        """The row indices a paint over [top, bottom] must draw: a partial
        repaint draws its region's rows and no more."""
        x, y, _w, _h = self.rect
        a = top - y - self._head + self._scroll_y
        b = bottom - y - self._head + self._scroll_y
        first = max(0, int(math.floor((a - ROW) / ROW)) + 1)
        last = min(len(self._rows) - 1, int(math.ceil(b / ROW)) - 1)
        return first, last

    def _action_geometry(self, index):
        """The action icons' hit rects of a row, in their list order: a box
        around the glyph's centre, the last icon at the row's right end."""
        _x, row_y, _w, _h = self._row_rect(index)
        cy = row_y + ROW / 2
        count = len(self.actions)
        rects = []
        for i, (name, callback) in enumerate(self.actions):
            cx = self.rect[0] + self.rect[2] - ICON_EDGE - (count - 1 - i) * ICON_STEP
            rects.append(((cx - ICON_STEP / 2, cy - ICON_STEP / 2, ICON_STEP, ICON_STEP),
                          name, callback))
        return rects

    # -- hover -------------------------------------------------------------------------

    def _pointer_state(self, x, y):
        """(row index, icon index) under a point: the hover is the slot under
        the pointer, never a key a wheel or a reorder would stale."""
        index = self._row_at_y(y)
        if index is None:
            return (None, None)
        for i, (rect, _name, _callback) in enumerate(self._action_geometry(index)):
            if (rect[0] <= x < rect[0] + rect[2]
                    and rect[1] <= y < rect[1] + rect[3]):
                return (index, i)
        return (index, None)

    def _set_hover_pos(self, x, y):
        self._hover_pos = (x, y)
        self._refresh_hover()

    def _refresh_hover(self):
        """Re-derive the hovered slot from the stored pointer position and
        repaint the rows whose tint or icons changed."""
        state = (self._pointer_state(*self._hover_pos) if self._hover_pos
                 else (None, None))
        if state == self._last_hover:
            return
        old = self._last_hover
        self._last_hover = state
        for index in (old[0], state[0]):
            self._invalidate_row(index)

    def _invalidate_row(self, index):
        if index is None:
            return
        if self.surface is not None:
            # a row outside the viewport draws nothing (the rows clip to
            # it): invalidating it is a repaint wasted outside the table's
            # rect (item 289)
            if 0 <= index < len(self._rows) and self._row_in_view(index):
                self.surface.invalidate(self._row_rect(index))
        else:
            self.invalidate()

    # -- selection -------------------------------------------------------------------

    def _select_index(self, index):
        """Select a row by index (on_select fires) and keep it visible."""
        if index is None or not (0 <= index < len(self._rows)):
            return
        self._selected = self._rows[index][0]
        self._ensure_selected_visible()
        if self.on_select is not None:
            self.on_select(self._selected)

    def _scroll_row_into_view(self, index):
        """Scroll by the smallest amount that keeps row `index` inside the
        viewport: the table's own rows, and nothing above them."""
        if index is None:
            return
        viewport = max(0.0, self.rect[3] - self._head)
        top = index * ROW - self._scroll_y
        if top < 0:
            self._set_scroll(float(index * ROW))
        elif top + ROW > viewport:
            self._set_scroll(float((index + 1) * ROW - viewport))

    def _walk_row_up(self, index):
        """Hand the row's rect up to every enclosing view, which scrolls as
        little as possible to bring it inside. The rect is read again at
        every ancestor: an inner view's scroll shifts the row, so the next
        one must get the rect that scroll left. The keyboard path only —
        a click keeps the enclosing views' offsets."""
        if index is None:
            return
        node = self.parent
        while node is not None:
            ensure = getattr(node, "ensure_visible", None)
            if ensure is not None:
                ensure(self._row_rect(index))
            node = node.parent

    def _ensure_selected_visible(self):
        """The keyboard selection kept visible: the table's own rows first,
        then the row's rect handed up to every enclosing view."""
        index = self._index_of(self._selected)
        self._scroll_row_into_view(index)
        self._walk_row_up(index)
        self._place_rename_field()
        self.invalidate()

    def ensure_visible(self, rect):
        """The surface brings a focused descendant into view: scroll the
        rows until its rect is inside the viewport, by as little as possible.
        The no-selection focus rect is for an enclosing view: the table's
        own rows do not move for it, and it is told apart by its meaning —
        the table holds the focus and has no selection — not by its height.
        While the focus is handed back after a rename the rect is the
        renamed row's, and the rows do move for it."""
        if not self._rows:
            return
        if (self._focus_back is None
                and self.surface is not None and self.surface.focused is self
                and self._index_of(self._selected) is None):
            return  # the no-selection focus rect, for an enclosing view
        _rx, ry, _rw, rh = rect
        if ry < self._view_top():
            self._set_scroll(self._scroll_y - (self._view_top() - ry))
        elif ry + rh > self._view_bottom():
            self._set_scroll(self._scroll_y + (ry + rh - self._view_bottom()))

    # -- keys ----------------------------------------------------------------------

    def on_key(self, event):
        if not self.is_active():
            return False
        count = len(self._rows)
        if count == 0:
            return False
        key = event.key
        if self._renaming is not None and key in ("up", "down", "home", "end"):
            # the rename field owns the keyboard: taken, and nothing moves
            return True
        index = self._index_of(self._selected)
        if key == "up":
            if index is not None and index == 0:
                return True
            self._select_index(count - 1 if index is None else index - 1)
            return True
        if key == "down":
            if index is not None and index == count - 1:
                return True
            self._select_index(0 if index is None else index + 1)
            return True
        if key == "home":
            if index != 0:
                self._select_index(0)
            return True
        if key == "end":
            if index != count - 1:
                self._select_index(count - 1)
            return True
        if key == "space" and self.multi and index is not None:
            self._toggle(self._selected)
            if self.on_select is not None:
                self.on_select(self._selected)
            return True
        if key == "enter":
            if self._selected is not None and self.on_activate is not None:
                self.on_activate(self._selected)
            return True
        return False

    # -- mouse -----------------------------------------------------------------------

    def on_mouse(self, event):
        kind = event.kind
        if kind == "wheel":
            return self._wheel(event)
        if kind == "enter":
            # a disable or a hide drops the hover without a "leave": the
            # slot the bookkeeping kept is stale, and the row the pointer
            # lands on again must be invalidated — the reset makes the
            # refresh see a change
            self._last_hover = (None, None)
            self._set_hover_pos(event.x, event.y)
            return False
        if kind == "move":
            self._set_hover_pos(event.x, event.y)
            return False
        if kind == "leave":
            self._hover_pos = None
            self._refresh_hover()
            return False
        if kind == "down":
            return self._press(event)
        if kind == "click":
            return self._click(event)
        return False

    def _wheel(self, event):
        """A notch over the rows scrolls them under the header that stays
        put; taken only when something moved."""
        if not self._rows or event.wheel == 0:
            return False
        before = self._scroll_y
        self._set_scroll(before - event.wheel * 40.0)
        return self._scroll_y != before

    def _press(self, event):
        """A press records what the release will do: the row's key with the
        full pointer state — the icon's index, or None for the row body.
        The surface sends the "click" only when the release lands inside, so
        a press dragged out of the table and released there does nothing."""
        x, y, w, h = self.rect
        if not (x <= event.x < x + w and y <= event.y < y + h):
            self._pressed = None
            return False
        index, icon = self._pointer_state(event.x, event.y)
        if index is None:
            self._pressed = None
            return False
        self._pressed = ("action" if icon is not None else "row",
                         self._rows[index][0], icon)
        return True

    def _click(self, event):
        """The release inside: do what the press recorded — only when the
        release's full (row, icon) state still matches it and the row's key
        still exists: a row that vanished mid-press, or a release that
        landed elsewhere — on another row, or on the icon of the row that
        was pressed — fires nothing."""
        pressed, self._pressed = self._pressed, None
        if pressed is None:
            return False
        kind, key, icon_at_press = pressed
        index = self._index_of(key)
        if index is None:
            return False  # the row vanished mid-press
        if kind == "action" and icon_at_press >= len(self.actions):
            return False  # the icon vanished mid-press
        row_state, icon_state = self._pointer_state(event.x, event.y)
        if row_state != index or icon_state != icon_at_press:
            return False  # the release landed somewhere else
        if kind == "action":
            callback = self.actions[icon_at_press][1]
            if callback is not None:
                callback(key)
        else:
            self._selected = key
            if self.multi:
                self._toggle(key)
            # a click scrolls no rows — the ruling: only the keyboard and
            # the focus hand-back bring a row into view (item 288); the
            # enclosing views keep their offsets too (item 256)
            self._place_rename_field()
            self.invalidate()
            if self.on_select is not None:
                self.on_select(key)
            if self.on_activate is not None:
                self.on_activate(key)
        return True

    # -- rows --------------------------------------------------------------------------

    def set_rows(self, rows):
        """Replace the rows: duplicate keys are a ValueError, the selection
        follows its key (cleared silently when it is gone), only the rows in
        view whose cells changed repaint, and the tree lays out again only
        when the number of rows changes."""
        new = [(key, list(cells)) for key, cells in rows]
        old = self._rows
        _check_keys(new)
        if _same_rows(new, old):
            return  # nothing changed: no repaint, no relayout
        count_changed = len(new) != len(old)
        self._rows = new
        keys = [key for key, _ in new]
        if self._selected is not None and self._selected not in keys:
            self._selected = None  # the key is gone: cleared silently
        self.picked &= set(keys)
        self._clamp_scroll()
        self._refresh_hover()  # the rows changed under a still pointer
        if self._renaming is not None:
            if self._renaming not in keys:
                self._end_rename()  # the row is gone: the rename ends, renaming nothing
            else:
                old_index = None
                for i, (old_key, _cells) in enumerate(old):
                    if old_key == self._renaming:
                        old_index = i
                        break
                new_index = self._index_of(self._renaming)
                if old_index is not None and new_index != old_index:
                    # keep the renamed row's slot: shift the scroll by the
                    # index change (item 198)
                    self._set_scroll(self._scroll_y + (new_index - old_index) * ROW)
                self._place_rename_field()  # the same field over the key's new row
        if count_changed:
            self._natural_size_changed()  # the room below the table follows
            return
        for index in range(max(len(old), len(new))):
            if (index >= len(old) or index >= len(new)
                    or not _same_row(old[index], new[index])):
                if index < len(new) and self._row_in_view(index):
                    self._invalidate_row(index)

    # -- rename --------------------------------------------------------------------------

    def start_rename(self, key):
        """Rename a row's rename column cell; an unknown key, a disabled
        table, does nothing."""
        if not self.is_active():
            return
        index = self._index_of(key)
        if index is None:
            return
        if self._renaming is not None:
            if self._renaming == key and self._rename_field is not None:
                return  # already renaming this row
            self._end_rename()  # another row's rename ends, cancelling it
        cells = self._rows[index][1]
        if not (0 <= self.rename_column < len(cells)):
            return
        value, _color = _cell_value(cells[self.rename_column])
        field = _RenameField(self._rename_finished, text=str(value),
                             on_commit=self._rename_committed)
        self._renaming = key
        self._rename_row_index = index  # the slot the rename holds (item 284)
        self._rename_field = field
        self.add(field)
        self._place_rename_field()
        if self.surface is not None:
            try:
                self.surface.focus(field)
            finally:
                # the field it replaced may have taken the focus elsewhere in
                # its blur commit — or raised on the way: a rename field
                # that never got the focus would stay open with no keyboard
                # (item 232), decided even when the focus raises (item 242).
                # And only this call's field ends: a nested start_rename that
                # legitimately replaced it keeps its rename (item 243)
                if (self._rename_field is field
                        and self.surface.focused is not field):
                    self._end_rename()
        self.invalidate()

    def _rename_finished(self, ended_by=None):
        """The rename field ended: Enter and Escape leave the keyboard on the
        table; focus loss and removal leave the surface's decision alone.
        Whether it renamed is the commit's doing."""
        renamed = self._renaming
        slot = self._rename_row_index
        if renamed is None:
            # the rename already ended inside the commit — an on_rename that
            # re-keyed the row ended it through set_rows: the recorded key
            # and slot are the rename's (item 284)
            renamed = self._renamed_key
            slot = self._renamed_slot
        self._end_rename()
        if ended_by in ("enter", "escape") and self.surface is not None:
            # handing the focus back brings the renamed row into view: while
            # the walk runs, focus_rect answers with that row's rect — the
            # key when it still exists, the slot the rename held when the
            # app re-keyed the row (item 284) — and no later scroll pulls
            # the view back out from under it
            self._focus_back = renamed
            self._focus_back_slot = slot
            try:
                self.surface.focus(self)
            finally:
                self._focus_back = None
                self._focus_back_slot = None
        elif (ended_by is None and self.surface is not None
                and self.surface.focused is self):
            # the rename ended by focus loss onto the table (Shift+Tab):
            # the walk is already running inside that focus change, so the
            # marker stays until the walk has run — cleared by a scheduled
            # call, the pattern the chrome's drag uses (item 287)
            self._focus_back = renamed
            self._focus_back_slot = slot
            wx.CallAfter(self._clear_focus_back)
        # the pointer may rest where the field was: re-resolve the hover at
        # the stored position so a tint shows under it without waiting for
        # the next move (item 290)
        if self._hover_pos is not None:
            self._set_hover_pos(*self._hover_pos)

    def _clear_focus_back(self):
        self._focus_back = None
        self._focus_back_slot = None

    def _rename_committed(self, text):
        """The field's text changed on Enter or focus loss: rename when the
        stripped text is non-empty and differs from the cell's."""
        key = self._renaming
        if key is None:
            return  # the rename already ended (the key gone, a new one)
        index = self._index_of(key)
        if index is None:
            return
        cells = self._rows[index][1]
        if not (0 <= self.rename_column < len(cells)):
            return
        old, _color = _cell_value(cells[self.rename_column])
        new = text.strip()
        if new and new != str(old) and self.on_rename is not None:
            self.on_rename(key, new)

    def _end_rename(self):
        if self._renaming is None:
            return
        # the key and slot are recorded before the clear: a re-key rename
        # ends through set_rows mid-commit, and the hand-back that follows
        # the field's own Enter still needs them (item 284)
        self._renamed_key = self._renaming
        self._renamed_slot = self._rename_row_index
        self._renaming = None
        field, self._rename_field = self._rename_field, None
        if field is not None:
            self.remove(field)  # the surface drops the focus it held
        self.invalidate()

    def remove(self, widget):
        """Detach `widget`: the rename field is an overlay with no layout
        effect, so it leaves cheaply — the table's own rect repaints and no
        relayout runs (item 269); every other child is a structural removal,
        which Widget.remove relays out and repaints. The field is matched by
        its type, not by this table's current rename: _end_rename clears the
        field before removing it."""
        if isinstance(widget, _RenameField) and any(c is widget for c in self.children):
            self.children = [child for child in self.children if child is not widget]
            widget.parent = None
            self.invalidate()
            if widget.surface is not None:
                widget.surface._widget_state_changed(widget)
            widget._inherit_surface(None)  # the field leaves the surface too (item 277)
            return
        super().remove(widget)

    def _place_rename_field(self):
        """The rename field over its row's rename column cell: the cell's
        own text is not drawn under it."""
        field = self._rename_field
        if field is None or self._renaming is None:
            return
        index = self._index_of(self._renaming)
        if index is None:
            return
        if not (0 <= self.rename_column < len(self.columns)):
            return
        cx, cw = self._column_spans()[self.rename_column]
        row_y = self.rect[1] + self._head + index * ROW - self._scroll_y
        field.layout(cx, row_y, cw, ROW)

    # -- paint ------------------------------------------------------------------------

    def paint(self, painter):
        x, y, w, h = self.rect
        region = self.surface._paint_region if self.surface is not None else None
        with painter.clip(x, y, w, h):  # nothing is drawn outside the rect
            self._paint_body(painter, painter.theme, region)
        if self._rename_field is not None:
            # the rename field only inside the rows' viewport: a row wheeled
            # out of it draws nothing
            with painter.clip(x, y + self._head, w, max(0.0, h - self._head)):
                super().paint(painter)
        else:
            super().paint(painter)  # the rename field over the body

    def _paint_body(self, painter, theme, region):
        x, y, w, h = self.rect
        size = theme.size_small
        spans = self._column_spans()
        active = self.is_active()
        # the hover is the bookkeeping's slot — the one _refresh_hover last
        # derived — gated by the surface hovering the table and its being
        # active: re-deriving it from the stored pointer position here would
        # tint the row under the old position after an enclosing view's
        # scroll moved the rows without telling the table
        hover_index, hover_icon = (None, None)
        if self.hovered and active:
            hover_index, hover_icon = self._last_hover
        top, bottom = ((region[1], region[1] + region[3]) if region
                       else (y, y + h))
        # the rows draw inside the viewport, under the header that stays
        # put: a row scrolled up into the header band draws nothing there
        row_top = max(top, y + self._head)
        row_bottom = min(bottom, y + h)
        # the header: upper-case 9 px bold DIM titles, aligned as their
        # column, drawn only when the region reaches the header band
        if y < bottom and y + self._head > top:
            title_y = y + self._head / 2 + theme.size_tiny * 0.35
            for (cx, cw), col in zip(spans, self.columns):
                with painter.clip(cx, y, cw, self._head):  # a zero-width column draws nothing
                    title = col.title.upper()
                    if col.align == "r":
                        painter.text(cx + cw - PAD, title_y, title, theme.size_tiny,
                                     self._colour(theme.dim), 700, "r")
                    elif col.align == "c":
                        painter.text(cx + cw / 2, title_y, title, theme.size_tiny,
                                     self._colour(theme.dim), 700, "c")
                    else:
                        painter.text(cx + PAD, title_y, title, theme.size_tiny,
                                     self._colour(theme.dim), 700, "l")
        if not self._rows:
            # the empty text in DIM, on its one row
            if y + self._head < bottom and y + self._head + ROW > top and self.empty:
                baseline = y + self._head + ROW / 2 + size * 0.35
                painter.text(x + PAD, baseline, self.empty, size,
                             self._colour(theme.dim), 400, "l")
            return
        # the rows the region reaches, under a header that stays put
        first, last = self._row_range(row_top, row_bottom)
        # 204: the rows clip to the viewport — a row scrolled partly under
        # the header paints nothing over the header band
        with painter.clip(x, y + self._head, w, max(0.0, h - self._head)):
            for index in range(first, last + 1):
                key, cells = self._rows[index]
                row_rect = self._row_rect(index)
                # the tint: the selected row CYAN at 10 %, the hovered one at
                # 5 %, and the hover alone needs the table active
                chosen = key in self.picked if self.multi else key == self._selected
                if chosen:
                    painter.rect(*row_rect,
                                 fill=self._colour(_blend(theme.cyan, 0.10, theme.background)))
                    if not active or self.multi:
                        # on a disabled table the half-alpha tint sits one
                        # step from an enabled table's hover tint, so the
                        # selected row carries a CYAN left edge the hover
                        # never draws: it reads as selected, not hovered
                        painter.rect(row_rect[0], row_rect[1], 2.0, ROW,
                                     fill=self._colour(theme.cyan))
                elif active and (index == hover_index or self.multi and self.focused and key == self._selected):
                    painter.rect(*row_rect,
                                 fill=self._colour(_blend(theme.cyan, 0.05, theme.background)))
                baseline = row_rect[1] + ROW / 2 + size * 0.35
                for ci, ((cx, cw), col) in enumerate(zip(spans, self.columns)):
                    if ci >= len(cells):
                        continue
                    self._paint_cell(painter, theme, col, cells[ci], cx, cw, row_rect[1], baseline,
                                     skip=(key == self._renaming and ci == self.rename_column))
                if active and (index == hover_index or key == self._selected):
                    # the actions at the row's right end, in their list order:
                    # the icon under the pointer CYAN, the others DIM
                    for i, (rect, name, _callback) in enumerate(self._action_geometry(index)):
                        hot = index == hover_index and i == hover_icon
                        painter.icon(rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, name, ICON_SIZE,
                                     self._colour(theme.cyan if hot else theme.dim))

    def _paint_cell(self, painter, theme, col, cell, cx, cw, row_y, baseline, skip):
        if skip:
            return  # the rename field covers the cell
        value, color = _cell_value(cell)
        with painter.clip(cx, row_y, cw, ROW):  # the cell draws inside its column
            if col.kind == "bar":
                # a 40 x 6 bar on the slate track, centred in the row
                track_x = cx + PAD
                bar_y = row_y + ROW / 2 - 3.0
                painter.rect(track_x, bar_y, 40.0, 6.0, fill=self._colour(_slate(theme)))
                fill = 40.0 * _clamp01(value)
                if fill > 0:
                    painter.rect(track_x, bar_y, fill, 6.0,
                                 fill=self._colour(theme.cyan if color is None else color))
            elif col.kind == "dot":
                # an 8 px StatusDot-state dot at the cell's centre
                if color is None:
                    color = getattr(theme, StatusDot.STATES.get(value, "dim"), theme.dim)
                painter.circle(cx + cw / 2, row_y + ROW / 2, 4.0, fill=self._colour(color))
            else:
                # the text cell: TEXT unless the cell gives its colour, fitted
                # to the column's room so a long value ellipsizes inside its
                # column instead of running into the next
                if color is None:
                    color = theme.text
                text = "" if value is None else str(value)
                room = cw - 2 * PAD
                if room > 0 and text:
                    text = _fitted_cell(painter, text, room, theme.size_small, 400)
                if not text:
                    return
                if col.align == "r":
                    painter.text(cx + cw - PAD, baseline, text, theme.size_small,
                                 self._colour(color), 400, "r")
                elif col.align == "c":
                    painter.text(cx + cw / 2, baseline, text, theme.size_small,
                                 self._colour(color), 400, "c")
                else:
                    painter.text(cx + PAD, baseline, text, theme.size_small,
                                 self._colour(color), 400, "l")
