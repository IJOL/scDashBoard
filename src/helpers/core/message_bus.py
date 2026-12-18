"""Minimal publish/subscribe message bus.

One daemon worker thread delivers every message to every subscriber of its
channel, in FIFO order. Callbacks run on that worker thread, never on the wx
main thread: handlers that touch the UI must marshal with wx.CallAfter.

Two flavours share one queue:

- channels: ``publish(name, content)`` / ``subscribe(name, callback)`` — the
  callback receives the whole :class:`Message`.
- events: ``emit(name, **fields)`` / ``on(name, callback)`` — the callback
  receives the fields only. An event is a channel named ``event.<name>``, so
  channel subscribers also see every event.
"""

import logging
import queue
import threading
import time
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

EVENT_PREFIX = "event."


@dataclass
class Message:
    """One published payload, delivered as-is to every subscriber."""

    channel: str
    content: object
    timestamp: float
    level: str = "INFO"
    metadata: dict = field(default_factory=dict)


class MessageBus:
    """Thread-safe pub/sub hub; instantiate one per application."""

    def __init__(self):
        self._lock = threading.Lock()
        self._by_channel: dict[str, list[str]] = {}
        self._subscriptions: dict[str, tuple[str, object]] = {}
        self._next_id = 0
        self._queue: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None

    # -- lifecycle ------------------------------------------------------

    def start(self):
        with self._lock:
            if self._worker is not None:
                return
            self._worker = threading.Thread(target=self._run, name="message-bus", daemon=True)
            self._worker.start()

    def stop(self, timeout: float = 5.0):
        self._queue.put(None)
        worker = self._worker
        if worker is not None:
            worker.join(timeout)
        with self._lock:
            self._worker = None

    # -- channels ---------------------------------------------------------

    def publish(self, channel: str, content, level: str = "INFO", **metadata):
        """Queue *content* for every subscriber of *channel*."""
        self._queue.put(
            Message(
                channel=channel,
                content=content,
                timestamp=time.time(),
                level=level,
                metadata=metadata,
            )
        )

    def subscribe(self, channel: str, callback) -> str:
        """Register ``callback(message)`` on *channel*; returns a subscription id."""
        with self._lock:
            self._next_id += 1
            subscription_id = f"sub-{self._next_id}"
            self._subscriptions[subscription_id] = (channel, callback)
            self._by_channel.setdefault(channel, []).append(subscription_id)
            return subscription_id

    def unsubscribe(self, subscription_id: str):
        with self._lock:
            entry = self._subscriptions.pop(subscription_id, None)
            if entry is None:
                return
            channel = entry[0]
            ids = self._by_channel.get(channel)
            if ids and subscription_id in ids:
                ids.remove(subscription_id)

    # -- events -----------------------------------------------------------

    def emit(self, name: str, **fields):
        """Publish *fields* as an event on channel ``event.<name>``."""
        self.publish(EVENT_PREFIX + name, fields, metadata={"is_event": True, "event": name})

    def on(self, name: str, callback) -> str:
        """Register ``callback(**fields)`` on event *name*."""

        def wrapped(message: Message):
            callback(**message.content)

        return self.subscribe(EVENT_PREFIX + name, wrapped)

    # -- internals ----------------------------------------------------------

    def _run(self):
        while True:
            message = self._queue.get()
            if message is None:
                break
            with self._lock:
                ids = list(self._by_channel.get(message.channel, ()))
            for subscription_id in ids:
                with self._lock:
                    entry = self._subscriptions.get(subscription_id)
                if entry is None:
                    continue
                try:
                    entry[1](message)
                except Exception:
                    log.exception("bus subscriber failed on channel %r", message.channel)