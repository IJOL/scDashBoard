"""The icon glyphs of the overlay's language.

Segoe MDL2 Assets (Windows 10 and 11) by name, from the plan's Global
Constraints: every icon the wxhud widgets draw is one of these, looked up
by name. The value is the glyph character itself, so ``ord(ICONS[name])``
is its code point.
"""

ICONS = {
    "close": chr(0xE8BB),
    "minimize": chr(0xE921),
    "open-folder": chr(0xED25),
    "play": chr(0xE768),
    "pause": chr(0xE769),
    "stop": chr(0xE71A),
    "record": chr(0xE7C8),
    "rename": chr(0xE8AC),
    "delete": chr(0xE74D),
    "star": chr(0xE734),
    "star-filled": chr(0xE735),
    "eye": chr(0xE890),
    "eye-off": chr(0xED1A),
    "paste": chr(0xE77F),
    "refresh": chr(0xE72C),
    "share": chr(0xE72D),
    "check": chr(0xE73E),
    "chevron-right": chr(0xE76C),
    "chevron-down": chr(0xE70D),
    "lock": chr(0xE72E),
    "search": chr(0xE721),
}
