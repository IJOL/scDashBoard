# Review of the own server: what is wrong, and what held

Reviewed: `tree/` as given on 2026-12-26 at 16:43. Everything ran on this PC. The probes are in `probes/`, what
they said in `out/`. No critical finding. Three are important; I would not merge without the first two.

## Important

### 1. A private group's password can be guessed through the live channel, with no limit and unseen

`relay/src/groups.js:114-118` (`channelOf`), `relay/src/index.js:567-609` (`handleJoin`).

The channel is `sha256(id:password)`, and the list gives the id to anybody with the key. So one can work out the
channel of each guess, join it on the socket and look at `presence_state`: if somebody is there, the guess is right.
The ten-a-minute limit only looks at `groups_join`, so it never sees this.

- Reproduced with raw sockets (`a2_oracle.py`): `dragon77` found at the 138th guess in 11 s, one socket, no JOIN.
- Reproduced with the real app in the group (`a4_oracle_app.py`): the intruder found the password, read Ana's states
  and chat, and wrote in her chat as "Bea". Meanwhile the list said 1 pilot and Ana's STATUS said "0 online".
- One socket makes about 12 guesses a second: a list of 10,000 usual passwords is 14 minutes and some 1,000 requests.

Smallest fix, tried (`out/tried.diff`): digest the stored hash, which has a random salt and never leaves the server,
instead of the password: `sha256(id:pass_hash)`. Four lines, no new column, nothing in the app. With it the same
guesser finds nothing, and creator and joiners still get the same channel, also after a sleep. Only the three checks
that assert the old formula fail (one in `check_groups.py`, two in `agent_groups.py`). The spec's line 40 changes.

### 2. When the key is changed, nobody is told, and the old apps spend everybody's day

`src/helpers/realtime/groups.py:247-261` (`_code_of`), `src/helpers/realtime/bridge.py:412-419` and `446-451`,
`src/helpers/core/shared_config.py:102-103`.

Changing the key is how the guide says to shut somebody out, so every player will meet it.

- STATUS says `InvalidStatus: server rejected WebSocket connection: HTTP 401`, and goes on saying it.
- GROUPS says `Could not refresh: the server refused the request`.
- SETTINGS says `saved`. Nothing says that the key is no longer good, or to paste the new connection.
- That app goes on asking some 15,000 times a day from the tray, and 17,000 more with GROUPS on the screen. A refused
  call is still one of the Worker's 100,000, so six or seven PCs left on with the old key end the day for all.

Reproduced: `h_new_key.py` (key changed under a running app, seven minutes counted), `e_reads.py key`.

