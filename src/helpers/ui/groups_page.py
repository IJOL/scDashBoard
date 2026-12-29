"""The GROUPS tab: the group you are in, every other group, and a new one.

Layout as the approved mockup (option B of 2026-12-22): YOUR GROUP (its
name, DEFAULT / PUBLIC / PRIVATE, its pilots, LEAVE, DELETE when you created
it), PILOTS (who is in it, squad by squad: pilots_section.py), the CHAT, ALL GROUPS (every other group with JOIN, a password field beside a
private one) and NEW GROUP (name, PUBLIC / PRIVATE, password, CREATE).

Every server call runs off the wx thread through `runner(work, done)`: the
default runs `work` in a daemon thread and hands its (result, error) back to
`done` with wx.CallAfter. One action at a time: while one is out, the action
buttons are off. The list is read when the tab is shown, after what one does here
and when the app changes group, and every REFRESH_S while it stays shown: each
time is one of the server's calls of the day, which are everybody's. With a key
that the server does not take it hardly asks.

Joining or creating a group stores it (helpers.realtime.groups) and switches
the group on, as PASTE CONNECTION does: a running group is stopped first so
it restarts once, into the new channel. Leaving or deleting goes back to
Everyone and restarts a running group. No password, owner token or key ever
reaches a label or the log.

A group can be made for orders (2026-12-25, user): its creator's ACTIONS are
done in everybody's game. The key that signs them is made here and kept with
the group (keep_orders), before the bridge finds the group. JOIN asks first in
one of those, and who accepts follows from the start; YOUR GROUP says how it is
now, as the desk of the orders tells (ORDERS_CHANNEL), with a button to stop.
A server that knows nothing of orders says so by its list, and the switch of
NEW GROUP is not there.

The group may also go without this page: its creator deletes it, or it
expires, and the app goes to Everyone. YOUR GROUP and the chat's field follow
the group's state at once, not at the next list: what is written there goes to
whom they name.
"""

import logging
import time
from dataclasses import dataclass

import wx

from wxhud import Button, Label, Section, Segmented, TextField, Toggle
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.channels import ORDERS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..overlay.grab import combination, orders_key
from ..realtime.groups import (
    DEFAULT_GROUP_NAME,
    ERROR_TEXT,
    REFUSED_S,
    CurrentGroup,
    GroupsError,
    api_from_config,
    check_new_group,
    current_group,
    forget_owned,
    keep_orders,
    member_id,
    orders_kept,
    owned_token,
    remember_owned,
    set_current_group,
)
from ..realtime.orders import new_keys
from ..services.orders_desk import DeskState
from .chat_section import ChatSection
from .hud_parts import WrappedLabel, run_in_thread, set_caption
from .pilots_section import PilotsSection
from .view_text import join_question, orders_text

log = logging.getLogger(__name__)

REFRESH_S = 30.0
KINDS = ("PUBLIC", "PRIVATE")
NO_PASSWORD = "type the group's password"


@dataclass
class GroupRow:
    """One other group in ALL GROUPS."""
    group_id: str
    name: Label
    tag: Label
    pilots: Label
    password: TextField | None
    join: Button
    widget: Row


def _tag(info):
    if info.permanent:
        return "DEFAULT", T.cyan
    return ("PRIVATE", T.amber) if info.private else ("PUBLIC", T.green)


def _orders_tag():
    return Label("ORDERS", color=T.cyan, size=T.size_small, weight=700)


def _pilots(count):
    return f"{count} pilot" if count == 1 else f"{count} pilots"


def _recolour(label, colour):
    """A label's colour, repainted only when it changes."""
    if label.color != colour:
        label.color = colour
        label.invalidate()


def _guarded(call):
    """`call` as a work that never raises: (result, None) or (None, GroupsError)."""
    def work():
        try:
            return call(), None
        except GroupsError as exc:
            return None, exc
        except Exception:  # a bug of ours must not kill the worker silently
            log.exception("groups: a call failed unexpectedly")
            return None, GroupsError("server")
    return work


