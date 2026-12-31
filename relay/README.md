# The relay — the whole server, on Cloudflare

The relay is the whole server of scDashBoard: the live channels (a
functional clone of Supabase Realtime), the groups and their passwords, the
key that checks a creator's orders, the clock, and the five shared settings.
One Worker, one Durable Object (`src/index.js`, with the groups' rules in
`src/groups.js`), no build step. The design is
`docs/superpowers/specs/2026-12-26-own-server-design.md`. Until 2026-12-26
the groups were SQL functions in Supabase; the history of the repository
keeps them, in `supabase/migrations/`.

## Put it on Cloudflare

Publish first and the key after: with no key the door is shut, so nothing is
open meanwhile. The commands, one after another:

1. `npm install` — in this folder. Downloads wrangler (it needs Node 22.19 or
   newer); asks for nothing else.
2. `npx wrangler login` — asks for your Cloudflare account: it opens the
   browser, you authorise, it comes back.
3. `npx wrangler deploy` — publishes the relay, and prints the worker's
   address. The first time it asks for a name for the account's address:
   everybody who has the connection sees it, so do not put your own name in it.
4. Make the key: `scd_` and 43 characters — 32 random bytes in base64url,
   with no padding. With Node, in any folder:
   `node -e "console.log('scd_' + require('crypto').randomBytes(32).toString('base64url'))"`.
   It is the server's whole door and is never logged.
5. `npx wrangler secret put RELAY_KEY` — asks for the value of the key:
   paste the one you made in step 4. Until this, the published relay
   refuses every request with 401: with no key the door is shut.
6. Last, the two lines for the players: the relay's address and the key,
   one under the other. They copy them and paste them with PASTE CONNECTION
   in the app's SETTINGS. A new address takes a couple of minutes to answer.

Whoever has the key gets in: to shut somebody out, make a new key (step 4),
put it (step 5) and give the two lines again. For half a minute some of
Cloudflare's machines go on with the key of before and refuse the new one
(seen on 2026-12-26); an app that is refused asks again by itself.

A smoke test without the app: ask the address for a socket without a key —
`https://<address>/realtime/v1/websocket?vsn=1.0.0` must answer HTTP 401
"No API key found in request", and with a wrong key, "Invalid API key".

## Publish it again

With the first four steps done once, `relay/tools/publish.py` does the rest:

    .venv\Scripts\python.exe relay\tools\publish.py main
    .venv\Scripts\python.exe relay\tools\publish.py main --new-key

The first publishes the relay of that commit; `--dry-run` only rehearses it. The second also
changes the key. The address and the key are kept in `relay/connection.txt`, the two lines for
the players, which git ignores: keep a copy of it somewhere safe.

`--new-admin-key` makes the owner's own key, which makes tables and runs any SQL. It is kept in
`relay/admin-key.txt`, that git ignores too: never give it with the connection. With no such key in
the Worker nobody is the owner. Then, from this PC:

    .venv\Scripts\python.exe relay\tools\sql.py "select * from turns"
    .venv\Scripts\python.exe relay\tools\sql.py "delete from turns where body = 'Pyro4'" --run

`relay/tools/tables.py` says which tables there are, and makes one, or adds columns to it:

    .venv\Scripts\python.exe relay\tools\tables.py
    .venv\Scripts\python.exe relay\tools\tables.py turns body:text! degrees:number at:number rough:bool

The others in `relay/tools/` look at the published one with that connection: `live_groups.py`
and `live_relay.py` (the checks below, with its real times), `ten_pilots.py` (orders among ten
invented pilots), `clock_truth.py`, `live_passwords.py`, `cpu_time.py`, `after_publish.py`,
`who_is_there.py`, `live_places.py` (invented pilots on a planet, with their meetings, and an app
that hears them), and `pilots_for.py`, which puts invented pilots in a group of yours.

## Try it on this PC

