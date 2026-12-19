"""The two containers of the main window: Tabs and Section.

Tabs hides every page but the current one (the surface then drops the
hover, capture and focus they hold), draws its header of upper-case labels
with a 2 px CYAN underline under the current one, and maps a click on the
header with the same label spans the paint uses. Section opens with a
crisp 1 px separator in CYAN at 12 %, its upper-case title, and — when it
has advanced children — an "ADVANCED ▸" link that expands them and makes
the whole tree lay out again, because the section's natural height
changes.
"""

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


class Tabs(Widget):
    """A header of upper-case labels over one visible page."""

    focusable = True

    def __init__(self, pages, index=0, on_change=None):
        super().__init__()
        self.pages = list(pages)
        self._index = index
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
        """The x span of every label, the way the paint draws them."""
        size = theme.size_small
        cursor = self.rect[0] + FIRST_LABEL
        spans = []
        for label, _page in self.pages:
            text = label.upper()
            width = painter.text_width(text, size, 700)
            spans.append((cursor, cursor + width))
            cursor += width + LABEL_GAP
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
        for i, (_label, page) in enumerate(self.pages):
            page.set_visible(i == index)
        self.invalidate()
        if self.on_change is not None:
            self.on_change(index)

    def on_mouse(self, event):
        if event.kind == "click":
            theme = self._theme_of()
            spans = self._spans(measuring_painter(theme), theme)
            for i, (left, right) in enumerate(spans):
                if left - 4 <= event.x <= right + 4 and event.y <= self.rect[1] + HEADER_H:
                    self.select(i)
                    break
        return False

    def on_key(self, event):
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
        for i, ((left, right), (_label, _page)) in enumerate(zip(self._spans(painter, theme),
                                                                 self.pages)):
            colour = theme.cyan if i == self._index else theme.dim
            painter.text(left, baseline, _label.upper(), size, colour, 700, "l")
            if i == self._index:
                # the underline: 2 px of CYAN as wide as the label
                painter.rect(left, baseline + 2.0, right - left, 2, fill=theme.cyan)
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
        self._advanced = list(advanced)
        self._expanded = False
        self.add(*children)
        self.add(*self._advanced)
        for child in self._advanced:
            child.set_visible(False)

    @property
    def expanded(self):
        return self._expanded

    def _theme_of(self):
        return self.surface.theme if self.surface is not None else DEFAULT_THEME

    def _groups(self):
        """The plain rows first, then the advanced ones when expanded."""
        groups = [self.children[:len(self.children) - len(self._advanced)]]
        if self._expanded:
            groups.append(self._advanced)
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
            left, right = self._link_span(measuring_painter(theme), theme)
            x, y, w, h = self.rect
            if y + 1 <= event.y <= y + 1 + TITLE_H and left - 4 <= event.x <= right + 4:
                self._toggle()
                return True
        return False

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        # a crisp 1 px filled separator: a line at y + 0.5 spreads over two
        # rows at 6 % and fails the crisp check
        painter.rect(x, y, w, 1, fill=with_alpha(theme.cyan, 0.12))
        painter.text(x + PAD, y + 1 + 13.0, self.title.upper(), theme.size_label,
                     theme.dim, 700, "l")
        if self._advanced:
            link_left, link_right = self._link_span(painter, theme)
            # the mockup's link: CYAN and bold (`.adv`), not a DIM whisper
            painter.text(link_right, y + 1 + 13.0, self._link_text(theme),
                         theme.size_label, theme.cyan, 700, "r")
        super().paint(painter)
