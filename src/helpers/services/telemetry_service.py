"""Wires the telemetry client to the message bus and the configuration.

Frames are published on the FRAME_CHANNEL as plain dicts; connection
lifecycle and errors are published on the STATUS_CHANNEL as
``{"state": ..., ...details}`` where state is one of connecting, connected,
error or stopped.

Every call carries a passphrase, and this module says which (zero setup,
2026-12-25). The game takes the one in its USER.cfg when it starts, and the app
writes it there (game_setup); a game that was already open, or whose USER.cfg
could not be written, has another. So the places are tried in turns, one for each
refusal, and read again every time.

A game that ends a running stream over its passphrase is a player who clicked
Regenerate in the Options. The next start would bring the old one back from
USER.cfg, so once the game accepts the new one it goes to SETTINGS, and from there
to USER.cfg.

A passphrase is a secret: it is never logged, only passed to the client.

The game sends the details of the tracked contract once for each of its revisions. They go
back into every frame that comes without them: the group looks at ten frames a second out of
twenty, and missed half of the objectives; and a part that is switched on later knew none
(2026-12-27).
"""

import logging
import os

from ..core.channels import FRAME_CHANNEL, STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.game_cfg import REPLACED, cfg_passphrase, sendable, usable_passphrase
from ..core.game_env import PROFILE, GameEnvironment
from ..core.game_profile import read_passphrase
from ..core.telemetry_client import NOT_CONNECTED, ActionCallError, TelemetryClient
from .capture import KEPT_KEY
from .game_setup import PASSPHRASE_KEY

log = logging.getLogger(__name__)


class TelemetryService:
    def __init__(self, bus, config: ConfigManager | None = None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        self._env = GameEnvironment(self._config)
        self._client: TelemetryClient | None = None
        self._accepted = None      # the last passphrase a game accepted while the app runs
        self._streaming = False    # the game is sending frames
        self._regenerated = False  # it ended a running stream over its passphrase
        self._contract = None      # the last tracked contract that came with its details

    def _passphrases(self) -> list:
        """The ones worth trying, best first and each once: the environment
        variable, the USER.cfg of the install in use, the last one accepted
        and its profile. Then, for a game open since before a change and an app
        started again after it: SETTINGS' and the one the app replaced."""
        env_name = self._config.get("telemetry.passphrase_env", "SCDASH_PASSPHRASE")
        active = self._env.active()
        in_file = in_profile = replaced = None
        if active:
            folder = active[1]
            in_file, replaced = cfg_passphrase(folder), cfg_passphrase(folder, REPLACED)
            in_profile = read_passphrase(folder / PROFILE)
        known = (os.environ.get(env_name) if env_name else None, in_file, self._accepted, in_profile,
                 self._config.get(PASSPHRASE_KEY), replaced)
        return list(dict.fromkeys(filter(sendable, known)))

    def _next_passphrase(self, refused=None):
        """The best one, or the one after a refused one; None when none is known."""
        known = self._passphrases()
        if refused in known:
            return known[(known.index(refused) + 1) % len(known)]
        return known[0] if known else None

    @property
    def is_running(self) -> bool:
        return self._client is not None

    def start(self):
        if self._client is not None:
            return
        target = self._config.get("telemetry.target", "127.0.0.1:2942")
        passphrase = self._next_passphrase()
        if not passphrase:
            log.info("no telemetry passphrase yet: the game setup writes one once it knows where the game is")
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

    def list_actions(self) -> list:
        """TelemetryClient.list_actions, through the running client."""
        return self._running_client().list_actions()

    def trigger_action(self, name, hold_ms=None) -> tuple:
        """TelemetryClient.trigger_action, through the running client."""
        return self._running_client().trigger_action(name, hold_ms)

    def _running_client(self):
        client = self._client
        if client is None:
            raise ActionCallError(NOT_CONNECTED)
        return client

    def _on_frame(self, frame: dict):
        tracked = ((frame.get("actor") or {}).get("state") or {}).get("tracked_contract")
        if tracked:
            if tracked.get("details") is not None:
                self._contract = tracked
            elif self._contract is not None and self._contract.get("revision") == tracked.get("revision"):
                tracked["details"], frame[KEPT_KEY] = self._contract["details"], True
        self._bus.publish(FRAME_CHANNEL, frame)

    def _on_status(self, state: str, **details):
        client = self._client
        if state != "connected":
            self._contract = None  # the next stream may be another game's, with its own revisions
        if client is not None and state == "connected":
            self._accept(client.passphrase)
        elif client is not None and state == "error":
            self._choose_after(details.get("code"), client)
        self._bus.publish(STATUS_CHANNEL, {"state": state, **details})

    def _accept(self, passphrase):
        if self._regenerated and passphrase != self._accepted and usable_passphrase(passphrase):
            self._config.set(PASSPHRASE_KEY, passphrase)
            log.info("the telemetry passphrase was changed in the game; SETTINGS has the new one")
        self._accepted, self._streaming, self._regenerated = passphrase, True, False

    def _choose_after(self, code, client):
        """The passphrase of the next call, after one that failed."""
        if code == "UNAUTHENTICATED":
            self._regenerated = self._regenerated or self._streaming
            client.set_passphrase(self._next_passphrase(refused=client.passphrase))
        elif code == "UNAVAILABLE":  # no game: the next one to open reads USER.cfg
            client.set_passphrase(self._next_passphrase())
        self._streaming = False