No account, no deploy, no window: the checks start their own server on this
PC with `tests/local_server.py` (wrangler on a free port, with a store that
goes when it stops) and stop it by its process id. From the repository root,
with the app's environment:

    .venv\Scripts\python.exe relay\tests\check_groups.py
    .venv\Scripts\python.exe relay\tests\agent_groups.py
    .venv\Scripts\python.exe relay\tests\check_relay.py
    .venv\Scripts\python.exe relay\tests\check_tables.py

each ends `FAILURES: none`. For a manual look, `npx wrangler dev
--var RELAY_KEY:<the key>` runs it locally on http://127.0.0.1:8787.

## What it answers

With the key in the `apikey` header or address (else the two 401):

| Call | Answer |
| --- | --- |
| `GET /rest/v1/config` (whatever its query) | the shared settings, as rows of `key` and `value` |
| `POST /rest/v1/rpc/groups_list` `{}` | every group, with how many pilots are in it |
| `…/groups_create` | its id, its channel and the owner token that deletes it |
| `…/groups_join` | its channel as JSON text; null for Everyone |
| `…/groups_heartbeat` | true, false or null |
| `…/groups_leave`, `…/groups_delete` | 204, nothing |
| `…/groups_orders_key` | the key that checks its orders, or null |
| `…/groups_clock` | the time they all go by, in milliseconds; the Worker says it, without its object, whose own clock goes late while it looks at a password |

A refusal is 400 with the code as its message (`name_taken`,
`wrong_password`, `no_group`…); ten wrong passwords in a minute from one
address (of an IPv6 one its first half counts, which is what a home has) put
every join of it that brings a password on wait, the right one too (429,
`slow_down`); a body over 4,096 bytes is refused without being read (413); a
trouble of the server's own is 500 (`broken`); anything else is 404.

## The tables

Anything else that the apps share goes in tables, with no code here
(`docs/superpowers/specs/2026-12-31-server-tables-design.md`):

| Call | What it does |
| --- | --- |
| `GET /rest/v1/<table>?n=gt.2&order=n.desc&limit=5` | its rows. Filters: `eq`, `neq`, `gt`, `gte`, `lt`, `lte`, `in.(1,2)`, `is.null` |
| `POST /rest/v1/<table>` | adds a row or a list of them; with `?on_conflict=body` it changes the one with the same `body` |
| `PATCH`, `DELETE /rest/v1/<table>?n=eq.2` | changes or deletes the rows of the filter, which there must be |
| `POST /rest/v1/rpc/sql_read` `{"query": "select 1"}` | a query, that can change nothing |
| `POST /rest/v1/rpc/sql_run` `{"query": "..."}` | any SQL, all of it or nothing: only with the owner's key |

With the owner's key in `authorization: Bearer <key>`, a `POST` makes the table, the columns and
the rule of `on_conflict` that are missing; with none it says which (`no_table`, `no_column`,
`not_unique`). Each row has an `id` and an `updated_at`, in milliseconds, of the server's. At most
10,000 rows in a table, 64 KB in a call, and 1,000 rows and 1 MiB in an answer: what `PATCH` and
`DELETE` answer is cut there, and what they do is not. A query cannot have the words `rollback` nor
`pragma`: they would reach beyond its own call.

There is one database: a `SELECT` sees the groups too, with the digests of their passwords, from
which the channel of a private group can be worked out. It is a server for people who trust each
other.

## Changing a shared setting

The five shared settings — `realtime.channel`, `realtime.event`,
`realtime.broadcast_interval_s`, `realtime.heartbeat_interval_s`,
`realtime.stale_after_s`, the values of `src/config.json.template` — are the
variable `SHARED` of `wrangler.jsonc`, in plain sight, for they are no
secret. To change one: change it there and publish the relay again
(`npx wrangler deploy`); the apps take the new values when they next read
the config.

The checks shorten some bounds with Worker variables (`GROUPS_SILENT_MS`,
`GROUPS_GUESS_MS`, `RELAY_STALE_MS`); the published configuration does not
have them, and the relay runs at its full bounds (60 s of silence, a minute
of wrong passwords, 75 s without a sign of life).
