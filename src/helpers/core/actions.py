"""The game's triggerable actions as the ACTIONS tab shows them.

The list comes from the game when the app runs, never from here: names such as
`v_toggle_landing_system` in categories such as `spaceship_movement`, and whether
the action can be held. This module turns them into words, groups and favourites,
filters them for the search, and puts the game's answer to a press into words.
Plain functions over plain data: no wx, no game, no config.
"""

from dataclasses import dataclass

PREFIXES = ("v_", "pl_")  # the game's own shorthand: vehicle, player
SHORTHAND = {  # and the rest of it, said as the game says it on the screen
    "atc": "ATC", "doorlocks": "door locks", "esp": "ESP", "flightready": "flight ready", "gforce": "G-force",
    "gmeter": "G-meter", "gsafe": "G-safe", "hud": "HUD", "ifcs": "IFCS", "mobiglas": "mobiGlas", "nav": "NAV",
    "portlocks": "port locks", "qdrive": "quantum drive", "scm": "SCM", "vtol": "VTOL",
}
NO_WAY_BACK = ("self_destruct", "eject", "emergency_exit", "jettison")  # the ship or the seat is lost
NO_CATEGORY = "OTHER"
NAME_MAX, TEXT_MAX = 60, 120  # characters of a name or a category, and of a message of the game

HOLD_CHOICES_MS = (500, 1000, 2000, 5000, 10000)  # the game holds 10 s at most
DEFAULT_HOLD_MS = 1000

GOOD, WAIT, BAD = "good", "wait", "bad"
ANSWERS = {
    "OK": ("sent", GOOD),
    "FILTERED": ("blocked by the game", WAIT),  # a menu, a cutscene, the pilot down
    "RATE_LIMITED": ("too soon", WAIT),
    "MAP_INACTIVE": ("not available now", WAIT),
    "UNKNOWN_ACTION": ("not allowed", BAD),
    "HOLD_NOT_ALLOWED": ("cannot be held", BAD),
    "FAILED": ("failed", BAD),
    # no answer from the game: the codes of telemetry_client.ActionCallError
    "PERMISSION_DENIED": ("off in the game", BAD),  # with its actions switched off, or none in this version
    "FAILED_PRECONDITION": ("off in the game", BAD),
    "UNIMPLEMENTED": ("off in the game", BAD),
    "NOT_CONNECTED": ("not connected", BAD),
    "UNAVAILABLE": ("not connected", BAD),
    "UNAUTHENTICATED": ("not connected", BAD),
    "DEADLINE_EXCEEDED": ("no answer", BAD),
    # an order of the group's creator that did not get to the game: helpers.services.orders_desk
    "NOT_IN_GAME": ("not in the game", WAIT),
    "PLAYING": ("playing a capture", WAIT),
    "LATE": ("too late", WAIT),
    "LOST": ("did not get to the group", BAD),
}


@dataclass(frozen=True)
class Action:
    """One action: the game's name for it, its category, and whether it can be held."""

    name: str
    category: str
    holdable: bool

    @property
    def label(self) -> str:
        """The name as words: v_toggle_landing_system -> Toggle landing system."""
        bare = next((self.name[len(prefix):] for prefix in PREFIXES if self.name.startswith(prefix)), self.name)
        words = " ".join(SHORTHAND.get(word, word) for word in one_line(bare.replace("_", " "), NAME_MAX).split())
        return words[:1].upper() + words[1:] if words else self.name

    @property
    def no_way_back(self) -> bool:
        """Whether it cannot be undone: a click on it is not enough."""
        return any(f"_{what}_" in f"_{self.name.casefold()}_" for what in NO_WAY_BACK)

    @property
    def group(self) -> str:
        return one_line(self.category.replace("_", " "), NAME_MAX).upper() or NO_CATEGORY


def actions_from(items) -> list:
    """The game's list as Actions, in its order: each name once, nameless ones out."""
    found = {}
    for item in items:
        name = item.get("name")
        if isinstance(name, str) and name.strip():
            found.setdefault(name, Action(name, str(item.get("category") or ""), bool(item.get("holdable"))))
    return list(found.values())


def matches(action: Action, query: str) -> bool:
    """Whether every word of the query is in the label, the game's name or the group."""
    text = f"{action.label} {action.name} {action.group}".casefold()
    return all(word in text for word in query.casefold().split())


def grouped(actions, query: str = "") -> list:
    """[(group, its actions that match)], both in alphabetical order; no empty group."""
    groups = {}
    for action in sorted(actions, key=lambda action: action.label.casefold()):
        if matches(action, query):
            groups.setdefault(action.group, []).append(action)
    return sorted(groups.items())


def favourites(actions, names) -> list:
    """The actions marked, in the order they were marked; those the game does not
    list now are left out."""
    known = {action.name: action for action in actions}
    marked = [name for name in names if isinstance(name, str)] if isinstance(names, list) else []
    return [known[name] for name in dict.fromkeys(marked) if name in known]


def hold_text(ms: int) -> str:
    return f"{ms / 1000:g}"


def answer(status: str) -> tuple:
    """The game's answer, or the reason there was none: (text, GOOD, WAIT or BAD)."""
    return ANSWERS.get(status, (f"failed ({status})", BAD))


def one_line(text, longest: int = TEXT_MAX) -> str:
    """A text that comes from the game, safe to show: one line, `longest` at most."""
    plain = "".join(char if char.isprintable() else " " for char in str(text or ""))
    line = " ".join(plain.split())
    return line if len(line) <= longest else line[:longest - 1] + "\u2026"
