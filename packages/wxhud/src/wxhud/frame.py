"""The HUD frame: the app's wx top-level around the drawn chrome.

HudFrame is a wx.Frame that never shows itself: wx.BORDER_NONE |
wx.MINIMIZE_BOX | wx.CLIP_CHILDREN, one SurfaceWindow filling it, the
Chrome around the root widget, placed with fit_geometry over the displays'
client areas. The size and min size are logical: the window turns them
into physical pixels at its SurfaceWindow's scale, and a remembered
geometry is a GetRect, physical already. wx 3.4 adds the native WS_CAPTION
to a frame with wx.MINIMIZE_BOX, so the frame takes it out after creation
(keeping WS_MINIMIZEBOX): the client area is the whole window.

The monitors may have different scales and may come and go while the app
runs: the sizes are worked out on the monitor where the frame goes, and
bring_into_sight(), for whoever shows the frame, brings back one that was
left outside every monitor or smaller than its min size.

A press on the title row or the grip only schedules, with wx.CallAfter:
the scheduled call ends the press (wx capture, surface capture, no click)
and runs the native drag, then on_geometry with the frame's rect — the drag
never runs inside the press itself, or the surface would stay captured.
Minimize iconizes; close calls on_close when given, else Close(). Hiding
or iconizing the frame clears its surface's focus, so an edited field
commits before the window goes to the tray.

native_drag and set_square_corners are reached through the chrome module
at call time, never imported by name: a test replaces them.
"""

import wx

from . import chrome
from .theme import DEFAULT_THEME
from .window import SurfaceWindow, client_areas, fill_with


def fit_geometry(geometry, size, min_size, displays):
    """Where the frame goes, pure: no geometry, `size` centred on the first
    display (client_areas() has the primary one there); otherwise the grab point (x + w / 2, y + 16) picks the display
    that holds it — the size clamped to at least min_size and at most that
    display, the rect shifted fully inside it. A grab point on no display
    comes back centred on the first display at its clamped remembered size.
    A tuple of four ints; the displays are never mutated."""
    if not displays:
        # no display to fit: the remembered (or default) size clamped to
        # min_size, at the remembered position (0, 0 without one)
        if geometry is None:
            w = max(int(size[0]), int(min_size[0]))
            h = max(int(size[1]), int(min_size[1]))
            return (0, 0, int(w), int(h))
        x, y, w, h = geometry
        w = max(int(w), int(min_size[0]))
        h = max(int(h), int(min_size[1]))
        return (int(round(x)), int(round(y)), int(w), int(h))
    first = displays[0]
    if geometry is None:
        w = min(max(int(size[0]), int(min_size[0])), int(first[2]))
        h = min(max(int(size[1]), int(min_size[1])), int(first[3]))
        return (int(round(first[0] + (first[2] - w) / 2)),
                int(round(first[1] + (first[3] - h) / 2)), w, h)
    x, y, w, h = geometry
    w = max(int(w), int(min_size[0]))
    h = max(int(h), int(min_size[1]))
    grab = (x + w / 2, y + 16)
    host = None
    for display in displays:
        dx, dy, dw, dh = display
        if dx <= grab[0] < dx + dw and dy <= grab[1] < dy + dh:
            host = display
            break
    if host is None:
        w = min(w, int(first[2]))
        h = min(h, int(first[3]))
        return (int(round(first[0] + (first[2] - w) / 2)),
                int(round(first[1] + (first[3] - h) / 2)), w, h)
    dx, dy, dw, dh = host
    w = min(w, int(dw))
    h = min(h, int(dh))
    if x < dx:
        x = dx
    if y < dy:
        y = dy
    if x + w > dx + dw:
        x = dx + dw - w
    if y + h > dy + dh:
        y = dy + dh - h
    return (int(round(x)), int(round(y)), int(w), int(h))


