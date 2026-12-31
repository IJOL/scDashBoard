"""The app's window: STATUS, GROUPS, ACTIONS, SETTINGS and CAPTURES in a
wxhud HudFrame, and the tray icon.

MainWindow is a plain object around the HudFrame, so it is called the way
the old frame was: Show() and Close(). Close() only hides the window to
the tray, and the first time a balloon says the app is still running; the
✕ and Alt+F4 reach it. An update is no hide (2026-12-26, review 329): the
app must end, whole, for the updater copy to swap the exe, so the updater
calls quit() instead of Close(): a hide would go to the tray and say, in a
balloon, that the app is still running while it closed to be updated.
quit() closes everything, once: the tray's Quit calls it, the updater
calls it before the exe is swapped, gui.py calls it again after the main
loop returns, and so does the end of the Windows session. A log off or a
shut down is never refused: wx would ask the window to close first, which
the tray-hiding close would refuse.

The window also tells what the game setup did (zero setup, 2026-12-25): the
game's telemetry switched on, or not, in a tray balloon, since the window
starts hidden; a folder it learned shows in SETTINGS and in the subtitle, and
the telemetry passphrase in SETTINGS.

One 250 ms timer drives the pages: STATUS refreshes, CAPTURES updates its
recording line, ACTIONS watches for a capture that starts and drops old
answers, and the title dot follows STATUS's chrome_state(). The window's
place and size are kept in the hidden key ui.window, as a GetRect (four
ints).
"""

import logging
import webbrowser

import wx
from wxhud import HudFrame, MenuItem, Tabs, TrayIcon
from wxhud import confirm as hud_confirm

from ..core.app_services import SWITCH_KEYS
from ..core.channels import GAME_SETUP_CHANNEL
from ..core.game_env import GameEnvironment
from ..overlay.chat_box import Desktop
from ..overlay.state import mode_short
from ..core.paths import resource_dir
from .actions_page import ActionsPage
from .captures_page import CapturesPage
from .groups_page import GroupsPage
from .settings_page import SettingsPage
from .status_page import StatusPage
from .view_text import change_text, setup_balloon, version_label

log = logging.getLogger(__name__)

TITLE = "SCDASHBOARD"
TOOLTIP = "scDashBoard"
SIZE = (820, 640)
MIN_SIZE = (560, 420)
TICK_MS = 250
GROUPS_TAB, ACTIONS_TAB, SETTINGS_TAB, CAPTURES_TAB = 1, 2, 3, 4
SUBTITLE_EVERY = 20  # ticks: the install in use is looked up every 5 s
GEOMETRY_KEY = "ui.window"
WEB_TITLE = "Web panel"
PAGE = "https://github.com/IJOL/scDashBoard"
ABOUT = """scDashBoard {version}

A companion for Star Citizen, by IJOL.
The web panel is the work of gutiforall.

An unofficial fan project, not affiliated with
nor endorsed by Cloud Imperium Games."""
BALLOON_TITLE = "scDashBoard"
BALLOON_TEXT = "scDashBoard is still running in the tray. Quit from its menu to end it."


def _app_icon():
    path = resource_dir() / "assets" / "scDashBoard.ico"
    if path.is_file():
        return wx.Icon(str(path), wx.BITMAP_TYPE_ICO)
    return wx.Icon()


