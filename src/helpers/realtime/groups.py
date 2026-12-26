"""Groups: the server's functions, and the group this PC is in.

The groups live in the group's server (relay/src/groups.js), behind functions
that its key may call: list, create, join, heartbeat, leave and delete, and, for the
groups made for orders, the key that checks an order and the clock they all go
by. Each call here is one POST to /rest/v1/rpc/groups_<name>, with the key in the
``apikey`` header and who calls in ``User-Agent``, as helpers.core.shared_config
reads the shared settings. Nothing here touches wx; callers run these off the wx
thread.

A refusal is a GroupsError whose code is the server's (bad_name, name_taken,
short_password, bad_member, too_many_groups, no_group, wrong_password,
not_owner, permanent, bad_orders_key, slow_down) or the client's own (network,
server, wrong_key: its owner changed it, later: the server is in trouble or has
spent its day, missing: that server has no groups, no_connection). Its text
never holds the key, a password, an owner token or the URL.

The group this PC is in and its password (to re-enter it at start) are kept
in the hidden config key ``realtime.group``; the owner tokens of the groups
it created, per group, in ``realtime.owned`` (switching groups keeps them);
``realtime.member_id`` is this install's random id, with which the server
counts its pilots. Of each group for orders that it created, the key that
signs them and the members' numbers are in ``realtime.orders``. None of them is
ever shown.

GroupMembership keeps this PC in its group from its own thread, apart from
the realtime websocket: it joins at once (the stored group, else Everyone)
and beats every HEARTBEAT_S, so a group outlives a slow connection or a game
that is not running. The realtime bridge only reads the channel it got, and
whoever does the orders is told of each group with its key (``on_joined``).
"""

import dataclasses
import datetime
import http.client
import json
import logging
import math
import re
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid

from .connection import WHO, WRONG_KEY, server

log = logging.getLogger(__name__)

DEFAULT_GROUP_NAME = "Everyone"
HEARTBEAT_S = 20.0  # the server puts out who is silent for 60
# A key that the server does not take (its owner changed it) is asked for again after the first of
# these, and each time after twice as long, up to the last: a refused call is one of everybody's
# calls of the day too, and an app may stay in the tray for days.
REFUSED_S = 30.0, 600.0
LEAVE_WAIT_S = 2.0  # how long quitting waits for the LEAVE: the app must not hang
NAME_MAX = 32
PASSWORD_MIN = 6
GROUP_KEY = "realtime.group"
MEMBER_KEY = "realtime.member_id"
OWNED_KEY = "realtime.owned"
ORDERS_KEY = "realtime.orders"
PUBLIC_KEY = re.compile(r"[A-Za-z0-9+/]{43}=")  # 32 bytes, in base64
# A private group's channel is a digest of its id and its password: it must
# never reach a log line (the realtime library logs topics at INFO).
PRIVATE_CHANNEL = re.compile(r"grp-[0-9a-f]{64}")
PRIVATE_SHOWN = "grp-<private>"
RPC_PATH = "/rest/v1/rpc/"
MEMBER_ID = re.compile(r"[0-9a-f-]{8,64}")

SERVER_CODES = ("bad_name", "name_taken", "short_password", "bad_member", "too_many_groups", "no_group",
                "wrong_password", "not_owner", "permanent", "bad_orders_key", "slow_down")
ERROR_TEXT = {
    "bad_name": f"the name needs 1 to {NAME_MAX} characters",
    "name_taken": "that name is taken",
    "short_password": f"a private group's password needs at least {PASSWORD_MIN} characters",
    "bad_member": "this PC's member id is broken",
    "too_many_groups": "there are too many groups; try later",
    "no_group": "that group no longer exists",
    "wrong_password": "wrong password",
    "not_owner": "only its creator can delete it",
    "permanent": f"{DEFAULT_GROUP_NAME} cannot be deleted",
    "bad_orders_key": "the key for its orders is broken; try again",
    "slow_down": "too many wrong passwords: wait a minute",
    "network": "the server cannot be reached",
    "wrong_key": WRONG_KEY,
    "later": "the server cannot answer now; if its day is spent, it comes back at {midnight}",
    "server": "the server refused the request",
    "missing": "this server has no groups",
    "no_connection": "no connection yet: use PASTE CONNECTION in SETTINGS > GROUP (REALTIME)",
    "public_password": "a public group takes no password: choose PRIVATE or clear it",
}


