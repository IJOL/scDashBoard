# A server of our own for everything — plan

**Goal:** nothing of the app needs Supabase: the relay on Cloudflare does all that it did.

**Spec:** `docs/superpowers/specs/2026-12-26-own-server-design.md`. The rules of the groups
are, one by one, the ones of `supabase/migrations/*.sql`, read in order: a later file
replaces what an earlier one said.

**Who:** Task 1, the helper. Tasks 2 to 5, the reviewer. Tasks 1 and 2 touch different
files and go at the same time, each in its own worktree; both start from the branch
`own-server`.

## Constraints for all

- Plain JavaScript modules in `relay/`, no build step, no package but wrangler. Python 3.12
  with the project's `.venv`; every test a plain script whose last line is `FAILURES: none`.
- Nothing leaves this PC but npm's downloads: no account, no deploy, no hosted project. No
  window, not the user's app, never `src/config.json`.
- Never logged nor answered: the key, a password, an owner token, the channel of a private
  group (`grp-` and 64 digits), what is said.
- No address of the user's relay in any file of the repository: it is public.

## Task 1: the groups and the shared settings on the relay

**Files:** new `relay/src/groups.js`; `relay/src/index.js` (the door and the way to them);
`relay/wrangler.jsonc` (`vars`); `relay/README.md`; `relay/tests/check_relay.py` (it starts
its server with `relay/tests/local_server.py`, as the new one does).

**Checks, written and failing:** `relay/tests/check_groups.py`. Against the real functions of
Supabase all its answers are the same but five, on purpose: a name with a NUL and a group
that is no id are refused with a code, a password left out is a wrong one, a body over the
limit is not read, and the store is looked at.

**What it answers** (with the key in `apikey`, header or address, as today; else the two 401):

| Call | Answer |
| --- | --- |
| `GET /rest/v1/config` (whatever its query) | 200, `[{"key", "value"}]` of the variable `SHARED` |
| `POST /rest/v1/rpc/groups_list` `{}` | 200, `[{id, name, private, permanent, pilots, orders}]` |
| `…/groups_create` `{p_name, p_private, p_password, p_member, p_handle, p_orders_key?}` | 200, `[{id, channel, owner_token}]` |
| `…/groups_join` `{p_group, p_password, p_member, p_handle}` | 200, the channel as JSON text; `null` for Everyone |
| `…/groups_heartbeat` `{p_group, p_member, p_handle}` | 200, `true`, `false` or `null` |
| `…/groups_leave` `{p_group, p_member}`; `…/groups_delete` `{p_group, p_owner_token}` | 204, nothing |
| `…/groups_orders_key` `{p_group}` | 200, the key or `null` |
| `…/groups_clock` `{}` | 200, `Date.now()` at the moment of answering |
| a refusal | 400, `{"code": "P0001", "details": null, "hint": null, "message": "<the code>"}` |
| too many wrong passwords | 429, the same body with `slow_down` |
| a body over 4,096 bytes | 413, without reading it whole |
| anything else | 404, `{"code": "PGRST202", …}` |

**How:**

- The door checks the key first, and hands these calls to the same object, `hub`: one object
  for everything. `groups.js` has the rules as a class `Groups` with the object's
  `ctx.storage.sql`, and knows nothing of HTTP nor of the sockets: `index.js` turns a call
  into one of its methods, and a refusal (a small class with the code) into its answer.
- Tables `groups` and `members`, made in the constructor when they are not there, with
  Everyone, whose id stays for good. `last_seen` is a number of milliseconds in `members`;
  a beat writes that one row. No index on it.
- 60 seconds of silence put one out (`GROUPS_SILENT_MS` shortens it for the checks), looked
  at where the migrations look: in list, create and join, never in a beat.
