"""What the ACTIONS tab has more for whoever directs a group made for orders.

The section goes over the list of actions, only while this PC directs a group (the
desk of the orders says so, helpers.services.orders_desk): who follows; whether PRESS
and HOLD are for everybody or for the own game alone, all at once or one by one; and the
rhythms of the lights, which are always everybody's. As PRESS and HOLD, its buttons take
no focus and are deliberate: a key held down, or a double click, does not send twice.

sent_line() is what LAST SENT says of an order while the answers come.
"""

from wxhud import Button, Label, Section, Segmented
from wxhud.layout import Column, Row
from wxhud.painter import measuring_painter
from wxhud.theme import DEFAULT_THEME as T
from wxhud.widget import Widget

from ..core.actions import answer, hold_text
from ..services.orders_desk import RHYTHMS, title

STEPS_MS = (200, 500, 1000)   # one by one
BEATS_MS = (250, 500, 1000)   # of the lights: the game refuses the same action twice in 0.2 s
LENGTHS_S = (5, 10, 30)
BUTTONS = (("BLINK", "blink"), ("ODD / EVEN", "turns"), ("RUN", "run"))
STOP = "Lights: stop"
NOBODY = "nobody follows you yet"
GAP = 8


def sent_line(sent) -> str:
    """An order given, and how many did it of the ones that followed then; whose game
    could not, and why, the own one among them."""
    order = sent.order
    what = title(order) + (f", held {hold_text(order.hold_ms)} s" if order.hold_ms else "")
    if order.kind in RHYTHMS:
        what += f", {order.seconds} s"
    if sent.own == "LOST" and not sent.answers:
        return f"{what}  {answer(sent.own)[0]}"
    way = ", one by one" if order.kind == "press" and order.step_ms else ""
    answers = dict(sent.answers)
    done = sum(answers.get(handle) == "OK" for handle in sent.asked)
    parts = [f"{done} of {len(sent.asked)}" if sent.asked else NOBODY]
    parts += [f"{handle}: {answer(said)[0]}" for handle, said in sent.answers if said != "OK"]
    if sent.own not in ("", "OK"):
        parts.append("you: it did not come back" if sent.own == "LOST" else f"you: {answer(sent.own)[0]}")
    return f"{what}  to everybody{way}: " + " \u00b7 ".join(parts)


class _Ends(Widget):
    """Two Rows at the two ends of a line; one under the other when they do not fit."""

    def __init__(self, left, right):
        super().__init__()
        self.add(left, right)

    def _sizes(self, painter, width):
        return [child.measure(painter, width) for child in self.children]

    def _fits(self, sizes, width):
        return sizes[0][0] + GAP + sizes[1][0] <= width

    def measure(self, painter, width):
        sizes = self._sizes(painter, width)
        gap = 0 if self._fits(sizes, width) else GAP - 2
        heights = [height for _width, height in sizes]
        return (min(width, sum(size[0] for size in sizes) + GAP), max(heights) if not gap else sum(heights) + gap)

    def layout(self, x, y, w, h):
        self.rect = (float(x), float(y), float(w), float(h))
        sizes = self._sizes(measuring_painter(self.surface.theme if self.surface is not None else T), w)
        (left_w, left_h), (right_w, right_h) = sizes
        left, right = self.children
        left.layout(x, y, min(left_w, w), left_h)
        right.layout(x + w - min(right_w, w), y if self._fits(sizes, w) else y + left_h + GAP - 2, min(right_w, w), right_h)


def _small(text):
    return Label(text, color=T.dim, size=T.size_small)


def _times(choices):
    """A choice of seconds, the middle one to begin with."""
    return Segmented([f"{seconds:g}" for seconds in choices], 1)


class Director:
    """The section. `services.orders` takes what is given here; `said(what, why)` writes in
    LAST SENT one that did not go; `on_change()` is told when PRESS is for others."""

    def __init__(self, services, said, on_change):
        self._services = services
        self._said = said
        self._directs = False
        self.who = Label("", weight=600)
        self.to = Segmented(["EVERYBODY", "ONLY ME"], 0, on_change=lambda _index: on_change())
        self.way = Segmented(["ALL AT ONCE", "ONE BY ONE"], 0)
        self.step = _times([ms / 1000 for ms in STEPS_MS])
        self.renumber = self._button("RENUMBER", lambda: self._services.orders.renumber())
        self.rhythms = [self._button(text, lambda kind=kind: self._lights(kind)) for text, kind in BUTTONS]
        self.beat = _times([ms / 1000 for ms in BEATS_MS])
        self.length = _times(LENGTHS_S)
        self.stop = self._button("STOP", self._stop, kind="danger")
        self.widget = Section("", Column(
            _Ends(self._row(self.who), self._row(_small("PRESS goes to"), self.to)),
            _Ends(self._row(self.way, _small("every"), self.step, _small("s")), self._row(self.renumber)),
            _Ends(self._row(Label("Lights", weight=600), *self.rhythms),
                  self._row(_small("every"), self.beat, _small("s  for"), self.length, _small("s"), self.stop)), gap=6))
        self.widget.visible = False

    @staticmethod
    def _row(*parts):
        return Row(*parts, gap=GAP, align="center")

    @staticmethod
    def _button(text, on_click, kind="normal"):
        button = Button(text, kind=kind, small=True, on_click=on_click, deliberate=True)
        button.focusable = False
        return button

    @property
    def for_everybody(self) -> bool:
        """Whether PRESS and HOLD go to whoever follows."""
        return self._directs and self.to.index == 0

    def show(self, state):
        """The desk's state: the section is there only for the creator of the group."""
        self._directs = state.role == "creator"
        if self._directs:
            following = len(state.followers)
            self.who.set_text(f"{following} of {max(state.others, following)} follow you" if following else NOBODY.capitalize())
            colour = T.green if following and following >= state.others else T.amber
            if self.who.color != colour:
                self.who.color = colour
                self.who.invalidate()
            heading = f"YOU DIRECT {state.group.upper()}"
            if self.widget.title != heading:
                self.widget.title = heading
                self.widget.invalidate()
        self.widget.set_visible(self._directs)

    def press(self, action, hold_ms=None) -> str:
        """To everybody, as it is chosen here; why it does not go, or ""."""
        return self._services.orders.press(action.name, hold_ms or 0, STEPS_MS[self.step.index] if self.way.index else 0)

    def _lights(self, kind):
        why = self._services.orders.lights(kind, BEATS_MS[self.beat.index], LENGTHS_S[self.length.index])
        if why:
            self._said(RHYTHMS[kind], why)

    def _stop(self):
        why = self._services.orders.stop_lights()
        if why:
            self._said(STOP, why)
