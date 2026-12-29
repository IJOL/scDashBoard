# The group on a monitor

User, 2026-12-29, on seeing the page of a monitor published in v0.2.5: "con todo el espacio que hay en mi pantalla lo
desaprovechas en tontadas; los grupos es lo más importante que hay que enseñar, con la máxima funcionalidad y detalle"; "toda
esa información ya está en el HUD; lo más importante es lo del casco, los grupos y los avisos a pantalla completa". It was made
with them looking at it, in five rounds, so this says what came out.

## What goes, and what stays

- **First, on a monitor: the group.** One's hull at the left, large; the group in the rest; and the warnings over all of it.
- **What the game's HUD says already** (flight, systems, aids, guns, quantum drive, server, body) is on *My panel*, the other page.

## How it is

- **Everybody is a list**, a line each, under the squad that they are in, in one, two or three columns. A first try had a whole
  card for each pilot: "lo actual es exagerado".
- **A squad that one points at** (its title, or its button at the top) has a card for each of its pilots, with all that is known.
  With no squads the button is *In detail*. The buttons say how many are in a bad way in each.
- **Oneself is apart**, in blue as on the map, with what the first page of a phone says, and never among the others: "no se
  puede confundir con los del grupo".
- **Three ways of looking:**
  - PVE: the contract of each one, and where they are.
  - PVP: where, the shields, the speed, the boost, the decoys and what is failing. PVE and PVP are the overlay's own switch
    (`overlay.mode`): what changes in one place changes in the other.
  - Technical: what they are doing, their server (in amber when it is not one's own), the mode of the game, where, and how
    long ago they were heard; and of oneself, the server, the ping and the frames. It is of this page alone.
- **The map** has the room that the group leaves: the fewer they are, the larger it is. Each pilot has the colour of their
  squad; those that are together share a mark.
- **Touching pilots** says what can be done with them: to another squad (who leads), to meet where one is, to write to them.
- **What is said** in the group, and a line to answer. It is kept while the app runs, and a line is refused when the group has
  changed while one wrote: other people would read it.
- **A warning** takes the whole window: the word, the hull, the decoys and the ship.

## The exact spot, with a button

"Tener un botón que haga showlocation en el juego". None of the 191 actions that the game lets other programs press opens its
chat, so *Locate me* writes there as a keyboard does (`helpers/services/locate.py`): Enter, `/showlocation`, Enter. Once for
each press of the player and at no other time, only in the game's own window, which it puts in front when the press was on a
browser, and never while Shift, Ctrl or Alt are held. The rest was there: the game leaves the spot on the clipboard and the app
reads it. The group does not get that spot, as before.

**It has not been tried in the game**: whether its chat takes it is to be seen there.

## Where it is

- `src/web/board.js`, with `ringOf` of `instruments.js`; `helpers/web/talk.py`; `helpers/web/group.py`, which tells more of each
  pilot. Nothing more is sent to the group: all of it came already, but for how long ago each was heard, which is known here.
- The doors `/say`, `/meet`, `/mode` and `/locate` of the panel, for a device that is in.
- The pages of a phone, a tablet and a touch bar are as they were: 105 of them against v0.2.5, element by element, with not one
  difference. The board takes some 3 % of one core with sixteen pilots who fight.

## Left out, to be thought about

- The orders of a group (ACTIONS), from here.
- Dragging a pilot to a squad with the mouse.
