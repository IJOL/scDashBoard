"""What SETTINGS shows of the web panel while it runs: the way in.

The address, the code of four digits, the QR code that has both, and NEW CODE. Its
switch and the rest of its settings are ordinary rows of the page; these are no keys
of the config: they are read from the part itself (helpers.web.panel.WebPanel, which
AppServices gives as `web`), again at each tick, for the PC may change its network.
"""

import webbrowser

import segno
from wxhud import Button, Label, Segmented, Toggle
from wxhud.layout import Column, Row
from wxhud.theme import DEFAULT_THEME as T
from wxhud.widget import Widget

from ..web.touch_screen import NONE
from .hud_parts import FixedLabel, LinkLabel, set_caption

LABEL_W = 190
NO_NETWORK = "This PC is on no network"
NOT_ENCRYPTED = "Not encrypted: for your network at home, not for a public one."
SCAN = "Scan it with the phone, or type the address and the code."
ASK_TITLE, ASK = "New code", "Every device will need the new code."
HERE_ONLY = "http://127.0.0.1"
AUTOMATIC, NO_SCREEN = "AUTOMATIC", "NONE"
HERE_HELP = "Click it to see the panel in your browser. On this PC there is no code to type."
OPEN_IT, CLOSE_IT = "OPEN ON THE TOUCH SCREEN", "CLOSE IT"
SCREEN_HELP = "Touching it does not take the keyboard from the game. It fills the screen, with no bars nor borders, and opens by itself with the panel."
ELSEWHERE = "Windows sends the touches to another screen: Control Panel \u203a Tablet PC Settings \u203a Setup."
FOCUS_HELP = "Opening it does take it for a moment: click on the game after."
MOUSE_HELP = "The pointer cannot enter that screen. Ctrl+Alt+B changes it, in the game too."


class QrCode(Widget):
    """A QR code: dark on white whatever the theme, for not every phone reads the opposite."""

    MODULE, QUIET = 4, 4  # pixels of a module, and modules of white that a reader needs around it
    WHITE, DARK = (255, 255, 255), (0, 0, 0)

    def __init__(self):
        super().__init__()
        self.text, self.modules = "", ()

    def set_text(self, text):
        if text == self.text:
            return
        before, self.text = len(self.modules), text
        self.modules = tuple(tuple(bool(module) for module in row) for row in segno.make(text, error="m", micro=False).matrix) if text else ()
        if self.surface is not None and len(self.modules) != before:
            self.surface.relayout()
            self.surface.invalidate()
        else:
            self.invalidate()

    def _side(self):
        return float((len(self.modules) + 2 * self.QUIET) * self.MODULE) if self.modules else 0.0

    def measure(self, painter, width):
        return self._side(), self._side()

    def paint(self, painter):
        if not self.modules:
            return
        x, y, size = round(self.rect[0]), round(self.rect[1]), self.MODULE
        painter.rect(x, y, self._side(), self._side(), fill=self.WHITE)
        for down, row in enumerate(self.modules, self.QUIET):
            start = None
            for across, dark in enumerate((*row, False)):  # each run of dark modules is one rectangle: no seams
                if dark and start is None:
                    start = across
                elif not dark and start is not None:
                    painter.rect(x + (self.QUIET + start) * size, y + down * size, (across - start) * size, size, fill=self.DARK)
                    start = None


