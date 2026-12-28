"""What SETTINGS shows of the web panel while it runs: the way in.

The address, the code of four digits, the QR code that has both, and NEW CODE. Its
switch and the rest of its settings are ordinary rows of the page; these are no keys
of the config: they are read from the part itself (helpers.web.panel.WebPanel, which
AppServices gives as `web`), again at each tick, for the PC may change its network.
"""

import segno
from wxhud import Button, Label
from wxhud.layout import Column, Row
from wxhud.theme import DEFAULT_THEME as T
from wxhud.widget import Widget

from .hud_parts import FixedLabel

LABEL_W = 190
NO_NETWORK = "This PC is on no network"
NOT_ENCRYPTED = "Not encrypted: for your network at home, not for a public one."
SCAN = "Scan it with the phone, or type the address and the code."
ASK_TITLE, ASK = "New code", "Every device will need the new code."
HERE_ONLY = "http://127.0.0.1"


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
    message)` asks before NEW CODE, which puts every device out."""

    def __init__(self, services, confirm):
        self._services, self._confirm = services, confirm
        self.address, self.code = Label("", weight=700), Label("", weight=700)
        self.devices = Label("", color=T.dim)
        self.new_code = Button("NEW CODE", on_click=self._renew)
        self.qr = QrCode()
        self.error = Label("", color=T.red, size=T.size_small)
        self._inside = Column(
            Row(FixedLabel("Address", LABEL_W), self.address, gap=10, align="center"),
            Row(FixedLabel("Code", LABEL_W), self.code, self.new_code, self.devices, gap=10, align="center"),
            Row(FixedLabel("", LABEL_W), self.qr, gap=10),
            Label(SCAN, color=T.dim, size=T.size_small),
            Label(NOT_ENCRYPTED, color=T.dim, size=T.size_small), gap=4)
        self._inside.visible = self.error.visible = False
        self.rows = [self.error, self._inside]
        self.tick()

    def tick(self):
        panel = getattr(self._services, "web", None)
        error = "" if panel is not None else self._services.last_error("web")
        self.error.set_text(f"It could not start: {error}" if error else "")
        self.error.set_visible(bool(error))
        self._inside.set_visible(panel is not None)
        if panel is None:
            self.qr.set_text("")
            return
        reachable = not panel.address.startswith(HERE_ONLY)
        self.address.set_text(panel.address if reachable else NO_NETWORK)
        self.code.set_text(panel.code)
        self.qr.set_text(panel.invitation if reachable else "")
        pages = panel.pages
        self.devices.set_text(f"Open on {pages} device{'' if pages == 1 else 's'}" if pages else "")

    def _renew(self):
        panel = getattr(self._services, "web", None)
        if panel is not None and self._confirm(ASK_TITLE, ASK):
            panel.renew_code()
            self.tick()
