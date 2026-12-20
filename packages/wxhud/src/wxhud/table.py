"""The table: the mockup's capture table, with inline rename.

A header row of upper-case 9 px bold DIM titles over 20 px rows: fixed-width
and flex columns, text cells (str or (str, RGB)), 40 x 6 bar cells on the
slate track and 8 px StatusDot-state dots. A click selects and activates;
the keys move the selection and keep it visible; the rows scroll inside
under a header that stays put. The actions are DIM icon glyphs at the right
end of the hovered and the selected row, drawn in paint and hit-tested by
hand — a child IconButton would take the pointer away from its own row.
Rename puts a TextField over the rename column's cell: it ends on Enter,
Escape and focus loss whether or not the text changed, and set_rows keeps
the same field over the key's new row while the key exists.
"""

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
    """A bar value: 0..1; NaN and None give 0, anything else clamps."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if value != value:  # NaN
        return 0.0
    return min(max(0.0, value), 1.0)


def _cell_value(cell):
    """A cell's value and colour: a plain value, or a (value, RGB) pair."""
    if isinstance(cell, tuple):
        return (cell[0] if cell else None), (cell[1] if len(cell) > 1 else None)
    return cell, None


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
    only for changed text, but the rename always ends."""

    def __init__(self, on_end, **kwargs):
        super().__init__(**kwargs)
        self._on_end = on_end

    def on_key(self, event):
        taken = super().on_key(event)
        if taken and event.key in ("enter", "escape"):
            self._on_end()
        return taken

    def on_focus(self, gained):
        super().on_focus(gained)
        if not gained:
            self._on_end()


class Table(_Themed):
    """The table with inline rename (plan 2, task 4)."""

    focusable = True

    def __init__(self, columns, rows=(), on_select=None, on_activate=None,
                 actions=(), on_rename=None, rename_column=0, max_rows=None, empty=""):
        super().__init__()
        self.columns = list(columns)
        self._rows = [(key, list(cells)) for key, cells in rows]
        self.on_select = on_select
        self.on_activate = on_activate
        self.actions = list(actions)
        self.on_rename = on_rename
        self.rename_column = rename_column
        self.max_rows = max_rows
        self.empty = empty
        self._selected = None
        self._hovered_key = None
        self._scroll_y = 0.0
        self._renaming = None
        self._rename_field = None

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
        return (float(width), HEADER + self._visible_count() * ROW)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        self._place_rename_field()  # the field over its row; no other children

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
        return self.rect[1] + HEADER

    def _view_bottom(self):
        return self.rect[1] + self.rect[3]

    def _max_scroll(self):
        return max(0.0, len(self._rows) * ROW - max(0.0, self.rect[3] - HEADER))

    def _clamp_scroll(self):
        self._scroll_y = min(max(0.0, self._scroll_y), self._max_scroll())

    def _row_rect(self, index):
        x, y, w, _h = self.rect
        return (x, y + HEADER + index * ROW - self._scroll_y, w, ROW)

    def _row_at_y(self, y):
        """The row index under a y inside the table, or None: the header and
        the space below the last row have none."""
        if y < self._view_top():
            return None
        index = int((y - self._view_top() + self._scroll_y) // ROW)
        return index if 0 <= index < len(self._rows) else None

    def _key_at_y(self, y):
        index = self._row_at_y(y)
        return self._rows[index][0] if index is not None else None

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

    # -- selection -------------------------------------------------------------------

    def _select_index(self, index):
        """Select a row by index (on_select fires) and keep it visible."""
        if index is None or not (0 <= index < len(self._rows)):
            return
        self._selected = self._rows[index][0]
        self._ensure_selected_visible()
        if self.on_select is not None:
            self.on_select(self._selected)

    def _ensure_selected_visible(self):
        """Scroll by the smallest amount that keeps the selected row fully
        inside the viewport."""
        index = self._index_of(self._selected)
        if index is None:
            return
        viewport = max(0.0, self.rect[3] - HEADER)
        top = index * ROW - self._scroll_y
        if top < 0:
            self._scroll_y = float(index * ROW)
        elif top + ROW > viewport:
            self._scroll_y = float((index + 1) * ROW - viewport)
        self._clamp_scroll()
        self._place_rename_field()
        self.invalidate()

    def ensure_visible(self, rect):
        """The surface brings a focused descendant into view: scroll the
        rows until its rect is inside the viewport, by as little as possible."""
        if not self._rows:
            return
        _rx, ry, _rw, rh = rect
        if ry < self._view_top():
            self._scroll_y -= self._view_top() - ry
        elif ry + rh > self._view_bottom():
            self._scroll_y += ry + rh - self._view_bottom()
        self._clamp_scroll()
        self._place_rename_field()
        self.invalidate()

    # -- keys ----------------------------------------------------------------------

    def on_key(self, event):
        if not self.is_active():
            return False
        count = len(self._rows)
        if count == 0:
            return False
        key = event.key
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
        if kind in ("enter", "move"):
            self._set_hovered_key(self._key_at_y(event.y))
            return False
        if kind == "leave":
            self._set_hovered_key(None)
            return False
        if kind == "down":
            return self._press(event)
        return False

    def _set_hovered_key(self, key):
        if key != self._hovered_key:
            self._hovered_key = key
            self.invalidate()

    def _wheel(self, event):
        """A notch over the rows scrolls them under the header that stays
        put; taken only when something moved."""
        if not self._rows or event.wheel == 0:
            return False
        before = self._scroll_y
        self._scroll_y = before - event.wheel * 40.0
        self._clamp_scroll()
        if self._scroll_y != before:
            self._place_rename_field()
            self.invalidate()
            return True
        return False

    def _press(self, event):
        """A press on an action icon calls it with the row's key, selecting
        and activating nothing; a press on a row selects and activates it."""
        x, y, w, h = self.rect
        if not (x <= event.x < x + w and y <= event.y < y + h):
            return False
        for key in (self._hovered_key, self._selected):
            if key is None:
                continue
            index = self._index_of(key)
            if index is None:
                continue
            for rect, _name, callback in self._action_geometry(index):
                if (rect[0] <= event.x < rect[0] + rect[2]
                        and rect[1] <= event.y < rect[1] + rect[3]):
                    if callback is not None:
                        callback(key)
                    return True
        index = self._row_at_y(event.y)
        if index is None:
            return False
        key = self._rows[index][0]
        self._selected = key
        self._ensure_selected_visible()
        if self.on_select is not None:
            self.on_select(key)
        if self.on_activate is not None:
            self.on_activate(key)
        return True

    # -- rows --------------------------------------------------------------------------

    def set_rows(self, rows):
        """Replace the rows: the selection follows its key (cleared silently
        when it is gone), only the rows whose cells changed repaint, and the
        tree lays out again only when the number of rows changes."""
        new = [(key, list(cells)) for key, cells in rows]
        old = self._rows
        if new == old:
            return  # nothing changed: no repaint, no relayout
        count_changed = len(new) != len(old)
        self._rows = new
        keys = [key for key, _ in new]
        if self._selected is not None and self._selected not in keys:
            self._selected = None  # the key is gone: cleared silently
        self._clamp_scroll()
        if self._hovered_key is not None and self._hovered_key not in keys:
            self._hovered_key = None
        if self._renaming is not None:
            if self._renaming not in keys:
                self._end_rename()  # the row is gone: the rename ends, renaming nothing
            else:
                self._place_rename_field()  # the same field over the key's new row
        if count_changed:
            self._natural_size_changed()  # the room below the table follows
            return
        for index in range(max(len(old), len(new))):
            if index >= len(old) or index >= len(new) or old[index] != new[index]:
                if index < len(new):
                    if self.surface is not None:
                        self.surface.invalidate(self._row_rect(index))
                    else:
                        self.invalidate()

    # -- rename --------------------------------------------------------------------------

    def start_rename(self, key):
        """Rename a row's rename column cell; an unknown key does nothing."""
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
        self._rename_field = field
        self.add(field)
        self._place_rename_field()
        if self.surface is not None:
            self.surface.focus(field)
        self.invalidate()

    def _rename_finished(self):
        """The rename field ended (Enter, Escape, focus loss, removal): the
        rename ends; whether it renamed is the commit's doing."""
        self._end_rename()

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
        self._renaming = None
        field, self._rename_field = self._rename_field, None
        if field is not None:
            self.remove(field)  # the surface drops the focus it held
        self.invalidate()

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
        row_y = self.rect[1] + HEADER + index * ROW - self._scroll_y
        field.layout(cx, row_y, cw, ROW)

    # -- paint ------------------------------------------------------------------------

    def paint(self, painter):
        x, y, w, h = self.rect
        with painter.clip(x, y, w, h):  # nothing is drawn outside the rect
            self._paint_body(painter, painter.theme)
        super().paint(painter)  # the rename field over the body

    def _paint_body(self, painter, theme):
        x, y, w, h = self.rect
        size = theme.size_small
        spans = self._column_spans()
        # the header: upper-case 9 px bold DIM titles
        title_y = y + HEADER / 2 + theme.size_tiny * 0.35
        for (cx, _cw), col in zip(spans, self.columns):
            painter.text(cx + PAD, title_y, col.title.upper(), theme.size_tiny,
                         self._colour(theme.dim), 700, "l")
        if not self._rows:
            # the empty text in DIM, on its one row
            baseline = y + HEADER + ROW / 2 + size * 0.35
            if self.empty:
                painter.text(x + PAD, baseline, self.empty, size,
                             self._colour(theme.dim), 400, "l")
            return
        # the visible rows, under a header that stays put
        viewport = max(0.0, h - HEADER)
        first = max(0, int(self._scroll_y // ROW))
        last = min(len(self._rows), int((self._scroll_y + viewport) // ROW) + 1)
        for index in range(first, last):
            key, cells = self._rows[index]
            row_rect = self._row_rect(index)
            # the tint: the selected row CYAN at 10 %, the hovered one at 5 %
            if key == self._selected:
                painter.rect(*row_rect,
                             fill=self._colour(_blend(theme.cyan, 0.10, theme.background)))
            elif key == self._hovered_key:
                painter.rect(*row_rect,
                             fill=self._colour(_blend(theme.cyan, 0.05, theme.background)))
            baseline = row_rect[1] + ROW / 2 + size * 0.35
            for ci, ((cx, cw), col) in enumerate(zip(spans, self.columns)):
                if ci >= len(cells):
                    continue
                self._paint_cell(painter, theme, col, cells[ci], cx, cw, row_rect[1], baseline,
                                 skip=(key == self._renaming and ci == self.rename_column))
            if key == self._hovered_key or key == self._selected:
                # the actions at the row's right end, in their list order
                for rect, name, _callback in self._action_geometry(index):
                    painter.icon(rect[0] + rect[2] / 2, rect[1] + rect[3] / 2, name, ICON_SIZE,
                                 self._colour(theme.dim))

    def _paint_cell(self, painter, theme, col, cell, cx, cw, row_y, baseline, skip):
        if skip:
            return  # the rename field covers the cell
        value, color = _cell_value(cell)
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
            # the text cell: TEXT unless the cell gives its colour
            if color is None:
                color = theme.text
            text = "" if value is None else str(value)
            if col.align == "r":
                painter.text(cx + cw - PAD, baseline, text, theme.size_small,
                             self._colour(color), 400, "r")
            elif col.align == "c":
                painter.text(cx + cw / 2, baseline, text, theme.size_small,
                             self._colour(color), 400, "c")
            else:
                painter.text(cx + PAD, baseline, text, theme.size_small,
                             self._colour(color), 400, "l")
