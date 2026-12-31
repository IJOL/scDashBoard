# Saved spots that are shared: design

Date: 2026-12-31. Size: small, in the app. It is the first use of the tables of our server
(`2026-12-31-server-tables-design.md`), which must be published before.

**Why:** a spot that one saves with Alt+Shift+End is only one's own. The user: "a table of saved
locations that the clients can follow like the ones that they make themselves, with the name and the
group if there is one".

## What the user decided

- **Who sees one:** with no group, everybody. With a group, only who is in that group.
- **Sharing is asked for,** with a `SHARE` button on each spot. Saving goes on being private.
- **When the group goes, so do its spots.** A group goes a minute after its last member leaves.
- **Only who shared it** changes its name or takes it away. The others follow it, or hide it.

## What one sees

- **Sharing:** `SHARE` on the map, with a saved spot picked, and in the table of STATUS. In a group it
  goes to the group; in Everyone, to everybody. Then the button is `UNSHARE`.
- **Those of others** are on the maps, on the planets and in space, and in STATUS after one's own, with
  who shared them: "Water · Ana". `GO BACK` works as with one's own: the arrow, the distance and `HERE`.
- **`HIDE`** in place of `FORGET`: that one is not seen on this PC any more.
- **Renaming** one's own renames it for all. `FORGET` on one that is shared takes it away for all too.
- **One that goes while I follow it** stays on my line until I press `STOP`.
- With no connection, the ones that were read last are still there, and `SHARE` says why it cannot be.

## Approaches

- **A. Asking the table every two minutes (recommended),** and at once on changing group and after
  sharing. Simple, and somebody else's spot takes two minutes at most to appear. Ten pilots day and
  night are 7,200 calls, of the 100,000 a day that there are.
- B. Telling the group through the live channel when there is a new one. It appears at once, but one
  for everybody would not reach those who are in a group, for they are in another channel.
- C. In the live state of each pilot, as the meetings. No table, but it goes when who shared it closes
  the app.

## The table

`tables.py shared_spots key:text! name:text body:text planet:text at:number point:json group_id:text owner:text handle:text`

- **`key`** is made by the app when sharing, and stays with the spot in `spots.json`.
- **`group_id`** is the group's id, or empty for everybody. Ids are never used twice, so nobody can come
  to see those of a group that went.
- **`owner`** is a digest of this PC's member id, and not the id: with it one could take somebody out
  of a group. **`handle`** is the name in the game.
- The app is who looks at whose each spot is. The server does not: whoever has the connection could
  change any, as was agreed for its tables.
- **Those of groups that went** are deleted by the next app that shares one: it asks which groups there
  are and deletes the rest.

What comes from others is looked at as everything that does: names of 60 letters with no odd signs,
three finite figures, a planet that the atlas knows, and 200 spots at most.

## The clock

A planet turns, and a spot is a point with its moment. With one's own spots a clock that is wrong is
wrong for both readings. Between two PCs it is not: a second is up to 700 metres on Nyx I. So
**readings take the time of the game**, that comes in each frame of the telemetry
(`header.game_time_unix_ms`), and not the PC's. With no telemetry, the PC's, as today, and such a spot
is not shared. It also mends *Locate me* on a PC with a wrong clock.

## Not in this piece

Categories, notes or pictures of a spot; the table of how the planets are turned; showing them in the
web panel; keeping a group's spots for another day.

## Done when

- With two apps against the relay on this PC: one shares in a group and the other, in that group,
  sees it and goes back to it; a third, in Everyone, does not. One shared in Everyone is seen by all.
- Renaming, `UNSHARE` and `FORGET` reach the other; `HIDE` does not. Nobody can change another's.
- The group goes, and its spots are not seen by anybody, and are deleted at the next `SHARE`.
- With the server stopped, or with no table in it, all of one's own goes on as today.
- Two PCs with clocks a minute apart give the same place on a planet that turns.
- With the user: a spot shared with another person, who flies to it.
