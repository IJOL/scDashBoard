"""The window chrome: the drawn window around a body widget.

Chrome is the overlay's window look as a widget: a 1 px CYAN 55 % border
with square top-left and bottom-right corners and 12 px cuts top-right and
bottom-left (the mockups' `.win` clip-path), a 32 px title row (a status
dot, the bold CYAN title, the DIM subtitle, the icon buttons) over a 1 px
CYAN 22 % line, the body below it inside the border, and a DIM resize grip
in the bottom-right corner when resizable. A press on the title row outside
its buttons calls on_move; a press on the grip calls on_resize; the icon
buttons call on_minimize / on_close.

The Win32 side lives here too: native_drag hands a press to Windows' own
move or size loop, set_square_corners asks DWM not to round the corners,
strip_native_caption takes WS_CAPTION out of a window wxWidgets gave one,
and end_press ends a press (wx capture, surface capture, no click) before a
drag. The frame modules reach all of them through this module at call
time, so tests can replace them; native_drag itself reaches the Win32
calls through ctypes.windll at call time.
"""

import ctypes

from .events import MouseEvent
from .widgets import _Themed, IconButton, StatusDot

HTCAPTION = 2
HTBOTTOMRIGHT = 17

ROW = 32.0     # the title row's height
CUT = 12.0     # the cut corners' size
PAD = 12.0     # the title row's start padding inside the border (the mockup's .title)
GAP = 8.0      # the spacing between the row's parts (the mockup's gap)
BUTTON = 22.0  # the icon buttons' square (IconButton's plain/close)
TITLE_SIZE = 12.0  # the title's size (the mockup's 12 px bold)

WM_NCLBUTTONDOWN = 0x00A1
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1


def native_drag(hwnd, hit):
    """Hand a press to Windows' own move or size loop: release the capture
    and send the non-client click; Windows runs its loop and returns at the
    release. The Win32 calls are reached through ctypes.windll at call
    time, so a test can record them instead."""
    user32 = ctypes.windll.user32
    user32.ReleaseCapture()
    user32.SendMessageW(int(hwnd), WM_NCLBUTTONDOWN, int(hit), 0)


def set_square_corners(hwnd):
    """Ask DWM not to round the window's corners; returns the HRESULT (0 on
    success, and on this machine). A failure is ignored by callers."""
    try:
        dwmapi = ctypes.windll.dwmapi
        value = ctypes.c_int(DWMWCP_DONOTROUND)
        return int(dwmapi.DwmSetWindowAttribute(int(hwnd),
                                                DWMWA_WINDOW_CORNER_PREFERENCE,
                                                ctypes.byref(value),
                                                ctypes.sizeof(value)))
    except (AttributeError, OSError):
        return 1  # no DWM here: the corners stay rounded


def strip_native_caption(hwnd):
    """Take WS_CAPTION out of the window's native style (wx 3.4 adds it to a
    frame with wx.MINIMIZE_BOX), keeping WS_MINIMIZEBOX so the taskbar can
    still minimize it, and re-frame the window: its client area is then the
    whole window."""
    user32 = ctypes.windll.user32
    style = user32.GetWindowLongW(int(hwnd), GWL_STYLE) & 0xFFFFFFFF
    user32.SetWindowLongW(int(hwnd), GWL_STYLE, style & ~WS_CAPTION)
    user32.SetWindowPos(int(hwnd), 0, 0, 0, 0, 0,
                        SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED)


def end_press(top, window, hit):
    """End the press a drag starts from, then drag the top-level: release the
    wx capture the surface window holds, end the surface's press with an
    "up" outside the pressed widget (an "up" outside never clicks), then the
    native drag on the top-level's handle. Reaches native_drag through this
    module's globals, so a test's stand-in is the one that runs."""
    surface = window.surface
    captured = surface.captured
    if window.HasCapture():
        window.ReleaseMouse()
    if captured is not None:
        rx, ry, _rw, _rh = captured.rect
        surface.dispatch_mouse(MouseEvent("up", rx - 40.0, ry - 40.0))
    native_drag(top.GetHandle(), hit)


def _blend(colour, alpha, under):
    """`colour` at `alpha` over `under`, as a flat RGB (no alpha channel)."""
    return tuple(round(colour[i] * alpha + under[i] * (1 - alpha)) for i in range(3))


def _buttons_span(count):
    """The width the `count` icon buttons take: their squares and the 2 px
    gaps between them."""
    return count * BUTTON + (count - 1) * 2