class WebSection:
    """`rows` go under the panel's switch; `tick()` brings them up to date. `confirm(title,
    message)` asks before NEW CODE, which puts every device out. The touch screen of this PC
    (helpers.web.touch_screen) has its rows here too: what there is to choose changes with the
    screens that are plugged in."""

    def __init__(self, services, confirm, config=None, browse=webbrowser.open):
        self._browse_to = browse
        self._services, self._confirm, self._config = services, confirm, config
        self.address, self.code = Label("", weight=700), Label("", weight=700)
        self.here = LinkLabel(on_click=self._browse)
        self.devices = Label("", color=T.dim)
        self.new_code = Button("NEW CODE", on_click=self._renew)
        self.qr = QrCode()
        self.error = Label("", color=T.red, size=T.size_small)
        self._inside = Column(
            Row(FixedLabel("Address", LABEL_W), self.address, gap=10, align="center"),
            Row(FixedLabel("On this PC", LABEL_W), self.here, gap=10, align="center"),
            Label(HERE_HELP, color=T.dim, size=T.size_small),
            Row(FixedLabel("Code", LABEL_W), self.code, self.new_code, self.devices, gap=10, align="center"),
            Row(FixedLabel("", LABEL_W), self.qr, gap=10),
            Label(SCAN, color=T.dim, size=T.size_small),
            Label(NOT_ENCRYPTED, color=T.dim, size=T.size_small), gap=4)
        self.names, self._values = [AUTOMATIC, NO_SCREEN], ["", NONE]  # what is read, and what is saved
        self.choice = Segmented(self.names, 0, on_change=self._picked)
        self._slot = Row(self.choice)
        self.open_button = Button(OPEN_IT, on_click=self._open_or_close)
        self.screen_note = Label("", color=T.dim)
        self.elsewhere = Label(ELSEWHERE, color=T.amber, size=T.size_small)
        self.mouse = Toggle(False, on_change=self._mouse_chosen)
        self.touch = Column(
            Row(FixedLabel("Touch screen", LABEL_W), self.open_button, self.screen_note, gap=10, align="center"),
            Row(FixedLabel("Which screen", LABEL_W), self._slot, gap=10, align="center"),
            self.elsewhere,
            Label(SCREEN_HELP, color=T.dim, size=T.size_small), Label(FOCUS_HELP, color=T.dim, size=T.size_small),
            Row(FixedLabel("Keep the mouse out of it", LABEL_W), self.mouse, gap=10, align="center"),
            Label(MOUSE_HELP, color=T.dim, size=T.size_small), gap=4)
        self._inside.visible = self.error.visible = self.touch.visible = False
        self.rows = [self.error, self._inside, self.touch]
        self.tick()

    def tick(self):
        panel = getattr(self._services, "web", None)
        error = "" if panel is not None else self._services.last_error("web")
        self.error.set_text(f"It could not start: {error}" if error else "")
        self.error.set_visible(bool(error))
        self._inside.set_visible(panel is not None)
        self._tick_screen(getattr(panel, "screen", None))
        if panel is None:
            self.qr.set_text("")
            return
        reachable = not panel.address.startswith(HERE_ONLY)
        self.address.set_text(panel.address if reachable else NO_NETWORK)
        set_caption(self.here, panel.here)
        self.code.set_text(panel.code)
        self.qr.set_text(panel.invitation if reachable else "")
        pages = panel.pages
        self.devices.set_text(f"Open on {pages} device{'' if pages == 1 else 's'}" if pages else "")

    # -- the touch screen of this PC ------------------------------------------------------

    def _tick_screen(self, screen):
        self.touch.set_visible(screen is not None)
        if screen is None:
            return
        chosen, names, touch, target = screen.chosen, screen.screens(), screen.touch_names(), screen.target
        if chosen not in ("", NONE, *names):
            names.append(chosen)  # it is not plugged in: it is still the one that was chosen
        self._values = ["", NONE, *names]
        self._offer([AUTOMATIC, NO_SCREEN, *(f"{name} (touch)" if name in touch else name for name in names)], self._values.index(chosen))
        self.elsewhere.set_visible(chosen != NONE and bool(target and touch) and target not in touch)
        set_caption(self.open_button, CLOSE_IT if screen.state else OPEN_IT)
        self.screen_note.set_text({"opening": "Opening\u2026", "open": "Open"}.get(screen.state) or screen.error
                                  or ("" if chosen not in ("", NONE) else target or "No touch screen was found"))
        self.mouse.set_value(screen.mouse_out)

    def _offer(self, names, index):
        if names == self.names:
            self.choice.set_index(index)
            return
        self.names, before = names, self.choice
        self.choice = Segmented(names, index, on_change=self._picked)
        self._slot.remove(before)
        self._slot.add(self.choice)
        if self._slot.surface is not None:  # add() lays nothing out
            self._slot.surface.relayout()
            self._slot.surface.invalidate()

    def _screen(self):
        return getattr(getattr(self._services, "web", None), "screen", None)

    def _picked(self, index):
        screen = self._screen()
        if screen is None or not 0 <= index < len(self.names):
            return
        was_open = bool(screen.state)
        self._config.set("web.screen", self._values[index])
        if was_open:
            screen.close()
            if self._values[index] != NONE:
                screen.open()
        self.tick()

    def _browse(self):
        self._browse_to(self.here.text)

    def _open_or_close(self):
        screen = self._screen()
        if screen is not None:
            (screen.close if screen.state else screen.open)()
            self.tick()

    def _mouse_chosen(self, on):
        self._config.set("web.mouse_out", bool(on))

    def _renew(self):
        panel = getattr(self._services, "web", None)
        if panel is not None and self._confirm(ASK_TITLE, ASK):
            panel.renew_code()
            self.tick()
