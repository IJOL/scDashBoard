"""Sharing a saved spot with one's group, or with everybody, and hearing what others share.

The design is docs/superpowers/specs/2026-12-31-shared-spots-design.md. They are rows of a table of
the group's server (relay/src/tables.js) that its owner has made: this only reads and writes them.
Who is in no group shares with everybody; who is in one, with that group, and when the group goes so
do its spots. Who shared one is the only one that changes it, and it is this that looks at that: the
server does not.

One's own spots and those of others are held by helpers.services.saved_spots. Everything of the
server's goes in a thread of its own, which asks again every two minutes. Nothing of a spot is logged.
"""

import collections
import hashlib
import http.client
import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from ..realtime.connection import WHO, WRONG_KEY, server
from ..realtime.groups import GroupsApi, GroupsError, current_group, member_id, says_later

log = logging.getLogger(__name__)

PATH = "/rest/v1/shared_spots"
EVERY_S = 120.0
SAID_S = 5.0       # how long what happened is told
ROWS = 400         # of an answer, the newest first
DEAD = 80          # groups that went, in one call
COLUMNS = "key,name,body,at,point,group_id,owner,handle"

SHARING = "Sharing\u2026"
NO_GROUP_PART = "GROUP (REALTIME) is off or not connected"
NOT_REACHED = "your group is not reached yet"
CHANGED = "you have changed group"
OLD_CLOCK = "saved with no telemetry. Save it again"
NO_TABLE = "this server keeps no spots"
NO_WAY = "the server cannot be reached"
LATER = "the server cannot answer now"
REFUSED = "the server refused it"


class NotDone(Exception):
    """The server did not do it; the text says why."""


