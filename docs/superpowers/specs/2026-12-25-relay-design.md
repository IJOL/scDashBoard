# A relay of our own — design

Date: 2026-12-25. Size: one Worker, one Durable Object, one check script.
The user ordered it (item 323): "a functional clone of Supabase Realtime as a
Cloudflare Worker with one Durable Object." The user gave the design, the
checks and the code to the builder to do; the reviewer only reviews. The
recording of what the real server answers, frame by frame, is
`relay/tests/realtime-recording.txt`; this
design and the code repeat it. The app changes nothing but an address, and
that address step is a later one: this branch touches nothing under `src/`,
`tests/` nor `tools/`.

## Intent

Everything the groups do — who is online, the conversation, one state a second
per pilot — rides on Supabase Realtime through `helpers/realtime/bridge.py`:
one socket, one topic per group, broadcast with `self` on, presence keyed by
the player's handle. That server is not ours. The relay is: the same protocol
on infrastructure we own, one object for every group of the user's project,
running on the Cloudflare free plan.

## What it does

- **Answers the recording, event for event and shape for shape.** `phx_reply`
  ok to join (with `postgres_changes: []`), to track, to untrack, to leave and
  to heartbeat; `presence_state` to a newcomer; `presence_diff` with joins and
  leaves (metas carrying `phx_ref`, `handle`, `status`) to the rest;
  `broadcast` echoed to everybody on the topic — `self` back to the sender when
  its join asked for it, an `ack` answered when its join asked for that;
  `phx_close` when a topic is left, carrying the join's `join_ref` as its ref,
  as there. The order of a reply and of a presence diff may be the other way
  round, as in the recording. A broadcast on a topic not joined answers
  `phx_reply` error `"unmatched topic"`.
- **Silence where the recording is silent:** text that is not JSON, an event
  nobody knows, `access_token`, a version that is not `1.0.0`, a join flagged
  private — all get nothing.
- **The key before the socket.** A wrong key, or none, is refused with HTTP
  401 before anything opens, with the recording's exact bodies ("Invalid API
  key" / "No API key found in request"). The key is the Worker's `RELAY_KEY`.
  It is never logged, nor are the topics of private groups (`grp-` followed by
  64 hex digits), nor what is said: the relay keeps nothing of the payloads.
- **It survives its own sleep.** The object hibernates when nobody speaks (the
  runtime's rule: about ten seconds without events; no timers — they would keep
  it awake). Every socket's state lives in its attachment, which survives
  hibernation, and the library's heartbeat is answered by the runtime's
  automatic response, which neither wakes the object nor is billed. So after a
  sleep: a newcomer still gets the presence of all that are there, a broadcast
  still reaches everybody, and one that goes is still told to the rest.
- **It leaves no ghost, whatever a client does.** Joining a topic the socket
  has already joined ends the old join: it gets its `phx_close` with its own
  `join_ref`, and if it had tracked, the rest are told that it leaves — the
  ghost is gone at once, not when the socket happens to close. A socket the
  relay decides is gone — bounded by rate, or with no sign of life for the
  stale bound — is told to the rest at the decision, not when the socket
  agrees to the close, and from then on nothing of it is listened to nor sent.
  A PC that dies without closing (its power, its network) stays as long as
  Cloudflare keeps the connection unless the relay looks: the look happens
  when something wakes the object anyway (a message, a new socket), at most
  once every few seconds, and a socket with no sign of life for 75 s — three
  of the library's 25 s beats with nothing else — is gone. No timers keep it
  awake; the beats the runtime answered without waking the object are read
  with `getWebSocketAutoResponseTimestamp`. A Worker variable (`RELAY_STALE_MS`)
  shortens the bound for the checks; the production configuration does not
  have one.
- **It bounds whatever comes** (below), so one bad client neither stops nor
  slows the others.

## What it does not do

- No Postgres changes, no private channels with tokens (a join flagged private
  gets nothing, as the recording shows), no replay, no stored messages: the
  app uses none of them.
- No second object and no sharding: one object for everything, the cost below.
- No login, no accounts: the one key is the whole door.
- No timers, no cron, no queues, no KV: the object must be able to sleep.

## How it works

- **The Worker** (`relay/src/index.js`) gates every request on the key — the
  `apikey` url parameter or the `apikey` header — and answers 401 before any
  socket opens. A `GET /status` with the key answers the object's own counts
  (how many times it has woken, how many sockets it holds): aggregate numbers
  only, never the key, a topic or a word; the checks read it to prove the
  object really slept. Everything else that is not a WebSocket upgrade is 404.
  The upgrade goes to the one Durable Object (`idFromName("hub")`), so every
  pilot of every group meets in one object.
