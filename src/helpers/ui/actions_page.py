"""The ACTIONS tab: the actions the game lets a client trigger, one click for each.

The list comes from the game when telemetry connects and on REFRESH, in groups that
open and close, with a search and the player's favourites on top. PRESS sends an
action once; HOLD, for the ones that can be held, with the length chosen beside it.
The game's answer shows beside the action for a moment and in LAST SENT.

The SDK's Developer Terms, §4: "The player controls each action… Send only documented
commands that the player deliberately initiates". So `_send` is the only way to the
game, only a click on PRESS or HOLD calls it, and nothing repeats it. Those two
buttons take no focus: a key held down on them would send the action again and again.
They are deliberate Buttons: a double click counts as one, and what the list brings
under a resting pointer takes no click. What cannot be undone asks first.

Whoever directs a group made for orders (2026-12-25, user) has one section more on
top (.director): there PRESS and HOLD are for everybody who follows, and go by the desk
of the orders instead of straight to the game: the own one does it with the rest. What
cannot be undone never goes to the others. LAST SENT follows the answers as they come.

Both calls wait for the game, so they run off the wx thread through `runner(work,
done)`, as in the GROUPS tab. The list is built whole and put in place at once, and
only when it really changed: rows that moved under the pointer would make the player
press another action.
"""

import collections
import datetime
import logging
import time
from dataclasses import dataclass

import wx
from wxhud import Button, Group, IconButton, Label, Section, Segmented, TextField
from wxhud import confirm as hud_confirm
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.actions import (
    BAD, DEFAULT_HOLD_MS, GOOD, HOLD_CHOICES_MS, WAIT, Action, actions_from, answer, favourites, grouped, hold_text,
    one_line,
)
from ..core.channels import ORDERS_CHANNEL, STATUS_CHANNEL
from ..core.telemetry_client import ActionCallError
from .director import Director, sent_line
from .hud_parts import FixedLabel, run_in_thread

log = logging.getLogger(__name__)

FAVOURITES_KEY = "actions.favourites"  # the game's names, in the order they were marked
HOLD_KEY = "actions.hold_ms"           # {the game's name: ms}

ANSWER_S = 2.5   # how long an answer stays beside its action
ANSWER_W = 118   # every row keeps this room for it, so nothing moves when it comes
LOG_LINES = 3
LEAST_ROWS = 3   # of the list on the page: in a window too short for that the whole page scrolls
NOTHING_SENT = "Nothing sent yet"
IN_GROUP, IN_SECTION = (0, 10, 0, 12), (0, 0, 0, 2)  # a Section brings 10 px of its own: both end up in line
ON_ITS_WAY = "\u2026"
COLOURS = {GOOD: T.green, WAIT: T.amber, BAD: T.red}

# Where things stand; PRESS and HOLD work in READY, and in FAILED with the list from before.
PLAYING, AWAY, READING, NONE, OFF, FAILED, READY = "playing", "away", "reading", "none", "off", "failed", "ready"
REFUSALS = ("PERMISSION_DENIED", "FAILED_PRECONDITION", "UNIMPLEMENTED")  # the game's actions are off
BY_ITSELF = "scDashBoard switches them on in its USER.cfg: start the game again once."
BY_HAND = "Switch them on in the game: Options > Comms, FOIP, VR & Head Tracking > Game Telemetry Actions."
LOADING = "If it is loading, press REFRESH once you are in; if not, start the game again once."
EXPLAINS = "One click sends one action to the game; nothing here fires by itself."
ASKS = "Send it to the game? It cannot be undone."
EXPLAINS_ALL = "One click sends one action to the game of everybody who follows you, and to yours."
ASKS_ALONE = "Send it to your game alone? It never goes to the others, and it cannot be undone."


@dataclass
class ActionRow:
    """One action where it shows: in FAVOURITES or in its group."""
    action: Action
    widget: Row
    star: IconButton
    label: Label
    answer: FixedLabel
    length: Segmented | None
    hold: Button | None
    press: Button


def _confirm_send(title, message):
    return hud_confirm(None, title, message, ok="Send", danger=True)


def _say(label, text, colour):
    label.set_text(text)
    if label.color != colour:
        label.color = colour
        label.invalidate()


class _Search(TextField):
    """Filters as it is typed, so it has no text to go back to: Escape clears it."""

    def on_key(self, event):
        if event.key == "escape" and self.is_active():
            if self.text:
                self.set_text("")
                self.on_change("")
            return True
        return super().on_key(event)


class _List(ScrollView):
    """The list of actions: it takes the room that the rest of the page leaves, LEAST_ROWS at least."""

    def measure(self, painter, width):
        return super().measure(painter, width)[0], float(LEAST_ROWS * painter.theme.row_h)


