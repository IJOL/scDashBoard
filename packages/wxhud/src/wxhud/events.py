"""Synthetic input events: the surface's vocabulary, frozen dataclasses.

A MouseEvent carries surface coordinates and the kind, button, wheel and
modifiers; a KeyEvent the key name, the modifiers and, for text, the
committed character. Widgets compare events by value, never mutate them.
"""

import dataclasses

MOUSE_KINDS = ("enter", "leave", "move", "down", "up", "click", "wheel")
KEY_KEYS = ("tab", "enter", "space", "escape", "left", "right", "up", "down",
            "home", "end", "pageup", "pagedown", "backspace", "delete")
MODS = ("ctrl", "shift", "alt")


@dataclasses.dataclass(frozen=True)
class MouseEvent:
    """One pointer event in surface coordinates."""

    kind: str
    x: float
    y: float
    button: int = 1
    wheel: int = 0
    mods: frozenset = frozenset()
    double: bool = False  # a "down" only: the second press of a double click


@dataclasses.dataclass(frozen=True)
class KeyEvent:
    """One key event; `char` carries committed IME text when key is "char"."""

    key: str
    mods: frozenset = frozenset()
    char: str = ""
