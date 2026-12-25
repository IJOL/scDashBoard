"""The surface: one widget tree, hit-testing, input routing, invalidation.

The surface is pure logic: it owns the tree's hover, capture and focus,
routes synthetic mouse and key events, tracks the dirty region and paints
through a Painter. The window adapter (task 6) feeds it wx events; the
testing helpers feed it synthetic ones. No window is ever needed.
"""

import contextlib
import math
import traceback

from .events import MouseEvent
from .theme import DEFAULT_THEME
from .widget import intersects, is_ancestor, union

STILL = 4.0  # px: a hand that shakes this little has not moved to another place


class Surface:
    """One widget tree and its input state."""

    def __init__(self, root, theme=DEFAULT_THEME, on_invalidate=None):
        self.root = root
        self.theme = theme
        self._on_invalidate = on_invalidate
        # the renderer the hosting window paints with: widgets measure with
        # it, so their caret follows the glyphs that get drawn (SurfaceWindow
        # sets it; a bare Surface measures with the default one)
        self.renderer = "default"
        self._size = (0.0, 0.0)
        self._hovered = None
        self._captured = None
        self._pointer = None    # where it was last
        self.slid_under = None  # see rearranging()
        self._slid_at = None    # where the pointer rested then
        self._focused = None
        # the widget whose on_focus(True) has not run yet, and the count of
        # _set_focused calls: a nested call during a blur decides whether
        # this call's gain hook still runs (items 214, 233, 236)
        self._gain_pending = None
        self._focus_gen = 0
        self.dirty = None
        self._paint_region = None
        # an optional host hook for a key no widget in the focus chain took
        # (the confirm dialog fills it in to answer Escape wherever the focus
        # is): None by default, so such a key reaches nothing
        self.on_unhandled_key = None
        root._inherit_surface(self)

    # -- geometry ---------------------------------------------------------------

    @property
    def size(self):
        return self._size

    @property
    def hovered(self):
        return self._hovered

    @property
    def captured(self):
        return self._captured

    @property
    def focused(self):
        return self._focused

    def resize(self, width, height):
        self._size = (float(width), float(height))
        self.relayout()
        self.invalidate()

    def relayout(self):
        with self.rearranging():
            self.root.layout(0, 0, *self._size)

    @contextlib.contextmanager
    def rearranging(self):
        """Around whatever moves the widgets, a layout or a scroll. The widget
        it brings under a pointer that rests stays in `slid_under` until the
        pointer moves to another place or the wheel turns: the player aimed at
        what was there before, and a deliberate Button takes no such click."""
        before = self._under_pointer()
        try:
            yield
        finally:
            after = self._under_pointer()
            if after is not before:
                self.slid_under, self._slid_at = after, self._pointer

    def _under_pointer(self):
        return self.root.hit(*self._pointer) if self._pointer is not None else None

    # -- invalidation --------------------------------------------------------------

    def invalidate(self, rect=None):
        """Unite `rect` into the dirty region (None: the whole surface) and
        tell the caller about this rect."""
        if rect is None:
            rect = (0.0, 0.0, *self._size)
        self.dirty = rect if self.dirty is None else union(self.dirty, rect)
        if self._on_invalidate is not None:
            self._on_invalidate(rect)

    def paint(self, painter, region=None):
        """Background, then the tree, skipping subtrees outside `region`;
        the dirty region is cleared. The region lives on the surface for
        the duration of the paint: every widget reads it from there, so
        none of them keeps a stale one."""
        painter.rect(0, 0, self._size[0], self._size[1], fill=self.theme.background)
        self._paint_region = region
        try:
            if self.root.is_shown() and (region is None or intersects(self.root.rect, region)):
                self.root.paint(painter)
        finally:
            self._paint_region = None
        self.dirty = None

    # -- mouse ----------------------------------------------------------------------

    def dispatch_mouse(self, event):
        self._pointer = (event.x, event.y)
        if self.slid_under is not None and math.dist(self._pointer, self._slid_at) > STILL:
            self.slid_under = None
        if self._captured is not None:
            self._dispatch_captured(event)
            return
        if event.kind == "move":
            self._hover(event)
            return
        if event.kind == "wheel":
            self._wheel(event)
            self.slid_under = None  # the player turned it: what is there now is what they see
            return
        # Any other event: the hover follows the event's own position first
        # (the tree may have moved under a still pointer: a wheel scroll, a
        # relayout, a window shown under a still cursor).
        self._hover_at(event.x, event.y)
        target = self._hovered
        if event.kind == "down" and target is not None:
            self._captured = target
            target.pressed = True
            first_error = None
            try:
                if target.focusable:
                    self.focus(target)
            except Exception as error:  # noqa: BLE001 - re-raised after the press
                first_error = error
            except BaseException:  # noqa: BLE001 - the press never landed
                # an interrupt from the focus (a blur's KeyboardInterrupt)
                # leaves no capture and no pressed widget behind: the press
                # never reached the widget, and a release must not click
                # what was never pressed — only while this call's target
                # still holds the capture: a commit that dropped the
                # capture and took another one keeps that one (item 275)
                if self._captured is target:
                    self._captured = None
                    target.pressed = False
                raise
            try:
                # the press lands even when the focus it brings raises: a
                # blur commit must not skip it — unless the commit dropped
                # the capture (it disabled, hid or removed the clicked
                # widget): the press then belongs to no one (items 212, 215)
                if self._captured is target:
                    target.on_mouse(event)
            except Exception as error:  # noqa: BLE001 - the first error stays first
                if first_error is None:
                    first_error = error
                else:
                    first_error.add_note(
                        "".join(traceback.format_exception(type(error), error,
                                                           error.__traceback__)))
            except BaseException as error:  # noqa: BLE001 - item 235: keep it with the kept error
                if first_error is not None:
                    error.add_note(
                        "".join(traceback.format_exception(type(first_error), first_error,
                                                           first_error.__traceback__)))
                raise
            if first_error is not None:
                raise first_error
        elif target is not None:
            target.on_mouse(event)

    def _dispatch_captured(self, event):
        """While captured, the captured widget gets every mouse event: press
        follows inside and outside, there is no enter/leave, and a click
        comes only from an up inside it. The "up" state changes run in a
        finally: a raising on_mouse leaves no capture and no pressed widget
        behind. The click runs after the try: a raising "up" is not followed
        by one."""
        captured = self._captured
        inside = captured.contains(event.x, event.y)
        if event.kind == "move":
            captured.pressed = inside
        click_after = False
        try:
            captured.on_mouse(event)
            click_after = event.kind == "up" and inside
        finally:
            if event.kind == "up":
                captured.pressed = False
                self._captured = None
                # After the release the hover names the widget under the up,
                # not the one that was captured (the drag may have ended
                # elsewhere).
                self._hover_at(event.x, event.y)
        if click_after:
            captured.on_mouse(MouseEvent("click", event.x, event.y,
                                         button=event.button, mods=event.mods))

    def _hover_at(self, x, y):
        """Move the hover to the deepest active widget under (x, y), with
        enter/leave; a disabled widget under the point hovers nothing."""
        found = self.root.hit(x, y)
        if found is not None and not found.is_active():
            found = None
        if found is self._hovered:
            return found
        old = self._hovered
        self._hovered = found
        if old is not None:
            old.hovered = False
            old.on_mouse(MouseEvent("leave", x, y))
        if found is not None:
            found.hovered = True
            found.on_mouse(MouseEvent("enter", x, y))
        return found

    def _hover(self, event):
        """A move: the hover follows it, and the widget takes the move."""
        found = self._hover_at(event.x, event.y)
        if found is not None:
            found.on_mouse(event)

    def _wheel(self, event):
        """The wheel starts at the deepest visible widget under the cursor —
        even a disabled one, which is skipped — and bubbles to the first
        active ancestor that takes it."""
        start = self.root.hit(event.x, event.y)
        while start is not None:
            if start.is_active() and start.on_mouse(event):
                break
            start = start.parent
        # The notch may have scrolled the content under the pointer: the
        # hover follows its position.
        self._hover_at(event.x, event.y)

    # -- keys and focus --------------------------------------------------------------

    def dispatch_key(self, event):
        if event.key == "tab":
            self.focus_next(backwards="shift" in event.mods)
            return
        widget = self._focused
        while widget is not None:
            if widget.on_key(event):
                return
            widget = widget.parent
        # no widget took the key: the host may answer it (None: nothing does)
        if self.on_unhandled_key is not None:
            self.on_unhandled_key(event)

    def focus(self, widget):
        """Give the focus to `widget` (None clears it); a widget that is not
        focusable or not active is ignored."""
        if widget is None:
            self._set_focused(None)
            return
        if (not widget.focusable or not widget.is_active() or widget is self._focused
                or not self._in_tree(widget)):
            return  # a removed widget is no longer on screen: never focused
        self._set_focused(widget)

    def _in_tree(self, widget):
        """Whether `widget` is still under this surface's root."""
        node = widget
        while node is not None:
            if node is self.root:
                return True
            node = node.parent
        return False

    def _set_focused(self, widget):
        old = self._focused
        if old is widget:
            return
        # every state first, the hooks last: a raising on_focus leaves no
        # focus half-updated. The flags go up front, so a raising (even a
        # KeyboardInterrupt) blur leaves them consistent (item 235); the
        # lose hook runs only for a widget that really had the focus — one
        # whose gain is still pending, an interrupted focus or a state
        # change mid-blur, never loses (items 214, 233); and the gain hook
        # runs only when no nested _set_focused ran during this call's
        # blur — a blur commit that refocused, even back here, already
        # decided this widget's hooks (item 236, and 214's main route)
        was_focused = old is not None and old.focused
        lose = was_focused and self._gain_pending is not old
        self._focused = widget
        if old is not None:
            old.focused = False
        if widget is not None:
            widget.focused = True
        self._gain_pending = widget
        self._focus_gen += 1
        gen = self._focus_gen
        first_error = None
        try:
            if lose:
                old.on_focus(False)
        except Exception as error:  # noqa: BLE001 - re-raised after the gain body
            first_error = error
        except BaseException:  # noqa: BLE001 - item 247: the intended widget
            # never gained: move the focus back to None so it takes no keys
            # it never earned, and its edit does not stay uncommitted forever
            # but only while this call still owns the focus: a nested
            # _set_focused during the blur (a commit that moves the focus
            # before it raises) may have taken it somewhere valid, and that
            # state is the one that must survive the interrupt
            if gen == self._focus_gen:
                self._focused = None
                if widget is not None:
                    widget.focused = False
                self._gain_pending = None
            raise
        try:
            # the gain hook and the scroll-into-view run even when the blur
            # raised — but only while this call's generation is the current
            # one and the widget still holds the focus
            if (gen == self._focus_gen and self._focused is widget
                    and widget is not None):
                self._gain_pending = None
                widget.on_focus(True)
                # the gain may have moved, cleared or hidden the focus: the
                # scroll-into-view walk runs only while this call still owns
                # the focus (item 248)
                if gen == self._focus_gen and self._focused is widget:
                    # A scroll view ancestor brings the focused widget into view,
                    # as little as possible; the widget says which rect via
                    # focus_rect (None: nothing to bring — a press owns the rows
                    # under it), and an inner scroll view moves the rect, so each
                    # step reads it again.
                    node = widget
                    while node is not None:
                        ensure = getattr(node, "ensure_visible", None)
                        if ensure is not None:
                            rect = widget.focus_rect()
                            if rect is None:
                                break
                            ensure(rect)
                        node = node.parent
        except Exception as error:  # noqa: BLE001 - the first error stays first
            if first_error is None:
                first_error = error
            else:
                first_error.add_note(
                    "".join(traceback.format_exception(type(error), error,
                                                       error.__traceback__)))
        except BaseException as error:  # noqa: BLE001 - item 235: keep it with the kept error
            if first_error is not None:
                error.add_note(
                    "".join(traceback.format_exception(type(first_error), first_error,
                                                       first_error.__traceback__)))
            raise
        if first_error is not None:
            raise first_error

    def focus_next(self, backwards=False):
        """Tab / Shift+Tab walk the active focusable widgets in tree order
        and wrap."""
        candidates = [widget for widget in self._tree_order()
                      if widget.focusable and widget.is_active()]
        if not candidates:
            return
        if any(widget is self._focused for widget in candidates):
            index = next(i for i, w in enumerate(candidates) if w is self._focused)
            step = -1 if backwards else 1
            self.focus(candidates[(index + step) % len(candidates)])
        else:
            self.focus(candidates[-1] if backwards else candidates[0])

    def _tree_order(self):
        order = []

        def walk(widget):
            order.append(widget)
            for child in widget.children:
                walk(child)

        walk(self.root)
        return order

    # -- state changes from the tree ---------------------------------------------------

    def _widget_state_changed(self, widget):
        """set_visible, set_enabled and remove reach here: a hover, capture or
        focus the widget holds or contains is cleared at once. Every state is
        dropped first and the hooks (capture_lost, on_focus) called last: a
        raising hook leaves no state half-updated."""
        dropped = []
        for name in ("hovered", "captured", "focused"):
            current = getattr(self, "_" + name)
            if current is None:
                continue
            if (current is widget or is_ancestor(widget, current)
                    or not current.is_shown() or not current.is_active()):
                # 245: decide the lose hook here, at drop time — the pending
                # marker is shared, and an earlier hook (a capture_lost that
                # moves the focus) may overwrite it before the hook loop runs
                was_focused = (name == "focused" and current.focused
                               and self._gain_pending is not current)
                setattr(self, "_" + name, None)
                if name == "hovered":
                    current.hovered = False
                elif name == "captured":
                    current.pressed = False
                else:
                    current.focused = False
                dropped.append((name, current, was_focused))
        first_error = None
        others = []
        for name, current, was_focused in dropped:
            # each hook in its own try: a raising one must not skip the
            # others; every error is kept — the first is re-raised, the
            # others attached as notes (item 210)
            try:
                if name == "captured":
                    # the widget never sees an "up": tell it the capture is
                    # gone, so a drag state of its own (a scroll thumb's
                    # grab) does not outlive the capture
                    lost = getattr(current, "capture_lost", None)
                    if lost is not None:
                        lost()
                elif name == "focused":
                    # a widget whose gain never ran — decided at drop time
                    # (item 233, 245) — never loses
                    if was_focused:
                        current.on_focus(False)
            except Exception as error:  # noqa: BLE001 - re-raised below
                if first_error is None:
                    first_error = error
                else:
                    others.append(error)
            except BaseException as error:  # noqa: BLE001 - item 246: keep it
                # with the kept errors
                for kept in ([first_error] if first_error is not None else []) + others:
                    if kept is not None:
                        error.add_note(
                            "".join(traceback.format_exception(type(kept), kept,
                                                               kept.__traceback__)))
                raise
        if first_error is not None:
            # the other raising hooks' errors are not lost: they are
            # attached to the first error the caller sees
            for error in others:
                first_error.add_note(
                    "".join(traceback.format_exception(type(error), error,
                                                       error.__traceback__)))
            raise first_error
