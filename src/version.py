"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 11
MATURITY = "hephaestanite"
PATCH = "f32f9ff"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "f32f9ff: A plan with no folder of this PC in it",
    "8fa1006: Room for the icons of a capture beside its size",
    "24c9dc7: Room for the icons of a saved spot beside where it is shared",
    "b9ba366: What the review of the calibration found",
    "2b3a8a7: What one player measures of a planet, all know",
    "802463c: Each Locate me at a place with a name says how its planet is turned",
    "e882f05: Call them what they are: locations, and calibration",
    "8d06287: Plan: how each planet is turned, learnt once and shared",
    "a2a41c0: Design: how each planet is turned, learnt once and shared",
    "2b4614e: What the review of the shared spots found",
    "7df51fd: SHARE on the map and in STATUS, and the spots of others",
    "4c4ca17: Share a saved spot with the group, or with everybody",
    "197f504: The saved spots hold those of others too",
    "9adfb89: A reading has the time of the game, not of this PC",
    "6474f1d: Plan: saved spots that are shared",
    "c3155f5: Design: saved spots that are shared",
    "70a1289: What the review of the tables found",
    "093b559: SQL on the server, and the owner's tools to run it and to make tables",
    "3a52bc6: The server keeps rows in tables that make themselves for the owner",
    "b2e57e5: Design and plan: one database, and only the owner makes tables",
    "f431e23: Plan: tables in the server that make themselves",
    "5ad2958: Design: tables in the server that make themselves, and a little SQL",
]
