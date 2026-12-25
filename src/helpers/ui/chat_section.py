"""The CHAT section of the GROUPS tab: the conversation of the session, and a
line to answer from the window.

One widget per line. A message draws three columns that never touch: the hour
(DIM, small) in 40 px, the name (bold, CYAN — AMBER when it is the player's
own) in 110 px cut with an ellipsis, and — after an 8 px gap — its words in
the room that is left, always at the same x, a column of their own however
long the name is, wrapped with Painter.wrap on 18 px rows. A message that
never left says its words once, in RED, in that column: "not sent: " and the
text, wrapped like any other. A group change is one 18 px line with the
group's name centred and a thin DIM line at each side of it, replaced in
place when two changes happen with nobody speaking. The list is a ScrollView
pinned to LIST_H (its natural height is zero, the viewport decides it): at
its end a new message scrolls to it, further up nothing under the player's
eyes moves, and past KEPT messages the first goes and the view stays put —
what was captured before the structural changes decides where the scroll
lands. Below, the field takes all the room there is with SEND at its right
end, a plain button: CREATE is the page's only primary one.

What is in the field is for one group, the one that the window names
(set_group: the page says it, and the field's own hint does). A group may be
deleted, or expire, and the app goes to Everyone by itself: what was being
written shows then as not sent and the field is left empty, so that the next
Enter does not say it to other people.

The bus calls its listeners on its own thread: every message is routed through
wx.CallAfter. The section never shows a window of its own — it lives in the
GROUPS tab, and hides with it when there is no connection at all.
"""

import math
from datetime import datetime

import wx

from wxhud import Button, Label, Section, TextField
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T
from wxhud.widget import Widget

from ..core.channels import CHAT_CHANNEL, REALTIME_STATUS_CHANNEL
from ..realtime.chat import TEXT_MAX

KEPT = 200        # messages the list keeps: the 201st evicts the first
LIST_H = 132.0     # the list's own height, whatever its content
ROW_H = 18.0       # a message's rows: the hour and the name on row 0
HOUR_W = 40.0      # the hour's column
NAME_W = 110.0     # the name's column, cut with an ellipsis when longer
WORDS_GAP = 8.0    # between the name's column and the words'
WORDS_X = HOUR_W + NAME_W + WORDS_GAP  # the words' column, its own
BAR_W = ScrollView.THUMB_W + 4.0  # at its right, the list's scroll bar
DIVIDER_GAP = 10.0  # between a divider's name and its lines
BASELINE = 13.0    # the baseline inside an 18 px row


class _Message(Widget):
    """One message: hour and name on row 0, the words in their column."""

    def __init__(self, hour, name, text, own=False, lost=False):
        super().__init__()
        self.hour = hour
        self.name = name
        self.text = text
        self.own = own
        self.lost = lost
        self._wrapped = None, []  # (room, the lines in it): measuring, laying out
        # and painting the same line would wrap it three times, and a huge
        # message would pay for it three times over

    def _shown(self):
        """What the words' column carries: a lost message says it never left,
        once, in the column like any other."""
        return f"not sent: {self.text}" if self.lost else self.text

    def _words(self, painter, width):
        if self._wrapped[0] != width:
            self._wrapped = width, painter.wrap(
                self._shown(), painter.theme.size_body, max(0.0, width - WORDS_X - BAR_W))
        return self._wrapped[1]

    def measure(self, painter, width):
        rows = max(1, len(self._words(painter, width)))
        return (float(width), ROW_H * rows)

    def paint(self, painter):
        theme = painter.theme
        x, y, w, _h = self.rect
        size = theme.size_small
        painter.text(x, y + BASELINE, self.hour, size, theme.dim, 400)
        name = painter.fit(self.name, size, NAME_W, 700)
        if name:
            painter.text(x + HOUR_W, y + BASELINE, name, size,
                         theme.amber if self.own else theme.cyan, 700)
        colour = theme.red if self.lost else theme.text
        for index, line in enumerate(self._words(painter, w)):
            painter.text(x + WORDS_X, y + ROW_H * index + BASELINE, line,
                         theme.size_body, colour, 400)


