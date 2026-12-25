"""The field one writes to the group in: the one of GROUPS, and the one over the overlay."""

from wxhud import TextField

from ..realtime.chat import TEXT_MAX


class ChatField(TextField):
    """The write field: at most TEXT_MAX characters, typed and pasted alike.
    The field's signature is pinned, so the cap lives in the insertion. It says for
    whom it is until something is written, also with the caret in it: after each
    message it is empty and one is still there."""

    placeholder_stays = True

    def _insert_text(self, text):
        if not text:
            return
        rng = self._sel_range()
        base = len(self.text) - (rng[1] - rng[0]) if rng else len(self.text)
        room = TEXT_MAX - base
        if room <= 0:
            return  # full: nothing more gets in, whatever comes
        if len(text) > room:
            text = text[:room]
        super()._insert_text(text)

    def take_focus(self):
        """To go on writing: the caret at the end, and nothing selected that the next
        letter would take away."""
        if self.surface is not None:
            self.surface.focus(self)
        self._move_to(len(self.text), False)