def error_text(code: str) -> str:
    """What the app says of it. The day of Cloudflare's free plan ends at midnight UTC,
    which is said by the clock here."""
    day = datetime.datetime.now(datetime.timezone.utc).date() + datetime.timedelta(days=1)
    midnight = datetime.datetime.combine(day, datetime.time(), datetime.timezone.utc)
    return ERROR_TEXT[code].replace("{midnight}", midnight.astimezone().strftime("%H:%M"))


class GroupsError(Exception):
    """A refused or failed groups call; `code` says which, the text says why."""

    def __init__(self, code: str):
        self.code = code if code in ERROR_TEXT else "server"
        super().__init__(error_text(self.code))


@dataclasses.dataclass(frozen=True)
class GroupInfo:
    """One group of the list. `orders`: whether it takes orders, None with a server
    that knows nothing of them."""
    id: str
    name: str
    private: bool
    permanent: bool
    pilots: int
    orders: bool | None = None


@dataclasses.dataclass
class CurrentGroup:
    """The group this PC is in (None anywhere means Everyone)."""
    id: str
    name: str
    private: bool
    password: str = ""


@dataclasses.dataclass(frozen=True)
class JoinedGroup:
    """What the membership got: the group (None: Everyone), its name, its
    channel (None: the shared realtime.channel), and whether the server has
    this PC in it yet (Everyone is entered on the shared channel even while
    the server cannot be reached). `orders_key` checks the orders of its creator:
    "" when it takes none."""
    group_id: str | None
    name: str
    channel: str | None
    registered: bool = True
    orders_key: str = ""


