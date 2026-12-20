"""The system clipboard behind a small seam.

wxhud widgets take a clipboard object with get_text() and set_text(s); the
real one wraps wx.TheClipboard. A failure gives "" (get_text) or does
nothing (set_text), so a clipboard that cannot be opened never crashes a
widget. Nothing in the tests touches the real clipboard: every field gets a
fake.
"""

import wx


class SystemClipboard:
    """The OS clipboard over wx.TheClipboard, with the two-method seam."""

    def get_text(self):
        """The clipboard's text, or "" when it cannot be read."""
        opened = False
        try:
            if not wx.TheClipboard.IsOpened():
                opened = bool(wx.TheClipboard.Open())
            if wx.TheClipboard.IsOpened():
                data = wx.TextDataObject()
                if wx.TheClipboard.GetData(data):
                    return data.GetText()
            return ""
        except Exception:  # noqa: BLE001 - a clipboard that fails gives ""
            return ""
        finally:
            if opened:  # close only what this call opened
                try:
                    wx.TheClipboard.Close()
                except Exception:  # noqa: BLE001
                    pass

    def set_text(self, s):
        """Write `s` to the clipboard; a failure does nothing."""
        opened = False
        try:
            if not wx.TheClipboard.IsOpened():
                opened = bool(wx.TheClipboard.Open())
            if wx.TheClipboard.IsOpened():
                wx.TheClipboard.SetData(wx.TextDataObject(s))
                # wx's documentation: text copied without Flush disappears
                # from the clipboard when the app exits
                wx.TheClipboard.Flush()
        except Exception:  # noqa: BLE001 - a clipboard that fails does nothing
            pass
        finally:
            if opened:  # close only what this call opened
                try:
                    wx.TheClipboard.Close()
                except Exception:  # noqa: BLE001
                    pass