class HudFrame(wx.Frame):
    """The app's window: the drawn chrome around the root widget."""

    def __init__(self, title, root, subtitle="", size=(720, 560), min_size=(480, 360),
                 geometry=None, on_geometry=None, on_close=None, theme=DEFAULT_THEME,
                 renderer="auto"):
        super().__init__(None, title=title, size=size,
                         style=wx.BORDER_NONE | wx.MINIMIZE_BOX | wx.CLIP_CHILDREN)
        self.on_geometry = on_geometry
        self.on_close = on_close
        # the chrome around the root, and its one SurfaceWindow filling it
        self.chrome = chrome.Chrome(title, root, subtitle)
        self.window = SurfaceWindow(self, self.chrome, theme=theme, renderer=renderer)
        # the drawn corners, once, through the module: a test records them
        chrome.set_square_corners(self.GetHandle())
        self._size, self._min_size = size, min_size  # logical
        # wx 3.4 gave the frame the native WS_CAPTION: take it out, keeping
        # the native minimize box, so the client area is the whole window
        chrome.strip_native_caption(self.GetHandle())
        fill_with(self, self.window)
        self._put(geometry)
        self.Bind(wx.EVT_SHOW, self._on_show)
        self.Bind(wx.EVT_ICONIZE, self._on_iconize)
        # the chrome's callbacks: the drag only schedules; close and minimize
        # act here
        self.chrome.on_move = lambda: self._schedule_drag(chrome.HTCAPTION)
        self.chrome.on_resize = lambda: self._schedule_drag(chrome.HTBOTTOMRIGHT)
        self.chrome.on_minimize = self._minimize
        self.chrome.on_close = self._close

    def _put(self, geometry):
        """Place the frame: a remembered geometry is a GetRect, physical already, and
        kept as given; None is the first size, on the primary display. The first pass
        takes it to its monitor, the second has that monitor's scale."""
        displays = client_areas()
        for _pass in range(2):
            size, smallest = self._physical(self._size), self._physical(self._min_size)
            self.SetMinSize(smallest)
            self.SetRect(fit_geometry(geometry, size, smallest, displays))
            self.window.scale = self.window.GetDPIScaleFactor()

    def _physical(self, size):
        """A logical size in the pixels of the monitor where the frame is."""
        return tuple(max(1, int(round(side * self.window.scale))) for side in size)

    def bring_into_sight(self):
        """Place it again if it is smaller than it can be, or if the middle of its title
        row is on no display: a monitor went away. One that can be seen stays."""
        if self.IsIconized():
            return
        x, y, w, h = self.GetRect()
        smallest = self._physical(self._min_size)
        if w < smallest[0] or h < smallest[1]:
            self._put(None)
        elif not any(dx <= x + w / 2 < dx + dw and dy <= y + 16 < dy + dh for dx, dy, dw, dh in client_areas()):
            self._put((x, y, w, h))

    def reset_place(self):
        """The first size, in the middle of the primary display."""
        self._put(None)

    def _on_show(self, event):
        # a hidden or iconized frame drops its surface's focus, so an edited
        # field commits before the window goes to the tray (plan 2, 79e06f3);
        # wxPython 4.4's ShowEvent answers IsShown(), not GetShow()
        if not event.IsShown():
            self.window.surface.focus(None)
        event.Skip()

    def _on_iconize(self, event):
        self.window.surface.focus(None)
        event.Skip()

    def Show(self, show=True):
        # a frame that never shows still answers to Show(False): wx fires no
        # event for hiding something already hidden, so the focus drops here;
        # wx's bool comes back, as wx.Frame.Show's does
        result = super().Show(show)
        if not show:
            self.window.surface.focus(None)
        return result

    def Hide(self):
        # wx's own Hide never goes through the Python Show override: the
        # focus drops here too, and wx's bool comes back
        result = super().Hide()
        self.window.surface.focus(None)
        return result

    def Iconize(self, iconize=True):
        super().Iconize(iconize)
        if iconize:
            self.window.surface.focus(None)

    def _schedule_drag(self, hit):
        # never inside the press itself: the surface would stay captured
        wx.CallAfter(self._drag, hit)

    def _drag(self, hit):
        chrome.end_press(self, self.window, hit)
        if self.on_geometry is not None:
            rect = self.GetRect()
            self.on_geometry((int(rect.x), int(rect.y), int(rect.width), int(rect.height)))

    def _minimize(self):
        self.Iconize(True)

    def _close(self):
        if self.on_close is not None:
            self.on_close()
        else:
            self.Close()
