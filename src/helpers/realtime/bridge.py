"""Supabase realtime bridge: broadcast + presence on one channel.

Port of the SCLogAnalyzer bridge design (realtime_bridge.py and
supabase_manager.py patterns; the authoritative map is
_archive/research/sclog-code-map.md §3) in this project's style:

- ONE channel (default ``scdashboard``, deliberately not SCLogAnalyzer's
  ``general``) with presence key = own handle and broadcast self on, and
  one event name (default ``scdashboard-event``) carrying pings and
  player states. Our own names keep this app from sharing presence and
  broadcast traffic with SCLogAnalyzer users on the same project.
- All network work happens in this object's own thread with its own
  asyncio loop. The message bus thread only stores the latest frame, so
  a broadcast can never stall bus delivery — the trap SCLogAnalyzer fell
  into by broadcasting from its bus handlers.
- No singletons, no import-time side effects (the ``supabase`` package
  is imported lazily inside the worker thread), and no wx calls from the
  worker thread: everything reaches the UI through the message bus
  (PARTICIPANTS_CHANNEL rows and REALTIME_STATUS_CHANNEL lifecycle).
- Heartbeat (presence track + ping broadcast) and a peer-silence check
  that reconnects, as in the original design. Solo sessions (no peer has
  ever pinged) never trigger the reconnect: there is no one to miss.
- Groups (2026-12-22): every session first joins the group this PC is in
  (helpers.realtime.groups; none stored means Everyone) and subscribes to
  the channel the server hands back, the shared ``channel`` for Everyone.
  A membership heartbeat to the server every HEARTBEAT_S keeps the group
  alive; a group that is gone (its creator deleted it, or it expired) sends
  the bridge back to Everyone. A project without the groups functions keeps
  the shared channel, as before groups existed. The test channel override
  skips all of it.

Configuration (src/config.json.template, section ``realtime``):

    enabled                start the bridge at startup (default false)
    supabase_key           anon key; the URL is derived from its JWT ref
    supabase_url           optional explicit URL override
    channel / event        channel and broadcast event names
    username               presence-key fallback when telemetry has no
                           player_name yet
    broadcast_interval_s   own state broadcast rate (default 1.0)
    heartbeat_interval_s   presence track + ping rate (default 30)
    stale_after_s          peer silence before reconnecting (default 120)
"""

import asyncio
import datetime
import logging
import threading
import time

from ..core.channels import FRAME_CHANNEL, PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.shared_config import refresh_shared
from ..overlay.state import Tracker
from ..services.capture import REPLAY_KEY
from . import groups as groups_module
from .groups import (
    DEFAULT_GROUP_NAME,
    GroupsError,
    api_from_config,
    current_group,
    member_id,
    set_current_group,
)
from .payload import (
    is_publishable_key,
    merge_participants,
    participant_from_envelope,
    peer_handle,
    player_state_payload,
    presence_payload,
    resolve_supabase_url,
)

log = logging.getLogger(__name__)

PING_TYPE = "ping"
PLAYER_STATE_TYPE = "player_state"


def _username_of(payload):
    """The envelope's username when it is a string, else None (item 55)."""
    data = payload.get("payload") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        data = payload
    username = data.get("username") if isinstance(data, dict) else None
    return username if isinstance(username, str) and username else None


def broadcastable(frame) -> bool:
    """Whether the own state from this frame goes to the group. A capture
    played in the app never does (2026-12-19, user): presence and pings go
    on, so the group is still seen and still sees me."""
    return isinstance(frame, dict) and not frame.get(REPLAY_KEY)

# How long the worker waits for the first telemetry frame before joining
# with the configured fallback handle (the presence key must be stable).
FIRST_FRAME_WAIT_S = 60.0
MAX_BACKOFF_S = 30.0
# A broken or foreign client may send a malformed broadcast every second:
# the drops are counted and logged at most this often, not one per message.
DROP_LOG_INTERVAL_S = 60.0


