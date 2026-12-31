"""The realtime bridge: broadcast + presence on one channel of the group's server.

Port of the SCLogAnalyzer bridge design (realtime_bridge.py and
supabase_manager.py patterns; the authoritative map is
docs/sclog-code-map.md §3) in this project's style:

- ONE channel (default ``scdashboard``, deliberately not SCLogAnalyzer's
  ``general``) with presence key = own handle and broadcast self on, and
  one event name (default ``scdashboard-event``) carrying pings and
  player states.
- All network work happens in this object's own thread with its own
  asyncio loop. The message bus thread only stores the latest frame, so
  a broadcast can never stall bus delivery — the trap SCLogAnalyzer fell
  into by broadcasting from its bus handlers.
- No singletons, no import-time side effects (the channels' library is
  imported lazily inside the worker thread), and no wx calls from the
  worker thread: everything reaches the UI through the message bus
  (PARTICIPANTS_CHANNEL rows and REALTIME_STATUS_CHANNEL lifecycle).
- Heartbeat (presence track + ping broadcast) and a peer-silence check
  that reconnects, as in the original design. Solo sessions (no peer has
  ever pinged) never trigger the reconnect: there is no one to miss.
- Groups (2026-12-22): a GroupMembership (helpers.realtime.groups), started
  with the bridge and stopped with it, keeps this PC in its group from its
  own thread: it joins at once and beats every HEARTBEAT_S, whatever the
  websocket, the first telemetry frame or the reconnect backoff are doing.
  Each session waits for its channel (the shared ``channel`` for
  Everyone) and moves when the group is gone (its creator deleted it, or
  it expired). A server without the groups functions keeps the shared
  channel, as before groups existed. The test channel override skips all
  of it.
- Chat (2026-12-25, plan 2026-12-25-overlay-chat): say() takes one line
  from any thread: the player's own line is published at once, the worker
  sends it one a second at most, and the server's echo of it (broadcast:
  self) is the only proof that it left — without the echo in ECHO_WAIT_S
  the line is published again, lost, and once more as sent if the echo comes
  after all. An echo is known by its id, not by the name: another app may
  have the same one. A line whose channel is not the bridge's any
  more is lost and never sent, and one written for another group than the
  session's is not taken. The lines that had not come
  back when the session ends, or the group is switched off, are told lost
  at once (review 305), not when the next session happens to connect.
  When the app quits instead (leave_group) with the session still
  connected, the lines that wait go first, at once — three at most, and
  stop() waits a second for them (review 310). Received lines are cleaned
  and throttled (helpers.realtime.chat). What is said never goes to the log.

- The own state (review 321, plan 2026-12-25-orders-group Task 1): a state
  goes out when others would see something new in it, one a second at most
  (helpers.realtime.pace); what cannot wait — the status, the
  lock — goes at once. Nothing goes out while the game has been quiet (no
  new frame for GAME_QUIET_S), and when somebody enters presence the pace
  hurries, so they see everybody within HELLO_S and not all at once.

- Orders (plan 2026-12-25-orders-group, Task 4): the desk that attach()
  takes (helpers.services.orders_desk) does all of it, and the bridge only
  carries. It tells the desk which group this PC is in, gives it each order
  that comes, whoever sent it (what is good is said by its signature, and
  one's own come back), sends the desk's at the next pass, whatever the pace,
  and adds what it tells to one's own state. An order is for its session: what
  had not gone when that ends does not go in the next.

- A meeting (plan 2026-12-27-meeting, Task 1): the meeting that the window's
  thread holds (helpers.services.meeting) is carried as the desk's is — the
  bridge tells it which group this PC is in, with a desk of the orders or
  without one, and adds what it tells to one's own state, at the pace that
  takes a meeting the others do not know at once.

Configuration (src/config.json.template, section ``realtime``):

    enabled                start the bridge at startup (default false)
    server_url             the address of the group's server
    server_key             the key that opens it
    channel / event        channel and broadcast event names
    username               presence-key fallback until the game says a
                           player_name; then the session joins again with it
    broadcast_interval_s   the least time between two states of yours
                           (default 1.0)
    heartbeat_interval_s   presence track + ping rate (default 30)
    stale_after_s          peer silence before reconnecting (default 120)
"""

