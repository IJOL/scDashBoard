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
        ctypes.windll.shcore.SetProcessDpiAwarenessContext(ctypes.c_int(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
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

    service = TelemetryService(bus, config)
    if config.get("telemetry.auto_connect", True):
        service.start()

    frame = MainFrame(bus, config, service)
    frame.Show()
    app.MainLoop()

    service.stop()
    bus.stop()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    main()