class Chrome(_Themed):
    """The drawn window chrome around a body widget."""

    def __init__(self, title, body, subtitle="", buttons=("minimize", "close"), resizable=True):
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.resizable = resizable
        self.on_move = None
        self.on_resize = None
        self.on_minimize = None
        self.on_close = None
        self._status = "off"
        self.add(body)  # the body: laid out below the title row
        self._buttons = []
        for name in buttons:
            button = IconButton(name, kind="close" if name == "close" else "plain")
            if name == "minimize":
                button.on_click = self._minimize
            elif name == "close":
                button.on_click = self._close
            self.add(button)
            self._buttons.append(button)

    def _minimize(self):
        if self.on_minimize is not None:
            self.on_minimize()

    def _close(self):
        if self.on_close is not None:
            self.on_close()

    def set_subtitle(self, text):
        if text != self.subtitle:
            self.subtitle = text
            self._invalidate_row()

    def set_status(self, state):
        if state != self._status:
            self._status = state
            self._invalidate_row()

    def _invalidate_row(self):
        """Repaint the title row alone: the dot and the texts live there,
        and the dirty region stays no taller than the row."""
        if self.surface is None:
            return
        x, y, w, h = self.rect
        self.surface.invalidate((float(x), float(y), float(w), min(ROW, float(h))))

    # -- geometry and input -----------------------------------------------------------

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        # the body below the title row, inside the border
        for child in self.children:
            if child in self._buttons:
                continue
            child.layout(x + 1, y + ROW + 1, w - 2, h - ROW - 2)
        # the icon buttons at the row's right end, in their list order
        count = len(self._buttons)
        if count:
            bx = x + w - 6 - _buttons_span(count)
            by = y + (ROW - BUTTON) / 2
            for button in self._buttons:
                button.layout(bx, by, BUTTON, BUTTON)
                bx += BUTTON + 2

    def _grip_hit(self, x, y):
        """The bottom-right 12 x 12 corner: the grip's hit area."""
        rx, ry, w, h = self.rect
        return x >= rx + w - CUT and y >= ry + h - CUT

    def hit(self, x, y):
        # the grip wins even over a body that covers the corner
        if self.resizable and self._grip_hit(x, y):
            return self
        return super().hit(x, y)

    def on_mouse(self, event):
        if not self.is_active():
            return False
        if event.kind != "down":
            return False
        if self.resizable and self._grip_hit(event.x, event.y):
            if self.on_resize is not None:
                self.on_resize()
            return True
        _x, y, _w, _h = self.rect
        if event.y < y + ROW:
            # the title row outside its buttons — a press on a button hits
            # the button, never gets here
            if self.on_move is not None:
                self.on_move()
            return True
        return False

    # -- paint ------------------------------------------------------------------------

    def paint(self, painter):
        if not self.is_shown():
            return
        super().paint(painter)  # the body and the icon buttons first...
        self._paint_frame(painter, painter.theme)  # ...then the border over them

    def _paint_frame(self, painter, theme):
        x, y, w, h = self.rect
        background = theme.background
        border = _blend(theme.cyan, 0.55, background)
        # the cut corners read as background, over a body that paints its
        # whole rect: one pixel per row on each diagonal side
        for i in range(int(CUT)):
            painter.rect(x + w - CUT + i, y + i, CUT - i, 1,
                         fill=self._colour(background))          # top-right cut
            painter.rect(x, y + h - CUT + i, i, 1,
                         fill=self._colour(background))          # bottom-left cut
        # the border: square top-left and bottom-right, the cuts' diagonals;
        # the left edge stops at the bottom-left cut's first row
        painter.rect(x, y, w - CUT, 1, fill=self._colour(border))            # top
        painter.rect(x, y, 1, h - 11, fill=self._colour(border))             # left
        painter.rect(x + w - 1, y + CUT, 1, h - CUT, fill=self._colour(border))  # right
        painter.rect(x + CUT, y + h - 1, w - CUT, 1, fill=self._colour(border))   # bottom
        for i in range(int(CUT)):
            painter.rect(x + w - CUT + i, y + i, 1, 1, fill=self._colour(border))
            painter.rect(x + i, y + h - CUT + i, 1, 1, fill=self._colour(border))
        # the 1 px line under the title row: CYAN at 22 %
        line = _blend(theme.cyan, 0.22, background)
        painter.rect(x + 1, y + ROW, w - 2, 1, fill=self._colour(line))
        # the status dot, left of the title
        colour = getattr(theme, StatusDot.STATES.get(self._status, "dim"), theme.dim)
        # inside the 1 px border, at the mockup's padding: the dot's ink
        # starts at x + 13
        painter.circle(x + 1 + PAD + 4, y + ROW / 2, 4, fill=self._colour(colour))
        # the title and the subtitle, each fitted to the room before the
        # row's first icon button: a long text ends in an ellipsis instead
        # of running under the buttons
        size = TITLE_SIZE
        baseline = y + ROW / 2 + size * 0.35
        count = len(self._buttons)
        if count:
            # 8 px before the first button — the mockup's gap — not flush
            # against it (item 224)
            right = x + w - 6 - _buttons_span(count) - GAP
        else:
            # no buttons: keep clear of the 12 px top-right cut (item 224)
            right = x + w - 6 - CUT
        title_x = x + 1 + PAD + 8 + GAP
        title = painter.fit(self.title, size, max(0.0, right - title_x), 700)
        if title:
            painter.text(title_x, baseline, title, size,
                         self._colour(theme.cyan), 700, "l")
        if self.subtitle:
            title_end = title_x + (painter.text_width(title, size, 700) if title else 0.0)
            sub_x = title_end + GAP
            subtitle = painter.fit(self.subtitle, size, max(0.0, right - sub_x), 400)
            if subtitle:
                painter.text(sub_x, baseline, subtitle, size,
                             self._colour(theme.dim), 400, "l")
        # the resize grip: three short DIM diagonals in the bottom-right corner
        if self.resizable:
            for a in (11, 7, 3):
                painter.line(x + w - a, y + h - 2, x + w - 2, y + h - a,
                             self._colour(theme.dim), 1.0)