import asyncio
import datetime
import logging
import random
import threading
import time
import uuid
from collections import OrderedDict, deque

from ..core.channels import CHAT_CHANNEL, FRAME_CHANNEL, PARTICIPANTS_CHANNEL, REALTIME_STATUS_CHANNEL
from ..core.config_utils import ConfigManager
from ..core.shared_config import refresh_shared
from ..overlay.state import Tracker
from ..services.capture import REPLAY_KEY
from .chat import CHAT_TYPE, Throttle, clean
from .connection import NOT_YET, WRONG_KEY, open_channels, server
from .groups import DEFAULT_GROUP_NAME, REFUSED_S, GroupMembership, api_from_config, error_text, says_later
from .pace import Pace
from .payload import (
    merge_participants,
    participant_from_envelope,
    peer_handle,
    player_state_payload,
    presence_payload,
)
from .wings import WINGS_TYPE

log = logging.getLogger(__name__)

PING_TYPE = "ping"
PLAYER_STATE_TYPE = "player_state"
ORDER_TYPE = "order"

# Group chat (plan 2026-12-25-overlay-chat, Task 1): the worker sends the
# lines say() leaves it one at a time, CHAT_EVERY_S apart, and the
# server's echo of a line (broadcast: self) is the only proof that it
# left — the library swallows a send on a closed connection. Without the
# echo in ECHO_WAIT_S the line is published again, lost. After a stop of the
# network the echo may come later than that: the ids of the last MINE_KEPT
# lines are known, a minute of them. What is said never goes to the log,
# dropped or failed as it is.
CHAT_EVERY_S = 1.0
ECHO_WAIT_S = 6.0
MINE_KEPT = 64
# Review 310: the app quits with lines waiting for their turn at the
# worker's pace (one a second each): they go at once instead, three at
# most — the others listen to three at once from one pilot — and
# stop(leave_group=True) waits for them to go, a second at most.
# Switching the group off does not: its lines keep the tell-lost at once
# of review 305.
CHAT_QUIT_BURST = 3
QUIT_CHAT_WAIT_S = 1.0
# Review 321: the game is closed when _look has seen no new frame for
# GAME_QUIET_S — nothing goes out then, not even the ten seconds' one (today
# the last state is repeated for ever), and it goes on when the game says
# another frame. When somebody enters presence the pace hurries by a random
# time of at most HELLO_S: they see everybody within that, and not all of
# them speak at once.
GAME_QUIET_S = 5.0
SAID_STATES = ("connecting", "connected", "error", "stale", "disabled")
HELLO_S = 3.0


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
# with the configured fallback handle: with the game open its frames are there
# at once. With it closed the group and its chat work all the same, and the
# session joins again when the game says another name (2026-12-25; it waited a
# minute, and then kept the fallback for as long as it ran).
FIRST_FRAME_WAIT_S = 3.0
MAX_BACKOFF_S = 30.0
# A broken or foreign client may send a malformed broadcast every second:
# the drops are counted and logged at most this often, not one per message.
DROP_LOG_INTERVAL_S = 60.0
# How long stop() waits for the session to close: a blink on the window's thread
# (the switch, JOIN, LEAVE), long enough to say goodbye when the app quits.
SWITCH_OFF_WAIT_S = 0.2
QUIT_WAIT_S = 5.0