- **The object** accepts hibernation WebSockets. Each socket keeps its state in
  its attachment (16,384 bytes, the runtime's bound): the topics it joined —
  each with its presence key, its `self`/`ack` flags, its join's `join_ref` —
  its tracked meta, and a rate bucket. The class is SQLite-backed
  (`new_sqlite_classes`); the wake counter the checks read lives there.
  Presence is the union of the live sockets' attachments: a newcomer's
  `presence_state` is assembled from them at join, so a sleep takes nothing.
- **Presence:** join answers ok and sends the state of all metas of the topic;
  a track stores the meta and tells every socket of the topic the diff (an
  identical re-track tells nothing, as in the recording); untrack, leave and a
  socket that goes — cleanly or without a word — tell the rest the leaves.
  Joining a topic twice on one socket: the old join gets its `phx_close` with
  its own `join_ref` — so the library knows the one that closes is the old
  join, not the new one — and if it had tracked, the rest are told it leaves.
  A topic and a presence key are strings the client sends: they may be
  `__proto__`, `constructor` or `toString`, and the state of a topic and the
  topics of a socket are asked with `Object.hasOwn` (and built null-prototype),
  so those names are keys and topics like any other and never break the ones
  that come later.
- **The heartbeat** is the topic `phoenix`. The library always sends the same
  text with `ref` null, so the answer — `phx_reply` ok, `ref` null — is set as
  an automatic response (`setWebSocketAutoResponse`): the runtime answers it
  without waking the object, for free. A heartbeat with any other shape is
  answered normally, echoing its ref, as in the recording.

## The bounds, and why

- **One message at most 65,536 bytes.** The app's largest frame — a
  player-state envelope, a chat line — is some two or three thousand bytes;
  64 KB is twenty times it. Larger is not this app; it is dropped without a
  sound.
- **25 messages a second from one socket** (a bucket of 25 at once, refilled
  at 25 a second). The app sends some two a second at most: one state a
  second, a track and a ping every thirty, chat in threes. 25 is ten times a
  bunch. One that passes is closed — the bridge reconnects by itself and the
  others never feel it. At the free plan's rate (twenty incoming messages
  count as one request) a flood costs at most a second of it before the close
  ends it, and the bridge's backoff spaces the rest.
- **8 topics in one socket.** The app uses exactly one topic per socket; eight
  is room for a curious client, and the ninth join is answered an error.
- **One tracked meta at most 1,024 bytes, 8,192 bytes tracked in all per
  socket, 64 metas in one topic.** The app's presence payload is some forty
  bytes (`{"handle": …, "status": "online"}`), and the app itself keeps at
  most 64 rows (`MAX_STATE_ROWS`). The attachment is 16,384 and must leave
  room for the topics and keys themselves: a topic at most 256 characters, a
  key at most 256 (the app's longest topic is `realtime:grp-` plus 64 hex
  digits, some eighty). An oversized track is dropped without a sound.
  The 64-metas bound is in the code: a track that would add a meta beyond it
  is dropped without a sound — but answered, as every track is.
- **The automatic answer at most 2,048 characters,** the runtime's bound: the
  heartbeat's request is 79 characters and its answer some 90.

## What it costs

The free plan: 100,000 requests a day, and twenty incoming WebSocket messages
count as one (outgoing is free); 13,000 GB-s a day, and one object awake all
day is some 11,000. So: ONE object for everything, and it sleeps when nobody
speaks — the heartbeats are answered without waking it and there are no
timers. A dozen pilots in play for a few hours is some thirteen incoming
messages a second between them at the busiest: some 50,000 requests a day if
they all flew all day, far less in real play, and a few hundred GB-s — inside
both bounds, with the per-socket bounds above capping any one client.

## How it is put on Cloudflare (`relay/README.md` has the user's copy)

`relay/wrangler.jsonc` binds the one class with `new_sqlite_classes` (the
migration tag `v1`) and nothing else. `npm install` in `relay/` is the whole
install: plain JavaScript modules, no build step, nothing to install but
wrangler. Development runs `wrangler dev` on 127.0.0.1 with
`--var RELAY_KEY:test-key`; production would set the real key as a secret
(`wrangler secret put RELAY_KEY`) and deploy — that step is the user's, with
an account. This branch neither logs in nor deploys nor lets anything leave
the PC but npm's downloads. An unset `RELAY_KEY` refuses everything: the door
is shut until the key is set.

## Testing

`relay/tests/check_relay.py` is a plain script in the style of `tests/`: it
starts the local wrangler server on a free port by itself (no Docker, no WSL,
no account), stops it at the end by its own process id, and drives it with
THE APP'S OWN library (realtime 2.34.3) AND THE APP'S OWN bridge
(`src/helpers/realtime/bridge.py`), unchanged, with `realtime.supabase_url`
at the local address. Cases: two pilots that see each other's state; a chat
line that comes back; one that goes and one that comes back; the same name
from two PCs; ten pilots at once with nothing lost; fifteen seconds of
silence and then all of it again, making sure the object had really slept
(the wake counter rises); and the bad clients — a wrong key, no key, a flood,
an oversized message — each refused or bounded without touching the others.
Its last line is `FAILURES: none`.

## Left to the builder

The exact texts of the bounds' errors; the wake counter's shape; the timing
of the checks' waits; and one judgement the recording left open: there, a
socket that closes cleanly is not told of to the rest within the recording's
window, while one that goes without a word is. The clone tells the rest of
every departure — the spec asks for it ("one that goes is told to the rest")
and the app's participant list needs it when a pilot stops cleanly.
