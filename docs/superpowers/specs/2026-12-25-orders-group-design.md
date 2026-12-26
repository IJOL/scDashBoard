# Orders groups: one press, everybody's game

The user asked for it on 2026-12-25: whoever creates a group can make every member's game do
an action at the same moment, "never in Everyone". It is for two things: **formations**, and
**films of the org** with its members doing things in time: emotes, lights switched on and off
together, and figures of light over a formation of ships or players.

## Decided by the user

- Only in a group that a player has created, public or private, and marked for orders when it
  was created. Never in Everyone.
- Only its creator gives orders. They press the actions of the ACTIONS tab, as always, and
  everybody does them; the creator's own game too, at the same moment.
- Any action that the game offers.
- Each member accepts on joining. From then on the orders are done by themselves.
- In the first version: all at once, one after another (the wave), and lights with a rhythm.
- Some ten people in a group, on Supabase's free plan.

## What it looks like

**Creating and joining.** NEW GROUP has an ORDERS switch, and the list says which groups have
it. A member sees in YOUR GROUP that they follow, their place, and a button to stop.

![GROUPS](assets/2026-12-25-orders-group/orders-groups.png)

JOIN asks first:

![The question on joining](assets/2026-12-25-orders-group/orders-accept.png)

**Giving orders.** In a group of theirs, the creator has this over the list of ACTIONS. PRESS
and HOLD go to everybody, or only to them; LAST SENT says how many did it, and who could not.

![ACTIONS, for the creator](assets/2026-12-25-orders-group/orders-actions.png)

**On the overlay** one line more, while one is in a group of these. A member, an order that is
coming, and the creator:

![A member](assets/2026-12-25-orders-group/orders-member.png)
![An order that is coming](assets/2026-12-25-orders-group/orders-member-order.png)
![The creator](assets/2026-12-25-orders-group/orders-creator.png)

## How it works

- **At the same moment.** An order says when, a second and a half after the click, by the
  server's clock. Each app knows how far its own clock is from that one (it asks a few times
  and keeps the quickest answer), so all of them press within some hundredths of a second.
- **One after another.** Each member has a number, in the order in which they began to follow;
  the creator is number 1. With ONE BY ONE each does it a moment after the one before. The
  number is theirs: whoever stops, loses the connection or starts the app again comes back to
  it, and nobody else moves; meanwhile their place is a silent beat. RENUMBER closes the gaps.
- **Lights with a rhythm.** BLINK: all on, all off. ODD / EVEN: in turns. RUN: one light that
  goes along the line. An order says it once, and each app works out its own part from its
  number. In a ship they are the ship's lights; on foot, the flashlight. STOP ends it. At the
  end each has them as at the start: the ships' lights on, the flashlights off.
- **Nobody can pass for the creator.** The channel of a group is open to whoever is in it, so
  each order is signed. The key to sign never leaves the PC that created the group; the one to
  check is kept with the group on the server. An order with a wrong signature, for another
  group, late, or seen before is ignored.
- **The answers.** Each app tells what its game said (done, blocked, not available now) with
  the state that it sends anyway, so the creator sees the count grow in a few seconds.

## So that nobody gets a fright

- **Four actions never go by order**, not even if one arrives signed: self destruct, eject,
  emergency exit, and jettisoning the volatile cargo. The creator's own PRESS on them is for
  their ship alone, and asks first, as now. (Jettisoning is new in LIVE's list, and today it
  goes with one click: it will ask too.)
- **Ctrl+Alt+End stops** at any moment, from the game, and follows again. So does the button in
  GROUPS. An orders line on the overlay says so all the time. The key works with the overlay
  off too: who films does not want it in the picture. For the creator it is STOP, for
  everybody's lights. (Only a HOLD under way cannot be cut: the game takes its length at the
  start, ten seconds at most.)
- **Each time the app starts it does not follow** until one presses that key or the button: a
  group forgotten since yesterday does not make anybody dance in the middle of a fight.
- Nothing is done at the main menu, while loading, nor while a capture plays.
- Four orders in two seconds at most; the rest are ignored.

## Calls I made

- A second and a half between the click and the moment: enough for a slow connection.
- The numbers go by arrival, and each member sees theirs: they take the place of their number.
  Changing them by hand is for later.
- ORDERS is chosen when the group is created and cannot be changed: nobody finds out later
  that the group they are in takes orders now.
- The group is directed from the PC that created it, and from no other: the key is there.
- The key is END, beside HOME of the chat, and can be changed in SETTINGS, which refuses the
  same one for both.

## Room for ten

Each app tells everybody its state once a second, and Supabase counts one message for sending
it and one more for each app that gets it: 30 a second with five pilots, 110 with ten. The free
plan has 100 a second, and cuts the connections over that, and 2 million a month: five pilots
use them up in 18 hours of play. **This is so today, in every group**, so it goes first:

- A state goes out when something that others see has changed, and every ten seconds if nothing
  has. A ship that is landed, or cruising, says little.
- The more pilots, the slower: once a second up to five, some four seconds with ten.
- What cannot wait goes at once: under fire, a missile, down, and `LOCK`. That it is over
  waits for its turn: in a recorded fight it comes and goes each second, and telling both
  doubled the messages (2026-12-26).

With ten pilots that is some 30 messages a second when all of them fight, and far fewer when
they do not: the month lasts from 18 hours of fighting to several times that. An order goes out
once, whatever it does: a rhythm of half a minute is one message for each app too.

## What it cannot do

- **What each one sees is up to the game.** The apps press at the same moment, but the game's
  servers show each player what the others do with a delay of their own (the ping was 265 ms in
  the flight of 2026-12-25). The best place for the camera is a player who is not in the scene.
- The game has no "flashlight on", only a switch: on foot everybody starts with it off.
- The game refuses the same action twice in 0.2 s, some emotes need one to be on foot, and the
  lights of a ship need its pilot. The creator sees who could not.

## What changes on the server

One new migration, which older versions of the app do not notice: a column with the group's
key to check (a group with one is an orders group), the list says which groups have it, and
two small functions, for that key and for the server's clock. **It is applied to the hosted
project only with the user's OK**, before the version that needs it is published.

## Approaches considered

- **What each member does.** Nothing after accepting (the user's choice: a film needs the hands
  free); hold a key to follow; or press once for each order, with a countdown.
- **How an order is trusted.** Signed, on the group's channel (chosen): quick, and there is
  nothing to keep on the server. Orders kept on the server, which checks who sends them:
  slower, and one more table. Not checked: any member could move the others' ships.

## Not in this piece

Giving orders from inside the game (`/salute` in the chat's line), sending one to some members
only, changing the numbers by hand, and a whole script with its times for a film.

## Done when

Tests cover who may order, what is refused, the moment of each one in the three ways, that
stopping stops, and how many messages ten pilots send. The realtime tester has invented members
that join a private orders group of the user's, with its password, follow it, and say how far
from the moment they were. Then the user directs a friend in the game.
