"""The SETTINGS page: the tab generated from the template and the schema.

Every template setting gets the control its kind asks for, in the section of
its template group, the rare ones under ADVANCED (settings_model and
settings_schema decide all of that). The user never edits config.json by
hand.

The Start with Windows switch is the one row that is no key of the config:
it lives in Windows' Run key through helpers.core.autostart, never in
config.json, and from source it is disabled and says why.

A change is saved at once through the config and applied live. A switch
goes through AppServices.set_enabled, which saves it and starts or stops the
part. Any other key restarts the part that reads it when that part runs:
overlay, group, Game.log or telemetry, and both telemetry and Game.log for a
game key. Text fields save on Enter or focus loss, never per keystroke.

A value parse_value refuses is not saved. Its error shows under the field,
and Escape or focus loss brings the saved value back: Escape also hides the
error, focus loss keeps it to say why the text went back. A setting the
group decides is shown with a lock, never edited.

GROUP (REALTIME) starts with PASTE CONNECTION: it reads the two lines the
group posts on Discord (the server's address and its key) from the clipboard,
saves both or neither, and switches the group on with them. COPY CONNECTION
beside it does the reverse: this PC's saved address and key, as the same two
lines, onto the clipboard to share them.
"""

import json
import logging
from dataclasses import dataclass, replace

from wxhud import Button, Label, Note, PathField, Section, Segmented, TextField, Toggle
from wxhud.clipboard import SystemClipboard
from wxhud.layout import Column, Row
from wxhud.scroll import ScrollView
from wxhud.theme import DEFAULT_THEME as T

from ..core.app_services import SWITCH_KEYS
from ..core.autostart import this_app
from ..core.config_utils import TEMPLATE_PATH
from ..core.hotkeys import MOUSE_KEYS, OTHERS, combination_of, words as key_words
from ..realtime.connection import ConnectionTextError, KEY_KEY, URL_KEY, parse_connection
from .hud_parts import FixedLabel, LockGlyph, set_caption
from .settings_model import build_sections, environment_choices, parse_value
from .settings_schema import APPLICATION, GROUP, KEYS as KEYS_SECTION, WEB_PANEL
from .view_text import version_label
from .web_section import WebSection

log = logging.getLogger(__name__)

LABEL_W = 190
LOCKED_HELP = "Set for the whole group"
SAVED = "\u2713 saved"
COPIED = "\u2713 copied"
READS = ("Reads the game's telemetry on this PC, its Game.log, the planets and places of its files and what",
         "its /showlocation leaves on the clipboard; sends the game only the actions you click, here or on",
         "the web panel, and /showlocation in its chat when you press Locate me there.")
# All of player_state_payload, in words. A label is one line, and these and the ones above are
# whole in the smallest window too: what is read and what goes out must be seen.
SENDS = ("Sends to the group, only while the group switch is on: what you write in the chat and where",
         "you call to meet; your name, status, health, mission, its place, location, shard and tags; your",
         "ship, its shields, hull, speed, flight mode, boost, countermeasures and alarms; and without a",
         "ship of your own, the air, your oxygen, injuries, EVA and your seat.")
SENTENCE_GAP = -5  # a label is as tall as a row: the lines of one sentence go closer
AUTOSTART_LABEL = "Start with Windows"
AUTOSTART_HELP = "With your Windows session, in the tray next to the clock."
AUTOSTART_SOURCE_HELP = "Only the packaged exe can start with Windows."
AUTOSTART_REFUSED = "Windows did not allow it."
PASTE_LABEL = "PASTE CONNECTION"
COPY_LABEL = "COPY CONNECTION"
PASTE_HELP = ("PASTE CONNECTION reads the two lines the group posts (the server, then the key); "
              "COPY CONNECTION puts this PC's two lines on the clipboard to share them.")