class MainWindow:
    """The window and the tray. `tray_factory(tooltip, items, on_activate)`
    builds the tray icon (default: wxhud's TrayIcon). `changes` are the commits
    since the version before (version.COMMIT_MESSAGES), for the About."""

    def __init__(self, bus, config, services, captures, version: str, tray_factory=None, desktop=None, browse=webbrowser.open, changes=()):
        self._bus = bus
        self._config = config
        self._services = services
        self._captures = captures
        self._version = version
        self._changes = [change_text(commit) for commit in changes]
        self._environment = GameEnvironment(config)
        self._balloon_shown = False
        self._quitted = False
        self.check_for_updates = None  # gui.py puts here who looks for them
        self._desktop, self._browse = desktop or Desktop(), browse
        self._had_the_keys = None  # the window that was in front before this one was asked for
        self._ticks = 0
        self._install = self._install_in_use()

        self.status = StatusPage(bus, config, services, captures)
        # the member row's name until the bridge's heartbeat brings the telemetry handle
        self.groups = GroupsPage(bus, config, services, handle=lambda: config.get("realtime.username", "") or "",
                                 confirm=self._confirm_join, shard=lambda: self.status.my_shard)
        self.actions = ActionsPage(bus, config, services, captures, confirm=self._confirm_send)
        self.settings = SettingsPage(config, services, version, confirm=self._confirm_code)
        self.captures_page = CapturesPage(bus, captures, confirm=self._confirm)
        self.tabs = Tabs([("Status", self.status.widget), ("Groups", self.groups.widget),
                          ("Actions", self.actions.widget), ("Settings", self.settings.widget),
                          ("Captures", self.captures_page.widget)],
                         on_change=self._tab_changed)
        self.frame = HudFrame(TITLE, self.tabs, subtitle=self._subtitle(), size=SIZE, min_size=MIN_SIZE,
                              geometry=self._saved_geometry(), on_geometry=self._save_geometry,
                              on_close=self.Close)
        icon = _app_icon()
        if icon.IsOk():
            self.frame.SetIcon(icon)
        self.frame.Bind(wx.EVT_CLOSE, self._on_close_event)
        app = wx.GetApp()
        if app is not None:
            # the window Windows' session end reaches (wx closes the top window)
            app.SetTopWindow(self.frame)
            self._session_handlers = (self._on_query_end_session, self._on_end_session)
            app.Bind(wx.EVT_QUERY_END_SESSION, self._session_handlers[0])
            app.Bind(wx.EVT_END_SESSION, self._session_handlers[1])
        self.timer = wx.Timer(self.frame)
        self.frame.Bind(wx.EVT_TIMER, self.tick, self.timer)
        self.timer.Start(TICK_MS)
        self.tray = (tray_factory or TrayIcon)(TOOLTIP, self.menu_items, on_activate=self.Show)
        self.tray.show(icon)
        self._setup_subscription = bus.subscribe(
            GAME_SETUP_CHANNEL, lambda message: wx.CallAfter(self._on_game_setup, message.content))

    # -- showing and hiding -------------------------------------------------------------------

    def Show(self):  # noqa: N802 - gui.py calls it as it called the old frame's Show()
        if self._quitted:
            return
        frame = self.frame
        if not frame.IsShown():
            self._tab_changed(self.tabs.index)  # read again: the tray's menu may have changed a value
        if frame.IsIconized():
            frame.Iconize(False)
        frame.bring_into_sight()  # a monitor may have gone since it was hidden
        frame.Show(True)
        frame.Raise()

    def reset_place(self):
        """From the tray: the window at its first size, in the middle of the primary monitor.
        On a monitor that is off Windows still counts it as in sight (2026-12-30)."""
        if self._quitted:
            return
        self.Show()
        self.frame.reset_place()
        self._save_final_geometry()

    def toggle(self):
        """The window's key (helpers.core.hotkeys): over the game and with the keyboard, or away
        when it is there already, and the keyboard back to whoever had it."""
        if self._quitted:
            return
        frame, front = self.frame, self._desktop.foreground()
        if frame.IsShown() and not frame.IsIconized() and front == frame.GetHandle():
            self.Close()
            self._desktop.give(self._had_the_keys)
            return
        self._had_the_keys = front
        self.Show()
        self._desktop.give(frame.GetHandle())  # Raise() alone leaves it blinking in the taskbar: the game is in front

    def toggle_overlay(self):
        """The overlay's key: the same switch as in the tray's menu."""
        if not self._quitted:
            self._services.set_enabled("overlay", not self._services.running("overlay"))

    def save_spot(self):
        """The key that saves where one is on a planet (2026-12-30, user)."""
        if not self._quitted:
            self._services.spots.save()

    def locate(self):
        """The key of Locate me: where one is now, for the map and the way back to a saved spot."""
        if not self._quitted:
            self._services.spots.ask()

    def toggle_panel(self):
        """The web panel's key: open on the screen that was chosen for it, or closed; with none, in the
        browser. Switched on first when it is off."""
        if self._quitted:
            return
        started = not self._services.running("web")
        if started:
            self._services.set_enabled("web", True)  # it opens by itself where it has a screen
        panel = self._services.web
        if panel is None:
            self.tray.balloon(WEB_TITLE, f"It could not start: {self._services.last_error('web')}")
        elif panel.screen.state and not started:
            panel.screen.close()
        elif panel.screen.has_a_place:
            panel.screen.open()
        else:
            self._browse(panel.here)

    def Close(self):  # noqa: N802 - the ✕ and Alt+F4 reach it; an update calls quit() instead (329)
        """Hide to the tray; the app keeps running. An edited field commits
        first, and the first close of the run says so in a balloon."""
        if self._quitted:
            return
        self.frame.window.surface.focus(None)  # an edited field commits before the hide
        self.frame.Hide()
        if not self._balloon_shown:
            self._balloon_shown = True
            self.tray.balloon(BALLOON_TITLE, BALLOON_TEXT)

    def _on_close_event(self, event):
        """wx's close (Alt+F4, frame.Close()): hide to the tray like the ✕;
        a close the app may not refuse quits instead."""
        if event.CanVeto() and not self._quitted:
            event.Veto()
            self.Close()
        else:
            self.quit()

    def _on_query_end_session(self, event):
        """Windows asks whether the session may end: never refuse. Not passed
        on (no Skip): wx's default would close the window, which hides to the
        tray and so would refuse the log off."""

    def _on_end_session(self, event):
        """The session ends: everything closes now, and the main loop ends so
        gui.py finishes the way it always does. Not passed on (no Skip):
        wx's default would call exit() at once, in the middle of it all."""
        self.quit()

    # -- the tick -----------------------------------------------------------------------------

    def tick(self, _event=None):
        """250 ms: STATUS refreshes, CAPTURES its recording line, ACTIONS its
        capture watch, SETTINGS follows the overlay's buttons, the title dot
        follows STATUS; every 5 s the subtitle reads the install again."""
        if self._quitted:
            return
        self.status.refresh()
        on_screen = self.frame.IsShown() and not self.frame.IsIconized()  # the tray or the taskbar: no polling
        self.groups.tick(visible=on_screen and self.tabs.index == GROUPS_TAB)
        self.actions.tick()  # always, shown or not: it notices a capture that starts
        self.settings.tick(visible=on_screen and self.tabs.index == SETTINGS_TAB)
        self.captures_page.refresh()
        self.frame.chrome.set_status(self.status.chrome_state())
        self._ticks += 1
        if self._ticks % SUBTITLE_EVERY == 0:
            self._install = self._install_in_use()
        self.frame.chrome.set_subtitle(self._subtitle())  # nothing repaints when it is the same

    def _install_in_use(self):
        active = self._environment.active()
        return active[0] if active else "no game install"

    def _subtitle(self):
        """v<version> · <install> · <where the player is: PU, AC, MENU>; the
        version gets one v, whether or not it already starts with one."""
        parts = [version_label(self._version), self._install]
        short = mode_short(self.status.game_mode)
        if short:
            parts.append(short)
        return " \u00b7 ".join(parts)

    def _on_game_setup(self, notice):
        """What helpers.services.game_setup found or did, on the wx main thread."""
        if self._quitted:  # a hop queued before quit() lands after it
            return
        self._install = self._install_in_use()
        self.frame.chrome.set_subtitle(self._subtitle())
        self.settings.refresh()
        balloon = setup_balloon(notice)
        if balloon is not None:
            self.tray.balloon(*balloon)

    def _tab_changed(self, index):
        if index == GROUPS_TAB:
            self.groups.show()
        elif index == SETTINGS_TAB:
            self.settings.refresh()  # the tray, the overlay or the group may have changed a value
        elif index == CAPTURES_TAB:
            self.captures_page.refresh_list()

    # -- the tray -----------------------------------------------------------------------------

    def menu_items(self):
        """The tray menu, built fresh each time it opens."""
        overlay_on = bool(self._config.get(SWITCH_KEYS["overlay"], True))
        web_on = bool(self._config.get(SWITCH_KEYS["web"], False))
        recording = bool(self._captures.recording)
        playing = bool(self._captures.playing)
        return [
            MenuItem("Show window", self.Show),
            MenuItem("Reset window position", self.reset_place),
            None,
            MenuItem("Overlay", lambda: self._services.set_enabled("overlay", not overlay_on), checked=overlay_on),
            MenuItem("Web panel", lambda: self._switch_web(not web_on), checked=web_on),
            MenuItem("Stop recording" if recording else "Record", self.captures_page.toggle_record,
                     enabled=not playing),
            None,
            MenuItem("Check for updates", lambda: self.check_for_updates(), enabled=self.check_for_updates is not None),
            MenuItem("About", self._about),
            None,
            MenuItem("Quit", self.quit),
        ]

    def tell(self, title, text):
        """A few words from the tray, with the window there or not."""
        if not self._quitted:
            self.tray.balloon(title, text)

    def _about(self):
        if hud_confirm(self.frame, "About scDashBoard", ABOUT.format(version=version_label(self._version)), ok="GITHUB", cancel="CLOSE",
                       details=("Recent changes", self._changes) if self._changes else None):
            webbrowser.open(PAGE)

    def _switch_web(self, on):
        """The web panel from the tray (2026-12-28, user). Nothing else on the screen would say
        where it is, or that it could not start; the code is not told, for others may be looking."""
        self._services.set_enabled("web", on)
        if not on:
            return
        panel = self._services.web
        if panel is not None:
            self.tray.balloon(WEB_TITLE, f"{panel.address}\nThe code is in SETTINGS.")
        else:
            self.tray.balloon(WEB_TITLE, f"It could not start: {self._services.last_error('web')}")

    def _confirm(self, title, message):
        return hud_confirm(self.frame, title, message, ok="Delete", danger=True)

    def _confirm_code(self, title, message):
        return hud_confirm(self.frame, title, message, ok="NEW CODE", cancel="CANCEL")

    def _confirm_send(self, title, message):
        return hud_confirm(self.frame, title, message, ok="Send", danger=True)

    def _confirm_join(self, title, message):
        return hud_confirm(self.frame, title, message, ok="ACCEPT AND JOIN", cancel="CANCEL")

    # -- the geometry -------------------------------------------------------------------------

    def _saved_geometry(self):
        """ui.window as a GetRect, or None when it is not four whole numbers."""
        raw = self._config.get(GEOMETRY_KEY)
        if not isinstance(raw, (list, tuple)) or len(raw) != 4 or any(isinstance(v, bool) for v in raw):
            return None
        try:
            return tuple(int(v) for v in raw)
        except (TypeError, ValueError, OverflowError):
            return None

    def _save_geometry(self, rect):
        self._config.set(GEOMETRY_KEY, [int(v) for v in rect])

    def _save_final_geometry(self):
        if self.frame.IsIconized():
            return  # an iconized frame's rect is the icon's: keep the last one saved
        rect = self.frame.GetRect()
        self._save_geometry((rect.x, rect.y, rect.width, rect.height))

    # -- quitting -----------------------------------------------------------------------------

    def quit(self):
        """Close everything, once, in this order: an edited field commits,
        the geometry is saved, the pages close, then the services, the
        captures, the tray icon and the frame, and the main loop ends. A step
        that fails is logged and the rest still run."""
        if self._quitted:
            return
        self._quitted = True
        self.timer.Stop()
        for name, step in (
            ("game setup", lambda: self._bus.unsubscribe(self._setup_subscription)),
            ("commit", lambda: self.frame.window.surface.focus(None)),
            ("geometry", self._save_final_geometry),
            ("status page", self.status.close),
            ("groups page", self.groups.close),
            ("actions page", self.actions.close),
            ("settings page", self.settings.close),
            ("captures page", self.captures_page.close),
            ("services", self._services.close),
            ("captures", self._captures.close),
            ("tray", self.tray.destroy),
            ("frame", self.frame.Destroy),
        ):
            try:
                step()
            except Exception:  # one part must not keep the rest running
                log.exception("quitting: the %s step failed", name)
        app = wx.GetApp()
        if app is not None:
            handlers = getattr(self, "_session_handlers", None)
            if handlers is not None:
                app.Unbind(wx.EVT_QUERY_END_SESSION, handler=handlers[0])
                app.Unbind(wx.EVT_END_SESSION, handler=handlers[1])
            app.ExitMainLoop()
