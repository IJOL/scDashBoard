"""Which Star Citizen install is in use, and where its files are.

Machine paths live only in the configuration: ``game.installs`` maps each
environment name (LIVE, PTU, ...) to its install directory. The code only
knows the game's own layout inside an install: Game.log at the root and the
profile holding the telemetry passphrase under user/client/0.

``game.environment`` picks the install. "auto" (the default) takes the one
whose Game.log was written last: the running game writes its log all the
time, and with the game closed it is the one played last. That is the rule
SCLogAnalyzer uses in ``detect_active_environment``. A name such as "LIVE"
forces that install; an unknown name falls back to "auto".

Resolving is a couple of ``stat`` calls, cheap enough to repeat on every
poll, so a switch from PTU to LIVE is followed without a restart.
"""

import logging
from pathlib import Path

from .config_utils import ConfigManager

log = logging.getLogger(__name__)

GAME_LOG = "Game.log"
PROFILE = Path("user", "client", "0", "Profiles", "default", "attributes.xml")


class GameEnvironment:
    def __init__(self, config=None):
        self._config = config or ConfigManager.get_instance()
        self._warned_choice = None

    def installs(self) -> dict:
        """Configured installs in configuration order, skipping empty paths and
        anything that is not one: this is read on the overlay's own tick."""
        raw = self._config.get("game.installs", {})
        if not isinstance(raw, dict):
            return {}
        return {name: Path(path) for name, path in raw.items() if path and isinstance(path, str)}

    def active(self):
        """``(name, install dir)`` in use, or None when no install is configured."""
        installs = self.installs()
        if not installs:
            return None

        choice = str(self._config.get("game.environment", "auto") or "auto")
        if choice.lower() != "auto":
            for name, path in installs.items():
                if name.lower() == choice.lower():
                    return name, path
            if choice != self._warned_choice:
                self._warned_choice = choice
                log.warning("game.environment %r is not in game.installs; using auto", choice)

        best, best_mtime = None, None
        for name, path in installs.items():
            try:
                mtime = (path / GAME_LOG).stat().st_mtime
            except OSError:
                continue
            if best_mtime is None or mtime > best_mtime:  # a tie keeps the configured order
                best, best_mtime = (name, path), mtime
        return best or next(iter(installs.items()))

    def game_log_path(self):
        active = self.active()
        return active[1] / GAME_LOG if active else None

    def profile_path(self):
        active = self.active()
        return active[1] / PROFILE if active else None