class SharedSpots:
    """`spots` is the SavedSpots, `handle` gives this player's name. The window's thread and the
    membership's call it, and neither waits."""

    def __init__(self, config, spots, handle, opener=urllib.request.urlopen):
        self._config, self._spots, self._handle, self._opener = config, spots, handle, opener
        self._group = None       # the group that one is in, "" for Everyone, None while there is no group part
        self._rows = []          # those of others in the last answer
        self._jobs = collections.deque()
        self._due = False        # it is to be asked for now
        self._forgot = False     # one was forgotten: it is told when it cannot be taken away
        self._lock = threading.RLock()  # of the group with what is shown of it
        self._wake = threading.Event()
        self._ending = threading.Event()
        self._thread = None
        self._told, self._told_at = "", 0.0
        self._failed = ""        # what the log knows already
        self.every_s = EVERY_S

    # -- what the others call ----------------------------------------------------------------

    @property
    def said(self) -> str:
        """What came of the last thing that was asked, for a moment; else ""."""
        return self._told if self._told == SHARING or time.monotonic() - self._told_at < SAID_S else ""

    def _say(self, words):
        self._told, self._told_at = words, time.monotonic()

    def entered(self, group):
        """This PC is in that group, "" for Everyone; None: there is no group part any more."""
        with self._lock:
            if group == self._group:
                return
            self._group = group
            if group is None:
                return
            self._show([row for row in self._rows if row.get("group_id") in ("", group)])  # those of the one before are not for here
        self._due = True
        self._wake.set()

    def toggle(self, ident):
        """Share one's own, or share it no more when it is shared. The group is the one of now, and not
        the one of when it goes; and its key is kept already, so that whatever comes of it the row can be found."""
        saved = self._spots.find(ident)
        if saved is None or saved.by:
            return
        if not saved.key:
            self._spots.shared(ident, uuid.uuid4().hex, None)
        self._say(SHARING)
        self._ask(self._toggle, (ident, self._group))

    def renamed(self, ident):
        """One's own has another name."""
        saved = self._spots.find(ident)
        if saved is not None and not saved.by and saved.key:
            self._ask(self._rename, ident)

    def forgotten(self, saved):
        """One's own was deleted: what it was. The spots remember its key until it is taken away."""
        if saved is not None and not saved.by and saved.key:
            self._forgot = self._due = True
            self._wake.set()

    def _ask(self, job, what):
        self._jobs.append((job, what))
        self._wake.set()

    # -- its thread --------------------------------------------------------------------------

    def start(self):
        if self._thread is None:
            self._ending.clear()
            self._thread = threading.Thread(target=self._run, name="shared-spots", daemon=True)
            self._thread.start()

    def stop(self):
        """What was asked for goes first, if the server answers at once."""
        self._ending.set()
        self._wake.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(2.0)  # one that waits for the server ends by itself

    def _run(self):
        while True:
            ending = self._ending.is_set()
            try:
                self.step()
            except Exception as exc:  # whatever it was, the next one has to work
                log.error("the shared spots failed: %s", type(exc).__name__)
            if ending:
                return
            if not self._wake.wait(self.every_s):
                self._due = True

    def step(self):
        """What there is to do now."""
        self._wake.clear()
        while self._jobs:
            job, what = self._jobs.popleft()
            job(what)
            self._due = True
        if self._due:
            self._due = False
            if self._ending.is_set():
                self._take_away()
            else:
                self.refresh()

    # -- the server --------------------------------------------------------------------------

    def _call(self, method, query, body=None):
        """What the server answers; NotDone says why it does not."""
        url, key = server(self._config)
        if not url:
            raise NotDone(NO_GROUP_PART)
        headers = {"apikey": key, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": WHO}
        try:
            request = urllib.request.Request(f"{url.rstrip('/')}{PATH}?{urllib.parse.urlencode(query)}", method=method, headers=headers,
                                             data=json.dumps(body).encode("utf-8") if body is not None else None)
            with self._opener(request, timeout=10.0) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as exc:
            try:
                why = json.loads(exc.read()).get("message")
            except (ValueError, OSError, AttributeError, http.client.HTTPException):
                why = ""
            raise NotDone(NO_TABLE if why == "no_table" else WRONG_KEY if exc.code == 401 else LATER if says_later(exc.code) else REFUSED) from None
        except (OSError, http.client.HTTPException):
            raise NotDone(NO_WAY) from None
        except ValueError:
            raise NotDone(REFUSED) from None

    def _owner(self) -> str:
        """Who this PC is, for the table: not its member id, with which one could be taken out of a group."""
        return hashlib.sha256(f"spots:{member_id(self._config)}".encode()).hexdigest()[:32]

    def _whole(self) -> bool:
        """Whether the group that one is in is the one that was chosen: while the server is not
        reached one is in Everyone, with the group still to come."""
        stored = current_group(self._config)
        return self._group == (stored.id if stored is not None else "")

    def _mine(self, saved) -> dict:
        return {"key": f"eq.{saved.key}", "owner": f"eq.{self._owner()}"}

    def refresh(self):
        """Ask what is shared, for this group and for everybody."""
        self._take_away()
        group = self._group
        if group is None:
            return
        query = {"group_id": f'in.("",{group})' if group else "eq.", "select": COLUMNS, "order": "id.desc", "limit": ROWS}
        try:
            rows = self._call("GET", query)
        except NotDone as why:
            if str(why) != self._failed:
                self._failed = str(why)
                log.warning("the shared spots could not be asked for: %s", why)
            return
        self._failed = ""
        if not isinstance(rows, list):
            return
        with self._lock:
            if group == self._group:
                self._came(rows, group)

    def _came(self, rows, group):
        gone = self._spots.gone
        rows = [row for row in rows if isinstance(row, dict) and not (row.get("owner") == self._owner() and row.get("key") in gone)]
        there = {row.get("key"): row.get("group_id") for row in rows if row.get("owner") == self._owner()}
        own = {spot.key: spot for spot in self._spots.all if not spot.by and spot.key}
        if len(rows) < ROWS:  # else one's own may be among the ones that did not fit
            for spot in own.values():
                if spot.key in there:
                    self._spots.shared(spot.ident, spot.key, there[spot.key])
                elif spot.group is not None and (spot.group in ("", group) or self._whole()):
                    self._spots.unshared(spot.ident)
        self._show([row for row in rows if not (row.get("key") in own and row.get("key") in there)])

    def _show(self, rows):
        self._rows = rows
        self._spots.others(rows)

    # -- what is asked of it -----------------------------------------------------------------

    def _toggle(self, what):
        ident, group = what
        saved = self._spots.find(ident)
        if saved is None:  # forgotten meanwhile
            self._say("")
        elif saved.group is not None:
            try:
                self._call("DELETE", self._mine(saved))
            except NotDone as why:
                self._say(f"Still shared: {why}")
            else:
                self._spots.unshared(ident)
                self._say("No longer shared")
        else:
            try:
                self._say(self._share(saved, group))
            except NotDone as why:
                self._say(f"Not shared: {why}")

    def _share(self, saved, group) -> str:
        if group is None:
            raise NotDone(NO_GROUP_PART)
        if group != self._group:
            raise NotDone(CHANGED)
        if not self._whole():
            raise NotDone(NOT_REACHED)
        if not saved.game:
            raise NotDone(OLD_CLOCK)
        self._clean()
        self._call("POST", {"on_conflict": "key"}, {
            "key": saved.key, "name": saved.name, "body": saved.body, "planet": saved.planet, "at": saved.at, "point": list(saved.point),
            "group_id": group, "owner": self._owner(), "handle": self._handle() or "Unknown"})
        self._spots.shared(saved.ident, saved.key, group)
        return "Shared with your group" if group else "Shared with everybody"

    def _clean(self):
        """Delete those of groups that went. The groups are asked for after the spots: so one that was
        made meanwhile is not taken for one that went."""
        try:
            rows = self._call("GET", {"select": "group_id", "group_id": "neq.", "limit": 1000})
            url, key = server(self._config)
            alive = {group.id for group in GroupsApi(url, key, opener=self._opener).list()}
            gone = sorted({row["group_id"] for row in rows} - alive)[:DEAD]
            if gone:
                self._call("DELETE", {"group_id": "in.(" + ",".join(f'"{one}"' for one in gone) + ")"})
        except (NotDone, GroupsError, KeyError, TypeError):
            pass  # the next one that shares will do it

    def _rename(self, ident):
        saved = self._spots.find(ident)
        if saved is None:
            return  # forgotten meanwhile
        try:
            self._call("PATCH", self._mine(saved), {"name": saved.name})
        except NotDone as why:
            self._say(f"The others see its old name: {why}")

    def _take_away(self):
        """Those that were forgotten: also the ones of another time, that could not be."""
        forgot, self._forgot = self._forgot, False
        if self._group is None:
            return
        for key in self._spots.gone:
            try:
                self._call("DELETE", {"key": f"eq.{key}", "owner": f"eq.{self._owner()}"})
            except NotDone as why:
                if forgot:
                    self._say(f"The others still see it: {why}")
                return
            self._spots.done(key)
