"""Groups: the server functions over PostgREST, and the group this PC is in.

The groups live in the project's database (supabase/migrations/
20261222000000_groups.sql) behind six functions the publishable key may run:
list, create, join, heartbeat, leave and delete. Each call here is one POST
to /rest/v1/rpc/groups_<name>, with the key in the ``apikey`` header only, as
helpers.core.shared_config reads the config table. Nothing here touches wx;
callers run these off the wx thread.

A refusal is a GroupsError whose code is the server's (bad_name, name_taken,
short_password, bad_member, too_many_groups, no_group, wrong_password,
not_owner, permanent) or the client's own (network, server, missing: the
functions are not installed on the project, no_connection). Its text never
holds the key, a password, an owner token or the URL.

The group this PC is in, its password (to re-enter it at start) and the
owner token of a group it created are kept in the hidden config key
``realtime.group``; ``realtime.member_id`` is this install's random id, with
which the server counts its pilots. Neither is ever shown.
"""

import dataclasses
import json
import re
import unicodedata
import urllib.error
import urllib.request
import uuid

from .payload import resolve_supabase_url

DEFAULT_GROUP_NAME = "Everyone"
HEARTBEAT_S = 10.0
NAME_MAX = 32
PASSWORD_MIN = 6
GROUP_KEY = "realtime.group"
MEMBER_KEY = "realtime.member_id"
RPC_PATH = "/rest/v1/rpc/"
MEMBER_ID = re.compile(r"[0-9a-f-]{8,64}")

SERVER_CODES = ("bad_name", "name_taken", "short_password", "bad_member", "too_many_groups", "no_group",
                "wrong_password", "not_owner", "permanent")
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
    "network": "the server cannot be reached",
    "server": "the server refused the request",
    "missing": "groups are not installed on this project yet (its owner runs tools/supabase_setup.py)",
    "no_connection": "no connection yet: use PASTE CONNECTION in SETTINGS > GROUP (REALTIME)",
}


class GroupsError(Exception):
    """A refused or failed groups call; `code` says which, the text says why."""

    def __init__(self, code: str):
        self.code = code if code in ERROR_TEXT else "server"
        super().__init__(ERROR_TEXT[self.code])


@dataclasses.dataclass(frozen=True)
class GroupInfo:
    """One group of the list."""
    id: str
    name: str
    private: bool
    permanent: bool
    pilots: int


@dataclasses.dataclass
class CurrentGroup:
    """The group this PC is in (None anywhere means Everyone)."""
    id: str
    name: str
    private: bool
    password: str = ""
    owner_token: str = ""


class GroupsApi:
    """The six server functions. `opener` is urllib's urlopen (a test seam)."""

    def __init__(self, url: str, key: str, opener=urllib.request.urlopen, timeout: float = 10.0):
        self._url = url.rstrip("/")
        self._key = key
        self._opener = opener
        self._timeout = timeout

    def _call(self, name: str, body: dict):
        """POST one function; its JSON answer, None for an empty one."""
        request = urllib.request.Request(
            f"{self._url}{RPC_PATH}groups_{name}",
            data=json.dumps(body).encode("utf-8"),
            headers={"apikey": self._key, "Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with self._opener(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise GroupsError(_code_of(exc)) from None
        except (urllib.error.URLError, OSError):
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
                              int(row["pilots"])) for row in rows]
        except (KeyError, TypeError, ValueError):
            raise GroupsError("server") from None

    def create(self, name: str, private: bool, password: str, member: str, handle: str) -> tuple:
        rows = self._call("create", {"p_name": name, "p_private": bool(private), "p_password": password,
                                     "p_member": member, "p_handle": handle})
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

    def heartbeat(self, group_id, member: str, handle: str) -> bool:
        alive = self._call("heartbeat", {"p_group": group_id, "p_member": member, "p_handle": handle})
        if not isinstance(alive, bool):
            raise GroupsError("server")
        return alive

    def leave(self, group_id: str, member: str) -> None:
        self._call("leave", {"p_group": group_id, "p_member": member})

    def delete(self, group_id: str, owner_token: str) -> None:
        self._call("delete", {"p_group": group_id, "p_owner_token": owner_token})


def _code_of(exc) -> str:
    """The code an HTTP error stands for: the server's own message, missing
    functions (404, PostgREST PGRST202), anything else is server."""
    try:
        data = json.loads(exc.read() or b"{}")
    except (ValueError, TypeError, OSError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    message = data.get("message")
    if message in SERVER_CODES:
        return message
    if exc.code == 404 or data.get("code") == "PGRST202":
        return "missing"
    return "server"


def api_from_config(config, opener=urllib.request.urlopen):
    """A GroupsApi for the configured project, or None without key or URL."""
    key = (config.get("realtime.supabase_key", "") or "").strip()
    url = resolve_supabase_url(key, config.get("realtime.supabase_url", "") or "")
    if not key or not url:
        return None
    return GroupsApi(url, key, opener=opener)


def member_id(config) -> str:
    """This install's member id: the stored one, or a new one stored first."""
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
    return CurrentGroup(group_id, name, bool(stored.get("private")), str(stored.get("password") or ""),
                        str(stored.get("owner_token") or ""))


def set_current_group(config, group) -> None:
    """Store the current group (None: Everyone), in one write."""
    config.set(GROUP_KEY, dataclasses.asdict(group) if group is not None else None)


def check_new_group(name: str, private: bool, password: str):
    """The code the server would refuse a new group with, or None: instant
    feedback before any network call."""
    name = (name or "").strip()
    if not 1 <= len(name) <= NAME_MAX or any(unicodedata.category(ch) == "Cc" for ch in name):
        return "bad_name"
    if private and len(password or "") < PASSWORD_MIN:
        return "short_password"
    return None
