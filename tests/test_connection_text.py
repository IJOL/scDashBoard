r"""Tests for reading the group's connection from pasted text
(helpers.realtime.connection): the URL and the key the group posts on
Discord, in two lines, found in whatever the clipboard holds.

Run from the project root:  .venv\Scripts\python.exe tests\test_connection_text.py

Pure text in, (url, key) or a reason out: no wx, no clipboard, no config.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


def finish():
    print()
    if failures:
        print(f"FAILURES: {len(failures)}: " + ", ".join(failures))
        sys.exit(1)
    print("FAILURES: none")
    sys.exit(0)


try:
    from helpers.realtime.connection import (  # noqa: E402
        EMPTY, NO_KEY, NO_URL, TWO_KEYS, TWO_URLS, ConnectionTextError, parse_connection,
    )
except ImportError as exc:
    check("helpers.realtime.connection imports", False, f"{type(exc).__name__}: {exc}")
    finish()

U = "https://abcd.supabase.co"
K = "sb_publishable_0123456789abcdef"
J = "eyJhbGciOiJIUzI1NiJ9.eyJyZWYiOiJhYmNkIn0.c2ln"


def parsed(text):
    """parse_connection's result, or ("error", message)."""
    try:
        return parse_connection(text)
    except ConnectionTextError as exc:
        return ("error", str(exc))


check("ConnectionTextError is a ValueError", issubclass(ConnectionTextError, ValueError))
check("plain: URL then key", parsed(f"{U}\n{K}") == (U, K), parsed(f"{U}\n{K}"))
check("reversed: key then URL", parsed(f"{K}\n{U}") == (U, K), parsed(f"{K}\n{U}"))

fenced = f"Hola grupo!\r\n```\r\n{U}/\r\n{K}\r\n```\r\n"
check("discord shapes: a greeting, a code block, CRLF and a trailing slash",
      parsed(fenced) == (U, K), parsed(fenced))
ticked = f"`{U}`\n`{K}`"
check("discord shapes: each line in single backticks", parsed(ticked) == (U, K), parsed(ticked))

check("legacy JWT: an anon key with two dots", parsed(f"{U}\n{J}") == (U, J), parsed(f"{U}\n{J}"))
upper = parsed(f"HTTPS://abcd.supabase.co\n{K}")
# the supabase client matches ^https?:// case-sensitively: a saved HTTPS:// never connects
check("upper-case scheme: the URL line, saved lower-case", upper == (U, K), upper)
words = parsed(f"{U} (our project)\n{K}   <- the key")
check("trailing words: only each line's first word is kept", words == (U, K), words)
angled = parsed(f"<{U}>\n{K}")
check("angle brackets (Discord's link without preview): still the URL", angled == (U, K), angled)

check("empty clipboard: nothing", parsed("") == ("error", EMPTY), parsed(""))
check("empty clipboard: only blank lines", parsed("  \n\n") == ("error", EMPTY), parsed("  \n\n"))
check("url only: no key", parsed(U) == ("error", NO_KEY), parsed(U))
check("key only: no URL", parsed(K) == ("error", NO_URL), parsed(K))
plain_http = f"http://abcd.supabase.co\n{K}"
check("http:// is not a URL", parsed(plain_http) == ("error", NO_URL), parsed(plain_http))

two_urls = f"{U}\nhttps://other.supabase.co\n{K}"
check("two urls", parsed(two_urls) == ("error", TWO_URLS), parsed(two_urls))
two_keys = parsed(f"{U}\n{K}\nsb_publishable_other")
check("two keys, no key echoed",
      two_keys == ("error", TWO_KEYS) and K not in two_keys[1] and "sb_publishable_other" not in two_keys[1],
      two_keys)

finish()
