"""The groups from the web panel: the list, join, create, leave and delete (gutiforall, 2026-12-28).

The same calls and the same rules as the GROUPS tab (helpers.ui.groups_page), for whoever has the
panel on a touch screen or a phone and does not want to go out of the game. A group for orders is
joined only in the window, where it is asked whether one accepts them. No password, owner token nor
key is logged, nor told back to the page.

do() is called from the web server's threads and waits for the group's server; what moves the
app's parts goes through `hop`, for they belong to the window's thread.
"""

import logging
import threading

from ..realtime.groups import (
    ERROR_TEXT,
    CurrentGroup,
    GroupsError,
    api_from_config,
    check_new_group,
    current_group,
    member_id,
    orders_kept,
    owned_token,
    remember_owned,
    set_current_group,
)

log = logging.getLogger(__name__)

BUSY = "one thing at a time"
NO_PASSWORD = "type its password"
FOR_ORDERS = "it is a group for orders: join it in the window of scDashBoard"
NO_SUCH = "no such thing"
GROUPS_MAX = 60


class GroupAdmin:
    """One for the whole app; the web panel asks it (`rooms`)."""

    def __init__(self, config, services, hop, api_factory=api_from_config):
        self._config, self._services, self._hop, self._api_factory = config, services, hop, api_factory
        self._lock = threading.Lock()  # one action at a time, as in the window

    def do(self, data) -> dict:
        """{"why": "" or what went wrong, "groups": the list, when it was asked for}."""
        what = {"list": self._list, "join": self._join, "create": self._create, "leave": self._leave, "delete": self._delete}.get(data.get("do"))
        if what is None:
            return {"why": NO_SUCH}
        if not self._lock.acquire(blocking=False):
            return {"why": BUSY}
        try:
            api = self._api_factory(self._config)
            if api is None:
                return {"why": ERROR_TEXT["no_connection"]}
            answer = what(api, data)
            return answer if isinstance(answer, dict) else {"why": answer or ""}
        except GroupsError as exc:
            return {"why": str(exc)}
        except Exception as exc:  # a bug of ours: its type, for what it says may hold a password
            log.error("the panel's groups failed: %s", type(exc).__name__)
            return {"why": ERROR_TEXT["server"]}
        finally:
            self._lock.release()

    def _who(self):
        return member_id(self._config), self._config.get("realtime.username", "") or ""

    def _list(self, api, _data):
        mine = current_group(self._config)
        rows = [{"id": one.id, "name": one.name, "private": one.private, "everyone": one.permanent, "pilots": one.pilots, "orders": bool(one.orders),
                 "mine": one.id == mine.id if mine is not None else one.permanent, "owned": bool(owned_token(self._config, one.id))} for one in api.list()]
        rows.sort(key=lambda one: (not one["mine"], not one["everyone"], one["name"].casefold()))
        return {"why": "", "groups": rows[:GROUPS_MAX]}

    def _join(self, api, data):
        wanted, password = data.get("id"), data.get("password") or ""
        info = next((one for one in api.list() if one.id == wanted), None)
        if info is None:
            return ERROR_TEXT["no_group"]
        if not isinstance(password, str) or info.private and not password:
            return NO_PASSWORD
        if info.orders and not orders_kept(self._config, info.id).get("key"):
            return FOR_ORDERS
        password = password if info.private else ""
        api.join(info.id, password, *self._who())
        set_current_group(self._config, None if info.permanent else CurrentGroup(info.id, info.name, info.private, password))
        self._hop(self._switch_on)

    def _create(self, api, data):
        name, private, password = data.get("name"), data.get("private") is True, data.get("password") or ""
        if not isinstance(name, str) or not isinstance(password, str):
            return ERROR_TEXT["bad_name"]
        name, password = name.strip(), password if private else ""
        code = check_new_group(name, private, password)
        if code is not None:
            return ERROR_TEXT[code]
        group_id, _channel, token = api.create(name, private, password, *self._who())
        remember_owned(self._config, group_id, token)
        set_current_group(self._config, CurrentGroup(group_id, name, private, password))

        def on():
            remember_owned(self._config, group_id, token)  # a list that the window asked for before drops the ones it does not know
            self._switch_on()
        self._hop(on)

    def _leave(self, api, _data):
        return self._back(lambda mine: api.leave(mine.id, self._who()[0]))

    def _delete(self, api, _data):
        return self._back(lambda mine: api.delete(mine.id, owned_token(self._config, mine.id)))

    def _back(self, call):
        """Out of one's group, to Everyone."""
        mine = current_group(self._config)
        if mine is None:
            return ""
        try:
            call(mine)
        except GroupsError as exc:
            if exc.code != "no_group":  # gone already: the same as done
                raise
        set_current_group(self._config, None)
        self._hop(self._restart)
        return ""

    # -- the app's parts, in the window's thread -------------------------------------------

    def _switch_on(self):
        self._services.stop("realtime")  # nothing, when it does not run
        self._services.set_enabled("realtime", True)

    def _restart(self):
        if self._services.running("realtime"):
            self._services.stop("realtime")
            self._services.start("realtime")
