"""Vertical and horizontal stacks: padding, gap, flex share, cross align.

`align` acts across the cross axis: horizontally in a Column (default
"stretch": the child takes the inner width), vertically in a Row (default
"center"). A flex child gets its natural size plus its share of the free
space, only when there is free space; when the children do not fit, they
shrink instead, the flexible ones first and then the widest, so a long
label ends in an ellipsis and a fixed-size widget keeps its size. Hidden
children take no space at all, and every child is placed on whole pixels,
so a 1 px border stays crisp.
"""

import math

from .painter import measuring_painter
from .theme import DEFAULT_THEME
from .widget import Widget


def _px(value):
    """The value snapped to a whole pixel: to the nearest, halves up."""
    return int(math.floor(value + 0.5))


class Spacer(Widget):
    """A blank of fixed size: takes its height (or width), nothing else."""

    def __init__(self, w=0, h=0):
        super().__init__()
        self.natural = (float(w), float(h))

    def measure(self, painter, width):
        return self.natural


class _Stack(Widget):
    """The common stack layout: padding, gap, flex share and cross align."""

    horizontal = False
    default_align = "stretch"

    def __init__(self, *children, gap=0, padding=0, align=None):
        super().__init__()
        self.gap = gap
        self.padding = padding if isinstance(padding, tuple) else (padding,) * 4
        self.align = align or self.default_align
        self.add(*children)

    def measure(self, painter, width):
        top, right, bottom, left = self.padding
        inner = width - left - right
        # the child's OWN visible flag: a hidden page must still measure its
        # content, or the Tabs' natural size ignores it (item 106)
        shown = [child for child in self.children if child.visible]
        sizes = [child.measure(painter, inner) for child in shown]
        gaps = self.gap * max(0, len(shown) - 1)
        if self.horizontal:
            # (width, height): the main axis is the width, the cross the height
            main = sum(size[0] for size in sizes) + gaps
            cross = max((size[1] for size in sizes), default=0)
            return (main + left + right, cross + top + bottom)
        # (width, height): the main axis is the height, the cross the width
        main = sum(size[1] for size in sizes) + gaps
        cross = max((size[0] for size in sizes), default=0)
        return (cross + left + right, main + top + bottom)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        top, right, bottom, left = self.padding
        # as in measure: a hidden page's children are laid out like the rest
        shown = [child for child in self.children if child.visible]
        ix, iy = x + left, y + top
        iw, ih = w - left - right, h - top - bottom
        theme = self.surface.theme if self.surface is not None else DEFAULT_THEME
        painter = measuring_painter(theme)
        naturals = [child.measure(painter, iw) for child in shown]
        gaps = self.gap * max(0, len(shown) - 1)
        room = iw if self.horizontal else ih
        main_total = sum((n[0] if self.horizontal else n[1]) for n in naturals) + gaps
        free = room - main_total
        total_flex = sum(child.flex for child in shown)
        # The main-axis size of every child: its natural size, plus its
        # share of the free space when there is free space. When the
        # children do not fit, they give space back instead: the
        # flexible ones first (they were promised the extra), then the
        # widest, which has the most room to lose, so a long label ends
        # in an ellipsis and a fixed-size widget keeps its size.
        sizes = [(n[0] if self.horizontal else n[1]) for n in naturals]
        if free < 0:
            overflow = -free
            flex_total = sum(child.flex for child in shown if child.flex > 0)
            if flex_total > 0:
                left_over = overflow
                for i, child in enumerate(shown):
                    if child.flex > 0:
                        cut = min(left_over, overflow * child.flex / flex_total, sizes[i])
                        sizes[i] -= cut
                        left_over -= cut
                overflow = left_over
            if overflow > 0:
                for i in sorted(range(len(shown)), key=lambda i: -sizes[i]):
                    if overflow <= 0:
                        break
                    cut = min(overflow, sizes[i])
                    sizes[i] -= cut
                    overflow -= cut
        cursor = iy if not self.horizontal else ix
        for child, natural, size in zip(shown, naturals, sizes):
            own = size
            if free > 0 and total_flex > 0 and child.flex > 0:
                own += free * child.flex / total_flex
            cross_size = natural[1] if self.horizontal else natural[0]
            # The cross axis: vertical in a Row, horizontal in a Column. A
            # child larger than the room is held to it, never past its edges.
            cross_base = iy if self.horizontal else ix
            cross_total = ih if self.horizontal else iw
            if self.align == "stretch":
                cross_pos = cross_base
                cross_size = cross_total
            else:
                cross_size = min(cross_size, cross_total)
                if self.align == "end":
                    cross_pos = cross_base + cross_total - cross_size
                elif self.align == "start":
                    cross_pos = cross_base
                else:  # "center"
                    cross_pos = cross_base + (cross_total - cross_size) / 2
            # Whole pixels: every edge lands on a pixel boundary, so a
            # 1 px border stays crisp on all four sides.
            main_pos = _px(cursor)
            own_px = _px(own)
            cross_pos = _px(cross_pos)
            cross_px = _px(cross_size)
            if self.horizontal:
                child.layout(main_pos, cross_pos, own_px, cross_px)
            else:
                child.layout(cross_pos, main_pos, cross_px, own_px)
            cursor += own + self.gap


class Column(_Stack):
    """Children stacked top to bottom."""

    horizontal = False
    default_align = "stretch"


class Row(_Stack):
    """Children side by side."""

    horizontal = True
    default_align = "center"