class _Divider(Widget):
    """A group change between the messages: the group's name, centred, with a
    thin DIM line at each side of it."""

    def __init__(self, group):
        super().__init__()
        self.group = group

    def measure(self, painter, width):
        return (float(width), ROW_H)

    def paint(self, painter):
        x, y, w, _h = self.rect
        theme = painter.theme
        size = theme.size_small
        name_w = painter.text_width(self.group, size, 700)
        mid = x + w / 2
        painter.text(mid, y + BASELINE, self.group, size, theme.dim, 700, "c")
        line_y = y + BASELINE - 4.0  # the row's middle, not the baseline
        left_end = mid - name_w / 2 - DIVIDER_GAP
        right_start = mid + name_w / 2 + DIVIDER_GAP
        if left_end > x:
            painter.line(x, line_y, left_end, line_y, theme.dim)
        if right_start < x + w:
            painter.line(right_start, line_y, x + w, line_y, theme.dim)


class _Viewport(Widget):
    """The list's room: a ScrollView pinned to LIST_H — a ScrollView's natural
    height is zero, the viewport decides the height, never the content."""

    def __init__(self):
        super().__init__()
        self._stack = Column()
        self._view = ScrollView(self._stack)
        self.add(self._view)

    def measure(self, painter, width):
        return (0.0, LIST_H)

    def layout(self, x, y, w, h):
        """Laid out again, narrower for example, with other heights: a list that was
        at its end stays at its end, where the next message comes."""
        self.rect = (float(x), float(y), float(w), float(h))
        if self.offset >= int(self.max_offset()):
            self._view.offset = math.inf  # the view takes it back to its new end
        self._view.layout(x, y, w, h)

    @property
    def offset(self):
        """The whole-pixel scroll offset of the inner view."""
        return self._view.offset

    def max_offset(self):
        return self._view.max_offset()

    def scroll_to(self, y):
        self._view.scroll_to(y)


class _ChatField(TextField):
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