class RealtimeBridge:
    """One instance per application; owns the realtime thread."""

    def __init__(self, bus, config: ConfigManager | None = None, channel_override: str | None = None,
                 groups_api_factory=None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        # A test channel for this run only (gui --realtime-channel, used with
        # tools/realtime_tester.py): it beats the group's shared channel.
        self._channel_override = (channel_override or "").strip() or None
        # config -> GroupsApi | None; None here means api_from_config.
        self._groups_api_factory = groups_api_factory
        self._load_settings()

        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._subscription = None

        # Shared between the bus thread and the worker thread.
        self._frame = None          # latest telemetry frame dict
        self._tracker = Tracker()   # own-state derivation (worker thread only)

        # Worker-thread only.
        self._channel = None
        self._handle = None
        self._states = {}           # handle -> (monotonic arrival, row)
        self._online = set()
        self._last_ping = {}        # handle -> monotonic
        self._dirty = False
        self._dropped = 0                 # malformed broadcasts since the last log
        self._drop_logged_at = -DROP_LOG_INTERVAL_S
        self._drop_sender = "Unknown"     # last dropped message's sender

    def _load_settings(self):
        """Read the realtime settings; shared (group) values win (shared_config)."""
        config = self._config
        self._key = (config.get("realtime.supabase_key", "") or "").strip()
        self._url_override = (config.get("realtime.supabase_url", "") or "").strip()
        self._channel_name = (config.get("realtime.channel", "") or "").strip() or "scdashboard"
        if self._channel_override:
            log.warning("realtime: test channel %r instead of the group's %r",
                        self._channel_override, self._channel_name)
            self._channel_name = self._channel_override
        self._event = (config.get("realtime.event", "") or "").strip() or "scdashboard-event"
        self._fallback_handle = (config.get("realtime.username", "") or "").strip() or "Unknown"
        self._broadcast_interval = float(config.get("realtime.broadcast_interval_s", 1.0))
        self._heartbeat_interval = float(config.get("realtime.heartbeat_interval_s", 30))
        self._stale_after = float(config.get("realtime.stale_after_s", 120))

    # -- lifecycle -----------------------------------------------------------

    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._subscription = self._bus.subscribe(FRAME_CHANNEL, self._on_frame_message)
        self._thread = threading.Thread(target=self._run, name="realtime-bridge", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0):
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        self._thread = None
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None

    # -- bus thread -----------------------------------------------------------

    def _on_frame_message(self, message):
        """Bus thread: store the frame; never touch the network here."""
        self._frame = message.content

    def _own_envelope(self, now: float):
        """The own player_state envelope from the latest frame, or None when
        there is nothing to send: no frame yet, or a capture playing."""
        frame = self._frame
        if not broadcastable(frame):
            return None
        state = self._tracker.update(frame, now)
        return {
            "username": self._handle,
            "timestamp": datetime.datetime.now().isoformat(),
            "event_data": player_state_payload(state, self._handle),
        }

    # -- worker thread ---------------------------------------------------------

    def _run(self):
        backoff = 1.0
        while not self._stop.is_set():
            try:
                reconnect, was_connected = asyncio.run(self._session())
            except Exception:
                log.exception("realtime session failed")
                self._status("error", detail="session failed, retrying")
                reconnect, was_connected = True, False
            if was_connected:
                # A session that connected and worked resets the backoff:
                # the next failure starts from a short wait again.
                backoff = 1.0
            if self._stop.is_set():
                break
            if not reconnect:
                break
            self._stop.wait(backoff)
            backoff = min(backoff * 2, MAX_BACKOFF_S)

    async def _session(self, connect=None):
        """One connect-send-listen session.

        Returns (reconnect_later, was_connected). The whole session, from
        client creation to the end, is wrapped in one try/finally so the
        channel and the realtime client are always closed cleanly: the
        server then sees presence leave on time instead of a timeout.
        """
        # The group settings come first: they may rename the channel or
        # change the rates. A failed fetch keeps the cached or default ones.
        result = await asyncio.to_thread(refresh_shared, self._config)
        self._load_settings()
        self._status("shared_config", result=result)

        url = resolve_supabase_url(self._key, self._url_override)
        if not self._key:
            log.warning("realtime: missing supabase_key; not connecting")
            self._status("disabled", detail="no supabase_key configured")
            return False, False
        if not url:
            if is_publishable_key(self._key):
                detail = "set realtime.supabase_url (publishable keys carry no project URL)"
            else:
                detail = "no project URL: set realtime.supabase_url"
            log.warning("realtime: %s; not connecting", detail)
            self._status("disabled", detail=detail)
            return False, False

        handle = await self._wait_for_handle()
        if handle is None:
            return False, False  # stopped while waiting

        # The group: its channel, and the API that keeps its membership alive
        # (None: no heartbeat this session).
        api, group_id, group_name = None, None, DEFAULT_GROUP_NAME
        if not self._channel_override:
            api = (self._groups_api_factory or api_from_config)(self._config)
        if api is not None:
            try:
                channel_name, group_id, group_name = await self._join_group(api, handle)
            except GroupsError as exc:
                if exc.code != "missing":
                    log.warning("realtime: could not join the group: %s", exc.code)
                    self._status("error", code=exc.code, details=str(exc))
                    return True, False
                log.info("realtime: groups are not installed on this project; the shared channel")
                api = None
            else:
                if channel_name:
                    self._channel_name = channel_name
        member = member_id(self._config) if api is not None else ""

        # Lazy import: the supabase package is heavy and must not run at
        # import time of the app. `connect` is a test seam: the tests drive
        # the session with a fake client, including its receive loop.
        if connect is None:
            from supabase import AsyncClientOptions, create_async_client
            connect = lambda url, key: create_async_client(  # noqa: E731
                url, key, options=AsyncClientOptions(schema="public"))
        client = await connect(url, self._key)
        channel = None
        try:
            try:
                await client.realtime.connect()
            except Exception as exc:
                log.warning("realtime: connect failed: %s", exc)
                self._status("error", code=type(exc).__name__, details=str(exc))
                return True, False

            channel = client.realtime.channel(
                self._channel_name,
                {"config": {"presence": {"key": handle}, "broadcast": {"self": True}}},
            )
            self._channel = channel
            self._wire_channel(channel)

            subscribed = asyncio.Event()
            subscribe_failed = []

            def on_subscribe(status, err=None):
                if status != "SUBSCRIBED":
                    subscribe_failed.append((status, err))
                subscribed.set()

            await channel.subscribe(on_subscribe)
            try:
                await asyncio.wait_for(subscribed.wait(), timeout=15)
            except asyncio.TimeoutError:
                log.warning("realtime: subscribe timed out")
                self._status("error", code="SUBSCRIBE_TIMEOUT")
                return True, False
            if subscribe_failed:
                status, err = subscribe_failed[0]
                log.warning("realtime: subscribe failed: %s %s", status, err)
                self._status("error", code=str(status), details=str(err))
                return True, False

            self._handle = handle
            # A fresh session sees a fresh channel: stale pings and presence
            # of the previous one must not leak into the new one.
            self._last_ping.clear()
            self._online.clear()
            self._status("connected", channel=self._channel_name, handle=handle, group=group_name)
            log.info("realtime: connected to %s as %s", group_name, handle)

            last_broadcast = 0.0
            last_heartbeat = 0.0
            last_check = 0.0
            last_beat = time.monotonic()  # the join just renewed the membership
            while not self._stop.is_set():
                now = time.monotonic()

                if api is not None and now - last_beat >= groups_module.HEARTBEAT_S:
                    last_beat = now
                    try:
                        alive = await asyncio.to_thread(api.heartbeat, group_id, member, self._handle)
                    except GroupsError as exc:
                        log.warning("realtime: group heartbeat failed: %s", exc.code)
                    else:
                        if not alive and group_id is not None:
                            log.info("realtime: %s is gone; back to %s", group_name, DEFAULT_GROUP_NAME)
                            set_current_group(self._config, None)
                            self._status("group_gone", group=group_name)
                            return True, True

                if now - last_broadcast >= self._broadcast_interval:
                    envelope = self._own_envelope(now)
                    if envelope is not None:
                        last_broadcast = now
                        await channel.send_broadcast(self._event, envelope)

                if now - last_heartbeat >= self._heartbeat_interval:
                    last_heartbeat = now
                    try:
                        await channel.track(presence_payload(self._handle))
                    except Exception:
                        log.exception("realtime: presence track failed")
                    await channel.send_broadcast(self._event, {
                        "username": self._handle,
                        "timestamp": datetime.datetime.now().isoformat(),
                        "event_data": {"type": PING_TYPE},
                    })
                    self._last_ping[self._handle] = now

                if now - last_check >= 5.0:
                    last_check = now
                    self._flush_drops(now)
                    self._prune_states(now)
                    listen = getattr(getattr(client, "realtime", None), "_listen_task", None)
                    if (listen is None or listen.done()) and not self._stop.is_set():
                        # The receive loop ended (an unexpected exception or
                        # a close inside the library). Alone in the channel
                        # the silence check never fires, and broadcasting
                        # would reach nobody: reconnect (review item 58).
                        if listen is not None and not listen.cancelled():
                            cause = listen.exception()  # also silences asyncio
                            if cause is not None:
                                log.warning("realtime: the receive loop ended: %s: %s",
                                            type(cause).__name__, cause)
                        log.warning("realtime: the receive loop ended; reconnecting")
                        self._status("error", detail="receive loop ended; reconnecting")
                        return True, True
                    if self._silence_exceeded(now):
                        log.warning("realtime: peer ping silence exceeded; reconnecting")
                        self._status("stale", detail="no peer ping; reconnecting")
                        return True, True

                if self._dirty:
                    self._dirty = False
                    self._publish_participants(now)

                await asyncio.sleep(0.1)
        finally:
            if channel is not None:
                try:
                    await channel.unsubscribe()
                except Exception:
                    pass
            try:
                await client.realtime.close()  # coroutine in realtime 2.4.3
            except Exception:
                pass
            self._channel = None
        return False, True

    async def _join_group(self, api, handle):
        """(channel or None, group id or None, group name): the stored group
        joined again, or Everyone. A stored group that no longer exists or
        whose password no longer opens it is forgotten (group_gone) and
        Everyone is joined instead. Other GroupsErrors go to the caller."""
        member = member_id(self._config)
        group = current_group(self._config)
        if group is not None:
            try:
                channel = await asyncio.to_thread(api.join, group.id, group.password, member, handle)
                return channel, group.id, group.name
            except GroupsError as exc:
                if exc.code not in ("no_group", "wrong_password"):
                    raise
                log.info("realtime: could not re-enter %s (%s); back to %s",
                         group.name, exc.code, DEFAULT_GROUP_NAME)
                set_current_group(self._config, None)
                self._status("group_gone", group=group.name)
        channel = await asyncio.to_thread(api.join, None, "", member, handle)
        return channel, None, DEFAULT_GROUP_NAME

    def _wire_channel(self, channel):
        """Register this bridge's presence and broadcast callbacks on `channel`
        and guard its message dispatch."""
        channel.on_presence_sync(lambda: self._on_presence())
        channel.on_presence_join(lambda key, current, new: self._on_presence())
        channel.on_presence_leave(lambda key, current, left: self._on_presence())
        channel.on_broadcast(event=self._event, callback=self._on_broadcast)
        self._guard_channel(channel)

    def _guard_channel(self, channel):
        """Drop, instead of raising, any message this channel fails to handle.

        realtime 2.34.3 dispatches every message with channel._handle_message
        inside its receive loop (client._listen), which catches nothing but
        ConnectionClosedError: one exception there ends reception until the
        session reconnects. Our broadcast callback guards itself, but the
        library's own presence code can raise too: it copies a peer's tracked
        meta over the server's presence_ref, so a non-hashable presence_ref
        breaks its set comprehensions. The bound method is wrapped on this
        channel instance only; tests/test_realtime.py drives the real receive
        loop, so a library update that reroutes the dispatch fails there.
        """
        handle_message = channel._handle_message

        def guarded(message):
            try:
                handle_message(message)
            except Exception as exc:
                self._note_drop(getattr(message, "event", type(message).__name__), exc,
                                _username_of(getattr(message, "payload", None)))

        channel._handle_message = guarded

    def _silence_exceeded(self, now) -> bool:
        """True when every peer that is in presence right now has been
        silent for more than `stale_after_s`.

        Peers that left presence are pruned from `_last_ping` by
        `_on_presence`, and a new session clears the table, so handles that
        are gone can never trigger the reconnect again (review item 14).
        """
        peers = [t for h, t in self._last_ping.items()
                 if h in self._online and h != self._handle]
        return bool(peers) and now - max(peers) > self._stale_after

    async def _wait_for_handle(self):
        """Stabilise the presence key: first telemetry handle, else fallback."""
        deadline = time.monotonic() + FIRST_FRAME_WAIT_S
        while time.monotonic() < deadline:
            if self._stop.is_set():
                return None
            handle = self._handle_from_frame()
            if handle:
                return handle
            await asyncio.sleep(0.2)
        return self._fallback_handle

    def _handle_from_frame(self):
        if not broadcastable(self._frame):
            # No frame yet: wait for one. A capture playing: its pilot is
            # whoever recorded it, so a reconnect keeps the handle this bridge
            # already knew instead of joining (and, after Stop, broadcasting)
            # under the fallback; with none known yet, it names nobody.
            return self._handle if isinstance(self._frame, dict) else None
        state = (self._frame.get("actor") or {}).get("state") or {}
        handle = (state.get("player_name") or "").strip()
        return handle or None

    # -- callbacks (worker thread) ---------------------------------------------

    def _on_broadcast(self, payload):
        """Receive one broadcast; a malformed one is dropped (see _guard_channel)."""
        try:
            self._receive(payload)
        except Exception as exc:
            self._note_drop("broadcast", exc, _username_of(payload))

    def _note_drop(self, kind, exc, sender=None):
        """Count a dropped message and log at most once per DROP_LOG_INTERVAL_S,
        with its traceback, so that a bug of ours still shows in the log. The
        sender names who to tell apart in a group (review item 55)."""
        self._dropped += 1
        self._drop_sender = peer_handle(sender)
        now = time.monotonic()
        if now - self._drop_logged_at >= DROP_LOG_INTERVAL_S:
            self._drop_logged_at = now
            log.warning("realtime: dropped %d malformed message(s); last from %s: %s, %s: %s",
                        self._dropped, self._drop_sender, kind, type(exc).__name__, exc,
                        exc_info=exc)
            self._dropped = 0

    def _flush_drops(self, now):
        """A sender that goes quiet must not leave its drops uncounted and
        unlogged (review item 54): the periodic check flushes a pending
        count once the interval has passed."""
        if self._dropped and now - self._drop_logged_at >= DROP_LOG_INTERVAL_S:
            self._drop_logged_at = now
            log.warning("realtime: %d malformed message(s) dropped; last from %s",
                        self._dropped, self._drop_sender)
            self._dropped = 0

    MAX_STATE_ROWS = 64

    def _prune_states(self, now):
        """The received-players table shrinks (review item 57): rows of peers
        that left or went stale are dropped, and an ever-growing one is
        capped, oldest out."""
        for handle in list(self._states):
            arrived = self._states[handle][0]
            if handle not in self._online and now - arrived > self._stale_after:
                del self._states[handle]
        excess = len(self._states) - self.MAX_STATE_ROWS
        if excess > 0:
            # Evict offline rows first, oldest out: a flood of invented
            # names must not evict the real online friends (item 63).
            ordered = sorted(self._states, key=lambda handle: self._states[handle][0])
            evict = [handle for handle in ordered if handle not in self._online][:excess]
            if len(evict) < excess:
                evict += [handle for handle in ordered
                          if handle in self._online and handle not in evict][:excess - len(evict)]
            for handle in evict:
                del self._states[handle]

    def _receive(self, payload):
        data = payload.get("payload") or payload
        username = data.get("username")
        # The raw text is the table key: it is matched against the peer's
        # presence key, which arrives as sent. Only the drawn handle is
        # normalized (participant_from_envelope); a non-text one is "Unknown".
        handle = username if isinstance(username, str) and username else "Unknown"
        if handle == self._handle:
            return  # our own echo (broadcast self is on)
        event_data = data.get("event_data") or data
        now = time.monotonic()
        kind = event_data.get("type")
        if kind == PING_TYPE:
            self._last_ping[handle] = now
            return
        if kind == PLAYER_STATE_TYPE:
            self._states[handle] = (now, participant_from_envelope(handle, event_data))
            self._dirty = True

    def _on_presence(self):
        channel = self._channel
        if channel is None:
            return
        try:
            self._online = set(channel.presence.state.keys())
        except Exception:
            log.exception("realtime: presence state read failed")
            return
        # Pings of handles that left presence are dropped: a peer that is
        # gone must never trigger the stale reconnect (review item 14).
        for handle in list(self._last_ping):
            if handle not in self._online:
                del self._last_ping[handle]
        self._dirty = True

    def _publish_participants(self, now):
        rows = merge_participants(
            self._states, self._online, now, self._stale_after, self._handle
        )
        self._bus.publish(PARTICIPANTS_CHANNEL, rows)

    # -- helpers -----------------------------------------------------------------

    def _status(self, state, **details):
        self._bus.publish(REALTIME_STATUS_CHANNEL, {"state": state, **details})

