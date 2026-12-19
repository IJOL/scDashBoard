"""scDashBoard entry point.

Run with:  python src/gui.py
(src/ must be importable; running this file directly guarantees it.)
"""

import ctypes
import logging
import sys
import tempfile
import threading
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from helpers.core.paths import app_dir, is_frozen  # noqa: E402
from helpers.services.updater import (  # noqa: E402
    UPDATER_EXE,
    cleanup_updater,
    download_update,
    find_update,
    run_updater_mode,
    stage_and_launch,
)

log = logging.getLogger("scdashboard")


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
            "supabase", "realtime",
            "helpers.core.config_utils", "helpers.services.telemetry_service",
            "helpers.ui.main_frame", "helpers.overlay.overlay", "helpers.realtime.bridge",
            "helpers.gamelog.service", "helpers.services.updater",
        ):
            importlib.import_module(module)
        from helpers.core import config_utils
        from version import VERSION

        if not config_utils.TEMPLATE_PATH.is_file():
            raise FileNotFoundError(f"bundled template missing: {config_utils.TEMPLATE_PATH}")
        out.write_text(f"ok {VERSION}\n", encoding="utf-8")
        return 0
    except Exception as exc:  # report anything, the point is to see it
        out.write_text(f"error {type(exc).__name__}: {exc}\n", encoding="utf-8")
        return 1


def start_updater(frozen, version, app, frame, finder=find_update, spawn=None) -> bool:
    """Check for a newer release in the background; only the frozen exe does.

    Returns whether anything was started. When a newer release exists, a
    native Yes/No dialog asks (piece 2 restyles it); Yes downloads it,
    stages the updater copy and quits so the copy can swap the exe.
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


def _offer_update(update, app, frame):
    import wx
    answer = wx.MessageBox(f"scDashBoard {update['tag']} is available. Update now?",
                           "Update available", wx.YES_NO | wx.ICON_QUESTION)
    if answer != wx.YES:
        return

    def fetch():
        try:
            work = Path(tempfile.mkdtemp(prefix="scdashboard-update-"))
            new_exe = download_update(update["url"], work)
            wx.CallAfter(_install_update, new_exe, app, frame)
        except Exception as exc:
            log.exception("update download failed")
            wx.CallAfter(wx.MessageBox, f"The update could not be downloaded: {exc}",
                         "Update failed", wx.OK | wx.ICON_ERROR)

    threading.Thread(target=fetch, name="update-download", daemon=True).start()


def _install_update(new_exe, app, frame):
    import wx
    try:
        stage_and_launch(new_exe, app_dir())
    except Exception as exc:
        log.exception("update staging failed")
        wx.MessageBox(f"The update could not be installed: {exc}", "Update failed", wx.OK | wx.ICON_ERROR)
        return
    if frame is not None:
        frame.Close()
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


def _install_excepthook():
    def hook(etype, value, tb):
        log.exception("unhandled exception", exc_info=(etype, value, tb))

    sys.excepthook = hook


def main():
    # The updater copy of the exe only swaps the app's exe and restarts it.
    if is_frozen() and Path(sys.executable).name.lower() == UPDATER_EXE.lower():
        sys.exit(run_updater_mode(sys.argv, Path(sys.executable)))
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-test":
        sys.exit(self_test(sys.argv[2]))

    import wx

    from helpers.core.config_utils import ConfigManager
    from helpers.core.message_bus import MessageBus
    from helpers.services.telemetry_service import TelemetryService
    from helpers.ui.main_frame import MainFrame
    from version import VERSION

    _set_dpi_awareness()
    _install_excepthook()

    app = wx.App()
    bus = MessageBus()
    bus.start()
    config = ConfigManager.get_instance()

    overlay = None
    if config.get("overlay.enabled", True):
        from helpers.overlay.overlay import Overlay
        overlay = Overlay(bus, config)
        overlay.show()

    service = TelemetryService(bus, config)
    if config.get("telemetry.auto_connect", True):
        service.start()

    frame = MainFrame(bus, config, service)
    frame.Show()
    start_updater(is_frozen(), VERSION, app, frame)

    realtime_bridge = None
    realtime_subscription = None
    if config.get("realtime.enabled", False):
        from helpers.core.channels import PARTICIPANTS_CHANNEL
        from helpers.realtime.bridge import RealtimeBridge
        realtime_bridge = RealtimeBridge(bus, config)
        realtime_bridge.start()
        if overlay is not None:
            def _on_participants(message):
                wx.CallAfter(overlay.set_participants, message.content)
            realtime_subscription = bus.subscribe(PARTICIPANTS_CHANNEL, _on_participants)

    gamelog_service = None
    gamelog_subscription = None
    if config.get("gamelog.enabled", False):
        from helpers.core.channels import GAMELOG_CHANNEL
        from helpers.gamelog.service import GameLogService
        gamelog_service = GameLogService(bus, config)
        gamelog_service.start()
        if overlay is not None:
            def _on_gamelog_event(message):
                wx.CallAfter(overlay.add_event, message.content["kind"], message.content["text"])
            gamelog_subscription = bus.subscribe(GAMELOG_CHANNEL, _on_gamelog_event)

    app.MainLoop()

    if gamelog_subscription is not None:
        bus.unsubscribe(gamelog_subscription)
    if gamelog_service is not None:
        gamelog_service.stop()
    if realtime_subscription is not None:
        bus.unsubscribe(realtime_subscription)
    if realtime_bridge is not None:
        realtime_bridge.stop()
    if overlay is not None:
        overlay.stop()
    service.stop()
    bus.stop()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    main()