- A password is kept as `pbkdf2$100000$<salt>$<hash>`, SHA-256, 16 bytes of salt, with Web
  Crypto. What `await` lets in between is looked at again before writing: twelve that make
  the same name at once make one group. Hashes are compared in constant time
  (`crypto.subtle.timingSafeEqual`).
- After ten wrong passwords in a minute from one address (`CF-Connecting-IP`), every JOIN of
  it that brings a password waits, the right one too, until that minute ends
  (`GROUPS_GUESS_MS` shortens it). In memory is enough. Nothing else waits.
- What comes is never trusted: any type in any field ends in a refusal, never in a 5xx. Names
  are counted in code points, and a name like `__proto__` is a name.
- `SHARED` in `wrangler.jsonc`, with the values of `src/config.json.template`:
  `realtime.channel`, `realtime.event`, `realtime.broadcast_interval_s`,
  `realtime.heartbeat_interval_s`, `realtime.stale_after_s`.
- The README says that the relay is the whole server now, how its owner makes a key
  (`scd_` and 43 characters: 32 random bytes in base64url), puts it with `wrangler secret
  put RELAY_KEY`, publishes, and changes a shared setting.

- [ ] `check_groups.py` ends `FAILURES: none`
- [ ] `check_relay.py` still does, with `local_server.py`
- [ ] Commits: "Keep the groups and the shared settings on the relay", "Start the relay's checks with one server"

## Task 2: the app's connection is to our server

**Files:** `src/config.json.template`, `src/helpers/core/shared_config.py`,
`src/helpers/realtime/{bridge,connection,groups,payload}.py`,
`src/helpers/ui/{settings_page,settings_schema}.py`, `src/gui.py`, `tools/realtime_tester.py`,
`requirements.txt`, and their tests.

- `realtime.supabase_url` and `realtime.supabase_key` become `realtime.server_url` and
  `realtime.server_key`. `connection.server(config) -> (url, key)` is the one place that
  reads them: `("", "")` when one is missing or the address is not `https://` (or this PC's
  own, for the checks). `resolve_supabase_url`, `supabase_url_from_key`,
  `is_publishable_key` and the JWT go.
- `connection.KEY = re.compile(r"scd_[A-Za-z0-9_-]{43}")`. PASTE and COPY as they are, with
  the words *server* and *key*.
- `connection.WHO`, `scDashBoard/<version>`, is the `User-Agent` of every HTTP call to the
  server: the functions, the clock and the shared settings.
- `slow_down` is one more of the server's codes: "too many wrong passwords; wait a minute".
- The channels' library alone: `realtime==2.34.3` in `requirements.txt`, and
  `AsyncRealtimeClient(url + "/realtime/v1", token=key)` in the bridge and in the tester.

- [ ] Commit: "Connect to our own server, and say who calls"

## Task 3: say it as often as our server lets us

**Files:** `src/helpers/realtime/{pace,groups}.py`, `docs/GUIDE.md`, tests.

- `pace.gap(base)`: the setting, whatever the number of pilots. What is urgent, what is not
  new and the ten seconds stay.
- `groups.HEARTBEAT_S = 20.0`; the texts that say 30 seconds say 60.

- [ ] Commit: "Say one's state every second, with any number of pilots"

## Task 4: Supabase goes

**Files:** `supabase/`, `tools/supabase_setup.py`, `tests/test_supabase_setup.py` deleted;
`docs/GUIDE.md`, `README.md`, `HANDOVER.md`, `relay/README.md`, comments. A check that the
word is left only where it is history (`docs/superpowers/`, `revision.md`) and where the
library's protocol is told.

- [ ] Commit: "Take Supabase out"

## Task 5: for real

- The same long random sequences of calls against the real functions in memory and against
  the relay: the same answers (kept out of the repository, with the functions).
- The whole suite, the whole app, the exe and its self-test.
- A fresh review of the branch, one pass of fixes, `main`.
- With the user: the relay published again with a new key, the checks against it, ten
  invented pilots with orders, the connection pasted in their app.
