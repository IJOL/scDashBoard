"""The containers of the main window: Tabs, Section and Group.

Tabs hides every page but the current one (the surface then drops the
hover, capture and focus they hold), draws its header of upper-case labels
with a 2 px CYAN underline under the current one, and maps a click on the
header with the same label spans the paint uses. Section opens with a
crisp 1 px separator in CYAN at 12 %, its upper-case title, and — when it
has advanced children — an "ADVANCED ▸" link that expands them and makes
the whole tree lay out again, because the section's natural height
changes. Group is a title row that opens and closes what is under it, with
a chevron and a note (a count), for long lists.
"""

import traceback

from .layout import Column
from .painter import measuring_painter
from .theme import DEFAULT_THEME, with_alpha
from .widget import Widget

HEADER_H = 24.0   # the tab label row plus its underline
TITLE_H = 18.0    # the section title row
PAD = 10.0
LABEL_GAP = 16.0  # the mockup's gaps between tab labels
FIRST_LABEL = 12.0
ROW_GAP = 5.0     # the mockup's space between the section's rows
BOTTOM_PAD = 6.0  # the mockup's room below the section's last row
TITLE_LINK_GAP = 6.0  # the room kept between the section title and its link
CHEVRON_X = 8.0   # a Group's chevron, from its left edge
CHEVRON_SIZE = 8.0
GROUP_TEXT_X = 20.0  # a Group's title, right of its chevron


