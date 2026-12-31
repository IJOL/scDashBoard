"""The PILOTS section of the GROUPS tab: who is in the group, squad by squad (2026-12-29, user).

The list was in STATUS, with the same columns. Moving people came from the web panel: whoever
created the group clicks one or more pilots and then a squad (gutiforall's, helpers.realtime.wings),
and everybody sees them there, here and on their panel. "Solo puedes mover gente a grupos que has
creado tú": in a group of somebody else there is the list alone, and Everyone has no squads.

One Table for each squad, under its name, and only the first has the titles of the columns. They are
in a view of their own, so a large group does not push the chat out of the window. Oneself is not
among them: YOU, beside the squads, is how who leads puts themself in one.

The bus calls on its own thread, so what it brings hops to the window's; the widgets change only in
tick(), which the window calls while the tab is shown, and only when something changed.
"""

import collections

import wx

from wxhud import Button, Label, Section, Table, TableColumn, TextField
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.channels import PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..overlay.panel import PHASE_STATUSES, STATUS_COLORS, participant_shard_color, participant_tags
from ..overlay.state import short_shard
from ..realtime.payload import peer_handle
from ..realtime.wings import NAME_MAX, WINGS
from .hud_parts import WrappedLabel, set_caption

LIST_H = 300.0  # the most that the list takes: a larger group scrolls inside
NOBODY = "Nobody else in the group right now"
OFF = "In no group (the group is off)"
CONNECTING = "In no group yet"
HOW = "Click one or more pilots, and then their squad. A squad with nobody clicked: to give it a name."
NOT_YOURS = "Whoever created the group moves its pilots from squad to squad."
IN_EVERYONE = "Squads are for the groups that you create."
# Of no squad and of each one, as on the web panel (src/web/facts/group.js, COLOURS).
COLOURS = ((107, 119, 127), (90, 169, 255), (92, 207, 138), (181, 148, 255), (67, 211, 200), (255, 143, 199), (216, 195, 138))


def columns() -> list:
    """What has a known length is as wide as its longest; names and places share the rest."""
    return [TableColumn("Pilot", flex=6), TableColumn("Ship", flex=5), TableColumn("Status", width=70),
            TableColumn("Hull", width=52, kind="bar"), TableColumn("Mission", flex=7),
            TableColumn("Location", flex=7), TableColumn("Shard", width=68), TableColumn("Tags", width=62)]


def pilot_rows(participants, mine="") -> list:
    """The rows of the pilots, (handle, cells); `mine` is one's own shard, for the colour of theirs."""
    rows, seen = [], collections.Counter()
    for p in participants:
        handle = p.get("handle") or "?"
        seen[handle] += 1
        status, mission, shard = p.get("status") or "", p.get("mission"), p.get("shard") or ""
        if status in PHASE_STATUSES:
            bar = 0.0  # at the main menu or loading: wxhud's bar column keeps only its track
        elif p.get("ship"):
            bar = float(p.get("hull") or 0.0)
        else:
            bar = float(p.get("health") or 0.0) / 100.0
        rows.append((handle if seen[handle] == 1 else f"{handle}#{seen[handle]}", [
            handle,
            p.get("ship") or "",
            (status, STATUS_COLORS.get(status, T.dim)),
            bar,
            " \u203a ".join(part for part in mission if part) if mission else "",
            p.get("location") or "",
            (short_shard(shard), participant_shard_color(mine, shard)) if shard else "",
            "  ".join(text for text, _colour in participant_tags(p)),
        ]))
    return rows


class SquadTitle(Button):
    """A squad's name over its pilots, and how many they are; a click picks them all."""

    H = 26.0

    def __init__(self, wing, on_click):
        super().__init__("", on_click=on_click)
        self.colour, self.count = COLOURS[wing], 0
        self.focusable = False

    def tell(self, name, count):
        if (name, count) != (self.text, self.count):
            self.text, self.count = name, count
            self.invalidate()

    def measure(self, painter, width):
        return (float(width), self.H)

    def paint(self, painter):
        theme, (x, y, w, h) = painter.theme, self.rect
        size, base = theme.size_small, y + h / 2 + 2
        name = painter.fit(self.text.upper(), size, w - 40, 700)
        painter.text(x + 4, base, name, size, self._colour(self.colour), 700)
        painter.text(x + 12 + painter.text_width(name, size, 700), base, str(self.count), size, self._colour(theme.dim), 400)
        painter.rect(x, y + h - 3, w, 2, fill=self._colour(self.colour))


