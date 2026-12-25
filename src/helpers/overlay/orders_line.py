"""The overlay's line about the orders of a group (2026-12-25, user).

One line under the pilots while one is in a group made for orders, in both layouts and
both modes: whose orders one follows and with which number, the one that is coming and
when, what one's game said, and the keys that stop them. For the creator, who follows and
the rhythm under way. All of it comes in the state of the desk (helpers.services.
orders_desk), which the overlay puts on the panel's as `orders`, with the keys in words
as `orders_keys`.

It is made of panel.py's own pieces, and panel.py asks for it when there is one. In a
short room the names get shorter, and never what says how to stop.
"""

import math
from typing import NamedTuple

from ..core.actions import BAD, GOOD, answer
from .panel import A, AMBER, CW, CYAN, DIM, GREEN, ORDERS_H, RED, TEXT, fit

SAID_S = 3.0   # how long what one's game said stays
LEFT, RIGHT = 25, 12
GAP = 6        # between two pieces
APART = 12     # what is said from the keys, at least
SIZE, SMALL = 12, 11


class Piece(NamedTuple):
    """Some words of one colour. `name` is what gets shorter when they do not all fit."""

    before: str
    name: str
    after: str
    colour: tuple
    weight: int = 600


def _words(words, colour):
    return Piece(words, "", "", colour)


def _order(state):
    """What there is to say of the last order: (is there anything, the right side); the
    right side is None when it is for the keys that stop it."""
    if not state.order:
        return False, None
    left = state.in_s()
    if left > 0:
        return True, (f"in {math.ceil(left)} s", CYAN)
    if state.past_s() < 0:
        return True, None
    if state.past_s() >= SAID_S:
        return False, None
    if not state.did:
        return True, ("\u2026", DIM)
    text, tone = answer(state.did)
    return True, ("done" if tone == GOOD else text, {GOOD: GREEN, BAD: RED}.get(tone, AMBER))


def says(S, compact: bool = False) -> tuple:
    """(the pieces of the left, (words, colour) of the right, whether it stands out)."""
    state, keys, them = S.orders, getattr(S, "orders_keys", ""), "" if compact else " them"

    def by_hand(what):
        return (f"{keys} {what}s{them}" if keys else f"{what}{them} in GROUPS", DIM)

    going, right = _order(state)
    if state.role == "creator":
        following = len(state.followers)
        who = f"{following} of {max(state.others, following)} follow" if following else "nobody follows yet"
        pieces = [Piece("You direct ", state.group, "", TEXT), _words(f"\u00b7 {who}" + (" \u00b7" if going else ""), DIM)]
        if going:
            pieces.append(Piece("", state.order, "", CYAN, 700))
        return tuple(pieces), (right or by_hand("stop")) if going else ("", DIM), False
    if not state.following:
        return (_words("Orders stopped", AMBER), Piece("\u00b7 ", state.group, "", DIM)), by_hand("follow"), False
    if going:
        return (Piece("", state.by, ":", CYAN, 700), Piece("", state.order, "", TEXT, 700)), right or by_hand("stop"), True
    number = () if state.place is None else (_words(f"\u00b7 you are {state.place + 1} of {state.count}", DIM),)
    return (Piece("", state.group, " takes orders", TEXT), *number), by_hand("stop"), False


def _rooms(widths, room) -> list:
    """How much of `room` each name gets: the short ones all that they need, and the long
    ones what is left, alike."""
    rooms, order = [0.0] * len(widths), sorted(range(len(widths)), key=lambda n: widths[n])
    for done, n in enumerate(order):
        rooms[n] = max(0.0, min(widths[n], room / (len(widths) - done)))
        room -= rooms[n]
    return rooms


def draw(c, S, y, width):
    """The line, with its top at `y`."""
    pieces, (right, right_colour), lit = says(S, width == CW)
    base = y + 15.5
    c.line(10, y + 1, width - 10, y + 1, A(CYAN, 0.22), 1)
    if lit:
        c.rect(1, y + 2, width - 2, ORDERS_H - 2, A(CYAN, 0.13))
    c.text(10, base, "\u25c6", SMALL, A(CYAN), "l", 400)
    room = width - LEFT - RIGHT
    if right:
        right = fit(c, right, SMALL, room * 0.6, 600)
        c.text(width - RIGHT, base, right, SMALL, A(right_colour), "r", 600)
        room -= c.text_width(right, SMALL, 600) + APART
    fixed = [c.text_width(piece.before + piece.after, SIZE, piece.weight) for piece in pieces]
    names = [c.text_width(piece.name, SIZE, piece.weight) + 1 if piece.name else 0.0 for piece in pieces]
    x = LEFT
    for piece, name in zip(pieces, _rooms(names, room - sum(fixed) - GAP * (len(pieces) - 1))):
        words = piece.before + (fit(c, piece.name, SIZE, name, piece.weight) if piece.name else "") + piece.after
        c.text(x, base, words, SIZE, A(piece.colour), "l", piece.weight)
        x += c.text_width(words, SIZE, piece.weight) + GAP