NOTHING_TO_COPY = "there is no server and key to copy yet"
NO_URL_TO_COPY = "there is no server to copy yet"
NO_KEY_TO_COPY = "there is no key to copy yet"
GROUP_SWITCH = "realtime.enabled"
SWITCH_PARTS = {key: part for part, key in SWITCH_KEYS.items()}
# The parts a key's template group restarts when they run; a key of its own wins.
RESTARTS = {
    "telemetry.auto_enable": (),  # the next lookup of the game setup reads these two; the stream goes on
    "telemetry.passphrase": (),
    "telemetry.money": (),  # read at each frame
    "overlay.mode": (),  # the overlay reads these as it draws; a restart would lose its mission
    "overlay.zoom": (),
    "overlay.compact": (),
    "overlay.chat_key": (),
    "overlay.orders_key": (),
    "overlay.map_key": (),
    "overlay.map": (),
    "overlay.point": (),
    "overlay": ("overlay",),
    "web.actions": (),  # read at each press
    "web.screen": (),   # the touch screen reads these two by itself
    "web.mouse_out": (),
    "web": ("web",),
    "realtime": ("realtime",),
    "gamelog": ("gamelog",),
    "telemetry": ("telemetry",),
    "game": ("telemetry", "gamelog"),
    "keys": (),  # looked at each time
}


# The keys that cannot be the same one, and whose each is.
KEYS = {**dict(zip(OTHERS, ("chat", "orders", "map"))), "keys.window": "window's", "keys.overlay": "overlay's", "keys.panel": "web panel's",
        "keys.save_spot": "saved spots'", "keys.locate": "locate me"}
KEYS_HELP = "Click one and press the keys that you want. They work in the game too, and it hears them: choose some that do nothing there."
PRESS_THEM = "PRESS THE KEYS\u2026 (ESC: AS IT WAS)"
NO_KEYS = "NONE"


# What the overlay's own buttons change: SETTINGS follows them while it is on the screen.
FOLLOWED = ("overlay.zoom", "overlay.mode", "overlay.compact", "web.enabled")  # the last one, from the tray


@dataclass
class SettingRow:
    """One setting on the page: its control (a Label when it is locked), the
    error line under it, the saved note beside it and the row's widget."""
    key: str
    control: object
    error: Label
    note: Note
    widget: object


class _SettingField(TextField):
    """A TextField whose commits go through the page's check. A refused value
    stays on screen until Escape or focus loss, which bring the saved value
    back. It is the extension wxhud's own rename field uses: on_key and
    on_focus overridden, the field's commit rules kept."""

    def __init__(self, text, on_commit, on_revert, masked=False):
        super().__init__(text, on_commit=on_commit, masked=masked)
        self.saved = text
        self._on_revert = on_revert

    def on_key(self, event):
        if event.key == "escape" and self.is_active():
            self._revert(escaped=True)
            return True
        return super().on_key(event)

    def on_focus(self, gained):
        super().on_focus(gained)  # losing the focus commits the edit
        if not gained and self.text != self.saved:
            self._revert(escaped=False)  # the commit was refused

    def _revert(self, escaped):
        if self.text != self.saved or self.committed != self.saved:
            self.set_text(self.saved)
        self._on_revert(escaped)


class KeyField(Row):
    """A combination of keys: a button that says it and, clicked, waits for another; and NONE."""

    def __init__(self, value, hotkeys, on_value):
        self.value, self.waiting = value, False
        self._hotkeys, self._on_value = hotkeys, on_value
        self.button = Button(self._words(), on_click=self._ask)
        self.none = Button(NO_KEYS, on_click=self._take_away, small=True)
        super().__init__(self.button, self.none, gap=8, align="center")

    def _words(self):
        return key_words(self.value).upper() or NO_KEYS

    def set_value(self, value):
        self.value = value
        if not self.waiting:
            set_caption(self.button, self._words())
        self.none.set_visible(bool(value))

    def _ask(self):
        if self.waiting:
            self.forget()
        elif self._hotkeys is not None:
            self.waiting = True
            set_caption(self.button, PRESS_THEM)
            self._hotkeys.record(self._pressed)

    def forget(self):
        """As it was: it was clicked again, or SETTINGS is not on the screen any more."""
        if self.waiting:
            self._hotkeys.forget()
            self._pressed(None)

    def _pressed(self, combination):
        self.waiting = False
        set_caption(self.button, self._words())
        if combination is not None:
            self._on_value(combination)

    def _take_away(self):
        self.forget()
        self._on_value("")


