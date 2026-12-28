"""Who may come into the web panel (helpers.web.door).

A code of four digits, made with secrets, for whoever types the address; a
cookie of one hmac for each device that enters with it, so the app can start
again and every device is remembered. Five wrong ones, then 30 s for everybody
not yet in. NEW CODE in SETTINGS changes the code and puts every device out:
the cookies are derived from it, so they stop being known.

Security, all of it: the cookie's value is hmac(secret, "scdash-web:" + code,
sha256) — it holds neither the code nor the secret; every comparison (the
code, the cookie) is hmac.compare_digest, never ==; nothing of the three is
ever logged. own_host and own_origin say whether a request comes from this
PC: a page of the internet can point its own name at this PC, but not a bare
address.
"""

import hashlib
import hmac
import ipaddress
import math
import secrets
import threading
import time

PAUSE_S = 30.0        # the pause after five wrong codes
WRONG_MAX = 5         # wrong ones before the pause
COOKIE_PREFIX = "scdash-web:"  # what the cookie's hmac hashes over, with the code


def new_code() -> str:
    """A code of four digits, from secrets."""
    return "".join(secrets.choice("0123456789") for _ in range(4))


def new_secret() -> str:
    """A secret of 32 bytes in hex, from secrets: another each time."""
    return secrets.token_hex(32)


def own_host(host, names) -> bool:
    """Whether a Host header is this PC: one of its addresses (every IPv4 and
    IPv6 it may have), "localhost", or one of `names` whatever its case — the
    PC's own name, with or without a .local behind it. A bare address only:
    evil.example pointing at this PC is another host."""
    if not isinstance(host, str) or not host:
        return False
    host = host.strip()
    port = ""
    if host.startswith("["):  # an IPv6 in brackets, as a Host header writes it
        end = host.find("]")
        if end < 0:
            return False
        try:
            ipaddress.ip_address(host[1:end])
        except ValueError:
            return False
        rest = host[end + 1:]
        if rest and not rest.startswith(":"):
            return False
        port = rest[1:]
        host = host[1:end]  # the address itself, for the check below
    else:
        if host.count(":") > 1:  # not bracketed and more than one colon: no host header is that
            return False
        if ":" in host:
            host, port = host.split(":", 1)
    # isascii() too: "²".isdigit() is true, and int() refuses it — an odd port is a plain no
    if port and not (port.isdigit() and port.isascii() and 0 < int(port) <= 65535):
        return False
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True  # an address of this PC, whatever it is
    except ValueError:
        pass
    lowered = host.casefold()
    if lowered == "localhost":
        return True
    wanted = {str(name).casefold() for name in names if name}
    if lowered in wanted:
        return True
    return lowered.endswith(".local") and lowered[:-len(".local")] in wanted


def here(client, host) -> bool:
    """Whether a request is of a browser on this very PC, which needs no code: it comes from here,
    and to the name that a PC has for itself. A tunnel to the internet comes from here too, with
    the name that it has outside."""
    name = host.strip().casefold().partition(":")[0] if isinstance(host, str) else ""
    return str(client).startswith("127.") and name in ("localhost", "127.0.0.1")


def own_origin(origin, host) -> bool:
    """Whether an Origin header is this PC's own page: http:// and this very
    host, whatever its case, and nothing after it. A press is taken only from
    our own page, so another web page open in the same browser can neither
    press nor read."""
    if not isinstance(origin, str) or not isinstance(host, str):
        return False
    prefix = "http://"
    if not origin.startswith(prefix):
        return False
    return origin[len(prefix):].casefold() == host.casefold()


class Door:
    """The code, the cookie and the pause of one web panel.

    enter(code) gives the cookie's value when the code is the right one, and
    None otherwise — including every try while the pause is on, the right one
    included. knows(cookie) says whether a cookie was given by this door for
    this code and secret: the same for the same secret and code, so the app
    can start again; another code or another secret does not know it. waiting()
    is the seconds left of the pause, whole, and 0 without one.
    """

    def __init__(self, secret: str, code: str, clock=time.monotonic):
        self._secret = secret
        self._code = code
        self._clock = clock
        self._lock = threading.Lock()
        self._wrong = 0
        self._pause_until = 0.0

    # -- the cookie -----------------------------------------------------------------

    def _cookie(self) -> str:
        """The value of the cookie: hmac(secret, "scdash-web:" + code, sha256).
        The same for the same secret and code, whatever the time; it holds
        neither the code nor the secret."""
        return hmac.new(self._secret.encode("utf-8"),
                        COOKIE_PREFIX.encode("utf-8") + self._code.encode("utf-8"),
                        hashlib.sha256).hexdigest()

    def knows(self, cookie) -> bool:
        """Whether a cookie is this door's own for its code. Every comparison
        is hmac.compare_digest; a cookie of another code or secret, of another
        length, or no cookie at all, is not known — and never raises."""
        if not isinstance(cookie, str) or not cookie:
            return False
        return hmac.compare_digest(cookie.encode("utf-8"), self._cookie().encode("utf-8"))

    def cookie(self) -> str:
        """The cookie's value, for the page that the app itself opens on this PC."""
        return self._cookie()

    # -- entering ---------------------------------------------------------------------

    def enter(self, code):
        """The cookie's value for the right code, None otherwise. A code that
        is no text, no text that is no code, and every try while the pause is
        on raise nothing; the fifth wrong one starts the pause, and a try in
        the pause does not make it longer."""
        with self._lock:
            if not self._code:  # a door with no code opens to nobody
                return None
            now = self._clock()
            if now < self._pause_until:
                return None
            # isascii() before the encode: a lone surrogate ("\ud800") raises in encode(), and
            # a code that is no ASCII is no code — a plain no, never a raise
            if not isinstance(code, str) or not code.isascii() or not hmac.compare_digest(code.encode("utf-8"),
                                                                                          self._code.encode("utf-8")):
                self._wrong += 1
                if self._wrong >= WRONG_MAX:
                    self._pause_until = now + PAUSE_S
                    self._wrong = 0  # the count begins again after the pause
                return None
            self._wrong = 0
            return self._cookie()

    def waiting(self) -> int:
        """The seconds left of the pause in whole seconds (19.5 left is 20),
        and 0 without one."""
        with self._lock:
            left = self._pause_until - self._clock()
            return math.ceil(left) if left > 0 else 0

    def renew(self, code):
        """NEW CODE: another code, and every cookie of the old one stops being
        known. The wrong count begins again; a pause already on stays on."""
        with self._lock:
            self._code = code
            self._wrong = 0