The other failures read as badly. With the day's limit spent, STATUS says `... HTTP 429`; with a Worker that breaks,
`... HTTP 500`; GROUPS says "the server refused the request" for both (`e_reads.py limit`, `broken`, with stand-ins
for Cloudflare's pages). Nothing says that it comes back at midnight UTC.

Smallest fix: `refresh_shared` is the first call of every session and already gets the 401. Let it answer
"wrong-key", and end the session there as "no-key" does, with "the server does not take this key any more: copy the
new connection and use PASTE CONNECTION". Stop the membership on it too, and map 401 to that text in `_code_of`. Map
a 429 without our code, and any 5xx, to a text that names midnight UTC.

### 3. GROUPS on the screen costs three times what the design counted

`src/helpers/ui/groups_page.py:71` (`REFRESH_S = 5.0`); `docs/GUIDE.md:673-675`; the spec, "What it costs".

GROUPS asks for the list every five seconds while it is on the screen, and the chat is in that tab. Supabase did not
count those calls; this server does. One real app counted by the server (`q_quota.py`), times ten:

| Ten pilots in flight | Requests a day |
| --- | --- |
| the window in the tray | 87,840 (the design says 86,400: right) |
| GROUPS on the screen | 259,920: the day is over in 9 hours |
| in a group for orders, in the tray | 106,713 (the clock: eight calls each five minutes) |

Twenty pilots with GROUPS in view spend the day in under five hours. The beats went from 10 to 20 s to save 4,320
calls a day per pilot; this one is 17,280.

Smallest fix: `REFRESH_S = 30.0`. One's own actions and a change of group already refresh at once. Correct "room for
ten pilots day and night" in the guide. `test_groups_page.py` pins the five seconds.

## Minor

**4. After PASTE, STATUS goes on saying "no connection yet: use PASTE CONNECTION in SETTINGS".**
`bridge.py:249-258`. The page keeps the last status until another comes: 3.3 s with a good connection and the game
closed, 18 s with a bad key (`p_paste.py`). It is the first thing the user will do with the new version. Fix, tried:
`self._status("connecting")` in `start()`.

**5. An odd address puts the key in the log and on the screen, and SETTINGS takes addresses that are never used.**
`connection.py:36` (`ADDRESS`), `54-59` (`_url`); `settings_schema.py:128`. PASTE takes `https://relay.x.dev/#`,
`https://ana@relay.x.dev` or `https://?x`. The sockets' library then refuses them with a text that holds the whole
URL, `apikey` included, and it goes to `scDashBoard.log` and to STATUS (`k_key_text.py`). Apart from that, typing
`relay.x.dev` or `http://...` in SETTINGS says "saved" while STATUS says there is no connection (`t_typed.py`). Fix,
the first half tried: `ADDRESS` with no `?`, `#`, `@` and a port of digits only, used by `_url` too; and as `accepts=`
of the Server field.

**6. With the day's written rows spent, everything stops, also what writes nothing.** `relay/src/index.js:201-206`.
The constructor writes the wake counter, which is there only for the checks. If that write fails, the object cannot
start: channels, clock, list and shared settings all answer 500. Simulated in a copy (`d_full.py`); without the
counter they go on. Pilots alone do not get there (43,200 rows for ten); somebody with the key does, in some 25,000
calls. Fix: a `try` around the counter and `ensure()`.

**7. The limit by address is no limit for an IPv6 line.** `index.js:329`. Each home has 2^64 addresses, and each is
counted apart: 300 wrong passwords from 300 addresses of one /64 were all looked at (`a3_addresses.py`, with the
header written by hand). It matters once 1 is fixed. Fix: count the first 64 bits.

**8. Texts of the old connection.** `docs/GUIDE.md:634-650` still explains "the project URL, then the publishable key",
`sb_publishable_...` and the legacy JWT; a search for "Supabase" does not find it. Also `settings_page.py:23-27`. And
`tools/realtime_tester.py:69` still beats each 10 s while its text says "no more often than" the app.

**9. Names may carry the control characters U+0080 to U+009F, which the migrations refused.** `groups.js:39`. The app
refuses them itself, so only another client can. Fix: `/[\x00-\x1F\x7F-\x9F]/`.

**10. The checks leave their store in the temporary folder.** `relay/tests/local_server.py:70`. The files are
still held when it removes them, and the error is ignored. There are now some 200 `relay-check-*` folders, 1 GB, in
`%TEMP%`. Asked again 0.1 s later they go (`u_leaves.py`). Fix: try for a second or two.

## Tests that would not notice

I broke 37 things in copies (`probes/mutants-*.json`, `out/mutants-*.txt`). These got past, and matter:

| Broken | Cheapest check |
| --- | --- |
| The limit is for everybody together, not for one address | ten wrong ones, then the right one with another `CF-Connecting-IP`: the local server takes that header |
| 30 s of silence instead of 60; the wrong passwords forgotten after 1 s | the checks shorten both, so nothing holds the real numbers: compare the two constants |
| `SHARED` of `wrangler.jsonc` is never read | start one server with another value |
| The key, an owner token or a private channel in the Worker's log | look for them in `wrangler.log` at the end |
| Passwords with 1 round, or all with the same salt; the owner token kept as it is | the check that reads the store can look for the three |
| `slow_down` makes the app forget its private group | `test_groups.py`: a stored group, and that refusal |
| One failed beat ends the membership, and the group dies a minute later | look at what `step()` answers, not only at the group |
| The tester sends the key to any address | a `load_settings` with `http://` |

## What held

- **The suites:** `check_groups.py`, `agent_groups.py`, `check_relay.py` with the two setting names put right, and 22
  of the app's tests that this piece touches.
- **The rules:** the same odd calls to the migrations on a Postgres in memory and to the relay: which refusal wins when
  several would do, null in each field, Everyone by null and by its id, deletion. Same answers, but for 9 and for how
  "Istanbul" with a Turkish capital and a final Greek sigma compare.
- **The door:** 23 paths, 7 methods, 3 keys, and some 1,600 bodies with odd values, wrong lengths or no end. Without
  the key always 401; never a 5xx, a hang or a secret in an answer.
- **The limit of wrong passwords:** 200 at the same instant from one address: ten looked at, 190 refused. Another
  address is not touched. An app that starts in that minute waits, says why, and gets in with its group kept. A sleep
  of the object forgets the count, as the plan accepts.
- **Its sleep:** sockets, presence, group and password, all as they were.
- **A new publication** over the same store, two apps in a private group: 6 s away, they read each other again 6.6 s
  after it is back, in the same group. Over a minute away, every group ends by the 60 s rule and the apps go to
  Everyone by themselves.
- **The old settings:** dropped from the file at the first start, the old key too; STATUS says to paste; the old group
  is told as gone and forgotten.
- **The pace:** 116 states in 120 s and 6 beats in 120 s, counted by the server.
- **The one function:** the app and the tester reach the server only through `connection.server`.
- **The shared settings:** changed, missing, of another type, or no `SHARED` at all.

## What I could not see from here

- **Whether Cloudflare's free plan lets the object do 100,000 rounds.** They take 28 ms of processor on this PC, and a
  free Worker has 10 ms a request; I believe that objects have their own, larger limit. Look at it on the published
  one: make and enter a private group while another socket is open, and see that the socket is not cut.
- What Cloudflare really answers when a limit is spent: I used stand-ins for its two pages.
- Anybody who knows the address can spend the day's requests without the key, for each 401 counts. No code can stop
  that on `workers.dev`.

Nothing of mine is left running, and `tree/` is as it was. Part of those `relay-check-*` folders are mine and part of
other sessions; I could not tell them apart, so I left them all.
