"""scDashBoard entry point.

Run with:  python src/gui.py
(src/ must be importable; running this file directly guarantees it.)
"""

import ctypes
import logging
import logging.handlers
import sys
import threading
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from helpers.core.paths import app_dir, is_frozen  # noqa: E402
from helpers.core.single_instance import acquire as acquire_instance  # noqa: E402
from helpers.services.updater import (  # noqa: E402
    UPDATER_EXE,
    cleanup_updater,
    fetch_and_stage,
    find_update,
    look_for_update,
    run_updater_mode,
)

# wxhud is never installed (plan 4, "wxhud on the path"): like src, it goes
# on sys.path when the app runs from source; the frozen exe carries it via
# PyInstaller's --paths (tools/build.py).
if not is_frozen():
    WXHUD_SRC = SRC_DIR.parent / "packages" / "wxhud" / "src"
    if str(WXHUD_SRC) not in sys.path:
        sys.path.insert(0, str(WXHUD_SRC))

log = logging.getLogger("scdashboard")

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging(frozen, log_dir):
    """Log to stderr from source; to a rotating file next to the exe when frozen.

    A windowed exe has no stderr, so without the file every warning (the
    update check, a missing passphrase, errors in wx callbacks) would be
    lost. Returns the log file path when one is used.
    """
    from helpers.realtime.groups import PrivateChannelFilter

    if not frozen:
        logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
        for handler in logging.getLogger().handlers:
            handler.addFilter(PrivateChannelFilter())  # realtime logs channel names at INFO
        return None
    path = Path(log_dir) / "scDashBoard.log"
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    # a private group's channel never reaches the file (realtime logs topics at INFO)
    handler.addFilter(PrivateChannelFilter())
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    threading.excepthook = lambda args: log.error(
        "unhandled exception in thread %s", args.thread.name if args.thread else "?",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    return path


MB_ICONWARNING = 0x30
MB_ICONINFORMATION = 0x40


def _native_message(text, title, icon=MB_ICONINFORMATION):
    """A Windows message box that needs no wx (the updater copy has no app)."""
    ctypes.windll.user32.MessageBoxW(None, text, title, icon)


def _native_warning(text, title):
    _native_message(text, title, MB_ICONWARNING)


def guard_single_instance(acquire=acquire_instance, notify=_native_warning) -> bool:
    """One scDashBoard per Windows session, as in SCLogAnalyzer: a second
    copy tells the player and does not start, since two copies would run
    two telemetry clients and two overlays on top of each other."""
    if acquire():
        return True
    log.warning("another scDashBoard is already running; this one does not start")
    # The window starts hidden: the running copy may show nothing at all
    # (overlay off), so say where it is rather than ask to close it.
    notify("scDashBoard is already running: it lives in the tray, next to the clock.\n"
           "Click its icon to open the window (if you do not see it, look behind the ^ arrow).",
           "scDashBoard")
    return False


def realtime_channel_override(argv) -> str | None:
    """`--realtime-channel <name>`: run realtime on a test channel of its own
    for this run (tools/realtime_tester.py), instead of the group's channel."""
    if "--realtime-channel" not in argv:
        return None
    index = argv.index("--realtime-channel")
    name = argv[index + 1].strip() if index + 1 < len(argv) else ""
    return name if name and not name.startswith("--") else None


def updater_entry(argv, own_exe, notify=_native_message, runner=run_updater_mode) -> int:
    """Run the updater copy; tell the user when the update could not be applied."""
    code = runner(argv, own_exe)
    if code != 0:
        notify("The update was not applied: scDashBoard was still running or its file was locked.\n"
               "The previous version is still in place.", "scDashBoard update")
    return code


def self_test(out_path) -> int:
    """Check, without any window, that the build carries everything the app imports.

    `scDashBoard.exe --self-test <file>` writes "ok <version>" to <file>
    (exit 0), or the import error (exit 1). A windowed exe has no console,
    hence the file. Used after a local build instead of starting the app,
    which would put an overlay on the screen.
    """
    out = Path(out_path)
    try:
        import importlib

        for module in (
            "wx", "grpc", "google.protobuf",
            "sc.game.telemetry.v1.api_pb2", "sc.game.telemetry.v1.api_pb2_grpc",
            "realtime",
            "helpers.core.config_utils", "helpers.core.message_bus", "helpers.services.telemetry_service",
            "helpers.core.app_services", "helpers.ui.view_text", "wxhud", "wxhud.icons",
            "helpers.ui.main_window", "helpers.ui.actions_page", "helpers.overlay.overlay", "helpers.overlay.pvp",
            "helpers.overlay.foot", "helpers.overlay.jump", "helpers.overlay.globe", "helpers.atlas.spots",
            "helpers.overlay.map_view", "helpers.overlay.map_panel", "helpers.overlay.map_hand", "helpers.overlay.flat_map", "helpers.overlay.whereabouts",
            "helpers.atlas.turn", "helpers.services.point_watcher", "helpers.services.meeting",
            "helpers.overlay.orders_line", "helpers.overlay.way_line", "helpers.overlay.system_view", "helpers.overlay.system_panel", "helpers.overlay.chat_box", "helpers.ui.chat_field",
            "helpers.realtime.bridge", "helpers.realtime.orders", "helpers.realtime.clock",
            "helpers.realtime.pace",
            "helpers.atlas.build", "helpers.atlas.picture", "helpers.services.atlas_keeper",
            "helpers.gamelog.service", "helpers.services.updater", "helpers.services.game_setup", "helpers.services.money", "helpers.services.orders_desk",
            "helpers.atlas.drawings", "helpers.web.panel", "helpers.web.server", "helpers.web.touch_screen", "helpers.web.desktop", "helpers.ui.web_section", "segno",
        ):
            importlib.import_module(module)
        from helpers.core import config_utils, paths
        from version import VERSION

        if not config_utils.TEMPLATE_PATH.is_file():
            raise FileNotFoundError(f"bundled template missing: {config_utils.TEMPLATE_PATH}")
        page = paths.resource_dir() / "web" / "panel.html"
        if not page.is_file():
            raise FileNotFoundError(f"bundled page missing: {page}")
        out.write_text(f"ok {VERSION}\n", encoding="utf-8")
        return 0
    except Exception as exc:  # report anything, the point is to see it
        out.write_text(f"error {type(exc).__name__}: {exc}\n", encoding="utf-8")
        return 1


def start_updater(frozen, version, app, frame, finder=find_update, spawn=None) -> bool:
    """Check for a newer release in the background; only the frozen exe does.

    Returns whether anything was started. When a newer release exists, the
    app asks in its own look — wxhud's confirm, Update or Later — where
    the window is or would be; Update downloads it, stages the updater
    copy and quits so the copy can swap the exe.
    """
    if not frozen:
        return False
    cleanup_updater(app_dir())

    def check():
        update = finder(version)
        if update:
            import wx
            wx.CallAfter(_offer_update, update, app, frame)

    if spawn is None:
        spawn = lambda fn: threading.Thread(target=fn, name="update-check", daemon=True).start()  # noqa: E731
    spawn(check)
    return True


class UpdateCheck:
    """Check for updates, from the tray's menu (2026-12-28, user): a newer release brings the same
    question as at the start; otherwise a balloon says that this one is the latest, or that it
    could not be asked. Clicked again while it looks, it does nothing."""

    def __init__(self, frozen, version, app, window, finder=look_for_update, spawn=None):
        self._frozen, self._version, self._app, self._window = frozen, version, app, window
        self._finder = finder
        self._spawn = spawn or (lambda fn: threading.Thread(target=fn, name="update-check", daemon=True).start())
        self._looking = False

    def __call__(self):
        if not self._frozen:
            self._window.tell("Check for updates", "Only the packaged exe updates itself. This one runs from source.")
        elif not self._looking:
            self._looking = True
            self._spawn(self._look)

    def _look(self):
        import wx
        wx.CallAfter(self._found, *self._finder(self._version))

    def _found(self, state, update):
        self._looking = False
        if state == "newer":
            _offer_update(update, self._app, self._window)
        elif state == "latest":
            self._window.tell("Check for updates", f"You have the latest version, {self._version}.")
        else:
            self._window.tell("Check for updates", "GitHub could not be asked. Try again later.")


def _offer_update(update, app, frame):
    import wx
    import wxhud

    # the question goes where the app's window is — on the screen or in
    # the tray — and works without one: None when there is no window
    parent = frame.frame if frame is not None else None
    answer = wxhud.confirm(parent, "Update available",
                           f"scDashBoard {update['tag']} is available. Update now?",
                           ok="Update", cancel="Later")
    if answer is not True:
        return

    def fetch():
        try:
            fetch_and_stage(update, app_dir())  # removes its ~90 MB download folder either way
        except Exception as exc:
            log.exception("update download failed")
            # the same notice, where the window is; the app goes on
            wx.CallAfter(wxhud.confirm, parent, "Update failed",
                         f"The update could not be downloaded: {exc}", cancel=None)
            return
        wx.CallAfter(_quit_for_update, app, frame)

    threading.Thread(target=fetch, name="update-download", daemon=True).start()


def _quit_for_update(app, frame):
    """The updater copy is running: quit so it can swap the exe.

    The window's quit() closes everything once and ends the main loop, so
    the quit() that gui.py runs after the loop finds nothing to do. Not
    Close(): that hides the window to the tray and says, in a balloon, that
    the app is still running while it closes for the update (329). Without
    a window, the main loop ends here.
    """
    if frame is not None:
        frame.quit()
    if app is not None:
        app.ExitMainLoop()


def _set_dpi_awareness():
    """Per-Monitor V2 DPI awareness, before any window exists."""
    try:
        user32 = ctypes.windll.user32
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
        # A False return can also mean awareness was already set (ERROR_ACCESS_DENIED).
        if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE, Windows 8.1
            except Exception:
                user32.SetProcessDPIAware()
    except Exception:
        log.warning("could not set DPI awareness")


APP_ID = "IJOL.scDashBoard"


def set_app_id(shell32=None) -> bool:
    """Give the process the app's own taskbar identity, before any window.

    2026-12-21 (user): the taskbar showed a generic icon for the window. From
    source the window belongs to the base Python's pythonw.exe (the venv
    launcher starts it as a child), and Windows groups taskbar buttons by
    the process's application id. Returns whether the id was taken; a
    failure is logged, never raised.
    """
    try:
        shell32 = shell32 if shell32 is not None else ctypes.windll.shell32
        result = shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception as exc:
        log.warning("could not set the taskbar identity: %s", exc)
        return False
    if result != 0:  # an HRESULT; S_OK is 0
        log.warning("could not set the taskbar identity (HRESULT %s)", result)
        return False
    return True


def _install_excepthook():
    def hook(etype, value, tb):
        log.exception("unhandled exception", exc_info=(etype, value, tb))

    sys.excepthook = hook


def main():
    # The reader of the game's files, which the app starts apart (atlas_keeper). Before the
    # log: the app has it open, and turns its file over when it is full.
    if sys.argv[1:2] == ["--atlas"]:
        from helpers.atlas.build import main as make_atlas
        sys.exit(make_atlas(sys.argv[2:]))
    configure_logging(is_frozen(), app_dir())
    # The updater copy of the exe only swaps the app's exe and restarts it.
    if is_frozen() and Path(sys.executable).name.lower() == UPDATER_EXE.lower():
        sys.exit(updater_entry(sys.argv, Path(sys.executable)))
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))
    # Only now: the updater copy and the self-test above must never take the
    # single-instance mutex (the updater runs while the old app still closes).
    if not guard_single_instance():
        return

    import wx

    from helpers.atlas.calibration import Calibration
    from helpers.core.app_services import AppServices
    from helpers.core.config_utils import ConfigManager
    from helpers.core.message_bus import MessageBus
    from helpers.services.atlas_keeper import AtlasKeeper
    from helpers.services.capture import CaptureController
    from helpers.services.game_setup import GameSetup
    from helpers.services.money import MoneyLog
    from helpers.services.point_watcher import PointWatcher
    from helpers.services.telemetry_service import TelemetryService
    from helpers.ui.main_window import MainWindow
    from helpers.web.touch_screen import remove_browser_folder
    from version import COMMIT_MESSAGES, VERSION

    _set_dpi_awareness()
    set_app_id()  # before any window: the taskbar button is the app's, not pythonw.exe's
    _install_excepthook()

    app = wx.App()
    bus = MessageBus()
    bus.start()
    config = ConfigManager.get_instance()
    # Config renewal (2026-12-19 design): bring config.json up to date with
    # this version — the keys the template no longer has are dropped, logged
    # by name — before any part uses the config.
    config.renew(VERSION)

    service = TelemetryService(bus, config)
    # Recording and playing captures in the app (2026-12-19, user).
    captures = CaptureController(bus, service)
    # The game's planets and places, read from its files apart from the app (2026-12-27):
    # the overlay and the group ask it where things are.
    atlas = AtlasKeeper(bus, config, app_dir() / "atlas")
    # AppServices owns the app's parts (telemetry, group, Game.log, overlay);
    # the switches in the config decide what runs now.
    services = AppServices(bus, config, service, captures,
                           channel_override=realtime_channel_override(sys.argv),
                           places=lambda: atlas.finder, maps=atlas.picture, turns=Calibration(app_dir() / "atlas" / "calibration.json", old=app_dir() / "atlas" / "turns.json"), keeper=atlas, spots_file=app_dir() / "atlas" / "spots.json")
    captures.hears(services.live_log)  # a recording keeps what only the Game.log says (2026-12-30)
    # Exactly where the player is, when they ask the game with /showlocation (2026-12-27).
    points = PointWatcher(bus, config)
    purse = MoneyLog(bus, config, app_dir())
    # The window drawn with wxhud, and its tray icon (plan 4), built before the
    # parts start: it hears their first messages (the group's state, the
    # Game.log's mission), which some of them send only once.
    window = MainWindow(bus, config, services, captures, VERSION, changes=COMMIT_MESSAGES)
    # Zero setup (2026-12-25, user): finds the game and switches its telemetry on
    # in its USER.cfg. Started before the parts, so an exe kept in the game's
    # folder starts them knowing the install.
    setup = GameSetup(bus, config, exe_dir=app_dir() if is_frozen() else None)
    setup.start()
    # What the web panel's browser left if the PC went off with it open.
    remove_browser_folder()
    services.start_configured()
    atlas.start()
    points.start()
    purse.start()
    # Only the overlay at start (2026-12-22, user): the window waits in the
    # tray, and its icon or menu shows it. The updater's question is the
    # app's own dialog, which goes where the window would be — on the
    # screen or in the tray — so it needs no shown window either.
    start_updater(is_frozen(), VERSION, app, window)
    window.check_for_updates = UpdateCheck(is_frozen(), VERSION, app, window)
    # The keys that open the three windows from the game (2026-12-29, user).
    services.hotkeys.start({"keys.window": window.toggle, "keys.overlay": window.toggle_overlay, "keys.panel": window.toggle_panel,
                            "keys.save_spot": window.save_spot, "keys.locate": window.locate})

    app.MainLoop()

    # Whatever ended the loop (Quit in the tray, or the updater's quit()),
    # the cleanup runs once: pages, services, captures, the tray and the
    # frame. quit() does nothing the second time.
    window.quit()
    points.stop()
    purse.stop()
    atlas.stop()
    setup.stop()
    bus.stop()


if __name__ == "__main__":
    main()  # logging is configured first thing in main()
