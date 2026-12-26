# A server of our own for everything — design

Date: 2026-12-26. Approved by the user that day. Size: a small project: the relay grows,
the app changes little, Supabase goes. The user, when the relay went to Cloudflare: "la
idea es no necesitar Supabase para nada". And on how the others would move: "no hay
usuarios". So it is done in one go: the new version knows only our server.

## Where we are

The relay (`relay/`) is on the user's Cloudflare, with its door shut to whoever has no
key. It does what Supabase Realtime did: who is online, the talk, each pilot's state, the
orders. The rest is still in the Supabase project: the groups and their passwords, the
key that checks a creator's orders, the clock they all go by, and the five shared
settings.

## Approaches

- **A. The relay answers at the addresses that the app calls in Supabase today
  (chosen).** For the app it is a change of server, not of language, and the server's
  rules, already written and tried, are the ones of `supabase/migrations/`.
- B. A protocol of our own. More freedom that nobody needs, and the app's side to be
  written again.
- C. The groups in a D1 database, apart from the live channels. Two places that must
  agree, and more requests of the free plan for each thing.

## The server

- **The same addresses:** `POST /rest/v1/rpc/groups_…` for the eight functions (list,
  create, join, heartbeat, leave, delete, orders_key, clock) and `GET /rest/v1/config`
  for the shared settings, with the key in the `apikey` header. Refusals as today: 400
  with the code as its `message` (`name_taken`, `wrong_password`, `no_group`…).
- **The same rules,** one by one: names of 1 to 32 characters and unique whatever the
  case, passwords of 6 at least, 200 groups at most, a group goes with the last one out,
  Everyone stays, only its creator deletes it. One changes: who is silent is out after 60
  seconds, not 30, and the app says that it is there every 20, not every 10. It halves
  what being in a group costs.
- **In the same object as the channels.** Its own SQLite keeps the groups, who is in each
  and when each was last heard of.
- **Passwords** are kept as PBKDF2-SHA-256 with a salt of their own, 100,000 rounds, the
  most that Cloudflare allows (it has no bcrypt). A private group's channel is a digest of
  its id and of that kept password, whose salt never leaves the server. (It was to be of the
  password itself, as in Supabase; the review showed that whoever has the key could try each
  guess on the live channels, a dozen a second and with no limit.)
- **Guessing has a price:** after ten wrong passwords in a minute from one address, that
  address waits a minute (`slow_down`). Of an IPv6 address it is the first half that counts,
  which is what a home has.
- **The time is told at the door,** by the Worker and not by its object. On Cloudflare a
  clock stands still while its program works and catches up little by little; the object
  looks at the passwords, and its time was seen a second late while some entered a private
  group. With ten pilots in one, their clocks went from 117 ms apart to 3.
- **The shared settings** are in `relay/wrangler.jsonc`, in plain sight, for they are no
  secret. To change one is to publish the relay again.

## The app

- **The connection is two settings of its own:** *Server*, an `https://` address, and
  *Key* (`realtime.server_url`, `realtime.server_key`), in the place of Supabase's. PASTE
  CONNECTION and COPY CONNECTION go on being two lines. The key is a new one of ours,
  `scd_` and 43 characters.
- **It says who it is** in each call: `User-Agent: scDashBoard/<version>`. Cloudflare
  turns away Python's own name (tried on 2026-12-26: 403).
- **One state a second, with any number of pilots.** With ten it was one every four
  seconds, only because of how Supabase counts.
- **The `supabase` package goes** from what the exe carries. What is needed of it is
  `realtime`, the library that speaks the channels' protocol, on its own.

## The change

The new version comes out and the user pastes the new connection once. The relay's key is
changed for the new one. Then the Supabase project can be deleted, which is for the user to
do; from the repository go `supabase/`, `tools/supabase_setup.py` and what the documents
say of them. Nothing is carried over: a group lives while somebody is in it.

An older version (up to v0.1.4) stays in Supabase while that exists, and with nobody there.

## What it costs

Nothing, on Cloudflare's free plan. Its limit is 100,000 requests a day, where twenty
messages count as one. Ten pilots day and night, each with a state a second, are 86,400,
and they write 43,200 rows of the 100,000 allowed. GROUPS on the screen asks for the list
every half a minute, not every five seconds as with Supabase, which did not count it: ten
of them all day are 28,800 more. The clock of a group for orders is the door's, which has a
limit of its own and is far from it. Past the limit the groups stop until one in the morning
in Spain (two in summer), and the rest of the app goes on.

A key that was changed is no way to spend it: an app that is turned away says so, with what
to do, and asks again ever more seldom, ten minutes at most.

## What could go wrong

The relay is one object in one place: if Cloudflare moves it, or the relay is published
again, the connections are cut and the apps come back by themselves within seconds, as
they do today.

## Checks

- The eight functions, in the same long random sequences of calls, against the real
  migrations on a Postgres in memory and against the relay: the same answers.
- The app's own client and its bridge against the relay on this PC, and then against the
  one on Cloudflare, with ten invented pilots, a group for orders included.
- The exe, without the `supabase` package.

## Not in this piece

Accounts, a list of who may enter, a history of the talk, a page to manage it. Voice.
