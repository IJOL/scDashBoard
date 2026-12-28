"""Whether the player's helmet is on, which only the Game.log says. After gutiforall's reader.

It hears the events of events.py. Seen in the logs of LIVE 5.0, 2026-12-18 to 27, among the
`attachment` ones that are persistent (the local ones come before, and are not to be trusted):

- a helmet at the port Armor_Helmet is on; the same one at weapon_attach_hand_... is in the
  hand, and at helmethook_attach on the belt; an `item_stored` of it puts it away;
- Body_ItemPort is a new body (entering a game, waking up in a bed), and what it wears comes in
  the same second: with no helmet a little later, it has none.

What happens when one is dropped has not been seen. A patch that changes these lines leaves it
at "not known".
"""

DRESSED_S = 3.0  # what a new body is given to put its helmet on


class Helmet:
    def __init__(self):
        self.reset()

    def reset(self):
        self._on, self._where = None, ""
        self._ident = None  # the helmet that was last on, in the hand or on the belt
        self._body = None   # when a body came whose helmet is not known yet

    def hear(self, name, data):
        if name == "attachment" and data["status"] == "persistent":
            self._attached(data["port"], data["item_id"], data["at"])
        elif name == "item_stored" and self._ident is not None and data["item_id"] == self._ident:
            self._on, self._where = False, "stored"
        elif name == "mode_end":
            self.reset()  # nobody is in the game

    def _attached(self, port, ident, at):
        if port == "Body_ItemPort":
            self.reset()
            self._body = at
        elif port == "Armor_Helmet":
            self._on, self._where, self._ident, self._body = True, "", ident, None
        elif ident == self._ident or (port == "helmethook_attach" and self._on is not True):
            self._on, self._ident, self._body = False, ident, None
            self._where = "belt" if port == "helmethook_attach" else "hand" if "hand" in port else ""

    def look(self, now) -> dict | None:
        """{"on", "where": "" | "hand" | "belt" | "stored"}, or None: not known."""
        if self._body is not None and now - self._body > DRESSED_S:
            return {"on": False, "where": ""}
        return None if self._on is None else {"on": self._on, "where": self._where}
