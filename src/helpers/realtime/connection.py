"""The group's connection read from pasted text: pure, no wx, no network.

The group's owner posts two lines on Discord, the project URL and the
publishable key (tools/supabase_setup.py prints them so). A participant
copies the message and SETTINGS' PASTE CONNECTION hands the clipboard's
text here. The two lines are found wherever they sit: in either order, with
a greeting around them, inside a Discord code block or single backticks,
with Windows line ends. Anything else is ignored.

A refusal says why without repeating any line, so the key never reaches an
error text.
"""

from .payload import PUBLISHABLE_PREFIX

EMPTY = "the clipboard is empty"
NO_URL = "the clipboard has no Supabase URL (a line starting with https://)"
NO_KEY = "the clipboard has no Supabase key (a line starting with sb_publishable_)"
TWO_URLS = "the clipboard has more than one https:// line"
TWO_KEYS = "the clipboard has more than one key line"

LEGACY_JWT_PREFIX = "eyJ"


class ConnectionTextError(ValueError):
    """The text holds no usable connection; the message says why."""


def _is_url(line: str) -> bool:
    return line.lower().startswith("https://")


def _is_key(line: str) -> bool:
    """A publishable key, or a legacy anon JWT (three dot-separated parts)."""
    return line.startswith(PUBLISHABLE_PREFIX) or (
        line.startswith(LEGACY_JWT_PREFIX) and line.count(".") == 2)


def parse_connection(text: str) -> tuple[str, str]:
    """(url, key) found in `text`, the URL without a trailing slash; raises
    ConnectionTextError when either is missing or appears twice."""
    lines = [line.strip().strip("`").strip() for line in str(text or "").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        raise ConnectionTextError(EMPTY)
    urls = [line for line in lines if _is_url(line)]
    keys = [line for line in lines if _is_key(line)]
    if len(urls) > 1:
        raise ConnectionTextError(TWO_URLS)
    if len(keys) > 1:
        raise ConnectionTextError(TWO_KEYS)
    if not urls:
        raise ConnectionTextError(NO_URL)
    if not keys:
        raise ConnectionTextError(NO_KEY)
    return urls[0].rstrip("/"), keys[0]