class ActionsPage:
    """The ACTIONS tab. `widget` is its wxhud root; the window calls tick() on
    its 250 ms tick and close() at quit. `services` is AppServices;
    `confirm(title, message) -> bool` asks before what cannot be undone."""

    def __init__(self, bus, config, services, captures, confirm=None, runner=None, clock=time.monotonic,
                 now=datetime.datetime.now):
        self._bus = bus
        self._config = config
        self._services = services
        self._captures = captures
        self._confirm = confirm or _confirm_send
        self._runner = runner or run_in_thread
        self._clock = clock
        self._now = now
        self._closed = False
        self._connected = False
        self._asking = False    # a list call is out
        self._ask_again = False  # the game came back while it was
        self._actions = None    # the last list, None before the first
        self._error = None      # why the last list call failed
        self._open = set()      # the groups the player opened
        self._sending = set()   # the actions on their way
        self._known = collections.deque(maxlen=64)  # the orders that LAST SENT has had, not to write one twice
        self._answers = {}      # action name -> (text, colour, when it goes)
        self._log = []          # LAST SENT, newest first: [hour, the order's id or "", what it says]
        self.groups = {}        # group title -> its Group on the page
        self._unmade = {}       # group title -> its actions, while it has never been open
        self.rows = {}          # action name -> its ActionRows on the page, FAVOURITES first

        self.director = Director(services, said=self._write, on_change=self._show_state)
        self.search = _Search("", placeholder="Search", on_change=lambda _text: self._show_list(from_top=True))
        self.search.flex = 1
        self.refresh_button = Button("REFRESH", on_click=self._refresh)
        # Always both there: the list must not move when what they say changes.
        self.state_line = Label("", weight=700)
        self.hint_line = Label("", color=T.dim, size=T.size_small)
        self.favourites_section = Section("FAVOURITES")
        self.nothing = Label("No action matches", color=T.dim)
        self._content = Column()
        self._holder = Column(self._content)
        self.list = _List(self._holder)
        self.list.flex = 1
        # Its room is there from the start: an answer must not take it from the list.
        self._log_labels = [Label("", size=T.size_small) for _ in range(LOG_LINES)]
        _say(self._log_labels[0], NOTHING_SENT, T.dim)
        self.log_section = Section("LAST SENT", Column(*self._log_labels))
        self.widget = ScrollView(Column(
            self.director.widget, Row(self.search, self.refresh_button, gap=10), self.state_line, self.hint_line,
            self.list, self.log_section, padding=12, gap=6))

        self._show_list()
        self._subscriptions = [
            bus.subscribe(STATUS_CHANNEL, lambda message: wx.CallAfter(self._on_status, message.content)),
            bus.subscribe(ORDERS_CHANNEL, lambda message: wx.CallAfter(self._on_orders, message.content))]

    # -- where things stand ----------------------------------------------------------------

    def _on_status(self, status):
        if self._closed:
            return
        before, self._connected = self._connected, status.get("state") == "connected"
        if self._connected and not before:
            self._ask()
        self._show_state()

    def _on_orders(self, state):
        """The desk of the orders: whether one directs a group, and what became of what was sent."""
        if self._closed:
            return
        self.director.show(state)
        for sent in reversed(state.sent):
            entry = next((entry for entry in self._log if entry[1] == sent.order.id), None)
            if entry is not None:
                entry[2] = sent_line(sent)
            elif sent.order.id not in self._known:
                self._known.append(sent.order.id)
                self._enter(sent.order.id, sent_line(sent))
        self._show_log()
        self._show_state()

    def _situation(self):
        if self._captures.playing:
            return PLAYING
        if not self._connected:
            return AWAY
        if self._asking and not self._actions:
            return READING
        if self._error in REFUSALS:
            return OFF
        if self._error is None and not self._actions:
            return NONE
        return FAILED if self._error else READY

    def _usable(self):
        situation = self._situation()
        return situation == READY or (situation == FAILED and bool(self._actions))

    def _show_state(self):
        """The two lines on top, and whether PRESS and HOLD can be used."""
        situation = self._situation()
        count = len(self._actions or ())
        text, hint = {
            PLAYING: ("A capture is playing", "Actions wait until it stops."),
            AWAY: ("Not connected to the game", "Its actions show here when telemetry connects."),
            READING: ("Reading the game's actions", ""),
            NONE: ("The game gives no actions", LOADING),
            OFF: ("The game's actions are off",
                  BY_ITSELF if self._config.get("telemetry.auto_enable", True) else BY_HAND),
            FAILED: (f"Could not read the actions: {answer(self._error)[0]}", "REFRESH asks again."),
            READY: (f"{count} action" if count == 1 else f"{count} actions",
                    EXPLAINS_ALL if self.director.for_everybody else EXPLAINS),
        }[situation]
        _say(self.state_line, text, T.text if situation in (READY, READING) else T.amber)
        self.hint_line.set_text(hint)
        for name in self.rows:
            self._show_buttons(name)

    def tick(self):
        """The window's tick: answers go when their time is up, and a capture
        may have started or stopped."""
        if self._closed:
            return
        for name in [name for name, (_text, _colour, until) in self._answers.items() if self._clock() >= until]:
            del self._answers[name]
            self._show_answer(name)
        self._show_state()  # repaints only what changed

    # -- the game's list -------------------------------------------------------------------

    def _refresh(self):
        if self._connected and not self._asking:
            self._ask()
            self._show_state()

    def _ask(self):
        """Ask the game for its list; one call at a time."""
        if self._asking:
            self._ask_again = True
            return
        self._asking, self._error = True, None
        self._runner(self._guarded(self._services.list_actions), self._listed)

    @staticmethod
    def _guarded(call, *args):
        """`call` as a work that never raises: (result, None) or (None, code)."""
        def work():
            try:
                return call(*args), None
            except ActionCallError as exc:
                return None, exc.code
            except Exception:  # a bug of ours must not kill the worker silently
                log.exception("actions: a call failed unexpectedly")
                return None, "FAILED"
        return work

    def _listed(self, value):
        self._asking = False
        if self._closed:
            return
        items, self._error = value
        if self._error is None:
            actions = actions_from(items)
            if self._actions is None or set(actions) != set(self._actions):  # their order says nothing
                self._actions = actions
                self._show_list()
        again, self._ask_again = self._ask_again, False
        if again and self._connected:
            self._ask()
        self._show_state()

    # -- showing it --------------------------------------------------------------------------

    def _show_list(self, from_top=False):
        """Build the list for what is known, marked and searched, and put it in
        place at once: a widget taken out alone lays the whole tree out. What
        the player was looking at stays under the pointer, unless `from_top`; at
        the top of the list FAVOURITES may grow in sight instead."""
        query, offset, above = self.search.text.strip(), self.list.offset, self._above_groups()
        actions = self._actions or []
        self.rows, self.groups, self._unmade = {}, {}, {}
        marked = [] if query else favourites(actions, self._marked())
        self.favourites_section = Section("FAVOURITES", *(self._row(action, IN_SECTION) for action in marked))
        self.favourites_section.visible = bool(marked)
        for title, members in grouped(actions, query):
            is_open = bool(query) or title in self._open
            if not is_open:
                self._unmade[title] = members
            self.groups[title] = Group(title, *(self._row(action) for action in members if is_open),
                                       note=str(len(members)), expanded=is_open,
                                       on_toggle=lambda on, title=title: self._toggled(title, on))
        self.nothing.visible = bool(query and actions and not self.groups)
        self._holder.remove(self._content)
        self._content = Column(self.favourites_section, *self.groups.values(), self.nothing, gap=4)
        self._holder.add(self._content)
        if self.widget.surface is not None:
            self.widget.surface.relayout()
            self.list.scroll_to(offset + self._above_groups() - above if offset and not from_top else 0)
            self.widget.surface.invalidate()
        self._show_state()

    def _above_groups(self):
        """How tall is what goes before the groups: FAVOURITES, when it shows."""
        first = next(iter(self.groups.values()), None)
        return first.rect[1] - self._content.rect[1] if first is not None else 0

    def _toggled(self, title, on):
        """The player opened or closed a group; its rows are made the first time."""
        self.groups[title].add(*(self._row(action) for action in self._unmade.pop(title, ())))
        self._show_state()
        if not self.search.text.strip():  # a search opens them all: that says nothing of the player's
            (self._open.add if on else self._open.discard)(title)

    def _row(self, action, padding=IN_GROUP):
        """A row for the action, as it stands now; returns its widget."""
        star = IconButton("star-filled" if action.name in self._marked() else "star",
                          on_click=lambda: self._mark(action.name))
        label = Label(action.label)
        label.flex = 1
        shown = FixedLabel("", ANSWER_W, size=T.size_small, align="r")
        kind = "danger" if action.no_way_back else "normal"
        press = Button("PRESS", kind=kind, small=True, on_click=lambda: self._send(action), deliberate=True)
        parts, length, hold = [star, label, shown], None, None
        if action.holdable:
            length = Segmented([hold_text(ms) for ms in HOLD_CHOICES_MS], HOLD_CHOICES_MS.index(self._hold_ms(action.name)),
                               on_change=lambda index: self._choose_length(action.name, HOLD_CHOICES_MS[index]))
            hold = Button("HOLD", kind=kind, small=True, on_click=lambda: self._send(action, self._hold_ms(action.name)),
                          deliberate=True)
            hold.focusable = False
            parts += [length, Label("s", color=T.dim, size=T.size_small), hold]
        press.focusable = False
        widget = Row(*parts, press, gap=8, padding=padding)
        self.rows.setdefault(action.name, []).append(ActionRow(action, widget, star, label, shown, length, hold, press))
        self._show_answer(action.name)
        return widget

    def _show_answer(self, name):
        """What the action's rows say: on its way, the game's answer, or nothing."""
        text, colour, _until = self._answers.get(name, ("", T.dim, 0))
        if name in self._sending:
            text, colour = ON_ITS_WAY, T.dim
        for row in self.rows.get(name, ()):
            _say(row.answer, text, colour)

    def _show_buttons(self, name):
        usable = self._usable() and name not in self._sending
        for row in self.rows.get(name, ()):
            for button in (row.press, row.hold):
                if button is not None:
                    button.set_enabled(usable)

    # -- the player's choices ------------------------------------------------------------------

    def _marked(self):
        marked = self._config.get(FAVOURITES_KEY)
        return marked if isinstance(marked, list) else []

    def _mark(self, name):
        """The star: into the favourites, or out. A name the game does not list
        now stays saved: another version of the game may bring it back."""
        marked, surface = self._marked(), self.widget.surface
        in_its_group = [row.star for row in self.rows.get(name, ()) if row.widget.parent is not self.favourites_section]
        has_keyboard = surface is not None and surface.focused is not None and surface.focused in in_its_group
        self._config.set(FAVOURITES_KEY, [other for other in marked if other != name] if name in marked else [*marked, name])
        self._show_list()
        if has_keyboard:
            surface.focus(self.rows[name][-1].star)

    def _lengths(self):
        lengths = self._config.get(HOLD_KEY)
        return lengths if isinstance(lengths, dict) else {}

    def _hold_ms(self, name):
        chosen = self._lengths().get(name)
        return chosen if chosen in HOLD_CHOICES_MS else DEFAULT_HOLD_MS

    def _choose_length(self, name, hold_ms):
        self._config.set(HOLD_KEY, {**self._lengths(), name: hold_ms})
        for row in self.rows.get(name, ()):
            row.length.set_index(HOLD_CHOICES_MS.index(hold_ms))

    # -- sending ---------------------------------------------------------------------------------

    def _send(self, action, hold_ms=None):
        """One press for one click of PRESS or HOLD; nothing else comes here.
        What cannot be undone asks first, and all may change meanwhile."""
        everybody = self.director.for_everybody
        if not self._can_send() or (action.no_way_back
                                    and not (self._confirm(action.label, ASKS_ALONE if everybody else ASKS) and self._can_send())):
            return
        if everybody and not action.no_way_back:
            why = self.director.press(action, hold_ms)
            text, tone = (why, WAIT) if why else answer("OK")
            self._answers[action.name] = (text, COLOURS[tone], self._clock() + ANSWER_S)
            self._show_answer(action.name)
            if why:
                self._write(action.label, why)
            return
        self._sending.add(action.name)
        self._show_answer(action.name)
        self._show_buttons(action.name)
        self._runner(self._guarded(self._services.trigger_action, action.name, hold_ms),
                     lambda value: self._answered(action, hold_ms, *value))

    def _can_send(self):
        return not self._closed and self._usable()  # a capture may have started since the last tick

    def _answered(self, action, hold_ms, result, code):
        if self._closed:
            return
        self._sending.discard(action.name)
        status, message = result if code is None else (code, "")
        text, tone = answer(status)
        self._answers[action.name] = (text, COLOURS[tone], self._clock() + ANSWER_S)
        if code in REFUSALS:  # the game gives its list and takes no press: its actions are off
            self._error = code
            self._show_state()
        self._show_answer(action.name)
        self._show_buttons(action.name)
        what = action.label + (f", held {hold_text(hold_ms)} s" if hold_ms else "")
        reason = one_line(message) if status != "OK" else ""
        self._write(what, text + (f": {reason}" if reason else ""))

    def _write(self, what, text):
        """A line of LAST SENT that will not change."""
        self._enter("", f"{what}  {text}")
        self._show_log()

    def _enter(self, order_id, text):
        self._log = [[f"{self._now():%H:%M:%S}", order_id, text], *self._log][:LOG_LINES]

    def _show_log(self):
        for label, line in zip(self._log_labels, self.log_texts()):
            _say(label, line, T.text)

    def log_texts(self):
        """LAST SENT, newest first."""
        return [f"{hour}  {text}" for hour, _order_id, text in self._log]

    def close(self):
        """Nothing lands after this; a second close() does nothing."""
        if not self._closed:
            self._closed = True
            for subscription in self._subscriptions:
                self._bus.unsubscribe(subscription)
