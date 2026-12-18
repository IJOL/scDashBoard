"""Wires the telemetry client to the message bus and the configuration.

Frames are published on the FRAME_CHANNEL as plain dicts; connection
lifecycle and errors are published on the STATUS_CHANNEL as
``{"state": ..., ...details}`` where state is one of connecting, connected,
error or stopped.
"""

import logging
import os

from ..core.channels import FRAME_CHANNEL, STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.game_profile import DEFAULT_PROFILE_PATH, read_passphrase
from ..core.telemetry_client import TelemetryClient

log = logging.getLogger(__name__)




class TelemetryService:
    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._profile_path = self._config.get("telemetry.profile_path", DEFAULT_PROFILE_PATH)
        self._client: TelemetryClient | None = None

    def _resolve_passphrase(self):
        """The env var overrides; else the game profile (review item 35).

        The value is a secret: it is never logged, only passed to the
        client.
        """
        env_name = self._config.get("telemetry.passphrase_env", "SCDASH_PASSPHRASE")
        passphrase = os.environ.get(env_name) if env_name else None
        if not passphrase:
            passphrase = read_passphrase(self._profile_path)
        return passphrase

    def _refresh_passphrase(self):
        """Regenerate changes the stored passphrase: re-read it, silently."""
        if self._client is None:
            return
        fresh = read_passphrase(self._profile_path)
        if fresh and fresh != self._client.passphrase:
            self._client.set_passphrase(fresh)
            log.info("telemetry passphrase re-read from the game profile")

    @property
    def is_running(self) -> bool:
        return self._client is not None

    def start(self):
        if self._client is not None:
            return
        target = self._config.get("telemetry.target", "127.0.0.1:2942")
        passphrase = self._resolve_passphrase()
        if not passphrase:
            log.warning(
                "no telemetry passphrase: set the telemetry.passphrase_env "
                "environment variable or enable telemetry in the game "
                "(the game's telemetry service requires one on every call)",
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
        if state == "error" and details.get("code") == "UNAUTHENTICATED":
            # Regenerate may have changed the stored passphrase.
            self._refresh_passphrase()
        self._bus.publish(STATUS_CHANNEL, {"state": state, **details})