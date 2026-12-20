"""The widget tree: plain objects with a rect, children, state and hooks.

Widgets are compared with `is`, never with `==` or hashing: the surface
holds them by identity. Hover, press and focus are attributes the surface
sets; the tree itself only owns geometry, visibility, enabled and the
painting recursion.
"""


def contains(rect, x, y):
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def intersects(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def union(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    x = min(ax, bx)
    y = min(ay, by)
    return (x, y, max(ax + aw, bx + bw) - x, max(ay + ah, by + bh) - y)


def is_ancestor(candidate, widget):
    """Whether `candidate` is an ancestor of `widget`."""
    parent = widget.parent
    while parent is not None:
        if parent is candidate:
            return True
        parent = parent.parent
    return False


class Widget:
    """One node of the tree; subclasses draw themselves in `paint`."""

    focusable = False

    def __init__(self):
        self.rect = (0.0, 0.0, 0.0, 0.0)
        self.children = []
        self.parent = None
        self.surface = None
        self.visible = True
        self.enabled = True
        self.flex = 0
        self.hovered = False
        self.pressed = False
        self.focused = False

    # -- tree -------------------------------------------------------------------

    def add(self, *widgets):
        """Append children and return self (the parent)."""
        for child in widgets:
            child.parent = self
            child._inherit_surface(self.surface)
            self.children.append(child)
        return self

    def _inherit_surface(self, surface):
        self.surface = surface
        for child in self.children:
            child._inherit_surface(surface)

    def remove(self, widget):
        """Detach `widget`; the surface hears about it and drops the hover,
        capture or focus it held."""
        if any(child is widget for child in self.children):
            self.children = [child for child in self.children if child is not widget]
            widget.parent = None
            if widget.surface is not None:
                # the tree's shape changed: lay it out again and repaint, as
                # set_visible does — the removed widget's rect stays drawn
                # on screen otherwise (item 249); the state hooks last: a
                # raising one must still leave the relayout and the repaint
                # done
                widget.surface.relayout()
                widget.surface.invalidate()
                widget.surface._widget_state_changed(widget)
            # the removed subtree no longer belongs to any surface: a later
            # removal inside it costs the live window nothing (item 277)
            widget._inherit_surface(None)

    # -- state --------------------------------------------------------------------

    def set_visible(self, visible):
        visible = bool(visible)
        if visible != self.visible:
            self.visible = visible
            if self.surface is not None:
                # the shape of the tree changed: lay it out again and
                # repaint everything, as Section._toggle does for its
                # rows; an unattached widget only repaints its own rect
                self.surface.relayout()
                self.surface.invalidate()
            else:
                self.invalidate()  # the look of what holds this rect changes
            # the state hooks last: a raising one must still leave the
            # relayout and the repaint done
            self._notify_state()

    def set_enabled(self, enabled):
        enabled = bool(enabled)
        if enabled != self.enabled:
            self.enabled = enabled
            self.invalidate()  # every widget draws its disabled look at half alpha
            self._notify_state()  # last: a raising hook leaves the repaint done

    def _notify_state(self):
        if self.surface is not None:
            self.surface._widget_state_changed(self)

    def is_shown(self):
        """Self and every ancestor visible."""
        widget = self
        while widget is not None:
            if not widget.visible:
                return False
            widget = widget.parent
        return True

    def is_active(self):
        """Shown and enabled all the way up the chain."""
        widget = self
        while widget is not None:
            if not widget.visible or not widget.enabled:
                return False
            widget = widget.parent
        return True

    def contains(self, x, y):
        return contains(self.rect, x, y)

    def hit(self, x, y):
        """The deepest shown widget containing the point, else self; None when
        the point is outside self."""
        if not self.contains(x, y):
            return None
        for child in reversed(self.children):
            if not child.is_shown():
                continue
            found = child.hit(x, y)
            if found is not None:
                return found
        return self

    def focus_rect(self):
        """The rect a focus of this widget wants brought into view: the
        widget's own. A table overrides it — nothing while pressed, the
        selected row's rect otherwise (review item 165)."""
        return self.rect

    # -- layout and painting ------------------------------------------------------

    def measure(self, painter, width):
        """The natural size at `width`; the base widget has none."""
        return (0.0, 0.0)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        for child in self.children:
            child.layout(x, y, w, h)

    def relayout(self):
        self.layout(*self.rect)

    def paint(self, painter):
        """Paint the shown children inside the paint region, if any: a
        subtree outside the region is skipped whole, before its `paint`
        runs. The region belongs to the surface for the duration of its
        `paint`; a widget painted outside one (directly, or unattached)
        has no region and paints itself."""
        if not self.is_shown():
            return
        surface = self.surface
        region = surface._paint_region if surface is not None else None
        if region is not None and not intersects(self.rect, region):
            return
        for child in self.children:
            if not child.is_shown():
                continue
            if region is not None and not intersects(child.rect, region):
                continue
            child.paint(painter)

    # -- hooks ---------------------------------------------------------------------

    def on_mouse(self, event):
        """True when the widget took the event (it stops bubbling)."""
        return False

    def on_key(self, event):
        """True when the widget took the key."""
        return False

    def on_focus(self, gained):
        """Called when the surface gives or takes the focus."""

    def invalidate(self):
        """Ask the surface to repaint this widget's rect."""
        if self.surface is not None:
            self.surface.invalidate(self.rect)
