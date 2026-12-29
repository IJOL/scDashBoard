"""What is said in the group, for the web panel (helpers.web.talk).

The lines come from the bus, as to the window and to the overlay (CHAT_CHANNEL), and are kept here while the
app runs: nothing goes to the disk nor to the log. What is written on the page goes by the app's own door
(AppServices.say), with its limits.
"""

import threading
import time

KEPT = 60        # lines that a page gets
CHANGED = "the group has changed"
NOBODY = "nobody would read it"


class Talk:
    """`say(text)` sends a line: "" when it is taken, or why not."""

    def __init__(self, say=None, clock=time.time):
        self._say, self._clock = say, clock
        self._lock = threading.Lock()  # the bus's thread writes and the panel's reads
        self._lines, self._group = [], None

    def _add(self, line):
        with self._lock:
            self._lines = [*self._lines, {"at": round(self._clock()), **line}][-KEPT:]

    def heard(self, content):
        """One line of CHAT_CHANNEL."""
        if isinstance(content, dict) and content.get("text"):
            self._add({"who": str(content.get("handle") or ""), "text": str(content["text"]), "own": content.get("own") is True, "lost": content.get("lost") is True})

    def entered(self, group):
        """The name of the group where one is: what comes after a change was said to other people."""
        if group == self._group:
            return
        if self._lines and "group" not in self._lines[-1]:
            self._add({"group": group})
        self._group = group

    @property
    def shown(self) -> list:
        return self._lines

    def say(self, data) -> str:
        """What the page wrote, for the group whose name it showed: "" when it was taken, or why not."""
        if self._say is None:
            return NOBODY
        if data.get("group") != self._group:  # it moved while one wrote, and other people would read it
            return CHANGED
        text = data.get("text")
        return self._say(text) if isinstance(text, str) else NOBODY
