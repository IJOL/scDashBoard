"""The confirm dialog: the drawn chrome around a message and its buttons.

ConfirmDialog is a wx.Dialog with wx.BORDER_NONE (and no native caption)
holding one SurfaceWindow whose root is a Chrome with the close button
alone and no grip: the message is one Label per line, top to bottom, and
below them Button(cancel) and Button(ok) — danger when asked for —
right-aligned, Cancel left of OK. cancel=None makes it a notice — there
is nothing to choose, so OK is alone, at the right and focused, also when
danger, and it answers True (Escape and the close icon answer False).
A message line wider than WRAP_AT (480 px) is cut in as many lines as it
needs with Painter.wrap — one Label per piece, in order, nothing lost; a
line that fits stays exactly as it was written, an empty one too, since
wrapping would join its double spaces. The rule of the display's height
goes on over the lines after the cut. The wx window carries the title
(what the taskbar and Alt+Tab say) and the icons of the app's top window
when that one is another window and has any. The dialog sizes itself to
show the lines and its title whole — the sizes are logical and become
physical pixels at the SurfaceWindow's scale, and a long message never
makes it wider or taller than the display it is placed on — and places
itself centred on its parent's screen rect (or on the target display
without one), fully inside a display's client area. The first focus is
set when the dialog is built: Cancel when danger, else OK.

details=(title, things) puts a list between the message and the buttons:
its small upper-case title and, for each thing, a point and its words,
cut as a line of the message is. It is as tall as it needs, up to
DETAILS_H, and from there it scrolls with the wheel or its thumb. With no
things there is none of it, and on a display with no room for all it is
the list that gives way, and not the message.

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
from .layout import Column, Row
from .painter import measuring_painter
from .scroll import ScrollView
from .theme import DEFAULT_THEME
from .widgets import _Themed, Button, Label
from .window import SurfaceWindow, client_areas, fill_with

MARGIN = 8.0     # the body's top and side margins
BOTTOM = 12.0    # the body's bottom margin
GAP = 8.0        # the spacing between the message and the buttons
WRAP_AT = 480.0  # a message line wider than this is cut in as many as it needs
DETAILS_H = 154.0  # the list under the message is as tall as it needs, up to this


def _display_for(parent, displays):
    """The display the dialog belongs on: the one holding the centre of the
    parent's screen rect; the first with no parent; when the centre is
    outside every display, the one with the largest overlap with the parent,
    or the nearest when none overlaps — never blindly the first (items 217,
    219)."""
    if parent is None or not displays:
        return 0
    px, py, pw, ph = tuple(parent.GetScreenRect())
    cx, cy = px + pw / 2, py + ph / 2
    for i, (ax, ay, aw, ah) in enumerate(displays):
        if ax <= cx < ax + aw and ay <= cy < ay + ah:
            return i
    best = None
    for i, (ax, ay, aw, ah) in enumerate(displays):
        ox = min(px + pw, ax + aw) - max(px, ax)
        oy = min(py + ph, ay + ah) - max(py, ay)
        overlap = max(0, ox) * max(0, oy)
        distance = 0 if overlap > 0 else (
            max(ax - (px + pw), px - (ax + aw), 0) ** 2
            + max(ay - (py + ph), py - (ay + ah), 0) ** 2)
        if best is None or (overlap, -distance) > best[0]:
            best = ((overlap, -distance), i)
    return best[1]


class _Body(_Themed):
    """The dialog's body: one Label per message line above a right-aligned
    pair of buttons — or OK alone at the right when cancel is None, a
    notice. Escape bubbles here from the focused button."""

    def __init__(self, lines, cancel, ok):
        super().__init__()
        self._lines = [Label(line) for line in lines]
        self._cancel = cancel  # None: OK alone, at the right
        self._ok = ok
        self._details = ()     # the list's title and its scroll view, when there is one
        self._list_h = 0.0
        self.on_escape = None
        self.add(*self._lines)
        if cancel is not None:
            self.add(cancel)
        self.add(ok)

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
        if self._details:
            title, view = self._details
            title.layout(x + MARGIN, cy + GAP, w - 2 * MARGIN, line_h)
            view.layout(x + MARGIN, cy + GAP + line_h, w - 2 * MARGIN, self._list_h)
        # the buttons right-aligned at the bottom, Cancel left of OK — or
        # OK alone at the right when there is no Cancel
        mp = measuring_painter(theme)
        ok_w = math.ceil(self._ok.measure(mp, 1e9)[0])
        by = y + h - BOTTOM - line_h
        ok_x = x + w - MARGIN - ok_w
        self._ok.layout(ok_x, by, ok_w, line_h)
        if self._cancel is not None:
            cancel_w = math.ceil(self._cancel.measure(mp, 1e9)[0])
            self._cancel.layout(ok_x - GAP - cancel_w, by, cancel_w, line_h)

    def set_details(self, title, view, height):
        """The list between the message and the buttons, so tall."""
        self._details, self._list_h = (title, view), height
        self.add(title, view)

    def set_lines(self, lines):
        """Replace the message lines: a display's height caps them (item
        218); the buttons stay below them. Every old child detaches first
        and the tree lays out once for all of them: removing the children
        one by one relayed out and repainted the whole surface per child.
        The state hooks run last, as a removal does: a raising one leaves
        the body with its new lines laid out (item 276)."""
        old = list(self.children)
        self.children = []
        for child in old:
            child.parent = None
        self._lines = [Label(line) for line in lines]
        self.add(*self._lines)
        if self._cancel is not None:
            self.add(self._cancel)
        self.add(self._ok)
        surface = self.surface
        if surface is not None:
            surface.relayout()
            surface.invalidate()
        else:
            self.invalidate()
        if surface is not None:
            # what the old children held drops last, as a removal would
            for child in old:
                surface._widget_state_changed(child)


def _listed(painter, theme, things):
    """A point and its words for each thing, the lines of one under its first letter."""
    return Column(*(Row(Label("\u2022"), Column(*(Label(line) for line in painter.wrap(thing, theme.size_body, WRAP_AT))), gap=6, align="start")
                    for thing in things))


class ConfirmDialog(wx.Dialog):
    """The drawn confirm dialog: a message and its buttons — two, or one
    (a notice) when cancel is None — and a list under the message, when
    there are `details`."""

    def __init__(self, parent, title, message, ok="OK", cancel="Cancel", danger=False, details=None):
        super().__init__(parent, style=wx.BORDER_NONE, title=title)
        # the taskbar and Alt+Tab say the title (above); the icons are the
        # app's top window's when that one is another window and has any —
        # alone on the screen the dialog would have neither name nor icon
        app = wx.GetApp()
        top = app.GetTopWindow() if app is not None else None
        if top is not None and top is not self:
            icons = top.GetIcons()
            if not icons.IsEmpty():
                self.SetIcons(icons)
        self.result = None
        self._answered = False
        theme = DEFAULT_THEME
        mp = measuring_painter(theme)
        # a line wider than WRAP_AT is cut in as many as it needs
        # (Painter.wrap); one that fits stays exactly as it was written —
        # wrapping would join its double spaces
        lines = []
        for line in message.split("\n"):
            if mp.text_width(line, theme.size_body, 400) > WRAP_AT:
                lines.extend(mp.wrap(line, theme.size_body, WRAP_AT))
            else:
                lines.append(line)
        cancel_button = Button(cancel, kind="normal") if cancel is not None else None
        ok_button = Button(ok, kind="danger" if danger else "primary")
        body = _Body(lines, cancel_button, ok_button)
        self._chrome = chrome.Chrome(title, body, buttons=("close",), resizable=False)
        self.window = SurfaceWindow(self, self._chrome)
        fill_with(self, self.window)
        displays = client_areas()
        target = _display_for(parent, displays) if displays else 0
        if displays:
            # on its display before anything is measured: that one has the scale
            x, y, w, h = displays[target]
            self.SetPosition((x + w // 2, y + h // 2))
            self.window.scale = self.window.GetDPIScaleFactor()
        # the dialog sizes itself to show the message whole: the longest
        # line, the button row's width and the title row's own room, the
        # rows and the buttons' heights
        scale = self.window.scale  # the surface paints at this scale
        if displays:
            # 218: the height caps at the display the dialog is placed on —
            # only the lines that fit show, the last of them ending in an
            # ellipsis
            area = displays[target]
            fixed = chrome.ROW + 1 + MARGIN + GAP + theme.row_h + BOTTOM + 1
            fits = int((area[3] / scale - fixed) // theme.row_h)
            if 0 < fits < len(lines):
                lines = lines[:fits]
                lines[-1] = lines[-1] + "…"
                body.set_lines(lines)
        line_w = max((mp.text_width(line, theme.size_body, 400) for line in lines),
                     default=0.0)
        line_w = math.ceil(line_w) + 2
        details_h = 0.0  # of the list under the message, with its title
        if details is not None and details[1]:
            things = _listed(mp, theme, details[1])
            natural_w, list_h = things.measure(mp, 1e9)
            list_h = min(list_h, DETAILS_H)
            if displays:  # the message goes before it
                list_h = min(list_h, area[3] / scale - fixed - len(lines) * theme.row_h - GAP - theme.row_h)
            if list_h >= theme.row_h:
                list_h = float(math.floor(list_h))
                details_h = GAP + theme.row_h + list_h
                body.set_details(Label(details[0], size=theme.size_label, color=theme.dim, weight=700, upper=True), ScrollView(things), list_h)
                line_w = max(line_w, natural_w + ScrollView.THUMB_W + GAP)  # the thumb is over nothing
        ok_w = math.ceil(ok_button.measure(mp, 1e9)[0])
        # the button row's room: Cancel and OK side by side, or OK alone
        # when there is nothing to choose
        row_w = (ok_w if cancel_button is None
                 else math.ceil(cancel_button.measure(mp, 1e9)[0]) + GAP + ok_w)
        # the title draws whole before the close icon: the width includes
        # the title row's room up to the first (only) icon button — with
        # the chrome's 8 px gap before it, as the chrome's own fit keeps
        # (item 240)
        title_w = math.ceil(mp.text_width(title, chrome.TITLE_SIZE, 700))
        title_room = 1 + chrome.PAD + 8 + chrome.GAP + title_w + chrome.GAP + 6 + chrome.BUTTON
        width = max(line_w, row_w, title_room) + 2 * MARGIN + 3
        if displays:
            # a long message never makes the dialog wider than the display
            # it is placed on (item 217); nor taller than it (item 218)
            width = min(width, area[2] / scale)
        height = (chrome.ROW + 1 + MARGIN + len(lines) * theme.row_h + details_h + GAP
                  + theme.row_h + BOTTOM + 1)
        if displays:
            height = min(height, area[3] / scale)
        # logical sizes at the surface's scale are physical pixels
        self.SetSize((int(round(width * scale)), int(round(height * scale))))
        # placed over the parent (or the target display), inside a display
        self._place(parent, displays, target)
        # no native caption either (wx 3.4): the client area is the window
        chrome.strip_native_caption(self.GetHandle())
        # the answers: the buttons, the close icon, Escape
        if cancel_button is not None:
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
        # the first focus is set when the dialog is built: Cancel when
        # danger, else OK — and OK alone when there is no Cancel
        self.window.surface.focus(cancel_button if danger and cancel_button is not None
                                  else ok_button)

    def _place(self, parent, displays, target):
        """Centre on the parent's screen rect — a child-window parent's rect
        is relative, its screen rect is not (item 220) — or on the target
        display's client area without one, and keep the rect inside a
        display's client area: the target display holds it fully inside when
        no display does already (items 219, 220)."""
        if not displays:
            return
        w, h = self.GetSize()
        if parent is not None:
            top = wx.GetTopLevelParent(parent)
            if top is not None and top is not parent and top.IsIconized():
                # a minimized frame's child windows sit at (-32000, -32000):
                # the frame's own rect is the restored one (item 241)
                px, py, pw, ph = tuple(top.GetRect())
            else:
                px, py, pw, ph = tuple(parent.GetScreenRect())
            cx, cy = px + pw / 2, py + ph / 2
        else:
            ax, ay, aw, ah = displays[target]
            cx, cy = ax + aw / 2, ay + ah / 2
        x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
        for area in displays:
            ax, ay, aw, ah = area
            if x >= ax and y >= ay and x + w <= ax + aw and y + h <= ay + ah:
                break
        else:
            ax, ay, aw, ah = displays[target]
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

    def ShowModal(self):
        """wx's own entry point resets the answer too: a direct ShowModal()
        on an answered dialog must not block the answers again (item 223)."""
        self.result = None
        self._answered = False
        return super().ShowModal()

    def show_modal(self):
        """Run the modal loop and answer: True on OK, False otherwise (also
        when nothing answered). The answer starts fresh: a result set
        outside a loop is dropped, so Cancel answers again inside it."""
        self.result = None
        self._answered = False
        self.ShowModal()
        return self.result is True


def confirm(parent, title, message, ok="OK", cancel="Cancel", danger=False, details=None):
    """One confirm dialog with these values, shown modally: True on OK,
    False otherwise."""
    dlg = ConfirmDialog(parent, title, message, ok, cancel, danger, details)
    try:
        return dlg.show_modal()
    finally:
        dlg.Destroy()
