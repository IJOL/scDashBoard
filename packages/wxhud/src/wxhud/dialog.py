"""The confirm dialog: the drawn chrome around a message and two buttons.

ConfirmDialog is a wx.Dialog with wx.BORDER_NONE (and no native caption)
holding one SurfaceWindow whose root is a Chrome with the close button
alone and no grip: the message is one Label per line, top to bottom, and
below them Button(cancel) and Button(ok) — danger when asked for —
right-aligned, Cancel left of OK. The dialog sizes itself to show them and
its title whole — the sizes are logical and become physical pixels at the
SurfaceWindow's scale, and a long message never makes it wider than the
first display — and places itself centred on its parent (or on the first
display without one), fully inside a display's client area. The first
focus is set when the dialog is built: Cancel when danger, else OK.

OK answers True; Cancel, Escape and the close icon answer False — Escape
wherever the focus is, through the surface's unhandled-key hook; each
answer ends the modal loop when it runs (IsModal()), otherwise only sets
result, once. show_modal() starts with no answer and returns a bool
(False when nothing answered); confirm() builds one dialog, shows it
modally, destroys it and returns its answer. The title row drags the
dialog as HudFrame's does, scheduled through wx.CallAfter and
chrome.end_press.
"""

import math

import wx

from . import chrome
from .painter import measuring_painter
from .theme import DEFAULT_THEME
from .widgets import _Themed, Button, Label
from .window import SurfaceWindow

MARGIN = 8.0     # the body's top and side margins
BOTTOM = 12.0    # the body's bottom margin
GAP = 8.0        # the spacing between the message and the buttons


class _Body(_Themed):
    """The dialog's body: one Label per message line above a right-aligned
    pair of buttons. Escape bubbles here from the focused button."""

    def __init__(self, lines, cancel, ok):
        super().__init__()
        self._lines = [Label(line) for line in lines]
        self._cancel = cancel
        self._ok = ok
        self.on_escape = None
        self.add(*self._lines)
        self.add(self._cancel, self._ok)

    def on_key(self, event):
        if event.key == "escape" and self.is_active():
            if self.on_escape is not None:
                self.on_escape()
            return True
        return False

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        theme = self._theme_of()
        line_h = theme.row_h
        cy = y + MARGIN
        for line in self._lines:
            line.layout(x + MARGIN, cy, w - 2 * MARGIN, line_h)
            cy += line_h
        # the buttons right-aligned at the bottom, Cancel left of OK
        mp = measuring_painter(theme)
        ok_w = math.ceil(self._ok.measure(mp, 1e9)[0])
        cancel_w = math.ceil(self._cancel.measure(mp, 1e9)[0])
        by = y + h - BOTTOM - line_h
        ok_x = x + w - MARGIN - ok_w
        self._ok.layout(ok_x, by, ok_w, line_h)
        self._cancel.layout(ok_x - GAP - cancel_w, by, cancel_w, line_h)


