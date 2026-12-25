"""The group's chat words: what one line may carry, and how often.

A chat message is one more kind of event on the group's channel (plan
2026-12-25-overlay-chat, Task 1): one line of at most TEXT_MAX characters,
sent and received by the realtime bridge and published on the message bus.
Nothing here touches the network, the bus or a window — the bridge does
the sending and the receiving, and this module only shapes and counts the
words.

- clean(value): the one bounded line a message (or a name) may carry —
  every run of white space one space, no character of the Unicode
  categories Cc, Cf, Co, Cs or Cn that is not white space itself (the
  control characters, the format ones — the bidi turns, the zero-width
  spaces, the soft hyphen — private use, surrogates and unassigned), at
  most TEXT_MAX characters; "" for anything that is not text. Accents
  and ñ stay, two at most on each letter (payload.unpiled).
- Throttle(rate, burst).allows(key, now): a token bucket for each key —
  `burst` at once, then `rate` per second — with at most 256 keys, the
  oldest (least recently used) out.
"""

import threading
import unicodedata
from collections import OrderedDict

from .payload import unpiled

CHAT_TYPE = "chat"
TEXT_MAX = 200

# The categories that never reach a screen or the channel: Cc control, Cf
# format (the bidi turns, the zero-width spaces, the soft hyphen), Co
# private use, Cs surrogates, Cn unassigned. White space among them (the
# line breaks and the tabs are Cc) is not dropped but collapsed into one
# space, like every other run of white space.
_FORBIDDEN = frozenset(("Cc", "Cf", "Co", "Cs", "Cn"))


def clean(value) -> str:
    """One bounded line of `value`: "" unless it is text, every run of white
    space (line breaks included) one space, nothing of a forbidden category
    that is not white space, at most TEXT_MAX characters. Accents stay.

    Only the first TEXT_MAX * 20 characters are looked at (review 304):
    nobody types that much into a chat line, and a huge one must not cost
    the thread the group and the window share, per message, before any
    limit.
    """
    if not isinstance(value, str):
        return ""
    prefix = value[:TEXT_MAX * 20]
    kept = [ch for ch in prefix if ch.isspace() or unicodedata.category(ch) not in _FORBIDDEN]
    return " ".join(unpiled("".join(kept)).split())[:TEXT_MAX]


class Throttle:
    """A token bucket for each key: `burst` messages at once, then `rate`
    per second. At most 256 keys are kept and the oldest (least recently
    used) is dropped, so a flood of invented keys cannot grow it. A clock
    that goes back only stops a bucket's refill; it never breaks one."""

    MAX_KEYS = 256

    def __init__(self, rate: float, burst: int):
        self._rate = float(rate)
        self._burst = float(burst)
        self._buckets: "OrderedDict[str, list]" = OrderedDict()  # key -> [tokens, last seen]
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._buckets)

    def allows(self, key, now: float) -> bool:
        """True when `key` may go once at `now` (monotonic); one of its
        tokens is then spent."""
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.MAX_KEYS:
                    self._buckets.popitem(last=False)  # the oldest out
                bucket = [self._burst, now]
                self._buckets[key] = bucket
            else:
                self._buckets.move_to_end(key)
            tokens, last = bucket
            if now > last:  # a clock that goes back refills nothing
                bucket[0] = min(self._burst, tokens + (now - last) * self._rate)
                bucket[1] = now
            if bucket[0] >= 1.0:
                bucket[0] -= 1.0
                return True
            return False