class GroupsApi:
    """The server functions. `opener` is urllib's urlopen (a test seam)."""

    def __init__(self, url: str, key: str, opener=urllib.request.urlopen, timeout: float = 10.0):
        self._url = url.rstrip("/")
        self._key = key
        self._opener = opener
        self._timeout = timeout
        self._line = None  # the connection that clock() keeps

    def _headers(self) -> dict:
        return {"apikey": self._key, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": WHO}

    def _call(self, name: str, body: dict):
        """POST one function; its JSON answer, None for an empty one."""
        request = urllib.request.Request(
            f"{self._url}{RPC_PATH}groups_{name}",
            data=json.dumps(body).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise GroupsError(_code_of(exc)) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError):
            # unreachable, a broken answer, or a URL urllib cannot use
            raise GroupsError("network") from None
        if not raw or not raw.strip():
            return None
        try:
            return json.loads(raw)
        except (ValueError, TypeError):
            raise GroupsError("server") from None

    def list(self) -> list:
        rows = self._call("list", {})
        if not isinstance(rows, list):
            raise GroupsError("server")
        try:
            return [GroupInfo(str(row["id"]), str(row["name"]), bool(row["private"]), bool(row["permanent"]),
                              int(row["pilots"]), bool(row["orders"]) if "orders" in row else None) for row in rows]
        except (KeyError, TypeError, ValueError):
            raise GroupsError("server") from None

    def create(self, name: str, private: bool, password: str, member: str, handle: str, orders_key: str = "") -> tuple:
        """`orders_key` makes it a group for orders; an older server knows no such argument."""
        rows = self._call("create", {"p_name": name, "p_private": bool(private), "p_password": password,
                                     "p_member": member, "p_handle": handle,
                                     **({"p_orders_key": orders_key} if orders_key else {})})
        row = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
        if row is None or not row.get("id") or not row.get("owner_token"):
            raise GroupsError("server")
        return str(row["id"]), row.get("channel"), str(row["owner_token"])

    def join(self, group_id, password: str, member: str, handle: str):
        channel = self._call("join", {"p_group": group_id, "p_password": password, "p_member": member,
                                      "p_handle": handle})
        if channel is not None and not isinstance(channel, str):
            raise GroupsError("server")
        return channel or None

    def heartbeat(self, group_id, member: str, handle: str):
        """True: renewed; False: the group is gone; None: the group is there
        but this member is not in it (join again)."""
        alive = self._call("heartbeat", {"p_group": group_id, "p_member": member, "p_handle": handle})
        if alive is not None and not isinstance(alive, bool):
            raise GroupsError("server")
        return alive

    def leave(self, group_id: str, member: str) -> None:
        self._call("leave", {"p_group": group_id, "p_member": member})

    def delete(self, group_id: str, owner_token: str) -> None:
        self._call("delete", {"p_group": group_id, "p_owner_token": owner_token})

    def orders_key(self, group_id: str) -> str:
        """The key that checks the orders of a group's creator; "" when it takes none,
        and with a server older than orders."""
        try:
            key = self._call("orders_key", {"p_group": group_id})
        except GroupsError as exc:
            if exc.code == "missing":
                return ""
            raise
        return key if isinstance(key, str) and PUBLIC_KEY.fullmatch(key) else ""

    def clock(self) -> float:
        """The server's time, in milliseconds. It is asked for several times in a row to
        know how long an answer takes, so it keeps its connection: a new one each time
        would put the greeting in the measure."""
        address = urllib.parse.urlsplit(self._url)
        try:
            if self._line is None:
                kind = http.client.HTTPConnection if address.scheme == "http" else http.client.HTTPSConnection
                self._line = kind(address.hostname, address.port, timeout=self._timeout)
            self._line.request("POST", f"{address.path}{RPC_PATH}groups_clock", b"{}",
                               self._headers())
            answer = self._line.getresponse()
            status, raw = answer.status, answer.read()
        except (OSError, http.client.HTTPException, ValueError, AttributeError, TypeError):
            if self._line is not None:
                self._line.close()  # the next one opens it again
            raise GroupsError("network") from None
        if status == 404:
            raise GroupsError("missing")
        try:
            now = json.loads(raw)
        except ValueError:
            now = None
        if status != 200 or isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise GroupsError("server")
        return float(now)


def _code_of(exc) -> str:
    """The code an HTTP error stands for: the server's own message, a key it does
    not take (401), missing functions (404, PGRST202), a trouble of the server's own,
    its day's limit among them (429 without its message, 5xx); anything else is server."""
    try:
        data = json.loads(exc.read() or b"{}")
    except (ValueError, TypeError, OSError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    message = data.get("message")
    if message in SERVER_CODES:
        return message
    if exc.code == 401:
        return "wrong_key"
    if exc.code == 404 or data.get("code") == "PGRST202":
        return "missing"
    if says_later(exc.code):
        return "later"
    return "server"


def says_later(status) -> bool:
    """Whether that HTTP status is a trouble of the server's own that passes by itself:
    Cloudflare's for a day that is spent, or something that broke there."""
    return isinstance(status, int) and (status == 429 or status >= 500)


def api_from_config(config, opener=urllib.request.urlopen):
    """A GroupsApi for the group's server, or None without one."""
    url, key = server(config)
    return GroupsApi(url, key, opener=opener) if url else None


_MEMBER_LOCK = threading.Lock()  # the tab and the heartbeat may both ask for the first one


def member_id(config) -> str:
    """This install's member id: the stored one, or a new one stored first."""
    with _MEMBER_LOCK:
        stored = config.get(MEMBER_KEY, "") or ""
        if isinstance(stored, str) and MEMBER_ID.fullmatch(stored):
            return stored
        made = uuid.uuid4().hex
        config.set(MEMBER_KEY, made)
        return made


def current_group(config):
    """The stored current group, or None (Everyone, or a malformed value)."""
    stored = config.get(GROUP_KEY, None)
    if not isinstance(stored, dict):
        return None
    group_id, name = stored.get("id"), stored.get("name")
    if not isinstance(group_id, str) or not group_id or not isinstance(name, str) or not name:
        return None
    return CurrentGroup(group_id, name, bool(stored.get("private")), str(stored.get("password") or ""))


def set_current_group(config, group) -> None:
    """Store the current group (None: Everyone), in one write."""
    config.set(GROUP_KEY, dataclasses.asdict(group) if group is not None else None)


def _owned(config) -> dict:
    stored = config.get(OWNED_KEY, None)
    if not isinstance(stored, dict):
        return {}
    return {str(k): str(v) for k, v in stored.items() if isinstance(k, str) and isinstance(v, str) and v}


def owned_token(config, group_id) -> str:
    """The owner token of a group this PC created, or ""."""
    return _owned(config).get(str(group_id or ""), "")


def remember_owned(config, group_id: str, token: str) -> None:
    owned = _owned(config)
    owned[group_id] = token
    config.set(OWNED_KEY, owned)


_ORDERS_LOCK = threading.Lock()  # the window keeps a new group's key while the desk keeps another's numbers


def forget_owned(config, keep) -> None:
    """Drop the tokens of every group not in `keep` (ids still listed), and what is
    kept of its orders."""
    keep = set(keep)
    owned = _owned(config)
    if not owned.keys() <= keep:
        config.set(OWNED_KEY, {group_id: token for group_id, token in owned.items() if group_id in keep} or None)
    with _ORDERS_LOCK:
        orders = _orders(config)
        if not orders.keys() <= keep:
            config.set(ORDERS_KEY, {group_id: what for group_id, what in orders.items() if group_id in keep} or None)


def _orders(config) -> dict:
    stored = config.get(ORDERS_KEY, None)
    if not isinstance(stored, dict):
        return {}
    return {str(k): dict(v) for k, v in stored.items() if isinstance(k, str) and isinstance(v, dict)}


def orders_kept(config, group_id) -> dict:
    """What this PC keeps of a group for orders that it created: `key`, the one that
    signs them, and `line`, the members in the order of their numbers. {} of any other."""
    return _orders(config).get(str(group_id or ""), {})


def keep_orders(config, group_id: str, **what) -> None:
    with _ORDERS_LOCK:
        kept = _orders(config)
        kept[group_id] = {**kept.get(group_id, {}), **what}
        config.set(ORDERS_KEY, kept)


def check_new_group(name: str, private: bool, password: str):
    """The code a new group is refused with before any network call (the
    server's own rules, and a password typed with PUBLIC chosen), or None."""
    name = (name or "").strip()
    if not 1 <= len(name) <= NAME_MAX or any(unicodedata.category(ch) == "Cc" for ch in name):
        return "bad_name"
    if private and len(password or "") < PASSWORD_MIN:
        return "short_password"
    if not private and password:
        return "public_password"
    return None


class PrivateChannelFilter(logging.Filter):
    """Masks a private group's channel in every log record: it is a digest of
    the group's id and its password, and anyone with the key could listen
    with it or guess the password from it."""

    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a broken record is left to logging
            return True
        if PRIVATE_CHANNEL.search(message):
            record.msg = PRIVATE_CHANNEL.sub(PRIVATE_SHOWN, message)
            record.args = None
        return True


class GroupMembership:
    """Keeps this PC in its group from a thread of its own.

    step() is one round: join when not in a group yet (the stored group,
    else Everyone), else a heartbeat. A stored group that is gone or no
    longer opens is forgotten (only if it is still the stored one) and
    Everyone is joined; `changed` then tells the bridge to move channel.
    `ready` is set once there is a channel to use: a joined group, Everyone
    on the shared channel while the server cannot be reached, or the shared
    channel for good when the functions are missing (`off`).
    `on_status(state, **details)` publishes group_gone and errors; no
    password, token or channel goes in them or in the log.
    `on_joined(joined)` is told of each JoinedGroup when it is another one, or
    when its orders_key comes: a stored group is asked for it after the JOIN, and
    again at each beat while the network fails.
    With a key that the server does not take it asks ever more seldom (REFUSED_S)."""

    def __init__(self, config, api, handle=lambda: "", on_status=lambda state, **details: None,
                 on_joined=lambda joined: None):
        self._config = config
        self._api = api
        self._handle = handle
        self._on_status = on_status
        self._on_joined = on_joined
        self._told = None      # the last one that on_joined heard of
        self._ask_key = False  # the group's key could not be asked for
        self._refused, self._refused_s = False, REFUSED_S[0]  # whether the last round was, and the wait after the next
        self._known_key = None, ""  # (group id, its key), which never changes
        self._lock = threading.Lock()
        self._joined = None
        self._stop = threading.Event()
        self._thread = None
        self._leave = False  # quitting: leave the group once the last call is back
        self._left = False
        self.ready = threading.Event()
        self.changed = threading.Event()
        self.off = False

    def joined(self):
        with self._lock:
            return self._joined

    def _set(self, joined):
        with self._lock:
            before, self._joined = self._joined, joined
        if self.ready.is_set() and before is not None and before.channel != joined.channel:
            self.changed.set()
        self.ready.set()
        told = joined.group_id, joined.name, joined.orders_key
        if told != self._told:
            self._told = told
            try:
                self._on_joined(joined)
            except Exception:  # a bug of who listens must not end the membership
                log.exception("groups: whoever listens to the group failed")

    def _orders_key(self, group_id) -> str:
        """Whether the group takes orders: its key, or "", also while it cannot be asked.
        One that is known is not asked for again: joining the same group once more must not
        put anybody out of its orders because the network fails just then."""
        if self._known_key[0] == group_id:
            return self._known_key[1]
        try:
            key = self._api.orders_key(group_id)
        except GroupsError as exc:
            log.warning("groups: could not ask whether the group takes orders: %s", exc.code)
            self._ask_key = True
            return ""
        self._ask_key, self._known_key = False, (group_id, key)
        return key

    def step(self):
        """One round; the seconds to wait before the next, None to stop."""
        if self._stop.is_set() or self.off:
            return None
        joined, self._refused = self.joined(), False
        wait = self._join() if joined is None or not joined.registered else self._beat(joined)
        if not self._refused:
            self._refused_s = REFUSED_S[0]
        elif wait is not None:
            wait, self._refused_s = self._refused_s, min(self._refused_s * 2, REFUSED_S[1])
        return wait

    def _failed(self, exc):
        self._refused = exc.code == "wrong_key"

    def _join(self):
        member, handle = member_id(self._config), self._handle() or ""
        stored = current_group(self._config)
        if stored is not None:
            try:
                channel = self._api.join(stored.id, stored.password, member, handle)
            except GroupsError as exc:
                if self._stop.is_set():
                    return None
                if exc.code == "missing":
                    return self._go_off()
                if exc.code not in ("no_group", "wrong_password"):
                    self._failed(exc)
                    log.warning("groups: could not join the group: %s", exc.code)
                    self._on_status("error", code=exc.code, details=str(exc))
                    return HEARTBEAT_S
                self._forget(stored)
            else:
                if self._stop.is_set():
                    return None
                self._set(JoinedGroup(stored.id, stored.name, channel, orders_key=self._orders_key(stored.id)))
                return HEARTBEAT_S
        try:
            channel = self._api.join(None, "", member, handle)
        except GroupsError as exc:
            if self._stop.is_set():
                return None
            if exc.code == "missing":
                return self._go_off()
            # Everyone's channel is known here: use it, register later
            self._failed(exc)
            log.warning("groups: could not join %s: %s", DEFAULT_GROUP_NAME, exc.code)
            self._set(JoinedGroup(None, DEFAULT_GROUP_NAME, None, registered=False))
            return HEARTBEAT_S
        if self._stop.is_set():
            return None
        self._ask_key = False
        self._set(JoinedGroup(None, DEFAULT_GROUP_NAME, channel))
        return HEARTBEAT_S

    def _beat(self, joined):
        try:
            alive = self._api.heartbeat(joined.group_id, member_id(self._config), self._handle() or "")
        except GroupsError as exc:
            self._failed(exc)
            log.warning("groups: heartbeat failed: %s", exc.code)
            return HEARTBEAT_S
        if self._stop.is_set():
            return None
        if alive is None:  # pruned or moved meanwhile: join again
            with self._lock:
                self._joined = dataclasses.replace(joined, registered=False)
            return self._join()
        if alive is False and joined.group_id is not None:
            stored = current_group(self._config)
            if stored is not None and stored.id == joined.group_id:
                self._forget(stored)
            with self._lock:
                self._joined = dataclasses.replace(joined, registered=False)
            return self._join()
        if self._ask_key:
            key = self._orders_key(joined.group_id)
            if key and not self._stop.is_set():
                self._set(dataclasses.replace(joined, orders_key=key))
        return HEARTBEAT_S

    def _forget(self, stored):
        log.info("groups: %s is gone; back to %s", stored.name, DEFAULT_GROUP_NAME)
        set_current_group(self._config, None)
        self._on_status("group_gone", group=stored.name)

    def _go_off(self):
        log.info("groups: this server has none; the shared channel")
        self.off = True
        self.ready.set()
        return None

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="group-membership", daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                wait = self.step()
            except Exception:  # a bug of ours must not end the membership
                log.exception("groups: a membership round failed")
                wait = HEARTBEAT_S
            if wait is None:
                break
            self._stop.wait(wait)
        if self._leave:
            self._leave_now()

    def stop(self, leave=False):
        """Stops at once: a call still out is let finish, its answer unused.

        With leave (the app quits) the group is left too, so the last one
        out deletes it at once. The LEAVE goes from the membership's own
        thread after its last call is back, so nothing it sent can land
        after it; stop waits up to LEAVE_WAIT_S for that. A call stuck on
        the network gets no LEAVE: the 60 s rule and the JOIN's pruning
        take over. A plain stop (the group switched off) leaves nothing, so
        a quick off and on keeps the group."""
        if leave:
            self._leave = True
        self._stop.set()
        if not leave:
            return
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(LEAVE_WAIT_S)
            if thread.is_alive():
                return
        self._leave_now()  # never started, or its thread has ended: once only

    def _leave_now(self):
        with self._lock:
            if self._left:
                return
            self._left = True
            joined = self._joined
        if self.off or joined is None or not joined.registered:
            return
        try:
            self._api.leave(joined.group_id, member_id(self._config))
        except GroupsError as exc:
            log.warning("groups: could not leave the group: %s", exc.code)
