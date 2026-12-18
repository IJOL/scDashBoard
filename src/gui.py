"""scDashBoard entry point.

Run with:  python src/gui.py
(src/ must be importable; running this file directly guarantees it.)
"""

import ctypes
import logging
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

log = logging.getLogger("scdashboard")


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