class GroupsPage:
    """The GROUPS tab. `widget` is its wxhud root; the window calls show() when
    the tab is shown, tick(visible) on its 250 ms tick and close() at quit.
    `handle()` names this pilot in the server's member row until the
    bridge's heartbeat renews it with the telemetry handle; `confirm(title,
    text)` asks before joining a group for orders."""

    def __init__(self, bus, config, services, api_factory=api_from_config, runner=None, clock=time.monotonic,
                 handle=lambda: "", confirm=lambda title, text: False, shard=lambda: ""):
        self._config = config
        self._services = services
        self._bus = bus
        self._api_factory = api_factory
        self._runner = runner or run_in_thread
        self._clock = clock
        self._handle = handle
        self._confirm = confirm
        self._closed = False
        self._list_again_s = REFRESH_S
        self._busy = False          # an action (join, create, leave, delete) is out
        self._listing = False       # a list call is out
        self._last_list = None      # when the last list call started
        self._groups = []           # the last list
        self._creates = 0           # groups created here: an older list must not drop a new token
        self.rows = {}              # group id -> GroupRow

        self.notice = Label("", color=T.amber)
        self.notice.visible = False

        self.current_name = Label(DEFAULT_GROUP_NAME, weight=700)
        self.current_orders = _orders_tag()
        self.current_orders.visible = False
        self.current_tag = Label("DEFAULT", color=T.cyan, size=T.size_small, weight=700)
        self.current_pilots = Label("", color=T.dim)
        self.current_pilots.flex = 1
        self.leave_button = Button("LEAVE", on_click=self._leave)
        self.delete_button = Button("DELETE", on_click=self._delete, kind="danger")
        self.leave_button.visible = self.delete_button.visible = False
        self.current_error = Label("", color=T.red, size=T.size_small)
        self.current_error.visible = False
        self.orders_line = Label("", color=T.dim, size=T.size_small)
        self.orders_line.flex = 1
        self.follow_button = Button("FOLLOW", on_click=self._follow, small=True)
        self.orders_row = Row(self.orders_line, self.follow_button, gap=10, align="center")
        self.orders_row.visible = False
        self._orders = DeskState()
        self.your_section = Section(
            "YOUR GROUP",
            Row(self.current_name, self.current_orders, self.current_tag, self.current_pilots, self.leave_button,
                self.delete_button, gap=10, align="center"),
            self.orders_row,
            self.current_error)

        self.list_column = Column(gap=4)
        self.join_error = Label("", color=T.red, size=T.size_small)
        self.join_error.visible = False
        self.all_section = Section("ALL GROUPS", self.list_column, self.join_error)

        self.new_name = TextField("", placeholder="name")
        self.new_name.flex = 2
        self.new_kind = Segmented(list(KINDS), 0)
        self.new_password = TextField("", masked=True, placeholder="password (private only)")
        self.new_password.flex = 1
        self.create_button = Button("CREATE", on_click=self._create, kind="primary")
        self.new_orders = Toggle(False)
        self.new_orders_text = WrappedLabel(
            "ORDERS: whoever joins has to accept, and then your ACTIONS are done in their game too. "
            "It cannot be changed later.", beside=40, color=T.dim, size=T.size_small)
        self.new_orders_text.flex = 1
        self.new_orders_row = Row(self.new_orders, self.new_orders_text, gap=10, align="center")
        self.new_orders_row.visible = False  # until a list says that the server knows of them
        self.create_error = Label("", color=T.red, size=T.size_small)
        self.create_error.visible = False
        self.new_section = Section(
            "NEW GROUP",
            Row(self.new_name, self.new_kind, self.new_password, self.create_button, gap=10, align="center"),
            self.new_orders_row,
            self.create_error)

        # before the chat's own: the words in its field go above the new group's line
        self._subscriptions = [bus.subscribe(REALTIME_STATUS_CHANNEL, self._on_group_state),
                               bus.subscribe(ORDERS_CHANNEL, self._on_orders)]
        # who is in it, from STATUS, and moving them from squad to squad, from the web panel (2026-12-29, user)
        self.pilots = PilotsSection(bus, services, shard)
        # the conversation of the session, under YOUR GROUP (2026-12-25, user)
        self.chat = ChatSection(bus, services)

        self.widget = ScrollView(Column(self.notice, self.your_section, self.pilots.widget, self.chat.widget,
                                        self.all_section, self.new_section, padding=12, gap=10))
        self._show_current()  # the settings know it before the first list

    # -- reading the list -------------------------------------------------------------------

    def show(self):
        """The tab was shown: read the list now."""
        self.pilots.tick(current_group(self._config) is None)
        self._refresh()

    def tick(self, visible: bool):
        """The window's tick: while shown, the list again every REFRESH_S."""
        if self._closed or not visible:
            return
        self.pilots.tick(current_group(self._config) is None)
        if self._last_list is None or self._clock() - self._last_list >= self._list_again_s:
            self._refresh()

    def _api(self):
        """The API, or None without a connection (the sections hide and the
        notice says so). Only a list that came back shows them again: a
        refresh on a project without the functions must not flicker them."""
        api = self._api_factory(self._config)
        if api is None:
            # the chat hides too: there is nobody to talk to
            for part in (self.your_section, self.all_section, self.new_section, self.chat.widget, self.pilots.widget):
                part.set_visible(False)
            self._say(ERROR_TEXT["no_connection"])
        return api

    def _refresh(self):
        if self._closed or self._listing:
            return
        api = self._api()
        self._last_list = self._clock()
        if api is None:
            return
        self._listing = True
        creates = self._creates
        self._runner(_guarded(api.list), lambda value: self._listed(value, creates))

    def _listed(self, value, creates=None):
        self._listing = False
        if self._closed:
            return
        groups, error = value
        self._list_again_s = REFUSED_S[1] if error is not None and error.code == "wrong_key" else REFRESH_S
        if error is not None:
            if error.code == "missing":
                for part in (self.your_section, self.all_section, self.new_section):
                    part.set_visible(False)
                self.chat.widget.set_visible(True)  # everybody is on the shared channel
                self.pilots.widget.set_visible(True)
                self.chat.set_group(None, "your group")
                self._say(str(error))
            else:
                self._say(str(error) if error.code == "wrong_key" else f"Could not refresh: {error}")  # the last rows stay
            return
        for part in (self.your_section, self.all_section, self.new_section, self.chat.widget, self.pilots.widget):
            part.set_visible(True)
        self._say("")
        self._groups = groups
        self.new_orders_row.set_visible(any(g.orders is not None for g in groups))
        if creates == self._creates:  # sent after the last CREATE: it knows every group made here
            forget_owned(self._config, keep={g.id for g in groups})  # tokens of groups that are gone
        self._show_groups()

    def _say(self, text):
        self.notice.set_text(text)
        self.notice.set_visible(bool(text))

    # -- showing it -------------------------------------------------------------------------

    def _current_id(self):
        """The id of the group you are in: the stored one, else Everyone's."""
        mine = current_group(self._config)
        if mine is not None:
            return mine.id
        return next((info.id for info in self._groups if info.permanent), None)

    def _on_group_state(self, message):
        wx.CallAfter(self._group_moved, message)  # the bus calls on its own thread

    def _group_moved(self, message):
        """The app has gone to another group, by itself or not."""
        content = message.content if isinstance(message.content, dict) else {}
        if self._closed or content.get("state") not in ("connected", "group_gone"):
            return
        if self.your_section.visible:
            self._show_current()
        self._last_list = None  # and the list, at the next tick that shows it

    def _on_orders(self, message):
        wx.CallAfter(self._show_orders, message.content)

    def _show_orders(self, state):
        """Whether one follows the orders of the group, or gives them."""
        if self._closed:
            return
        self._orders = state
        text = orders_text(state)
        self.orders_line.set_text(text)
        set_caption(self.follow_button, "STOP FOLLOWING" if state.following else "FOLLOW")
        self.follow_button.set_visible(state.role == "member")
        self.orders_row.set_visible(bool(text))

    def _follow(self):
        self._services.orders.follow(not self._orders.following)

    def _show_current(self):
        """YOUR GROUP as the settings have it now, and whom the chat's field is for."""
        mine = current_group(self._config)
        current_id = self._current_id()
        info = next((g for g in self._groups if g.id == current_id), None)
        if info is not None:
            tag, colour = _tag(info)
            self.current_name.set_text(info.name)
            self.current_pilots.set_text(_pilots(info.pilots))
        else:
            tag, colour = (("PRIVATE", T.amber) if mine.private else ("PUBLIC", T.green)) if mine else ("DEFAULT", T.cyan)
            self.current_name.set_text(mine.name if mine else DEFAULT_GROUP_NAME)
            self.current_pilots.set_text("")
        self.current_tag.set_text(tag)
        _recolour(self.current_tag, colour)
        self.current_orders.set_visible(info is not None and bool(info.orders))
        self.leave_button.set_visible(mine is not None)
        self.delete_button.set_visible(mine is not None and bool(owned_token(self._config, mine.id)))
        self.chat.set_group(mine.id if mine is not None else "", self.current_name.text)

    def _show_groups(self):
        self._show_current()
        current_id = self._current_id()
        others = [g for g in self._groups if g.id != current_id]
        wanted = [g.id for g in others]
        for group_id in list(self.rows):
            if group_id not in wanted:
                del self.rows[group_id]
        for g in others:
            row = self.rows.get(g.id)
            if row is None or (row.password is None) == g.private:
                row = self.rows[g.id] = self._row(g)
            tag, colour = _tag(g)
            row.name.set_text(g.name)
            row.tag.set_text(tag)
            _recolour(row.tag, colour)
            row.pilots.set_text(_pilots(g.pilots))
        shown = [child for child in self.list_column.children]
        target = [self.rows[group_id].widget for group_id in wanted]
        if len(shown) != len(target) or any(a is not b for a, b in zip(shown, target)):
            for child in shown:
                self.list_column.remove(child)
            if target:
                self.list_column.add(*target)
            surface = self.list_column.surface
            if surface is not None:
                surface.relayout()
                surface.invalidate()
        self._set_buttons()

    def _row(self, info):
        name = Label(info.name)
        name.flex = 1
        tag = Label("", size=T.size_small, weight=700)
        pilots = Label("", color=T.dim)
        password = TextField("", masked=True, placeholder="password") if info.private else None
        join = Button("JOIN", on_click=lambda group_id=info.id: self._join(group_id))
        parts = [name] + ([_orders_tag()] if info.orders else []) + [tag, pilots] + ([password] if password is not None else []) + [join]
        return GroupRow(info.id, name, tag, pilots, password, join, Row(*parts, gap=10, align="center"))

    def _set_buttons(self):
        enabled = not self._busy
        for row in self.rows.values():
            row.join.set_enabled(enabled)
        for button in (self.create_button, self.leave_button, self.delete_button):
            button.set_enabled(enabled)

    # -- actions ----------------------------------------------------------------------------

    def _start(self, call, done):
        """One action at a time: off the wx thread, the buttons off meanwhile."""
        if self._busy or self._closed:
            return False
        self._busy = True
        self._set_buttons()

        def finished(value):
            self._busy = False
            if self._closed:
                return
            self._set_buttons()
            done(*value)

        self._runner(_guarded(call), finished)
        return True

    def _switch_on(self):
        """The group on, as PASTE CONNECTION does: a running one restarts once."""
        if self._services.running("realtime"):
            self._services.stop("realtime")
        self._services.set_enabled("realtime", True)

    def _restart_if_running(self):
        if self._services.running("realtime"):
            self._services.stop("realtime")
            self._services.start("realtime")

    @staticmethod
    def _show_error(label, text):
        label.set_text(text)
        label.set_visible(bool(text))

    def _join(self, group_id):
        if self._busy:
            return
        info = next((g for g in self._groups if g.id == group_id), None)
        row = self.rows.get(group_id)
        api = self._api_factory(self._config)
        if info is None or row is None or api is None:
            return
        password = row.password.text if row.password is not None else ""
        if info.private and not password:
            self._show_error(self.join_error, f"Not joined: {NO_PASSWORD}")
            return
        # its creator is not asked, and does not have to accept: they give the orders
        asks = bool(info.orders) and not orders_kept(self._config, info.id).get("key")
        if asks and not self._confirm(*join_question(info.name, combination(orders_key(self._config)))):
            return
        member, handle = member_id(self._config), self._handle() or ""

        def done(_channel, error):
            if error is not None:
                self._show_error(self.join_error, f"Not joined: {error}")
                return
            self._show_error(self.join_error, "")
            # Everyone is the default: joining it stores no group (no LEAVE there)
            set_current_group(self._config, None if info.permanent
                              else CurrentGroup(info.id, info.name, info.private, password))
            self._show_current()
            if row.password is not None:
                row.password.set_text("")
            if asks:
                self._services.orders.accept(info.id)  # before the bridge finds the group
            self._switch_on()
            self._last_list = None
            self._refresh()

        self._start(lambda: api.join(info.id, password, member, handle), done)

    def _create(self):
        if self._busy:
            return
        name = (self.new_name.text or "").strip()
        private = self.new_kind.index == 1
        typed = self.new_password.text or ""
        code = check_new_group(name, private, typed)  # a password with PUBLIC chosen is refused, not dropped
        password = typed if private else ""
        if code is not None:
            self._show_error(self.create_error, f"Not created: {ERROR_TEXT[code]}")
            return
        api = self._api_factory(self._config)
        if api is None:
            return
        member, handle = member_id(self._config), self._handle() or ""
        # the key that signs its orders stays in this PC; the server gets the one that checks them
        signs, checks = new_keys() if self.new_orders.value and self.new_orders_row.visible else ("", "")

        def done(made, error):
            if error is not None:
                self._show_error(self.create_error, f"Not created: {error}")
                return
            self._show_error(self.create_error, "")
            group_id, _channel, token = made
            set_current_group(self._config, CurrentGroup(group_id, name, private, password))
            self._show_current()
            self._creates += 1
            remember_owned(self._config, group_id, token)  # kept apart: switching groups keeps it
            if signs:
                keep_orders(self._config, group_id, key=signs)
            self.new_orders.set_value(False)
            self.new_name.set_text("")
            self.new_password.set_text("")
            self.new_kind.set_index(0)
            self._switch_on()
            self._last_list = None
            self._refresh()

        self._start(lambda: api.create(name, private, password, member, handle, *([checks] if checks else [])), done)

    def _back_to_everyone(self, verb, call):
        mine = current_group(self._config)
        api = self._api_factory(self._config)
        if self._busy or mine is None or api is None:
            return

        def done(_result, error):
            if error is not None and error.code != "no_group":  # gone already: the same as done
                self._show_error(self.current_error, f"Not {verb}: {error}")
                return
            self._show_error(self.current_error, "")
            set_current_group(self._config, None)
            self._show_current()
            self._restart_if_running()
            self._last_list = None
            self._refresh()

        self._start(lambda: call(api, mine), done)

    def _leave(self):
        member = member_id(self._config)
        self._back_to_everyone("left", lambda api, mine: api.leave(mine.id, member))

    def _delete(self):
        token = owned_token(self._config, (current_group(self._config) or CurrentGroup("", "", False)).id)
        self._back_to_everyone("deleted", lambda api, mine: api.delete(mine.id, token))

    def close(self):
        """Nothing lands after this; a second close() does nothing."""
        if self._closed:
            return
        self._closed = True
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
        self.pilots.close()
        self.chat.close()
