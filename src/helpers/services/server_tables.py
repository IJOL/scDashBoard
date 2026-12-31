"""The tables of the group's server, for whoever shares something in them (relay/src/tables.js).

Its owner makes them (relay/tools/tables.py): here rows are only read and written, with the
addresses that Supabase has. Every call waits for the server: never the window's thread nor the bus's.
"""

import http.client
import json
import urllib.error
import urllib.parse
import urllib.request

from ..realtime.connection import WHO, WRONG_KEY, server
from ..realtime.groups import says_later

NO_CONNECTION = "GROUP (REALTIME) is off or not connected"
NO_TABLE = "this server has no place for it"
NO_WAY = "the server cannot be reached"
LATER = "the server cannot answer now"
REFUSED = "the server refused it"


class NotDone(Exception):
    """The server did not do it; the text says why."""


class ServerTables:
    def __init__(self, config, opener=urllib.request.urlopen):
        self.config, self.opener = config, opener

    def call(self, method, table, query, body=None):
        """What the server answers; NotDone says why it does not."""
        url, key = server(self.config)
        if not url:
            raise NotDone(NO_CONNECTION)
        headers = {"apikey": key, "Content-Type": "application/json", "Accept": "application/json", "User-Agent": WHO}
        try:
            request = urllib.request.Request(f"{url.rstrip('/')}/rest/v1/{table}?{urllib.parse.urlencode(query)}", method=method, headers=headers,
                                             data=json.dumps(body).encode("utf-8") if body is not None else None)
            with self.opener(request, timeout=10.0) as answer:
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
