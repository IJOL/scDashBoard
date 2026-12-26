r"""Tests for the group's connection (helpers.realtime.connection): the server and the key,
found in the two lines the group posts on Discord, whatever the clipboard holds; the one
place that reads them from the settings; who the app says it is; and the channels opened at
that server with no more than the library that speaks their protocol.

Run from the project root:  .venv\Scripts\python.exe tests\test_connection_text.py

No wx, no clipboard, no network.
"""

import asyncio
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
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
        EMPTY, HALF_KEY, NO_KEY, NO_URL, NOT_YET, TWO_KEYS, TWO_URLS, WHO, ConnectionTextError, open_channels, parse_connection, server,
    )
except ImportError as exc:
    check("helpers.realtime.connection imports", False, f"{type(exc).__name__}: {exc}")
    finish()

U = "https://server.example.dev"
K = "scd_0123456789abcdefghijklmnopqrstuvwxyzABCDEF-"


def parsed(text):
    """parse_connection's result, or ("error", message)."""
    try:
        return parse_connection(text)
    except ConnectionTextError as exc:
        return ("error", str(exc))


# 1. The two lines ---------------------------------------------------------------------------

check("ConnectionTextError is a ValueError", issubclass(ConnectionTextError, ValueError))
check("plain: the server, then the key", parsed(f"{U}\n{K}") == (U, K), parsed(f"{U}\n{K}"))
check("reversed: the key, then the server", parsed(f"{K}\n{U}") == (U, K), parsed(f"{K}\n{U}"))

fenced = f"Hola grupo!\r\n```\r\n{U}/\r\n{K}\r\n```\r\n"
check("discord shapes: a greeting, a code block, CRLF and a trailing slash", parsed(fenced) == (U, K), parsed(fenced))
ticked = f"`{U}`\n`{K}`"
check("discord shapes: each line in single backticks", parsed(ticked) == (U, K), parsed(ticked))
upper = parsed(f"HTTPS://server.example.dev\n{K}")
check("upper-case scheme: saved lower-case", upper == (U, K), upper)
words = parsed(f"{U} (our server)\n{K}   <- the key")
check("trailing words: only each line's first word is kept", words == (U, K), words)
angled = parsed(f"<{U}>\n{K}")
check("angle brackets (Discord's link without preview)", angled == (U, K), angled)

check("empty clipboard: nothing", parsed("") == ("error", EMPTY), parsed(""))
check("empty clipboard: only blank lines", parsed("  \n\n") == ("error", EMPTY), parsed("  \n\n"))
check("the server only", parsed(U) == ("error", NO_KEY), parsed(U))
check("the key only", parsed(K) == ("error", NO_URL), parsed(K))
NOT_ONE = ("https://server.example.dev/#", "https://server.example.dev/?a=1", "https://ana@server.example.dev", "https://?x", "https://#", "https://server.example.dev:port",
           "https://[::1]")
said = [parsed(f"{url}\n{K}") for url in NOT_ONE]
check("an https:// line that is no server's address, which the channels' library would refuse saying the key aloud", said == [("error", NO_URL)] * len(NOT_ONE), said)
more = parsed(f"see https://discord.com/x?y=1\nhttps://discord.com/x?y=1\n{U}:8443/relay/\n{K}")
check("... and does not count as a second one", more == (f"{U}:8443/relay", K), more)
plain_http = f"http://server.example.dev\n{K}"
check("http:// is no address of a server", parsed(plain_http) == ("error", NO_URL), parsed(plain_http))
check("two servers", parsed(f"{U}\nhttps://other.example.dev\n{K}") == ("error", TWO_URLS))
two_keys = parsed(f"{U}\n{K}\n{K[:-1]}x")
check("two keys, and neither is repeated", two_keys == ("error", TWO_KEYS) and K[:-1] not in two_keys[1], two_keys)
for half in (K[:-1], K[:20], "scd_", K + "x"):
    said = parsed(f"{U}\n{half}")
    check(f"a key of {len(half)} characters, badly copied: it says so", said == ("error", HALF_KEY), said)
old = parsed(f"{U}\nsb_publishable_0123456789abcdef")
check("a key of the old server is none", old == ("error", NO_KEY), old)
check("the reasons speak of a server and a key, in plain words", [NO_URL, NO_KEY, HALF_KEY] == [
    "the clipboard has no server (a line starting with https://)", "the clipboard has no key (a line starting with scd_)",
    "the key is not whole: copy its line again"], [NO_URL, NO_KEY, HALF_KEY])


# 2. From the settings -------------------------------------------------------------------------

class Config(dict):
    def get(self, path, default=None):
        return dict.get(self, path, default)


def of(url, key):
    return server(Config({"realtime.server_url": url, "realtime.server_key": key}))


check("the server of the settings, without its last slash nor spaces", of(f"  {U}/ ", f" {K}  ") == (U, K), of(f"  {U}/ ", f" {K}  "))
check("... none when one of the two is missing", of(U, "") == of("", K) == of(None, K) == of(U, None) == server(Config()) == ("", ""))
ODD = ("http://server.example.dev", "ftp://x", "server.example.dev", "https://", "https:// x", "wss://x", 5, *NOT_ONE)
check("... nor with an address that is not https://", {of(url, K) for url in ODD} == {("", "")}, [of(url, K) for url in ODD])
check("... but this PC's own, for the checks", of("http://127.0.0.1:8787", "test-key") == ("http://127.0.0.1:8787", "test-key")
      and of("http://localhost:1", "k") == ("http://localhost:1", "k"))
check("... and not one that begins like it", of("http://127.0.0.1.example.dev", K) == ("", "") and of("http://localhost.example.dev", K) == ("", ""))
check("what is said without one", NOT_YET == "no connection yet: use PASTE CONNECTION in SETTINGS", NOT_YET)


# 3. Who calls, and with what --------------------------------------------------------------------

from version import VERSION  # noqa: E402

check("who the app says it is", WHO == f"scDashBoard/{VERSION}" and re.fullmatch(r"[\x21-\x7e]+", WHO), WHO)
client = asyncio.run(open_channels(U, K))
check("the channels are at the server, with the key", client.realtime.url == f"wss://server.example.dev/realtime/v1/websocket?apikey={K}",
      client.realtime.url.replace(K, "<key>"))
here = asyncio.run(open_channels("http://127.0.0.1:8787", "test-key")).realtime.url
check("... and at this PC's own, for the checks", here == "ws://127.0.0.1:8787/realtime/v1/websocket?apikey=test-key", here)
probe = ("import asyncio, sys; sys.path.insert(0, 'src'); from helpers.realtime import bridge, connection;"
         f"asyncio.run(connection.open_channels('{U}', 'k'));"
         "print([name for name in ('supabase', 'postgrest', 'storage3', 'supabase_auth') if name in sys.modules])")
found = subprocess.run([sys.executable, "-B", "-c", probe], cwd=ROOT, capture_output=True, text=True)
check("nothing of Supabase's package is loaded for it", found.stdout.strip() == "[]", found.stdout + found.stderr[-300:])
needs = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
check("... nor asked for: only the channels' library", "realtime==2.34.3" in needs and not any(line.startswith("supabase") for line in needs), needs)
uses = [f"{file.name}:{number}" for folder in ("src", "tools") for file in (ROOT / folder).rglob("*.py")
        for number, line in enumerate(file.read_text(encoding="utf-8").splitlines(), 1)
        if re.match(r"\s*(from|import)\s+supabase\b", line) or re.search(r'"supabase",', line)]
check("... nor used by the app or its tools", uses == [], uses)

finish()
