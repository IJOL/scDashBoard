"""The tray icon: the scDashBoard icon in the notification area.

TrayIcon is a wx.adv.TaskBarIcon that shows nothing until show() puts an
icon in the tray. Its menu is built fresh from items() each time it is
needed: one entry per item in the list's order, a separator exactly where
the list has None, a checkable entry for checked not None (checked with
it), disabled entries for enabled False. Every entry binds its own
item's callback — the binding is per entry, never a late closure over the
loop's variable — so an entry always calls its own callback. A left click
calls on_activate; note that the Win32 double-click sequence (DOWN, UP,
DCLICK, UP) delivers two LEFT_UP events, so on_activate runs twice —
fine for "show", wrong for a toggle. hide() and destroy() take the icon
back out; destroy() is final — it removes the icon, then destroys the
object, and every later call is a no-op, because a second native Destroy
corrupts the heap and kills the process at the next idle.
"""

import dataclasses
from typing import Callable

import wx
import wx.adv


@dataclasses.dataclass
class MenuItem:
    """One tray-menu entry: the label, the callback a click runs, an
    optional check state (None: a plain entry, not checkable) and the
    enabled flag."""

    label: str
    callback: Callable[[], None]
    checked: bool | None = None
    enabled: bool = True


class TrayIcon(wx.adv.TaskBarIcon):
    """The tray icon: a tooltip, the menu items and the left-click
    callback. Building it puts nothing in the tray; show() does."""

    def __init__(self, tooltip: str, items: Callable[[], list],
                 on_activate: Callable[[], None] | None = None):
        super().__init__()
        self._tooltip = tooltip
        self._items = items
        self.on_activate = on_activate
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_UP, self._on_left_up)

    # -- the menu ---------------------------------------------------------------------
    def build_menu(self) -> wx.Menu:
        """A fresh wx.Menu from items() as they are now: one entry per item
        in the list's order, a separator exactly where the list has None, a
        checkable entry for checked not None (checked with it), disabled
        entries for enabled False. Each entry binds its own item's
        callback: the binding is per entry, never a late closure over the
        loop's variable, so an entry always calls its own callback."""
        menu = wx.Menu()
        for item in self._items():
            if item is None:
                menu.AppendSeparator()
                continue
            if item.checked is None:
                # "&" is wx's mnemonic marker and "\t" an accelerator
                # separator: escape "&" so a label carries its data (267)
                entry = menu.Append(wx.ID_ANY, item.label.replace("&", "&&"))
            else:
                entry = menu.AppendCheckItem(wx.ID_ANY, item.label.replace("&", "&&"))
                entry.Check(bool(item.checked))
            if not item.enabled:
                entry.Enable(False)
            menu.Bind(wx.EVT_MENU, self._entry_handler(item), id=entry.GetId())
        return menu

    @staticmethod
    def _entry_handler(item: MenuItem):
        """One entry's handler: bound to its item at build time."""
        callback = item.callback

        def handle(_event):
            callback()

        return handle

    def CreatePopupMenu(self) -> wx.Menu:
        """wx asks for the popup menu on a right click: a fresh one from
        items() as they are at that call."""
        return self.build_menu()

    # -- the tray -------------------------------------------------------------------------
    def _on_left_up(self, _event):
        if self.on_activate is not None:
            self.on_activate()

    def show(self, icon: wx.Icon):
        """Put the icon in the tray with the tooltip. Returns wx's bool.
        After destroy() it is a no-op (item 262)."""
        if getattr(self, "_destroyed", False):
            return False
        return self.SetIcon(icon, self._tooltip)

    def hide(self):
        """Take the icon out of the tray. After destroy() it is a no-op
        (item 262)."""
        if getattr(self, "_destroyed", False):
            return False
        return self.RemoveIcon()

    def balloon(self, title: str, text: str):
        """A balloon notification above the tray. After destroy() it is a
        no-op (item 262)."""
        if getattr(self, "_destroyed", False):
            return False
        return self.ShowBalloon(title, text)

    def destroy(self):
        """Remove the icon, then destroy the object: no tray entry outlives
        the icon, and nothing runs after the destroy. destroy() is final:
        a second call raises nothing and reaches no tray call, because a
        second native Destroy corrupts the heap and kills the process at
        the next idle — Quit from the tray menu and the frame's close path
        may both tear the tray down (item 262)."""
        if getattr(self, "_destroyed", False):
            return
        self._destroyed = True
        self.RemoveIcon()
        self.Destroy()