class RealtimeBridge:
    """One instance per application; owns the realtime thread."""

    def __init__(self, bus, config: ConfigManager | None = None, channel_override: str | None = None,
                 groups_api_factory=None, places=lambda: None, meeting=None, wings=None, shared=None):
        self._bus = bus
        self._config = config or ConfigManager.get_instance()
        # A test channel for this run only (gui --realtime-channel, used with
        # tools/realtime_tester.py): it beats the group's shared channel.
        self._channel_override = (channel_override or "").strip() or None
        # config -> GroupsApi | None; None here means api_from_config.
        self._groups_api_factory = groups_api_factory
        self._membership = None  # the GroupMembership while the bridge runs
        self._desk = None        # who does the orders (attach)
        self._meeting = meeting  # who holds the meeting (the window's thread), or None
        self._wings = wings      # who knows of the group's wings (helpers.realtime.wings), or None
        self._shared = shared    # who shares the saved spots (helpers.services.shared_spots), or None
        self._desk_lock = threading.Lock()  # a group is not told after stop(); the desk never needs it
        self._orders = deque()   # what the desk gives, until the next pass; under _chat_lock
        self._load_settings()

        self._stop = threading.Event()
        self.said = {}  # the last content of the group's two channels, for who comes to them later
        self._thread: threading.Thread | None = None
        self._subscription = None

        # Shared between the bus thread and the worker thread.
        self._frame = None          # latest telemetry frame dict
        self._tracker = Tracker(places=places)  # own-state derivation (worker thread only)
        self._seen = None           # the last frame that the tracker saw

        # Worker-thread only.
        self._channel = None
        self._handle = None
        self._states = {}           # handle -> (monotonic arrival, row)
        self._online = set()
        self._last_ping = {}        # handle -> monotonic
        self._pace = None           # the session's own-state pace (review 321)
        self._frame_seen_at = None  # when _look last saw a new frame (review 321)
        self._dirty = False
        self._dropped = 0                 # malformed broadcasts since the last log
        self._drop_logged_at = -DROP_LOG_INTERVAL_S
        self._drop_sender = "Unknown"     # last dropped message's sender

        # Chat (plan 2026-12-25): say() runs on the window's thread and the
        # rest on this object's worker, so what they share is locked. The
        # outbox holds the lines say() leaves for the worker: (text, the
        # channel it is for, id, handle). The throttles count what is
        # received: one a second from one pilot (three at once, the network
        # delivers in bunches) and ten at once from anyone together.
        self._chat_lock = threading.Lock()
        self._chat_outbox = deque()
        self._chat_connected = False  # between the connected status and the end of the session
        self._chat_group = ""         # the id of the group the session is in ("": Everyone)
        self._chat_last = 0.0         # worker: when the last chat line left
        self._chat_echoes = {}        # id -> (deadline, handle, text); under _chat_lock (review 305)
        self._chat_mine = OrderedDict()  # id -> (handle, text) of the last lines sent, None once back; same lock
        self._chat_quit = threading.Event()     # the app quits: what waits in the outbox goes at once (review 310)
        self._chat_flushed = threading.Event()  # the at-once lines have gone: stop() waits on this, not on the lock
        self._refused = False  # the server did not take the key in the last session
        self._chat_one = Throttle(1.0, 3)
        self._chat_crowd = Throttle(5.0, 10)

    def _load_settings(self):
        """Read the realtime settings; shared (group) values win (shared_config)."""
        config = self._config
        self._url, self._key = server(config)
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

    def attach(self, desk):
        """Who does the group's orders (helpers.services.orders_desk), before
        start(). It outlives the bridge: another one takes this one's place."""
        self._desk = desk
        desk.send = self.send_order

    def start(self):
        if self._thread is not None:
            return
        self._stop.clear()
        self._status("connecting")  # what the one before said is not of this one
        self._subscription = self._bus.subscribe(FRAME_CHANNEL, self._on_frame_message)
        self._membership = self._make_membership()
        if self._membership is not None:
            self._membership.start()
        elif self._channel_override and self._meeting is not None:
            self._meeting.entered(self._channel_override)  # nobody else is on it: it is as a group of one's own
        self._thread = threading.Thread(target=self._run, name="realtime-bridge", daemon=True)
        self._thread.start()

    def _make_membership(self):
        """The group membership for this run, or None: a test channel, or no
        server for the groups (the shared channel then)."""
        if self._channel_override:
            return None
        api = (self._groups_api_factory or api_from_config)(self._config)
        if api is None:
            return None
        return GroupMembership(self._config, api, handle=self._current_handle, on_status=self._status,
                               on_joined=self._entered)

    def _entered(self, joined):
        """This PC is in another group (the membership's thread): the meeting has
        to know which, and the desk too, with the key that checks its orders."""
        group = joined.group_id or ""
        with self._desk_lock:
            if self._stop.is_set():
                return  # the bridge that took its place tells them now
            if self._meeting is not None:
                self._meeting.entered(group)
            if self._wings is not None:
                self._wings.entered(group)
            if self._shared is not None:
                self._shared.entered(group)
            if self._desk is not None:
                self._desk.entered(group, joined.name, joined.orders_key)

    @property
    def handle(self) -> str:
        """This player's name, as the others see it."""
        return self._current_handle()

    def _current_handle(self):
        """The name for the group's member row: the session's handle, else the
        latest frame's, else the configured fallback."""
        return self._handle or self._handle_from_frame() or self._fallback_handle

    def stop(self, leave_group: bool = False):
        """Stop the session and the membership, for good: a stopped bridge is
        not started again. leave_group (the app quits) also leaves the group,
        waiting a moment for the LEAVE and for the session to close; switching
        the group off does not, so a quick off and on keeps the group, and a
        session slow to close ends on its own without telling anybody more:
        the next bridge may be running already. The lines that had not come
        back are told lost here, at once, before _stop is set: a stopped
        session publishes nothing (review 305). Quitting with the session
        connected first lets the lines that wait go at once (review 310):
        _flush_chat_on_quit waits for them, a second at most."""
        if leave_group:
            self._flush_chat_on_quit()
        if self._membership is not None:
            self._membership.stop(leave=leave_group)  # a call still out is let finish unused
        self._tell_lost_pending()
        self._stop.set()
        with self._desk_lock:  # after the last word of the membership, if it was saying it
            if self._desk is not None:
                self._desk.entered("", "", "")
            if self._meeting is not None:
                self._meeting.entered("")
            if self._wings is not None:
                self._wings.entered("")
            if self._shared is not None:
                self._shared.entered(None)
        thread = self._thread
        if thread is not None:
            thread.join(QUIT_WAIT_S if leave_group else SWITCH_OFF_WAIT_S)
        self._thread = None
        if self._subscription is not None:
            self._bus.unsubscribe(self._subscription)
            self._subscription = None

    # -- the group's door ------------------------------------------------------

    def say(self, text, group=None) -> str:
        """One line to the group, callable from any thread (the window's is
        the usual one): "" when the bridge takes the message — an empty one
        is taken and sends nothing — "not connected to the group" when no
        session is connected right now. `group` is the id of the one that it
        is written for ("": Everyone; None: whichever it is): the session may
        have moved to another by itself, whose pilots must not read it. The
        own line is published at once; the worker sends it, one a second at
        most. What is said never goes to the log."""
        with self._chat_lock:
            if self._stop.is_set() or not self._chat_connected:
                return "not connected to the group"
            membership = self._membership  # none on a test channel, and off without the groups functions
            if group is not None and membership is not None and not membership.off and group != self._chat_group:
                return "the group has changed"
            line = clean(text)
            if not line:
                return ""
            handle = self._handle or ""
            self._publish(CHAT_CHANNEL, {"handle": handle, "text": line, "own": True, "lost": False})
            self._chat_outbox.append((line, self._channel_name, uuid.uuid4().hex[:8], handle))
        return ""

    def send_order(self, event_data) -> bool:
        """An order of the desk's, for the next pass of the loop; False when
        there is no session to take it. From any thread, and it waits for none."""
        with self._chat_lock:
            if self._stop.is_set() or not self._chat_connected:
                return False
            self._orders.append(event_data)
            return True

    # -- bus thread -----------------------------------------------------------

    def _on_frame_message(self, message):
        """Bus thread: store the frame; never touch the network here."""
        self._frame = message.content

    def _look(self, now: float):
        """The tracker sees each new frame that the loop finds, some ten a second. What
        takes several of them to know (the tunnel of a gate, the side being hit) it never
        knew with one a second, which is how often a state goes out."""
        frame = self._frame
        if frame is not self._seen and broadcastable(frame):
            self._seen = frame
            self._frame_seen_at = now  # the game is talking (review 321)
            self._tracker.update(frame, now)

    def _own_envelope(self, now: float):
        """The own player_state envelope from the latest frame, or None when
        there is nothing to send: no frame yet, or a capture playing."""
        frame = self._frame
        if not broadcastable(frame):
            return None
        state = self._tracker.update(frame, now)
        told = self._desk.told() if self._desk is not None else {}
        if self._meeting is not None:
            told = {**told, **self._meeting.told()}
        return self._envelope({**player_state_payload(state, self._handle), **told})

    def _envelope(self, event_data):
        return {
            "username": self._handle,
            "timestamp": datetime.datetime.now().isoformat(),
            "event_data": event_data,
        }

    # -- worker thread ---------------------------------------------------------

    def _run(self):
        backoff, refused = 1.0, REFUSED_S[0]
        while not self._stop.is_set():
            self._refused = False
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
            if self._refused:  # the key is not the server's: PASTE brings another bridge, and this one asks seldom
                self._stop.wait(refused)
                refused = min(refused * 2, REFUSED_S[1])
                continue
            refused = REFUSED_S[0]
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

        if not self._url:
            log.warning("realtime: no server; not connecting")
            self._status("disabled", detail=NOT_YET)
            return False, False
        if result == "wrong-key":
            return self._turned_away()

        handle = await self._wait_for_handle()
        if handle is None:
            return False, False  # stopped while waiting

        # The group's channel, from the membership (it joined on its own
        # thread, already before any handle): wait until it has one.
        membership = self._membership
        group_name, group_id = DEFAULT_GROUP_NAME, ""
        if membership is not None:
            while not membership.ready.is_set():
                if self._stop.is_set():
                    return False, False
                await asyncio.sleep(0.1)
            membership.changed.clear()
            joined = membership.joined()
            if joined is not None:
                group_name, group_id = joined.name, joined.group_id or ""
                if joined.channel:
                    self._channel_name = joined.channel

        # `connect` is a test seam: the tests drive the session with a fake
        # client, including its receive loop.
        client = await (connect or open_channels)(self._url, self._key)
        channel = None
        try:
            try:
                await client.realtime.connect()
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)  # the server's, when it answered
                if status == 401:
                    return self._turned_away()
                said = str(exc).replace(self._key, "<key>")  # the library's own errors may say the whole address
                log.warning("realtime: connect failed: %s", said)
                if says_later(status):
                    self._status("error", detail=error_text("later"))
                else:
                    self._status("error", code=type(exc).__name__, details=said)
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
            self._pace = Pace(self._broadcast_interval)  # review 321
            with self._chat_lock:
                self._chat_group = group_id
                self._chat_connected = True  # from here on say() takes lines
            self._status("connected", channel=self._channel_name, handle=handle, group=group_name)
            log.info("realtime: connected to %s as %s", group_name, handle)

            last_heartbeat = 0.0
            # who starts together, or comes back together from a cut, must not
            # ping together for ever: ten pings are 110 messages in one second
            next_ping = time.monotonic() + random.uniform(0, self._heartbeat_interval)
            last_check = 0.0
            while not self._stop.is_set():
                now = time.monotonic()

                if membership is not None and membership.changed.is_set():
                    # the group is gone: the membership joined Everyone
                    log.info("realtime: the group changed; moving channel")
                    return True, True

                name = self._handle_from_frame()
                if name and name != self._handle:
                    # joined before the game said who plays: the name is the key of
                    # everything one sends, so it is a new session
                    log.info("realtime: the game says the player's name; joining again with it")
                    return True, True

                while self._orders:
                    await channel.send_broadcast(self._event, self._envelope(self._orders.popleft()))
                wings = self._wings.due(now) if self._wings is not None else None
                if wings is not None:
                    await channel.send_broadcast(self._event, self._envelope(wings))

                self._look(now)
                # Review 321: the own envelope is built each pass and sent
                # only when the pace says that it is due, and never while
                # the game has been quiet: the last new frame more than
                # GAME_QUIET_S old is the game closed.
                if self._frame_seen_at is None or now - self._frame_seen_at <= GAME_QUIET_S:
                    envelope = self._own_envelope(now)
                    if envelope is not None:
                        state = envelope["event_data"]
                        if self._pace.due(state, now):
                            self._pace.sent(state, now)
                            await channel.send_broadcast(self._event, envelope)

                if now - last_heartbeat >= self._heartbeat_interval:
                    last_heartbeat = now
                    try:
                        await channel.track(presence_payload(self._handle))
                    except Exception:
                        log.exception("realtime: presence track failed")

                if now >= next_ping:
                    next_ping = now + self._heartbeat_interval
                    await channel.send_broadcast(self._event, self._envelope({"type": PING_TYPE}))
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

                await self._pump_chat(now, channel)

                await asyncio.sleep(0.1)
        finally:
            with self._chat_lock:
                self._chat_connected = False  # the session is over: say() says so
                self._orders.clear()
            # Review 305: the connection died (or the group moved): the lines
            # that had not come back are told lost at once, not when the next
            # session happens to connect — which may be minutes later or never.
            self._tell_lost_pending()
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

    def _turned_away(self):
        """The end of a session whose key the server does not take: its owner has changed
        it, most likely. Nothing else is asked for, and the next session comes late."""
        log.warning("realtime: the server does not take this key")
        self._status("error", detail=WRONG_KEY)
        self._refused = True
        return True, False

    async def _pump_chat(self, now: float, channel):
        """Worker thread: tell the player about the echoes that did not come
        back in ECHO_WAIT_S, drop the queued lines whose channel is not the
        bridge's any more, and send the rest one at a time, CHAT_EVERY_S
        apart. The group may have moved between the click and the send: a
        line for one channel never reaches another, and it is told lost at
        once rather than after a send pace that will never come. What is
        said never goes to the log. When the app quits (review 310) what
        waits goes at once instead, three lines at most, and the worker
        says so (_chat_flushed) for stop() to wait on."""
        while True:  # lines for a channel that is gone are lost at once
            with self._chat_lock:
                item = (self._chat_outbox.popleft()
                        if self._chat_outbox and self._chat_outbox[0][1] != self._channel_name else None)
                if item is not None:
                    text, _gone, _msg_id, handle = item
                    self._publish(CHAT_CHANNEL, {"handle": handle, "text": text, "own": True, "lost": True})
            if item is None:
                break
        # How many lines this pump sends: one at the pace, or — the app quits,
        # review 310 — what waits at once, three at most, because the others
        # listen to three at once from one pilot. Once those have gone
        # (_chat_flushed) the budget is 0, so the pump does not keep sending
        # while stop() waits for the LEAVE and more than three go with nobody
        # told of the rest (review 314); the end of the session tells them
        # lost, as before.
        if self._chat_quit.is_set():
            budget = 0 if self._chat_flushed.is_set() else CHAT_QUIT_BURST
        elif self._chat_outbox and now - self._chat_last >= CHAT_EVERY_S:
            budget = 1
        else:
            budget = 0
        while budget > 0 and self._chat_outbox:
            with self._chat_lock:
                item = self._chat_outbox.popleft() if self._chat_outbox else None
                if item is not None:
                    text, _want, msg_id, handle = item
                    self._chat_last = now
                    # The echo is the only proof the line left: the library
                    # swallows a send on a closed connection, so a send that
                    # fails or goes nowhere simply never comes back. It is
                    # registered under the same lock as the pop (review 305),
                    # so a line is never untracked between the pop and the
                    # send, however stop() and the session's end interleave.
                    self._chat_echoes[msg_id] = (now + ECHO_WAIT_S, handle, text)
                    self._chat_mine[msg_id] = (handle, text)
                    if len(self._chat_mine) > MINE_KEPT:
                        self._chat_mine.popitem(last=False)
            if item is None:
                break
            budget -= 1
            try:
                await channel.send_broadcast(self._event, {
                    "username": self._handle,
                    "timestamp": datetime.datetime.now().isoformat(),
                    "event_data": {"type": CHAT_TYPE, "id": msg_id, "text": text},
                })
            except Exception:
                pass  # the echo will not come, and the line is told lost
        if self._chat_quit.is_set():
            self._chat_flushed.set()  # what could go at once has gone: stop() waits on this
        with self._chat_lock:  # _chat_echoes is shared with stop()'s tell (review 305)
            expired = [(msg_id, self._chat_echoes.pop(msg_id))
                       for msg_id, (deadline, _h, _t) in list(self._chat_echoes.items())
                       if now >= deadline]
            for _msg_id, (_deadline, handle, text) in expired:
                self._publish(CHAT_CHANNEL, {"handle": handle, "text": text, "own": True, "lost": True})

    def _tell_lost_pending(self):
        """Tell lost, at once, the lines that had not come back when the
        session ended or the group is switched off (review 305): the ones on
        their way first — sent, their echo not back — and then the ones
        waiting in the outbox. Each one once: both tables are emptied under
        the lock, so a line the session's end or a stop() has taken cannot be
        told twice, and the publishing is under the same lock — a stopped
        session publishes nothing, so the tell must run before _stop is set
        (stop()) and cannot be cut off by it mid-tell. What had come back is
        not told: its echo left it in _chat_echoes."""
        with self._chat_lock:
            on_their_way = list(self._chat_echoes.values())
            self._chat_echoes.clear()
            waiting = list(self._chat_outbox)
            self._chat_outbox.clear()
            for _deadline, handle, text in on_their_way:
                self._publish(CHAT_CHANNEL, {"handle": handle, "text": text, "own": True, "lost": True})
            for text, _channel, _msg_id, handle in waiting:
                self._publish(CHAT_CHANNEL, {"handle": handle, "text": text, "own": True, "lost": True})

    def _flush_chat_on_quit(self):
        """Review 310: the app quits (leave_group) with lines waiting for
        their second in line at the worker's pace. Instead of their turn —
        and instead of the tell-lost that follows a session ending at once —
        the worker sends what waits at once, three lines at most (the others
        listen to three at once from one pilot), and this waits for them to
        go, a second at most; the ones beyond that keep the tell-lost as
        now. The wait never holds _chat_lock — the worker needs it to send —
        and ends early when the session ends meanwhile: its end tells them
        lost, as review 305. With no session connected there is nothing to
        wait for: no wait, as with a dead connection."""
        with self._chat_lock:
            if not self._chat_connected or not self._chat_outbox:
                return
            self._chat_quit.set()
        deadline = time.monotonic() + QUIT_CHAT_WAIT_S
        while time.monotonic() < deadline:
            if self._chat_flushed.is_set():
                return
            with self._chat_lock:
                if not self._chat_connected:
                    return  # the session ended meanwhile: its end tells them lost
            time.sleep(0.02)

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
        """The presence key: the first telemetry handle, else the fallback, until the
        game says another."""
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
        event_data = data.get("event_data") or data
        kind = event_data.get("type") if isinstance(event_data, dict) else None
        if kind == ORDER_TYPE:
            if self._desk is not None:
                self._desk.hear(event_data)
            return
        # Our own echoes (broadcast self is on): a chat line is known by its id, for
        # two pilots that the game has not named yet are both Unknown, and there is
        # the same player on two PCs; the rest goes by the name.
        if self._came_back(event_data.get("id")) if kind == CHAT_TYPE else handle == self._handle:
            return
        now = time.monotonic()
        if kind == PING_TYPE:
            self._last_ping[handle] = now
            return
        if kind == PLAYER_STATE_TYPE:
            row = participant_from_envelope(handle, event_data)
            if not self._chat_group and not self._channel_override:
                row["meet"] = None  # Everyone has no meetings, though an app that was changed may send them
            row["heard"] = now
            self._states[handle] = (now, row)
            self._dirty = True
        elif kind == WINGS_TYPE:
            if self._wings is not None:
                self._wings.hear(handle, event_data, self._online)
        elif kind == CHAT_TYPE:
            self._receive_chat(handle, event_data, now)

    def _came_back(self, msg_id) -> bool:
        """Whether a chat line is one of ours, back from the server: the only proof
        that it left. One already told lost had left after all, and is said again."""
        with self._chat_lock:  # shared with stop()'s tell (review 305)
            if not isinstance(msg_id, str) or msg_id not in self._chat_mine:
                return False
            said, self._chat_mine[msg_id] = self._chat_mine[msg_id], None
            if self._chat_echoes.pop(msg_id, None) is None and said is not None:
                handle, text = said
                self._publish(CHAT_CHANNEL, {"handle": handle, "text": text, "own": True, "lost": False})
            return True

    def _receive_chat(self, handle, event_data, now):
        """One chat line from a peer (worker thread): its text and its name
        cleaned like every text of theirs, and heard only as the design
        allows — one a second from the same pilot (three at once, the
        network delivers in bunches) first, and the ten at once from anyone
        together only for what passed it (review 303): a pilot that floods
        spends its own bucket, not everybody's turn. A pilot is the name that
        shows: with letters that nobody sees after it, it is the same one. A
        line that says nothing is dropped without a sound; what is said never
        goes to the log."""
        text = clean(event_data.get("text"))
        if not text:
            return
        name = peer_handle(clean(handle))
        if not self._chat_one.allows(name, now):  # one bucket per pilot, first
            return
        if not self._chat_crowd.allows("", now):  # one bucket for everyone together
            return
        self._publish(CHAT_CHANNEL, {"handle": name, "text": text, "own": False, "lost": False})

    def _on_presence(self):
        channel = self._channel
        if channel is None:
            return
        try:
            online = set(channel.presence.state.keys())
        except Exception:
            log.exception("realtime: presence state read failed")
            return
        # Review 321: somebody new hurries the pace — they see everybody's
        # state within HELLO_S, and not all at once (the time is at random).
        # Not at once: several may be coming, and one state is for all of them.
        # Not for oneself (the session's first track), and not for one that
        # leaves: going says nothing.
        came = online - self._online
        self._online = online
        if self._pace is not None and any(h != self._handle for h in came):
            self._pace.hurry(time.monotonic() + random.uniform(HELLO_S / 2, HELLO_S))
        if self._wings is not None and came:
            self._wings.came(time.monotonic())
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
        self._publish(PARTICIPANTS_CHANNEL, rows)

    # -- helpers -----------------------------------------------------------------

    def _status(self, state, **details):
        self._publish(REALTIME_STATUS_CHANNEL, {"state": state, **details})

    def _publish(self, channel, content):
        if not self._stop.is_set():  # a stopped session still closing has nothing to say
            if channel == PARTICIPANTS_CHANNEL or channel == REALTIME_STATUS_CHANNEL and content["state"] in SAID_STATES:
                self.said = {**self.said, channel: content}
            self._bus.publish(channel, content)
