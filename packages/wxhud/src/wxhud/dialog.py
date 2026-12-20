"""The confirm dialog: the drawn chrome around a message and two buttons.

ConfirmDialog is a wx.Dialog with wx.BORDER_NONE (and no native caption)
holding one SurfaceWindow whose root is a Chrome with the close button
alone and no grip: the message is one Label per line, top to bottom, and
below them Button(cancel) and Button(ok) — danger when asked for —
right-aligned, Cancel left of OK. The dialog sizes itself to show them
whole. The first focus is set when the dialog is built: Cancel when
danger, else OK.

OK answers True; Cancel, Escape and the close icon answer False; each
ends the modal loop when it runs (IsModal()), otherwise only sets result.
show_modal() returns a bool (False when nothing answered); confirm()
builds one dialog, shows it modally, destroys it and returns its answer.
The title row drags the dialog as HudFrame's does, scheduled through
wx.CallAfter and chrome.end_press.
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
        # line and the button row's width, the rows and the buttons' heights
        theme = DEFAULT_THEME
        mp = measuring_painter(theme)
        line_w = max((mp.text_width(line, theme.size_body, 400) for line in lines),
                     default=0.0)
        line_w = math.ceil(line_w) + 2
        ok_w = math.ceil(ok_button.measure(mp, 1e9)[0])
        cancel_w = math.ceil(cancel_button.measure(mp, 1e9)[0])
        width = max(line_w, cancel_w + GAP + ok_w) + 2 * MARGIN + 3
        height = (chrome.ROW + 1 + MARGIN + len(lines) * theme.row_h + GAP
                  + theme.row_h + BOTTOM + 1)
        self.SetSize((int(width), int(height)))
        self.Layout()
        # no native caption either (wx 3.4): the client area is the window
        chrome.strip_native_caption(self.GetHandle())
        # the answers: the buttons, the close icon, Escape
        cancel_button.on_click = lambda: self._answer(False)
        ok_button.on_click = lambda: self._answer(True)
        self._chrome.on_close = lambda: self._answer(False)
        body.on_escape = lambda: self._answer(False)
        # the title row drags the dialog, scheduled like HudFrame's
        self._chrome.on_move = lambda: wx.CallAfter(chrome.end_press, self, self.window,
                                                    chrome.HTCAPTION)
        # the first focus is set when the dialog is built
        self.window.surface.focus(cancel_button if danger else ok_button)

    def _answer(self, value):
        if self._answered:
            return
        self._answered = True
        self.result = value
        if self.IsModal():
            self.EndModal(wx.ID_OK if value else wx.ID_CANCEL)

    def show_modal(self):
        """Run the modal loop and answer: True on OK, False otherwise (also
        when nothing answered)."""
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