def _shade(colour, active):
    """`colour` at full strength, or half of it when the widget is not
    active: the disabled look the simple widgets share. An RGBA colour
    keeps its own alpha, halved."""
    if active:
        return colour
    if len(colour) == 4:
        return (*colour[:3], colour[3] // 2)
    return with_alpha(colour, 0.5)


class Tabs(Widget):
    """A header of upper-case labels over one visible page."""

    focusable = True

    def __init__(self, pages, index=0, on_change=None):
        super().__init__()
        self.pages = list(pages)
        self._index = index
        self._drawn = None  # (the rect, the spans) of the last paint
        self.on_change = on_change
        for i, (_label, page) in enumerate(self.pages):
            self.add(page)
            page.set_visible(i == index)

    @property
    def index(self):
        return self._index

    def _theme_of(self):
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def _spans(self, painter, theme):
        """The x span of every label: its share of the header. With the
        room for every label at its natural width the spans are the
        labels' own widths; a header too narrow for them gives each label
        its proportional share, so the paint can fit every label inside
        its span and none runs past the Tabs' rect."""
        size = theme.size_small
        texts = [label.upper() for label, _page in self.pages]
        naturals = [painter.text_width(text, size, 700) for text in texts]
        room = max(0.0, self.rect[2] - FIRST_LABEL - LABEL_GAP * max(0, len(texts) - 1))
        total = sum(naturals)
        if total > room:
            shares = [room * natural / total for natural in naturals]
        else:
            shares = naturals
        spans = []
        cursor = self.rect[0] + FIRST_LABEL
        for share in shares:
            spans.append((cursor, cursor + share))
            cursor += share + LABEL_GAP
        return spans

    def measure(self, painter, width):
        theme = painter.theme
        header = (labels := sum(painter.text_width(label.upper(), theme.size_small, 700)
                                for label, _page in self.pages)
                  + FIRST_LABEL + LABEL_GAP * (len(self.pages) - 1))
        pages_w = max((page.measure(painter, width)[0] for _label, page in self.pages),
                      default=0)
        pages_h = max((page.measure(painter, width)[1] for _label, page in self.pages),
                      default=0)
        # a Tabs placed by its natural size must not squeeze its pages
        return (max(header, pages_w), HEADER_H + pages_h)

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        for i, (_label, page) in enumerate(self.pages):
            page.set_visible(i == self._index)
            page.layout(x, y + HEADER_H, w, max(0.0, h - HEADER_H))

    def select(self, index):
        """Show page `index`; the callback only fires on a change."""
        if not 0 <= index < len(self.pages) or index == self._index:
            return
        self._index = index
        # every page's visibility in its own try: one raising hide must not
        # leave the later pages unshown (item 213); the first error is
        # re-raised after the callback ran, the others kept as notes
        # (item 212)
        first_error = None
        for i, (_label, page) in enumerate(self.pages):
            try:
                page.set_visible(i == index)
            except Exception as error:  # noqa: BLE001 - re-raised below
                if first_error is None:
                    first_error = error
                else:
                    first_error.add_note(
                        "".join(traceback.format_exception(type(error), error,
                                                           error.__traceback__)))
            except BaseException as error:  # noqa: BLE001 - item 246: keep it
                # with the kept error
                if first_error is not None:
                    error.add_note(
                        "".join(traceback.format_exception(type(first_error), first_error,
                                                           first_error.__traceback__)))
                raise
        self.invalidate()
        try:
            # the callback runs even when hiding a page raised its focus's
            # commit: the page has switched, the callback must fire
            if self.on_change is not None:
                self.on_change(index)
        except Exception as error:  # noqa: BLE001 - the first error stays first
            if first_error is None:
                first_error = error
            else:
                first_error.add_note(
                    "".join(traceback.format_exception(type(error), error,
                                                       error.__traceback__)))
        except BaseException as error:  # noqa: BLE001 - item 246: keep it
            # with the kept error
            if first_error is not None:
                error.add_note(
                    "".join(traceback.format_exception(type(first_error), first_error,
                                                       first_error.__traceback__)))
            raise
        if first_error is not None:
            raise first_error

    def on_mouse(self, event):
        if event.kind == "click":
            theme = self._theme_of()
            # where the labels were drawn: the measuring context gives other widths
            # than the paint's on a monitor that is not at 100 % (2026-12-30)
            rect, spans = self._drawn or (None, None)
            if rect != self.rect:
                spans = self._spans(measuring_painter(theme), theme)
            for i, (left, right) in enumerate(spans):
                if left - 4 <= event.x <= right + 4 and event.y <= self.rect[1] + HEADER_H:
                    self.select(i)
                    break
        return False

    def on_key(self, event):
        # The arrows act only when the header itself holds the focus: an
        # arrow bubbling up from a widget of the page belongs to that
        # widget, not to the header.
        if self.surface is None or self.surface.focused is not self:
            return False
        if event.key == "right":
            self.select(self._index + 1)
            return True
        if event.key == "left":
            self.select(self._index - 1)
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        size = theme.size_small
        baseline = y + 16.0
        active = self.is_active()
        # the clip keeps the header ink inside the Tabs' rect even where a
        # fitted label's antialiasing would bleed a pixel past its span
        spans = self._spans(painter, theme)
        self._drawn = self.rect, spans
        with painter.clip(x, y, w, h):
            for i, ((left, right), (_label, _page)) in enumerate(zip(spans, self.pages)):
                fitted = painter.fit(_label.upper(), size, right - left, 700)
                if not fitted:
                    continue
                colour = _shade(theme.cyan if i == self._index else theme.dim, active)
                painter.text(left, baseline, fitted, size, colour, 700, "l")
                if i == self._index:
                    # the underline: 2 px of CYAN as wide as the drawn label
                    painter.rect(left, baseline + 2.0, painter.text_width(fitted, size, 700),
                                 2, fill=colour)
            if self.focused:
                # the header answers Left/Right: a keyboard user must see it
                painter.rect(x, y, w - 1, HEADER_H - 1, stroke=theme.cyan, sw=1)
        super().paint(painter)


class Section(Widget):
    """A separator, an upper-case title, its children and — optionally — a
    collapsible ADVANCED part."""

    def __init__(self, title, *children, advanced=()):
        super().__init__()
        self.title = title
        self._plain = list(children)
        self._advanced = list(advanced)
        self._expanded = False
        self._drawn = None  # (the rect, the link's span) of the last paint
        # the base add: the two lists are already filled, and the override
        # below would double them in _plain
        super().add(*self._plain, *self._advanced)
        for child in self._advanced:
            child.set_visible(False)

    def add(self, *widgets):
        """Append children; a row added after the construction joins the
        plain ones, so it is laid out and measured like them."""
        for widget in widgets:
            if not any(widget is advanced for advanced in self._advanced):
                self._plain.append(widget)
        return super().add(*widgets)

    def remove(self, widget):
        """Detach `widget`; both row lists drop it first, so the relayout
        the detach triggers already lays the remaining rows without it:
        the removed row's place closes at once, and the link follows the
        advanced children that remain."""
        self._plain = [row for row in self._plain if row is not widget]
        self._advanced = [advanced for advanced in self._advanced if advanced is not widget]
        super().remove(widget)

    @property
    def expanded(self):
        return self._expanded

    def _theme_of(self):
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def _groups(self):
        """The plain rows first, then the advanced ones when expanded. A row
        whose own `visible` flag is off gives its place back, its gap
        included: the hidden rows are left out entirely."""
        groups = [[row for row in self._plain if row.visible]]
        if self._expanded:
            groups.append([row for row in self._advanced if row.visible])
        return groups

    def _rows(self):
        """Every shown row in order: one gap between consecutive rows,
        whatever group they belong to (item 100)."""
        rows = []
        for group in self._groups():
            rows.extend(group)
        return rows

    def measure(self, painter, width):
        theme = painter.theme
        inner = width - 2 * PAD
        rows = self._rows()
        heights = [1 + TITLE_H + BOTTOM_PAD, ROW_GAP * max(0, len(rows) - 1)]
        widths = [0]
        for child in rows:
            w, h = child.measure(painter, inner)
            heights.append(h)
            widths.append(w)
        return (max(widths) + 2 * PAD, sum(heights))

    def layout(self, x, y, w, h):
        self.rect = (x, y, w, h)
        theme = self._theme_of()
        inner = w - 2 * PAD
        cursor = y + 1 + TITLE_H
        for i, child in enumerate(self._rows()):
            if i:
                cursor += ROW_GAP
            cw, ch = child.measure(measuring_painter(theme), inner)
            child.layout(x + PAD, cursor, inner, ch)
            cursor += ch

    def _toggle(self):
        self._expanded = not self._expanded
        for child in self._advanced:
            child.set_visible(self._expanded)
        if self.surface is not None:
            # the natural height changed: lay the whole tree out again, and
            # invalidate everything below (the simple, correct choice)
            self.surface.relayout()
            self.surface.invalidate()

    def _link_span(self, painter, theme):
        width = painter.text_width(self._link_text(theme), theme.size_label, 700)
        right = self.rect[0] + self.rect[2] - PAD
        return right - width, right

    def _link_text(self, theme):
        return "ADVANCED ▾" if self._expanded else "ADVANCED ▸"

    def on_mouse(self, event):
        if event.kind == "click" and self._advanced:
            theme = self._theme_of()
            rect, span = self._drawn or (None, None)  # where it was drawn, as in Tabs
            left, right = span if rect == self.rect else self._link_span(measuring_painter(theme), theme)
            x, y, w, h = self.rect
            if y + 1 <= event.y <= y + 1 + TITLE_H and left - 4 <= event.x <= right + 4:
                self._toggle()
                return True
        return False

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        size = theme.size_label
        baseline = y + 1 + 13.0
        active = self.is_active()
        # a crisp 1 px filled separator: a line at y + 0.5 spreads over two
        # rows at 6 % and fails the crisp check
        painter.rect(x, y, w, 1, fill=_shade(with_alpha(theme.cyan, 0.12), active))
        # the title fits the room left of the ADVANCED link, keeping a few
        # px between the two; without a link it fits the whole inner width
        room_right = x + w - PAD
        if self._advanced:
            link_left, link_right = self._link_span(painter, theme)
            self._drawn = self.rect, (link_left, link_right)
            room_right = link_left - TITLE_LINK_GAP
        fitted = painter.fit(self.title.upper(), size, max(0.0, room_right - (x + PAD)), 700)
        painter.text(x + PAD, baseline, fitted, size, _shade(theme.dim, active), 700, "l")
        if self._advanced:
            # the mockup's link: CYAN and bold (`.adv`), not a DIM whisper
            painter.text(link_right, baseline, self._link_text(theme), size,
                         _shade(theme.cyan, active), 700, "r")
        super().paint(painter)


class Group(Widget):
    """A title row that opens and closes the children under it, with a
    chevron and a `note` at its right. The player toggles it with a click
    anywhere on the title row, or Space or Enter while it has the focus;
    `on_toggle(expanded)` then runs before the new layout, so a page can
    fill the group when it is first opened. set_expanded calls nothing."""

    focusable = True

    def __init__(self, title, *children, note="", expanded=False, on_toggle=None):
        super().__init__()
        self.title = title
        self.note = note
        self.on_toggle = on_toggle
        self._body = Column(*children, gap=ROW_GAP)
        self._body.visible = bool(expanded)
        super().add(self._body)

    def add(self, *widgets):
        self._body.add(*widgets)
        return self

    def remove(self, widget):
        self._body.remove(widget)

    @property
    def expanded(self):
        return self._body.visible

    def set_expanded(self, on):
        self._body.set_visible(on)  # lays the tree out again, and drops the focus of what it hides

    def set_note(self, text):
        if text != self.note:
            self.note = text
            self.invalidate()

    def _theme_of(self):
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def focus_rect(self):
        """Its title row: the list under it may be taller than the page."""
        x, y, w, _h = self.rect
        return (x, y, w, self._theme_of().row_h)

    def measure(self, painter, width):
        theme = painter.theme
        title = painter.text_width(self.title.upper(), theme.size_label, 700)
        note = painter.text_width(self.note, theme.size_label, 400)
        w, h = GROUP_TEXT_X + title + TITLE_LINK_GAP + note + PAD, theme.row_h
        if self.expanded:
            body_w, body_h = self._body.measure(painter, width)
            w, h = max(w, body_w), h + body_h
        return (w, h)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        title_h = self._theme_of().row_h
        self._body.layout(x, y + title_h, w, max(0.0, h - title_h))

    def _toggle(self):
        expanded = not self.expanded
        try:
            if self.on_toggle is not None:
                self.on_toggle(expanded)
        finally:
            self.set_expanded(expanded)

    def on_mouse(self, event):
        # the hit widget is the group itself only on its title row: the body
        # covers the rest
        if event.kind in ("enter", "leave"):
            self.surface.invalidate(self.focus_rect())
        elif event.kind == "click":
            self._toggle()
            return True
        return False

    def on_key(self, event):
        # a key a child leaves bubbles up to here: only the group's own count
        if self.focused and event.key in ("space", "enter"):
            self._toggle()
            return True
        return False

    def on_focus(self, gained):
        self.invalidate()

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.focus_rect()
        size = theme.size_label
        active = self.is_active()
        baseline = y + h / 2 + size * 0.35
        if self.hovered and active:
            painter.rect(x, y, w, h, fill=with_alpha(theme.cyan, 0.08))
        painter.icon(x + CHEVRON_X, y + h / 2, "chevron-down" if self.expanded else "chevron-right",
                     CHEVRON_SIZE, _shade(theme.cyan, active))
        right = x + w - PAD
        if self.note:
            painter.text(right, baseline, self.note, size, _shade(theme.dim, active), 400, "r")
            right -= painter.text_width(self.note, size, 400) + TITLE_LINK_GAP
        left = x + GROUP_TEXT_X
        painter.text(left, baseline, painter.fit(self.title.upper(), size, max(0.0, right - left), 700), size,
                     _shade(theme.dim, active), 700, "l")
        if self.focused:
            painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)
        super().paint(painter)
