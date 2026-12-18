"""Read the game telemetry passphrase from the PTU profile.

The game generates the passphrase at launch when the options-menu field
was empty, and stores it in the profile XML next to the other telemetry
flags:

    <Attr name="GameTelemetryPassphrase" value="..."/>

Verified on build 13461600 (2026-12-18, review item 35): the stored
value is the same passphrase the user reads in Options. Regenerate
changes it, so callers re-read on UNAUTHENTICATED.

The value is a secret: never log it and never broadcast it.
"""

import xml.etree.ElementTree as ET

DEFAULT_PROFILE_PATH = (
    r"E:\Roberts Space Industries\StarCitizen\PTU"
    r"\user\client\0\Profiles\default\attributes.xml"
)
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