def _load_template():
    try:
        with open(TEMPLATE_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        log.exception("could not read %s", TEMPLATE_PATH)
        return {}


def _display(value) -> str:
    """A value as a field shows it."""
    if value is None:
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value)
    return str(value)


def _options(field) -> list:
    """What a choice's segments say."""
    return [f"{choice}{field.unit}".upper() for choice in field.choices]


def _index(choices, value):
    """The choice that matches the value (any case), or 0 (AUTO)."""
    wanted = str(value or "").lower()
    for i, choice in enumerate(choices):
        if str(choice).lower() == wanted or choice == value:  # 3.0 is the same as 3
            return i
    return 0


class SettingsPage:
    """The SETTINGS tab. `widget` is its wxhud root (a ScrollView); the window
    calls refresh() when the tab is shown or the group's settings arrive, and
    close() when the app quits. `choose_folder(current) -> str | None` picks
    an install folder (None: the PathField's own folder dialog). `clipboard`
    is anything with get_text() (default: the system clipboard). `autostart`
    is the Start with Windows switch (default: this app's own). `confirm(title,
    message)` asks before the web panel's NEW CODE; without one the answer is no."""

    def __init__(self, config, services, version: str, choose_folder=None, template=None, clipboard=None,
                 autostart=None, confirm=lambda _title, _message: False):
        self._config = config
        self._services = services
        self._version = version
        self._choose = choose_folder
        self._clipboard = clipboard if clipboard is not None else SystemClipboard()
        self._template = template if template is not None else _load_template()
        self._autostart = autostart if autostart is not None else this_app()
        self._closed = False
        self._last_note = None
        self._settings = {}            # key -> the Setting shown
        self._environment_slot = None  # the Row holding game.environment's Segmented
        self.rows = {}
        self.sections = {}
        self.web = WebSection(services, confirm, config)  # the way in, under its switch
        blocks = []
        for group in build_sections(self._template, self._values()):
            plain = [self._row(setting) for setting in group.settings]
            advanced = [self._row(setting) for setting in group.advanced]
            if group.title == APPLICATION:
                plain = self._application_rows() + plain
            elif group.title == KEYS_SECTION:
                plain = [Label(KEYS_HELP, color=T.dim, size=T.size_small)] + plain
            elif group.title == GROUP:
                plain = [self._paste_row()] + plain
            elif group.title == WEB_PANEL:
                plain = plain[:1] + self.web.rows + plain[1:]
            block = Section(group.title, *plain, advanced=advanced)
            self.sections[group.title] = block
            blocks.append(block)
        self.widget = ScrollView(Column(*blocks, padding=12, gap=10))

    # -- building ------------------------------------------------------------------------

    def _values(self):
        """config.all() (nested), with the group's shared layer on top: all()
        does not hold it, and a dotted key wins in build_sections' lookup."""
        values = self._config.all()
        shared = getattr(self._config, "shared_values", None)
        if callable(shared):
            values.update(shared())
        return values

    def _application_rows(self):
        return [Label(f"scDashBoard {version_label(self._version)}", weight=700),
                Column(*(Label(line, color=T.dim) for line in READS), gap=SENTENCE_GAP),
                Column(*(Label(line, color=T.dim) for line in SENDS), gap=SENTENCE_GAP),
                self._autostart_row()]

    def _autostart_row(self):
        """The Start with Windows switch, after the lines that say what
        the app reads and sends. It is no key of the config — it lives in
        Windows' Run key through helpers.core.autostart — so it is no row of
        self.rows either; from source the switch is disabled and says why."""
        available = self._autostart.available
        control = Toggle(self._autostart.on(), on_change=self._autostart_chosen)
        if not available:
            control.enabled = False  # from source there is no exe to start
        error = Label("", color=T.red, size=T.size_small)
        error.visible = False
        note = Note("")
        widget = Column(Row(FixedLabel(AUTOSTART_LABEL, LABEL_W), control, note, gap=10, align="center"),
                        Label(AUTOSTART_HELP if available else AUTOSTART_SOURCE_HELP,
                              color=T.dim, size=T.size_small),
                        error, gap=2)
        self.autostart_row = SettingRow("autostart", control, error, note, widget)
        return widget

    def _paste_row(self):
        """PASTE CONNECTION and COPY CONNECTION, their shared note, help line
        and error line, laid out like a setting row."""
        self.paste_button = Button(PASTE_LABEL, on_click=self._paste_connection, kind="primary")
        self.copy_button = Button(COPY_LABEL, on_click=self._copy_connection)
        self.paste_note = Note("")
        self.paste_error = Label("", color=T.red, size=T.size_small)
        self.paste_error.visible = False
        return Column(Row(self.paste_button, self.copy_button, self.paste_note, gap=10, align="center"),
                      Label(PASTE_HELP, color=T.dim, size=T.size_small), self.paste_error, gap=2)

    def _row(self, setting):
        key = setting.key
        self._settings[key] = setting
        label = FixedLabel(setting.field.label, LABEL_W)
        error = Label("", color=T.red, size=T.size_small)
        error.visible = False
        note = Note("")
        if setting.locked:
            control = Label(_display(setting.value), color=T.dim)
            control.flex = 1
            line = Row(label, LockGlyph(), control, gap=8, align="center")
            help_text = LOCKED_HELP
        else:
            control = self._control(setting)
            holder = control
            if key == "game.environment":
                holder = self._environment_slot = Row(control)
            line = Row(label, holder, note, gap=10, align="center")
            help_text = setting.field.help
        children = [line]
        if help_text:
            children.append(Label(help_text, color=T.dim, size=T.size_small))
        children.append(error)
        widget = Column(*children, gap=2)
        self.rows[key] = SettingRow(key, control, error, note, widget)
        return widget

    def _control(self, setting):
        key, kind, value = setting.key, setting.field.kind, setting.value
        if kind == "bool":
            return Toggle(bool(value), on_change=lambda on, key=key: self._chosen(key, on))
        if kind == "choice":
            return self._segmented(setting)
        if kind == "key":
            return KeyField(_display(value), getattr(self._services, "hotkeys", None), lambda combination, key=key: self._typed(key, combination))
        if kind == "path":
            control = PathField(_display(value), on_commit=lambda text, key=key: self._typed(key, text),
                                choose=self._choose)
        else:
            control = _SettingField(_display(value), on_commit=lambda text, key=key: self._typed(key, text),
                                    on_revert=lambda escaped, key=key: self._reverted(key, escaped),
                                    masked=kind == "secret")
        control.flex = 1
        return control

    def _segmented(self, setting):
        return Segmented(_options(setting.field), _index(setting.field.choices, setting.value),
                         on_change=lambda index, key=setting.key: self._picked(key, index))

    # -- changes -----------------------------------------------------------------------------

    def _chosen(self, key, value):
        """A toggle flipped: saved at once."""
        ok, parsed, message = parse_value(self._settings[key], value)
        taken = self._taken(key, parsed)
        if ok and taken:
            ok, message = False, f"The {taken} key uses it."
            self.rows[key].control.set_index(_index(self._settings[key].field.choices, self._settings[key].value))
        if ok:
            self._save(key, parsed)
            self._forget_taken(key)
        else:
            self._show_error(key, message)

    def _taken(self, key, value) -> str:
        """Whose the keys of `value` are already, or "" when they are nobody's."""
        wanted = combination_of(key, value) if key in KEYS else ""
        if not wanted:
            return ""
        if wanted == MOUSE_KEYS:
            return "mouse's"
        return next((whose for other, whose in KEYS.items() if other != key and combination_of(other, self._settings[other].value) == wanted), "")

    def _forget_taken(self, key):
        """What was said of the others may have been about this one."""
        for other in KEYS if key in KEYS else ():
            if other != key:
                self._hide_error(other)

    def _picked(self, key, index):
        """A segment chosen: saved at once."""
        choices = list(self._settings[key].field.choices)
        if 0 <= index < len(choices):
            self._chosen(key, choices[index])

    def _typed(self, key, text):
        """A text field committed (Enter or focus loss)."""
        ok, parsed, message = parse_value(self._settings[key], text)
        taken = self._taken(key, parsed) if ok else ""
        if not ok or taken:
            self._show_error(key, f"The {taken} key uses it." if taken else message)
            return
        self._save(key, parsed)
        self._forget_taken(key)
        shown = _display(parsed)
        control = self.rows[key].control
        if isinstance(control, KeyField):
            control.set_value(shown)
            return
        if isinstance(control, _SettingField):
            control.saved = shown
        if control_text(control) != shown:
            control.set_text(shown)  # trimmed or normalised: the field shows what was saved

    def _reverted(self, key, escaped):
        if escaped:
            self._hide_error(key)

    def _save(self, key, value):
        setting = self._settings[key]
        setting.value = value
        part = SWITCH_PARTS.get(key)
        if part is not None:
            self._services.set_enabled(part, value)  # saves the switch and applies it
        else:
            self._config.set(key, value)
            self._restart(key)
        self._hide_error(key)
        self._show_saved(key)
        if key.startswith("web."):
            self.web.tick()
        if key.startswith("game.installs."):
            self._sync_environment()

    def _restart(self, key):
        for part in RESTARTS.get(key, RESTARTS.get(key.split(".", 1)[0], ())):
            if self._services.running(part):
                self._services.stop(part)
                self._services.start(part)

    def _paste_connection(self):
        """PASTE CONNECTION: the server and the key from the clipboard, both saved
        or neither, then the group switched on with them (stopped first when
        it ran, so it restarts once). A refusal says why and touches nothing;
        no value ever reaches the log."""
        try:
            url, key = parse_connection(self._clipboard.get_text())
        except ConnectionTextError as exc:
            self._refuse_connection(f"Not saved: {exc}")
            return
        # one write of config.json for both: never a new server with the old key on disk
        self._config.set(URL_KEY, url, save=False)
        self._config.set(KEY_KEY, key)
        for name, value in ((URL_KEY, url), (KEY_KEY, key)):
            self._settings[name].value = value
            control = self.rows[name].control
            if isinstance(control, _SettingField):
                control.saved = value
            if control_text(control) != value:
                control.set_text(value)
            self._hide_error(name)
        if self._services.running("realtime"):
            self._services.stop("realtime")
        self._services.set_enabled("realtime", True)
        self._settings[GROUP_SWITCH].value = True
        switch = self.rows[GROUP_SWITCH].control
        if isinstance(switch, Toggle):
            switch.set_value(True)
        self.paste_error.set_text("")
        self.paste_error.set_visible(False)
        self._show_note(self.paste_note)
        log.info("realtime: group connection pasted")

    def _copy_connection(self):
        """COPY CONNECTION: this PC's saved server and key, as the two lines
        PASTE CONNECTION reads, onto the clipboard. Saves nothing; no value
        is logged."""
        url, key = ((self._config.get(name, "") or "").strip() for name in (URL_KEY, KEY_KEY))
        url = url.rstrip("/")
        if not url or not key:
            reason = NOTHING_TO_COPY if not (url or key) else (NO_URL_TO_COPY if not url else NO_KEY_TO_COPY)
            self._refuse_connection(f"Not copied: {reason}")
            return
        self._clipboard.set_text(f"{url}\n{key}")
        self.paste_error.set_text("")
        self.paste_error.set_visible(False)
        self._show_note(self.paste_note, COPIED)
        log.info("realtime: group connection copied")

    def _refuse_connection(self, message):
        """The connection row's refusal: the reason under the buttons, and
        no earlier note beside them to contradict it."""
        self.paste_error.set_text(message)
        self.paste_error.set_visible(True)
        self.paste_note.hide()
        if self._last_note is self.paste_note:
            self._last_note = None

    def _show_saved(self, key):
        self._show_note(self.rows[key].note)

    def _show_note(self, note, text=SAVED):
        if self._last_note is not None and self._last_note is not note:
            self._last_note.hide()
        note.show(text)
        self._last_note = note

    def _show_error(self, key, message):
        error = self.rows[key].error
        error.set_text(f"Not saved: {message}")  # under a field that shows the saved value again
        error.set_visible(True)

    def _hide_error(self, key):
        error = self.rows[key].error
        if error.visible or error.text:
            error.set_text("")
            error.set_visible(False)

    # -- the Start with Windows switch -------------------------------------------------------

    def _autostart_chosen(self, on):
        """The switch flipped: Windows decides what starts with it, and
        nothing of this goes to config.json."""
        try:
            self._autostart.set(on)
        except OSError:
            row = self.autostart_row
            row.control.set_value(not on)  # back to the state Windows kept
            error = row.error
            error.set_text(f"Not saved: {AUTOSTART_REFUSED}")
            error.set_visible(True)
            row.note.hide()  # no earlier note beside the refusal to contradict it
            if self._last_note is row.note:
                self._last_note = None
        else:
            self._hide_autostart_error()
            self._show_note(self.autostart_row.note)

    def _hide_autostart_error(self):
        error = self.autostart_row.error
        if error.visible or error.text:
            error.set_text("")
            error.set_visible(False)

    # -- the environment choices ---------------------------------------------------------------

    def _installs(self):
        return {key.rsplit(".", 1)[1]: setting.value for key, setting in self._settings.items()
                if key.startswith("game.installs.")}

    def _sync_environment(self):
        """The environment choices follow the install folders: when they
        change, the Segmented is rebuilt with them."""
        setting = self._settings.get("game.environment")
        if setting is None:
            return
        choices = tuple(environment_choices(self._installs()))
        if tuple(setting.field.choices) != choices:
            setting.field = replace(setting.field, choices=choices)
        self._show_choice(setting)

    def _show_choice(self, setting):
        row = self.rows[setting.key]
        control = row.control
        if not isinstance(control, Segmented):
            return  # locked: shown as text
        if control.options == _options(setting.field):
            control.set_index(_index(setting.field.choices, setting.value))
            return
        fresh = self._segmented(setting)
        slot = self._environment_slot
        slot.remove(control)
        slot.add(fresh)
        row.control = fresh
        if slot.surface is not None:  # add() lays nothing out: the tree changed
            slot.surface.relayout()
            slot.surface.invalidate()

    # -- refresh and close ---------------------------------------------------------------------

    def refresh(self):
        """Read the values again (another part of the app, the tray or the
        group may have changed them) and show them; a field being edited
        keeps the user's text. Saves nothing."""
        if self._closed:
            return
        for group in build_sections(self._template, self._values()):
            for setting in list(group.settings) + list(group.advanced):
                row = self.rows.get(setting.key)
                if row is None:
                    continue
                self._settings[setting.key] = setting
                self._show_value(row, setting)
        # The Start with Windows switch lives in Windows' Run key, not in the
        # config, so the loop above never reaches it: read Windows again, so a
        # change made outside the app (Windows' own Startup page) shows when
        # SETTINGS is shown. set_value never fires on_change, so nothing is
        # written back to Windows.
        self.autostart_row.control.set_value(self._autostart.on())
        self.web.tick()

    def tick(self, visible: bool):
        """The window's tick: with SETTINGS on the screen, what the overlay's buttons
        have changed shows here too. It saves nothing."""
        if self._closed:
            return
        if not visible:
            for row in self.rows.values():
                if isinstance(row.control, KeyField):
                    row.control.forget()  # nobody sees what it asks for, and the windows' keys would do nothing
            return
        if any(key in self.rows and self._config.get(key) != self._settings[key].value for key in FOLLOWED):
            self.refresh()
        else:
            self.web.tick()

    def _show_value(self, row, setting):
        control = row.control
        shown = _display(setting.value)
        if isinstance(control, Label):  # locked: the value as text
            control.set_text(shown)
        elif isinstance(control, Toggle):
            control.set_value(bool(setting.value))
        elif isinstance(control, Segmented):
            self._show_choice(setting)
        elif isinstance(control, KeyField):
            control.set_value(shown)
        elif isinstance(control, PathField):
            if not control.field.focused and (control.field.text != shown or control.field.committed != shown):
                control.set_text(shown)
        elif isinstance(control, _SettingField):
            control.saved = shown
            if not control.focused and (control.text != shown or control.committed != shown):
                control.set_text(shown)

    def close(self):
        """The page holds no subscription; a second close() does nothing."""
        self._closed = True


def control_text(control):
    """The text a field control shows (a PathField's own field)."""
    if isinstance(control, PathField):
        return control.field.text
    return getattr(control, "text", "")
