"""Read the game telemetry passphrase from a game profile.

The game generates the passphrase when Game Telemetry is on and the
options-menu field is empty, and stores it in the profile XML next to the
other telemetry flags:

    <Attr name="GameTelemetryPassphrase" value="..."/>

Verified on PTU build 13461600 (2026-12-18, review item 35) and on LIVE
5.0.205.33738 (2026-12-19): the stored value is the same passphrase the
user reads in Options. On a fresh install telemetry is off and there is no
passphrase until it is switched on. Regenerate changes it, so callers
re-read on UNAUTHENTICATED. Each install (PTU, LIVE) has its own profile;
GameEnvironment.profile_path() gives the one in use.

A passphrase in the install's USER.cfg (helpers.core.game_cfg) wins over this
one, and the game does not copy it here (verified on LIVE, 2026-12-25).

The value is a secret: never log it and never broadcast it.
"""

import xml.etree.ElementTree as ET

ATTR_NAME = "GameTelemetryPassphrase"


def read_passphrase(profile_path):
    """The stored passphrase, or None when absent or unreadable."""
    try:
        tree = ET.parse(str(profile_path))
    except (OSError, ET.ParseError):
        return None
    for attr in tree.iter("Attr"):
        if attr.get("name") == ATTR_NAME:
            value = (attr.get("value") or "").strip()
            return value or None
    return None