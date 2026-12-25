r"""What the realtime tests share: a made-up server that joins several apps in memory. What
one sends on a channel reaches everybody on it, the sender included, as Supabase does with
`broadcast: self`; who is there is known by presence. No network, no window.

Not a test file: tests/test_chat.py, tests/test_pace.py and others import it.
"""

import asyncio
import contextlib
import threading
import time
import types

from helpers.core.channels import CHAT_CHANNEL, REALTIME_STATUS_CHANNEL
from helpers.realtime import bridge as bridge_module
from helpers.realtime.bridge import RealtimeBridge
from helpers.realtime.groups import JoinedGroup

bridge_module.refresh_shared = lambda _config: "defaults"  # no network


class Server:
    def __init__(self):
        self.channels = {}
        self.sent = []       # (channel name, sender, event_data)
        self.counted = []    # (when, how many messages it is for Supabase: one sent and one for each that gets it)
        self.deaf = False    # what is sent goes nowhere, as on a dead connection
        self.broken = False  # sending fails, and the session ends

    def deliver(self, name, event, data):
        self.sent.append((name, data["username"], data["event_data"]))
        if self.deaf:
            return
        there = list(self.channels.get(name, []))
        self.counted.append((time.monotonic(), 1 + len(there)))
        for channel in there:
            channel._handle_message(types.SimpleNamespace(event=event, payload={"type": "broadcast", "event": event, "payload": data}))

    def of_kind(self, kind, sender=None):
        """[(channel name, sender, event_data)] of that type, of one sender or of all."""
        return [(name, who, data) for name, who, data in list(self.sent) if data.get("type") == kind and sender in (None, who)]

    def chats(self):
        return self.of_kind("chat")

    def presence_changed(self, name):
        there = list(self.channels.get(name, []))
        state = {channel.key: [channel.tracked] for channel in there if channel.tracked is not None}
        for channel in there:
            channel.presence.state = dict(state)
            channel.on_sync()


class Channel:
    def __init__(self, server, name, key=""):
        self.server, self.name, self.key, self.callback = server, name, key, None
        self.presence, self.tracked, self.on_sync = types.SimpleNamespace(state={}), None, lambda: None

    def on_presence_sync(self, callback):
        self.on_sync = callback

    def on_presence_join(self, _callback):
        pass

    on_presence_leave = on_presence_join

    def on_broadcast(self, event, callback):
        self.callback = callback

    async def subscribe(self, done):
        self.server.channels.setdefault(self.name, []).append(self)
        done("SUBSCRIBED")

    async def track(self, payload):
        self.tracked = payload
        self.server.presence_changed(self.name)

    async def unsubscribe(self):
        with contextlib.suppress(ValueError):
            self.server.channels.get(self.name, []).remove(self)
        self.server.presence_changed(self.name)

    async def send_broadcast(self, event, data):
        if self.server.broken:
            raise ConnectionError("the connection is gone")
        self.server.deliver(self.name, event, data)

    def _handle_message(self, message):
        self.callback(message.payload)


class Config(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def set(self, key, value, save=True):
        self[key] = value


class Bus:
    """A bus that calls its listeners at once, and remembers all; `said` and `states` are
    the chat's and the group's, for a test to look at and to empty."""

    def __init__(self):
        self.published, self.listeners, self.said, self.states = [], [], [], []

    def publish(self, channel, content):
        self.published.append((channel, content))
        {CHAT_CHANNEL: self.said, REALTIME_STATUS_CHANNEL: self.states}.get(channel, []).append(content)
        for name, callback in list(self.listeners):
            if name == channel:
                callback(types.SimpleNamespace(content=content))

    def subscribe(self, channel, callback):
        self.listeners.append((channel, callback))
        return channel, callback

    def unsubscribe(self, subscription):
        if subscription in self.listeners:
            self.listeners.remove(subscription)

    def on(self, channel):
        return [content for name, content in list(self.published) if name == channel]


def frame(handle, **extra):
    return {"game": {"state": "GAME_STATE_IN_GAME"},
            "actor": {"vitals": {"health": {"current": 100.0}}, "state": {"player_name": handle}}, **extra}


class Member:
    """A membership that is in that group already ("": Everyone)."""

    off = False

    def __init__(self, group_id, name, channel, **more):
        self.group = JoinedGroup(group_id or None, name, channel, **more)
        self.ready, self.changed = threading.Event(), threading.Event()
        self.ready.set()

    def joined(self):
        return self.group

    def stop(self, leave=False):
        pass


class Pilot:
    """One app's bridge on the made-up server, its session in a thread of its own. `how`
    goes to the bridge; without a `member` it is on a test channel."""

    def __init__(self, server, handle, channel="scdashboard", member=None, interval=0.2, how=None, **extra):
        self.server, self.bus, self.handle = server, Bus(), handle
        self.config = Config({
            "realtime.supabase_key": "x", "realtime.supabase_url": "https://abc.supabase.co", "realtime.channel": channel,
            "realtime.broadcast_interval_s": interval})
        self.bridge = RealtimeBridge(self.bus, self.config, channel_override=None if member else channel, **(how or {}))
        if member is not None:
            self.bridge._membership = member
        self.bridge._frame = frame(handle, **extra)
        self.thread, self.ended = None, None  # `ended`: what the session answered

    def join(self):
        async def connect(_url, _key):
            async def nothing():
                pass
            client = types.SimpleNamespace()
            client.realtime = types.SimpleNamespace(
                connect=nothing, close=nothing, _listen_task=asyncio.get_running_loop().create_future(),
                channel=lambda name, config: Channel(self.server, name, config["config"]["presence"]["key"]))
            return client

        def session():
            with contextlib.suppress(ConnectionError):
                self.ended = asyncio.run(self.bridge._session(connect=connect))

        self.thread = threading.Thread(target=session, daemon=True)
        self.thread.start()
        wait(lambda: any(state.get("state") == "connected" for state in self.bus.states))
        return self

    def leave(self):
        self.bridge.stop()
        if self.thread is not None:
            self.thread.join(3)


def wait(ready, seconds=3.0):
    """True as soon as `ready` is; False when it never was."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if ready():
            return True
        time.sleep(0.02)
    return ready()


@contextlib.contextmanager
def table(*handles, **how):
    """A server and its pilots, already connected."""
    server = Server()
    pilots = [Pilot(server, handle, **how).join() for handle in handles]
    try:
        yield (server, *pilots)
    finally:
        for pilot in pilots:
            pilot.leave()
