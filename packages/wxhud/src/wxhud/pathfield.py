"""The path field: a Row of a TextField and an open-folder IconButton.

The field is the TextField itself, with its own look and commit rules:
typing commits on Enter or focus loss. The button asks the `choose`
callable for a path — by default a modal wx.DirDialog, built only when
the button is pressed — and a non-empty answer that differs from the
committed value lands in the field and commits once through `on_commit`;
None and "" change nothing. `set_text` replaces the text and the
committed value silently, so a later Enter commits nothing.
"""

import os

from .layout import Row
from .textfield import TextField
from .widgets import IconButton


def _folder_chooser(title):
    """The default `choose`: a closure over the dialog's title. The dialog
    itself is built only when the closure runs — a PathField's construction
    never touches the desktop, and a caller's `choose` replaces it whole."""

    def choose(current):
        import wx  # lazy: the dialog exists only once the button is pressed
        default = current if os.path.isdir(current) else ""
        dialog = wx.DirDialog(None, title, defaultPath=default,
                              style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST)
        try:
            if dialog.ShowModal() == wx.ID_OK:
                return dialog.GetPath()
            return None
        finally:
            dialog.Destroy()

    return choose


class PathField(Row):
    """A path as a flexible TextField with an open-folder button at its
    right end. `choose` is any callable taking the field's current text and
    returning the new path or None; `on_commit` runs whenever the committed
    value changes — typing (Enter or focus loss) or a different answer from
    `choose`."""

    def __init__(self, text="", on_commit=None, choose=None,
                 title="Choose a folder", placeholder=""):
        super().__init__()
        self._committed = text  # the value the field last committed
        self.on_commit = on_commit
        self._choose = _folder_chooser(title) if choose is None else choose
        self.field = TextField(text, on_commit=self._field_committed,
                               placeholder=placeholder)
        self.field.flex = 1  # the field takes the room the button leaves
        self.button = IconButton("open-folder", on_click=self._on_button,
                                 kind="normal")
        self.add(self.field, self.button)

    def set_text(self, text):
        """Put `text` in the field and track it as committed, silently."""
        self.field.set_text(text)
        self._committed = text

    # -- commits ----------------------------------------------------------------

    def _field_committed(self, text):
        """The field committed (Enter or focus loss): track the new value
        and pass it on."""
        self._committed = text
        if self.on_commit is not None:
            self.on_commit(text)

    def _on_button(self):
        """Ask `choose` for a path. A non-empty answer that differs from the
        committed one lands in the field — silently, so a later Enter or
        blur commits nothing — and commits once through `on_commit`. None
        and "" change nothing, and so does the answer the field already
        committed."""
        answer = self._choose(self.field.text)
        if answer and answer != self._committed:
            self.field.set_text(answer)
            self._committed = answer
            if self.on_commit is not None:
                self.on_commit(answer)
