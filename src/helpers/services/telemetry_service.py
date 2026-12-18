"""Wires the telemetry client to the message bus and the configuration.

Frames are published on the FRAME_CHANNEL as plain dicts; connection
lifecycle and errors are published on the STATUS_CHANNEL as
``{"state": ..., ...details}`` where state is one of connecting, connected,
error or stopped.
"""

import logging
import os

from ..core.config_utils import ConfigManager
from ..core.telemetry_client import TelemetryClient

log = logging.getLogger(__name__)

FRAME_CHANNEL = "telemetry.frame"
STATUS_CHANNEL = "telemetry.status"


class TelemetryService:
    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._client: TelemetryClient | None = None

    @property
    def is_running(self) -> bool:
        return self._client is not None

    def start(self):
        if self._client is not None:
            return
        target = self._config.get("telemetry.target", "127.0.0.1:2942")
        env_name = self._config.get("telemetry.passphrase_env", "SCDASH_PASSPHRASE")
        passphrase = os.environ.get(env_name) if env_name else None
        if not passphrase:
            log.warning(
                "no telemetry passphrase: set the %s environment variable "
                "(the game's telemetry service requires one on every call)",
                env_name,
            )
        self._client = TelemetryClient(
            target=target,
            passphrase=passphrase,
            on_frame=self._on_frame,
            on_status=self._on_status,
        )
        self._client.start()

    def stop(self):
        if self._client is not None:
            self._client.stop()
            self._client = None

    def _on_frame(self, frame: dict):
        self._bus.publish(FRAME_CHANNEL, frame)

    def _on_status(self, state: str, **details):
        self._bus.publish(STATUS_CHANNEL, {"state": state, **details})