class _Capped(ScrollView):
    """As high as what it has, up to LIST_H; from there it scrolls."""

    def measure(self, painter, width):
        w, h = self.child.measure(painter, width)
        return (w, min(h, LIST_H))


class PilotsSection:
    """`services.wings` are the squads, `shard()` tells one's own server and `widget` is the section
    for a page to hold."""

    def __init__(self, bus, services, shard=lambda: ""):
        self._bus, self._services, self._shard = bus, services, shard
        self._participants, self._me, self._state = [], "", ""
        self._everyone = True
        self._seen = None        # what the widgets say now
        self._with_me = False    # YOU is picked
        self._naming = 0         # the squad that is being given a name
        self._closed = False
        self.tables, self.titles = {}, {}  # of each squad that has somebody
        self._handles = {}  # of each row: two may be called alike

        self.empty = Label(CONNECTING, color=T.dim, size=T.size_small)
        self.yours = Label("", color=T.cyan, size=T.size_small, weight=700)
        self.stack = Column(gap=4)
        self.view = _Capped(self.stack)
        self.you = Button("YOU", on_click=self._pick_me, small=True)
        self.how = WrappedLabel(HOW, color=T.dim, size=T.size_small)
        self.how.flex = 1
        self.clear = Button("CLEAR", on_click=self._clear, small=True)
        self.lead_row = Row(self.you, self.how, self.clear, gap=8, align="center")
        self.squads = [Button("", on_click=lambda wing=wing: self._squad_clicked(wing), small=True) for wing in (*range(1, WINGS + 1), 0)]
        for button in self.squads:
            button.flex = 1
        self.squads_row = Row(*self.squads, gap=6, align="center")
        self.name_label = Label("", color=T.dim, size=T.size_small)
        self.name = TextField("", placeholder="name", on_enter=lambda _text: self._name_it(), on_escape=self._no_name)
        self.name.flex = 1
        self.name_row = Row(self.name_label, self.name, Button("SAVE", on_click=self._name_it, small=True), Button("CANCEL", on_click=self._no_name, small=True), gap=8, align="center")
        self.error = Label("", color=T.red, size=T.size_small)
        for widget in (self.yours, self.lead_row, self.squads_row, self.name_row, self.error):
            widget.visible = False
        self.widget = Section("PILOTS", self.yours, self.empty, self.view, self.lead_row, self.squads_row, self.name_row, self.error)
        self._subscriptions = [bus.subscribe(PARTICIPANTS_CHANNEL, self._hop(self._on_participants)),
                               bus.subscribe(REALTIME_STATUS_CHANNEL, self._hop(self._on_status))]

    # -- the bus -------------------------------------------------------------------------

    def _hop(self, handler):
        return lambda message: wx.CallAfter(self._run, handler, message.content)

    def _run(self, handler, content):
        if not self._closed:  # a hop queued before close() lands after it
            handler(content)

    def _on_participants(self, participants):
        self._participants = list(participants) if isinstance(participants, list) else []

    def _on_status(self, status):
        status = status if isinstance(status, dict) else {}
        state = status.get("state")
        if state == "shared_config":
            return  # a word about the settings, not about the connection
        self._state = state or ""
        if state == "connected":
            self._me = peer_handle(status.get("handle"))
        else:
            self._participants = []

    # -- showing it ------------------------------------------------------------------------

    @property
    def picked(self) -> list:
        """The names of who is picked, oneself among them."""
        return [*([self._me] if self._with_me else []), *(self._handles[wing, key] for wing, table in self.tables.items() for key in table.keys if key in table.picked)]

    def _name_of(self, wing) -> str:
        names = self._services.wings.names
        return (names[wing - 1] or f"Squad {wing}") if wing else "No squad"

    def tick(self, everyone=True):
        """While the tab is shown; `everyone` is whether one is in the group of everybody, that nobody created."""
        if self._closed:
            return
        running, wings = self._services.running("realtime"), self._services.wings
        if not running and self._participants:
            self._participants = []  # the group is gone with the bridge
        seen = (running, self._state, self._me, self._participants, dict(wings.who), wings.names, wings.leads, self._shard(), everyone)
        if seen == self._seen:
            return
        self._seen, self._everyone = seen, everyone
        self._show(running, wings)

    def _show(self, running, wings):
        shown = self._participants if running else []
        by_wing = {wing: [p for p in shown if wings.who.get(p.get("handle"), 0) == wing] for wing in (*range(1, WINGS + 1), 0)}
        titled = bool(wings.who) or wings.leads
        there = [wing for wing, those in by_wing.items() if those]
        for wing in list(self.tables):
            if wing not in there:
                del self.tables[wing], self.titles[wing]
        for wing in there:
            if wing not in self.tables:
                self.titles[wing] = SquadTitle(wing, lambda wing=wing: self._pick_squad(wing))
                self.tables[wing] = Table(columns(), on_select=lambda _key: self._tell_picked())
        self._handles = {}
        for number, wing in enumerate(there):
            table, rows = self.tables[wing], pilot_rows(by_wing[wing], self._shard())
            table.set_header(number == 0)
            table.multi = wings.leads
            if not wings.leads:
                table.pick(())
            table.set_rows(rows)
            self._handles.update({(wing, key): cells[0] for key, cells in rows})
            self.titles[wing].tell(self._name_of(wing), len(by_wing[wing]))
        self._stack([widget for wing in there for widget in ((self.titles[wing],) if titled else ()) + (self.tables[wing],)])
        self.empty.set_text(NOBODY if running and self._state == "connected" else CONNECTING if running else OFF)
        self.empty.set_visible(not there)
        self.view.set_visible(bool(there))
        mine = wings.who.get(self._me, 0)
        self.yours.set_text(f"You are in {self._name_of(mine)}" if mine else "")
        self.yours.set_visible(bool(mine) and running)
        self.lead_row.set_visible(running and self._state == "connected")
        for button, wing in zip(self.squads, (*range(1, WINGS + 1), 0)):
            set_caption(button, self._name_of(wing).upper())
        if not wings.leads:
            self._with_me, self._naming = False, 0
        self._tell_picked()

    def _stack(self, wanted):
        """The titles and the tables, in order; laid out again only when they are others."""
        shown = list(self.stack.children)
        if len(shown) == len(wanted) and all(a is b for a, b in zip(shown, wanted)):
            return
        for child in shown:
            self.stack.remove(child)
        if wanted:
            self.stack.add(*wanted)
        surface = self.stack.surface
        if surface is not None:
            surface.relayout()
            surface.invalidate()

    def _tell_picked(self):
        """What there is to do with whoever is picked: only for who leads."""
        leads, count = self._services.wings.leads, len(self.picked) - self._with_me
        self.you.kind = "primary" if self._with_me else "normal"
        self.you.invalidate()
        others = f"{count} pilot" if count == 1 else f"{count} pilots"
        who = " and ".join(part for part in ("You" if self._with_me else "", others if count else "") if part)
        self.how.set_text((f"{who}: now the squad." if who else HOW) if leads else IN_EVERYONE if self._everyone else NOT_YOURS)
        self.you.set_visible(leads)
        self.clear.set_visible(leads and bool(who))
        self.squads_row.set_visible(leads and not self._naming)
        self.name_row.set_visible(leads and bool(self._naming))

    # -- moving people ------------------------------------------------------------------------

    def _pick_me(self):
        self._with_me = not self._with_me
        self._tell_picked()

    def _pick_squad(self, wing):
        """A squad's title: all of it, or none when it is all picked."""
        if not self._services.wings.leads:
            return
        table = self.tables[wing]
        table.pick(() if len(table.picked) == len(table.keys) else table.keys)
        self._tell_picked()

    def _clear(self):
        self._with_me = False
        for table in self.tables.values():
            table.pick(())
        self._tell_picked()

    def _squad_clicked(self, wing):
        names = self.picked
        if names:
            self._say(self._services.wings.put(names, wing))
            self._clear()
            self.tick(self._everyone)  # at once, not at the next tick
        elif wing:
            self._naming = wing
            self.name_label.set_text(f"Name of {self._name_of(wing)}")
            self.name.set_text(self._services.wings.names[wing - 1])
            self._tell_picked()
            if self.name.surface is not None:
                self.name.surface.focus(self.name)

    def _name_it(self):
        wing, self._naming = self._naming, 0
        if wing:
            self._say(self._services.wings.name(wing, (self.name.text or "").strip()[:NAME_MAX]))
        self._tell_picked()
        self.tick(self._everyone)

    def _no_name(self, _text=""):
        self._naming = 0
        self._tell_picked()

    def _say(self, why):
        self.error.set_text(f"Not done: {why}" if why else "")
        self.error.set_visible(bool(why))

    def close(self):
        """Nothing lands after this; a second close() does nothing."""
        if self._closed:
            return
        self._closed = True
        for subscription in self._subscriptions:
            self._bus.unsubscribe(subscription)