class ConfirmDialog(wx.Dialog):
    """The drawn confirm dialog: a message and two buttons."""

    def __init__(self, parent, title, message, ok="OK", cancel="Cancel", danger=False):
        super().__init__(parent, style=wx.BORDER_NONE)
        self.result = None
        self._answered = False
        lines = message.split("\n")
        cancel_button = Button(cancel, kind="normal")
        ok_button = Button(ok, kind="danger" if danger else "primary")
        body = _Body(lines, cancel_button, ok_button)
        self._chrome = chrome.Chrome(title, body, buttons=("close",), resizable=False)
        self.window = SurfaceWindow(self, self._chrome)
        sizer = wx.BoxSizer()
        sizer.Add(self.window, 1, wx.EXPAND)
        self.SetSizer(sizer)
        # the dialog sizes itself to show the message whole: the longest
        # line, the button row's width and the title row's own room, the
        # rows and the buttons' heights
        theme = DEFAULT_THEME
        mp = measuring_painter(theme)
        scale = self.window.scale  # the surface paints at this scale
        line_w = max((mp.text_width(line, theme.size_body, 400) for line in lines),
                     default=0.0)
        line_w = math.ceil(line_w) + 2
        ok_w = math.ceil(ok_button.measure(mp, 1e9)[0])
        cancel_w = math.ceil(cancel_button.measure(mp, 1e9)[0])
        # the title draws whole before the close icon: the width includes
        # the title row's room up to the first (only) icon button
        title_w = math.ceil(mp.text_width(title, chrome.TITLE_SIZE, 700))
        title_room = 1 + chrome.PAD + 8 + chrome.GAP + title_w + 6 + chrome.BUTTON
        width = max(line_w, cancel_w + GAP + ok_w, title_room) + 2 * MARGIN + 3
        displays = [tuple(wx.Display(i).GetClientArea())
                    for i in range(wx.Display.GetCount())]
        if displays:
            # a long message never makes the dialog wider than the display
            width = min(width, displays[0][2] / scale)
        height = (chrome.ROW + 1 + MARGIN + len(lines) * theme.row_h + GAP
                  + theme.row_h + BOTTOM + 1)
        # logical sizes at the surface's scale are physical pixels
        self.SetSize((int(round(width * scale)), int(round(height * scale))))
        self.Layout()
        # placed over the parent (or the first display), inside a display
        self._place(parent, displays)
        # no native caption either (wx 3.4): the client area is the window
        chrome.strip_native_caption(self.GetHandle())
        # the answers: the buttons, the close icon, Escape
        cancel_button.on_click = lambda: self._answer(False)
        ok_button.on_click = lambda: self._answer(True)
        self._chrome.on_close = lambda: self._answer(False)
        body.on_escape = lambda: self._answer(False)
        # Escape answers wherever the focus is: the surface asks when no
        # widget took the key
        self.window.surface.on_unhandled_key = self._on_unhandled_key
        # the title row drags the dialog, scheduled like HudFrame's
        self._chrome.on_move = lambda: wx.CallAfter(chrome.end_press, self, self.window,
                                                    chrome.HTCAPTION)
        # the first focus is set when the dialog is built
        self.window.surface.focus(cancel_button if danger else ok_button)

    def _place(self, parent, displays):
        """Centre on the parent, or on the first display's client area
        without one, and keep the rect inside a display's client area: the
        display under the centre holds it fully inside when no display does
        already."""
        if not displays:
            return
        w, h = self.GetSize()
        if parent is not None:
            px, py, pw, ph = tuple(parent.GetRect())
            cx, cy = px + pw / 2, py + ph / 2
        else:
            ax, ay, aw, ah = displays[0]
            cx, cy = ax + aw / 2, ay + ah / 2
        x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
        for area in displays:
            ax, ay, aw, ah = area
            if x >= ax and y >= ay and x + w <= ax + aw and y + h <= ay + ah:
                break
        else:
            host = next((area for area in displays
                         if area[0] <= cx < area[0] + area[2]
                         and area[1] <= cy < area[1] + area[3]), displays[0])
            ax, ay, aw, ah = host
            x = ax if w >= aw else min(max(x, ax), ax + aw - w)
            y = ay if h >= ah else min(max(y, ay), ay + ah - h)
        self.SetPosition((x, y))

    def _on_unhandled_key(self, event):
        # Escape answers the dialog wherever the focus is: no widget took
        # the key, so the surface asks here
        if event.key == "escape":
            self._answer(False)

    def _answer(self, value):
        if self._answered:
            return
        self._answered = True
        self.result = value
        if self.IsModal():
            self.EndModal(wx.ID_OK if value else wx.ID_CANCEL)

    def show_modal(self):
        """Run the modal loop and answer: True on OK, False otherwise (also
        when nothing answered). The answer starts fresh: a result set
        outside a loop is dropped, so Cancel answers again inside it."""
        self.result = None
        self._answered = False
        self.ShowModal()
        return self.result is True


def confirm(parent, title, message, ok="OK", cancel="Cancel", danger=False):
    """One confirm dialog with these values, shown modally: True on OK,
    False otherwise."""
    dlg = ConfirmDialog(parent, title, message, ok, cancel, danger)
    try:
        return dlg.show_modal()
    finally:
        dlg.Destroy()
