"""gRPC client for the game's local GameTelemetryService (sc.game.telemetry.v1).

Contract (official Star Citizen SDK, docs/telemetry-service.md):

- the service listens on 127.0.0.1:2942 by default (grpc.client.server.port);
- every call must send the metadata "authorization: Bearer <passphrase>".
  The game takes it from its USER.cfg, or makes one and keeps it in its
  profile (Options > Comms, FOIP, VR & Head Tracking);
- TelemetryStream pushes about 20 frames per second; sub-frames are present
  only while their data applies (proto3 omits default values);
- known failure codes: UNAUTHENTICATED (missing/wrong passphrase),
  RESOURCE_EXHAUSTED (burst of wrong passphrases, up to one second),
  UNAVAILABLE (game not running or service not started).

The stream runs in a daemon thread with exponential-backoff reconnects, 5 s
apart at most: a player waits for that data. A failure that repeats is logged
once, until the stream works or fails another way.
on_frame(dict) fires on that thread for every frame (a plain dict with
proto field names preserved); callers that touch the wx UI must marshal
with wx.CallAfter.

While it streams, the client also asks for the actions the game lets a
client trigger (list_actions) and presses one (trigger_action), from any
thread but the wx one: both wait for the game's answer. The SDK's Developer
Terms, §4, rule trigger_action: "Send only documented commands that the
player deliberately initiates". So one call sends one request, gRPC's own
retries are off, and nothing here calls it: a click in ACTIONS does, or an
order of a group that the player follows (helpers.services.orders_desk).
"""

import logging
import threading
import time

import grpc
from google.protobuf.json_format import MessageToDict

from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc

log = logging.getLogger(__name__)

DEFAULT_TARGET = "127.0.0.1:2942"
FIRST_RETRY_S = 1.0
MAX_BACKOFF_S = 5.0
CHANNEL_OPTIONS = [("grpc.enable_retries", 0)]  # an action must never be sent again behind the player's back
# An action call: the game answers from its main thread, which loading keeps busy. A hold gets no more
# ("press now and release after", says the protocol): an old click must not start one later.
CALL_TIMEOUT_S = 3.0
MAX_HOLD_MS = 10000    # the game's own limit
NOT_CONNECTED = "NOT_CONNECTED"
STATUS_PREFIX = "TRIGGER_GAME_ACTION_STATUS_"

STATUS_HINTS = {
    # Zero setup (2026-12-25): the app switches telemetry on in the game's USER.cfg, which
    # counts from the game's next start (helpers.services.game_setup), and knows the
    # passphrase (helpers.services.telemetry_service).
    "UNAUTHENTICATED": (
        "The game refused the passphrase. Trying the others known; if this stays, "
        "restart the game."
    ),
    "RESOURCE_EXHAUSTED": (
        "The game is rate-limiting after a burst of wrong passphrases: every "
        "call fails for up to one second, even the right one."
    ),
    "UNAVAILABLE": (
        "Connects by itself once the game is loaded. If telemetry was just switched "
        "on, restart the game."
    ),
}