class ChatSection:
    """The conversation of the session: `bus` carries the group's messages and
    its connection state, `services` says the answer line, `now()` names the
    hour. `widget` is the section for a page to hold; nothing else is shown."""

    def __init__(self, bus, services, now=datetime.now):
        self._bus = bus
        self._services = services
        self._now = now
        self._group = None       # the name of the one last connected to
        self._written_for = None  # the id of the one that the window names, for the words in the field
        self._me = ""            # my name in the group
        self._closed = False
        self._placeholder = Label("Nobody has said anything yet.", color=T.dim, size=T.size_small)
        self.list = _Viewport()
        self.list._stack.add(self._placeholder)
        self.field = _ChatField(placeholder="Write to your group", on_enter=self._answered)
        self.field.flex = 1  # the field takes all the room there is
        # SEND is plain: CREATE is the page's only primary one
        self.send_button = Button("SEND", on_click=self._clicked)
        self.error = Label("", color=T.red, size=T.size_small)
        self.error.visible = False
        self.widget = Section("CHAT", self.list,
                              Row(self.field, self.send_button, gap=8, align="center"),
                              self.error)
        self.lines = []  # the messages and the dividers, oldest first
        self._subscriptions = [
            bus.subscribe(CHAT_CHANNEL, self._on_chat),
            bus.subscribe(REALTIME_STATUS_CHANNEL, self._on_status),
        ]

    # -- the bus -------------------------------------------------------------------------

    def _on_chat(self, message):
        # the bus calls its listeners on its own thread: the tree is wx's
        wx.CallAfter(self._handle_chat, message)

    def _on_status(self, message):
        wx.CallAfter(self._handle_status, message)

    def _handle_chat(self, message):
        if self._closed:
            return
        content = message.content if isinstance(message.content, dict) else {}
        widget = _Message(self._now().strftime("%H:%M"),
                          content.get("handle") or "",
                          content.get("text") or "",
                          own=bool(content.get("own", False)),
                          lost=bool(content.get("lost", False)))
        self._insert(widget)

    def _handle_status(self, message):
        if self._closed:
            return
        content = message.content if isinstance(message.content, dict) else {}
        group = content.get("group")
        if group is None or content.get("state") != "connected":
            return  # the group that is gone has its name in its state too
        self._me = content.get("handle") or self._me
        if self._group is None:
            self._group = group  # the first connection adds nothing
            return
        if group == self._group:
            return  # nor does a reconnection to the same group
        self._group = group
        if self.lines and isinstance(self.lines[-1], _Divider):
            # two changes with nobody speaking leave one line, the last
            self.lines[-1].group = group
            self.lines[-1].invalidate()
        else:
            self._insert(_Divider(group))

    # -- the group that the words are for ----------------------------------------------------

    def set_group(self, group_id, name):
        """The group that the window says one is in ("": Everyone; None: it knows of
        no groups). Another one leaves the field empty."""
        if None not in (self._written_for, group_id) and group_id != self._written_for:
            self._take_back()
        self._written_for = group_id
        hint = f"Write to {name}"
        if self.field.placeholder != hint:
            self.field.placeholder = hint
            self.field.invalidate()

    def _take_back(self):
        """What was being written was for the group before: it shows as not sent, to be
        read again, and is not in the field any more."""
        text = self.field.text.strip()
        self.field.set_text("")
        self.error.set_visible(False)
        if text:
            self._insert(_Message(self._now().strftime("%H:%M"), self._me, text, own=True, lost=True))

    # -- the list --------------------------------------------------------------------------

    def _at_end(self):
        return self.list.offset >= int(self.list.max_offset())

    def _relayout(self):
        surface = self.list.surface
        if surface is not None:
            surface.relayout()
            surface.invalidate()

    def _insert(self, widget):
        """One line into the list, keeping the scroll where the player left
        it: at_end, the offset and the height to be removed are captured
        BEFORE the structural changes, the widget is added, the tree is laid
        out once, and only then does the scroll move."""
        at_end = self._at_end()
        offset_before = self.list.offset
        evicted = self.lines[0] if len(self.lines) >= KEPT else None
        removed_h = evicted.rect[3] if evicted is not None else 0.0
        self.lines.append(widget)
        self.list._stack.add(widget)
        if evicted is not None:
            # the 201st: the first goes, and its removal relayouts the tree
            # once, with the new line already in it
            self.lines.remove(evicted)
            self.list._stack.remove(evicted)
        elif isinstance(widget, _Message) and self._placeholder.parent is not None:
            # the session's first message: the placeholder gives its place.
            # A divider is not a message: the placeholder stays until one comes
            self.list._stack.remove(self._placeholder)
        else:
            self._relayout()
        if at_end:
            self.list.scroll_to(self.list.max_offset())
        elif removed_h:
            # the evicted line's height left the content: the offset goes down
            # by it and the view stays where it was
            self.list.scroll_to(offset_before - removed_h)

    # -- answering --------------------------------------------------------------------------

    def _answered(self, _text):
        """Enter in the field: say what is written."""
        self._send()

    def _clicked(self):
        """SEND: the same, and one goes on writing."""
        self._send()
        self.field.take_focus()

    def _send(self):
        text = self.field.text
        if not text.strip():
            return  # nothing written, nothing said
        reason = self._services.say(text, self._written_for)
        if reason:
            # refused: the words stay and it says why, until the next try
            self.error.set_text(f"Not sent: {reason}")
            self.error.set_visible(True)
        else:
            self.field.set_text("")
            self.error.set_visible(False)

    def close(self):
        """Stop listening; a second close() does nothing."""
        if self._closed:
            return
        self._closed = True
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
        self._subscriptions = []
