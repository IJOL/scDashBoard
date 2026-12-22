"""The group's connection read from pasted text: pure, no wx, no network.

The group's owner posts two lines on Discord, the project URL and the
publishable key (tools/supabase_setup.py prints them so). A participant
copies the message and SETTINGS' PASTE CONNECTION hands the clipboard's
text here. The two lines are found wherever they sit: in either order, with
a greeting around them, inside a Discord code block or single backticks,
in Discord's <link> form, with Windows line ends. Only a line's first word
counts ("https://x.supabase.co (ours)" is the URL), and the scheme is saved
lower-case: the supabase client refuses HTTPS:// and spaces. Anything else
is ignored.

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
SCHEME = "https://"
WRAPPERS = "`<>"  # Discord's code spans and its <link> without a preview


class ConnectionTextError(ValueError):
    """The text holds no usable connection; the message says why."""


def _first_word(line: str) -> str:
    """The line's first word without Discord's wrappers, or ""."""
    words = line.strip().strip(WRAPPERS).split()
    return words[0].strip(WRAPPERS) if words else ""


def _url(word: str) -> str | None:
    """The word as a URL with a lower-case scheme and no trailing slash, or
    None when it is not an https:// address."""
    if not word.lower().startswith(SCHEME) or len(word) <= len(SCHEME):
        return None
    return (SCHEME + word[len(SCHEME):]).rstrip("/")


def _is_key(word: str) -> bool:
    """A publishable key, or a legacy anon JWT (three dot-separated parts)."""
    return word.startswith(PUBLISHABLE_PREFIX) or (
        word.startswith(LEGACY_JWT_PREFIX) and word.count(".") == 2)


def parse_connection(text: str) -> tuple[str, str]:
    """(url, key) found in `text`; raises ConnectionTextError when either is
    missing or appears twice."""
    words = [_first_word(line) for line in str(text or "").splitlines()]
    words = [word for word in words if word]
    if not words:
        raise ConnectionTextError(EMPTY)
    urls = [url for url in map(_url, words) if url]
    keys = [word for word in words if _is_key(word)]
    if len(urls) > 1:
        raise ConnectionTextError(TWO_URLS)
    if len(keys) > 1:
        raise ConnectionTextError(TWO_KEYS)
    if not urls:
        raise ConnectionTextError(NO_URL)
    if not keys:
        raise ConnectionTextError(NO_KEY)
    return urls[0], keys[0]
