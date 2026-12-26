"""The group's connection: its server, and the key that opens it.

The group's owner posts two lines on Discord, the server's address and the key
(relay/README.md says how they are made). A participant copies the message and
SETTINGS' PASTE CONNECTION hands the clipboard's text here. The two lines are
found wherever they sit: in either order, with a greeting around them, inside
a Discord code block or single backticks, in Discord's <link> form, with
Windows line ends. Only a line's first word counts ("https://x.dev (ours)" is
the server), and the scheme is saved lower-case. Anything else is ignored.

A refusal says why without repeating any line, so the key never reaches an
error text.

Everything that calls the server asks here which one it is (server), says who
it is (WHO) and, for the live channels, opens them here (open_channels).
"""

import re
import types

from version import VERSION

EMPTY = "the clipboard is empty"
NO_URL = "the clipboard has no server (a line starting with https://)"
NO_KEY = "the clipboard has no key (a line starting with scd_)"
HALF_KEY = "the key is not whole: copy its line again"
TWO_URLS = "the clipboard has more than one https:// line"
TWO_KEYS = "the clipboard has more than one key line"
NOT_YET = "no connection yet: use PASTE CONNECTION in SETTINGS"
WRONG_KEY = "the server does not take this key: copy the new connection and use PASTE CONNECTION in SETTINGS"

URL_KEY = "realtime.server_url"
KEY_KEY = "realtime.server_key"
SCHEME = "https://"
KEY_START = "scd_"
KEY = re.compile(r"scd_[A-Za-z0-9_-]{43}")  # 32 random bytes, in base64url
# This PC's own is for the checks. With a "?", a "#" or an "@" the channels' library would refuse
# it, with an error that says the whole address aloud, key included.
ADDRESS = re.compile(r"(https://[^\s/?#@:\[\]]+|http://(127\.0\.0\.1|localhost))(:\d+)?(/[^\s?#]*)?")
WRAPPERS = "`<>"  # Discord's code spans and its <link> without a preview

# Who calls, in every HTTP call: Cloudflare turns away Python's own name with a 403
# before the server sees it (tried on 2026-12-26).
WHO = f"scDashBoard/{VERSION}"


class ConnectionTextError(ValueError):
    """The text holds no usable connection; the message says why."""


def usable_address(text) -> bool:
    """Whether the app would call it."""
    return isinstance(text, str) and ADDRESS.fullmatch(text.strip().rstrip("/")) is not None


def usable_key(text) -> bool:
    """Whether it is a whole key of a server of ours."""
    return isinstance(text, str) and KEY.fullmatch(text.strip()) is not None


def _first_word(line: str) -> str:
    """The line's first word without Discord's wrappers, or ""."""
    words = line.strip().strip(WRAPPERS).split()
    return words[0].strip(WRAPPERS) if words else ""


def _url(word: str) -> str | None:
    """The word as an address with a lower-case scheme and no trailing slash, or
    None when it is not an https:// one of a server."""
    if not word.lower().startswith(SCHEME):
        return None
    url = (SCHEME + word[len(SCHEME):]).rstrip("/")
    return url if usable_address(url) else None


def parse_connection(text: str) -> tuple[str, str]:
    """(server, key) found in `text`; raises ConnectionTextError when either is
    missing, appears twice or was not copied whole."""
    words = [_first_word(line) for line in str(text or "").splitlines()]
    words = [word for word in words if word]
    if not words:
        raise ConnectionTextError(EMPTY)
    urls = [url for url in map(_url, words) if url]
    keys = [word for word in words if word.startswith(KEY_START)]
    if len(urls) > 1:
        raise ConnectionTextError(TWO_URLS)
    if len(keys) > 1:
        raise ConnectionTextError(TWO_KEYS)
    if not urls:
        raise ConnectionTextError(NO_URL)
    if not keys:
        raise ConnectionTextError(NO_KEY)
    if not usable_key(keys[0]):
        raise ConnectionTextError(HALF_KEY)
    return urls[0], keys[0]


def server(config) -> tuple[str, str]:
    """(address, key) of the settings; ("", "") when one is missing, or when the
    address is not one to send a key to."""
    url, key = (value.strip() if isinstance(value, str) else ""
                for value in (config.get(URL_KEY, ""), config.get(KEY_KEY, "")))
    url = url.rstrip("/")
    return (url, key) if key and usable_address(url) else ("", "")


async def open_channels(url: str, key: str):
    """The client of the live channels, not connected yet, as `.realtime`. The library
    is heavy: it comes in with the first connection and not with the app."""
    from realtime import AsyncRealtimeClient
    return types.SimpleNamespace(realtime=AsyncRealtimeClient(f"{url}/realtime/v1", token=key))