class ActionCallError(Exception):
    """An action call without an answer from the game. `code` says why: a gRPC
    status name, or NOT_CONNECTED when there is no stream to call through."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class TelemetryClient:
    """Connects to the local telemetry service and streams frames."""

    def __init__(self, target: str = DEFAULT_TARGET, passphrase: str | None = None,
                 on_frame=None, on_status=None):
        self.target = target
        self.passphrase = passphrase
        self.on_frame = on_frame
        self.on_status = on_status
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._call = None
        self._channel = None  # the running stream's, for the action calls

    def set_passphrase(self, passphrase):
        """Replace the passphrase (Regenerate changes it). Never log the value."""
        self.passphrase = passphrase

    @property
    def metadata(self):
        """gRPC metadata required on every call ("Bearer " is case-sensitive)."""
        if not self.passphrase:
            return None
        return (("authorization", f"Bearer {self.passphrase}"),)

    # -- lifecycle ---------------------------------------------------------

    def start(self):
        with self._lock:
            if self._thread is not None:
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="telemetry-client", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0):
        self._stop.set()
        with self._lock:
            call = self._call
        if call is not None:
            # Thread-safe: the stream loop gets RpcError CANCELLED and exits,
            # even when no frames arrive (menus, loading screens).
            call.cancel()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout)
        self._thread = None

    # -- actions --------------------------------------------------------------

    def list_actions(self) -> list:
        """The actions the game lets a client trigger, in its order:
        [{"name", "category", "holdable"}]. Raises ActionCallError."""
        answer = self._ask("ListTriggerableActions", api_pb2.ListTriggerableActionsRequest())
        return [{"name": action.action_name, "category": action.category, "holdable": action.holdable}
                for action in answer.actions]

    def trigger_action(self, name: str, hold_ms=None) -> tuple:
        """Press the action once, or hold it for `hold_ms`; only ever for a
        click of the player, or an order that they follow. Returns the game's answer, (status name without
        its prefix, message). Raises ActionCallError."""
        request = api_pb2.TriggerGameActionRequest(action_name=name)
        if hold_ms and hold_ms > 0:
            request.hold_ms = min(int(hold_ms), MAX_HOLD_MS)
        answer = self._ask("TriggerGameAction", request)
        known = api_pb2.TriggerGameActionStatus.DESCRIPTOR.values_by_number.get(answer.status)
        return (known.name.removeprefix(STATUS_PREFIX) if known else str(answer.status)), answer.message

    def _ask(self, call, request):
        with self._lock:
            channel = self._channel
        if channel is None:
            raise ActionCallError(NOT_CONNECTED)
        try:
            stub = api_pb2_grpc.GameTelemetryServiceStub(channel)
            return getattr(stub, call)(request, metadata=self.metadata, timeout=CALL_TIMEOUT_S)
        except grpc.RpcError as exc:
            code = exc.code().name if exc.code() is not None else "UNKNOWN"
            if code == "CANCELLED":  # our own stream closed the channel under the call
                code = NOT_CONNECTED
        except ValueError:  # the channel was closed just before the call
            code = NOT_CONNECTED
        log.info("%s got no answer: %s", call, code)
        raise ActionCallError(code)

    # -- internals ------------------------------------------------------------

    def _report(self, state: str, **details):
        if self.on_status is None:
            return
        try:
            self.on_status(state, **details)
        except Exception:
            log.exception("on_status callback failed")

    def _run(self):
        backoff, logged = FIRST_RETRY_S, None
        while not self._stop.is_set():
            self._report("connecting", target=self.target)
            try:
                with grpc.insecure_channel(self.target, options=CHANNEL_OPTIONS) as channel:
                    stub = api_pb2_grpc.GameTelemetryServiceStub(channel)
                    request = api_pb2.TelemetryStreamRequest()
                    call = stub.TelemetryStream(request, metadata=self.metadata)
                    with self._lock:
                        self._call = call
                    if self._stop.is_set():
                        call.cancel()
                    try:
                        first_frame = True
                        for frame in call:
                            if self._stop.is_set():
                                break
                            if first_frame:
                                first_frame = False
                                backoff, logged = FIRST_RETRY_S, None
                                log.info("telemetry stream connected")
                                with self._lock:
                                    self._channel = channel
                                self._report("connected", target=self.target)
                            if self.on_frame is None:
                                continue
                            try:
                                self.on_frame(MessageToDict(frame, preserving_proto_field_name=True))
                            except Exception:
                                log.exception("on_frame callback failed")
                    finally:
                        with self._lock:
                            self._call = self._channel = None
            except grpc.RpcError as exc:
                if self._stop.is_set():
                    break
                code = exc.code()
                if code is grpc.StatusCode.CANCELLED:
                    break
                name = code.name if code is not None else "UNKNOWN"
                if name != logged:
                    logged = name
                    log.warning("telemetry stream ended: %s: %s", name, exc.details())
                self._report("error", code=name, details=exc.details(), hint=STATUS_HINTS.get(name))
            except Exception:
                if self._stop.is_set():
                    break
                if logged != "LOCAL":
                    logged = "LOCAL"
                    log.exception("telemetry client error")
                self._report("error", code="LOCAL")
            if self._stop.is_set():
                break
            self._stop.wait(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_S)
        self._report("stopped")
