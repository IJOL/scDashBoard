"""The slider: the current window's time bar as a wxhud widget.

A press anywhere holds it and moves the value to the pointer (a track
click); moves while held follow the pointer and call on_drag; the release
commits the value the last press or move gave — the release's own position
never moves it, because the window turns a lost OS capture into an "up" at
(-1, -1). A capture the surface drops while held (the slider hidden with its
tab, disabled, removed) ends the hold and commits once. Keys move by the
step (Left / Right) or 0.1 (PageUp / PageDown), Home / End to the ends,
each committing at once when the value changes — and taken even when it
does not, while held they do nothing. Look: a 4 px slate track, a CYAN fill
up to the value, a crisp 3 x 12 TEXT marker on whole pixels, a 1 px CYAN
focus ring while focused.
"""

from .theme import with_alpha
from .widgets import _Themed

_TRACK_H = 4.0     # the track's height, the Bar's track colour
_MARKER_W = 3.0    # the marker's width
_MARKER_H = 12.0   # the marker's height, straddling the track
_PAD = 2.0         # the track's inset from the rect's left and right


def _slate(theme):
    """The Bar's track colour: DIM at a quarter over the background."""
    dim, background = theme.dim, theme.background
    return tuple(round(dim[i] * 0.25 + background[i] * 0.75) for i in range(3))


class Slider(_Themed):
    """A 0..1 value bar you press, drag and release."""

    focusable = True

    def __init__(self, value=0.0, on_commit=None, on_drag=None, step=0.01):
        super().__init__()
        self._value = self._clamp(value)
        self._held = False
        self._on_commit = on_commit
        self._on_drag = on_drag
        self._step = step

    # -- value -------------------------------------------------------------------

    @staticmethod
    def _clamp(value):
        """0..1; NaN and None give 0, anything else clamps (inf to the top)."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return 0.0
        if value != value:  # NaN
            return 0.0
        return min(max(0.0, value), 1.0)

    @property
    def value(self):
        return self._value

    @property
    def held(self):
        return self._held

    def set_value(self, value):
        """Move the value silently; ignored while held (a drag owns the
        pointer), and it works while disabled (the app resets a disabled time
        bar). Never calls back, and repaints only on a change: a paused
        player at 5 Hz must not repaint for nothing."""
        if self._held:
            return
        new = self._clamp(value)
        if new == self._value:
            return
        self._value = new
        self.invalidate()

    def on_focus(self, gained):
        # the focus ring depends on the focus: it repaints either way
        self.invalidate()

    def measure(self, painter, width):
        return (120.0, painter.theme.row_h)

    # -- geometry ------------------------------------------------------------------

    def _track(self):
        """The track's left edge and span, in surface coordinates; the paint
        and the pointer-to-value mapping share them."""
        x, _y, w, _h = self.rect
        return x + _PAD, w - 2 * _PAD

    def _value_at_x(self, x):
        left, span = self._track()
        if span <= 0:
            return self._value
        return self._clamp((x - left) / span)

    # -- mouse ---------------------------------------------------------------------

    def on_mouse(self, event):
        if not self.is_active():
            return False
        kind = event.kind
        if kind == "down":
            # a press holds it and moves the value to the pointer (a track
            # click); the surface has already captured and focused it
            self._held = True
            self._value = self._value_at_x(event.x)
            self.invalidate()
            return True
        if kind == "move":
            if self._held:
                new = self._value_at_x(event.x)
                if new != self._value:
                    self._value = new
                    # the repaint before the callback: a raising on_drag must
                    # still leave the move painted
                    self.invalidate()
                    if self._on_drag is not None:
                        self._on_drag(self._value)
            return True
        if kind == "up":
            if self._held:
                # the release commits the value the last press or move gave;
                # the release's own position never moves it (the window sends
                # a lost OS capture as an "up" at (-1, -1))
                self._held = False
                # the repaint before the callback: a raising on_commit must
                # still leave the release painted
                self.invalidate()
                if self._on_commit is not None:
                    self._on_commit(self._value)
            return True
        return False

    def capture_lost(self):
        """The surface dropped the capture while held (hidden, disabled,
        removed): end the hold and commit once. A stray "up" afterwards
        commits nothing, for the hold is over."""
        if self._held:
            self._held = False
            self.invalidate()  # before the callback, as the release does
            if self._on_commit is not None:
                self._on_commit(self._value)

    # -- keys ----------------------------------------------------------------------

    def _key_move(self, value):
        """Move by a key: commit only on a change (holding Left at 0 must not
        re-seek at autorepeat rate); the key is taken either way."""
        new = self._clamp(value)
        if new != self._value:
            self._value = new
            self.invalidate()
            if self._on_commit is not None:
                self._on_commit(self._value)
        return True

    def on_key(self, event):
        if not self.is_active():
            return False
        key = event.key
        if self._held and key in ("left", "right", "pagedown", "pageup",
                                  "home", "end"):
            # taken, and nothing moves: a drag owns the value until the
            # release
            return True
        if key == "left":
            return self._key_move(self._value - self._step)
        if key == "right":
            return self._key_move(self._value + self._step)
        if key == "pagedown":
            return self._key_move(self._value - 0.1)
        if key == "pageup":
            return self._key_move(self._value + 0.1)
        if key == "home":
            return self._key_move(0.0)
        if key == "end":
            return self._key_move(1.0)
        return False

    # -- paint -----------------------------------------------------------------------

    def paint(self, painter):
        theme = painter.theme
        x, y, w, h = self.rect
        left, span = self._track()
        with painter.clip(x, y, w, h):  # nothing is drawn outside the rect
            track_y = y + (h - _TRACK_H) / 2
            # the track: the Bar's track colour across the inner width
            painter.rect(left, track_y, span, _TRACK_H, fill=self._colour(_slate(theme)))
            # the CYAN fill from the track's start up to the value
            if self._value > 0:
                painter.rect(left, track_y, span * self._value, _TRACK_H,
                             fill=self._colour(theme.cyan))
            # the marker: a crisp 3 x 12 block of TEXT on whole pixels, at the
            # value's x, straddling the track
            vx = left + self._value * span
            marker_x = round(vx) - 1
            marker_y = round(y + (h - _MARKER_H) / 2)
            painter.rect(marker_x, marker_y, _MARKER_W, _MARKER_H,
                         fill=self._colour(theme.text))
            if self.focused:
                # a 1 px CYAN ring inside the rect
                painter.rect(x + 1, y + 1, w - 3, h - 3, stroke=theme.cyan, sw=1)
