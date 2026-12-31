"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 3
RELEASE = 0
MATURITY = "corundum"
PATCH = "1988e1d"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "1988e1d: What the review of the web panel found",
    "a7a6247: A page of the web panel that cannot draw a state stops no other",
    "7c2e038: How the web panel is written, and what it does not say alike",
    "88edb5c: The helmet's button answers on a phone",
    "864ed76: Each colour of the web panel has one name",
    "740802b: The pages of the web panel, with templates, and each figure worked out in one place",
    "9234efe: One way to talk to the PC, and one to remember",
    "da0e969: The web panel's scripts as modules, and lit-html",
    "23cceff: Screenshots of the web panel, to compare the ones of before with the ones of now",
    "d0f87b5: Plan: the web panel with templates, and nothing written twice",
    "133bdbf: Design: the web panel with templates, and nothing written twice",
    "418ee07: What was brought from the table of the calibrations stays when the server has none",
    "7fa9d89: How a /showlocation becomes a place on a planet, and the tables that share it",
    "d6e9d6c: The calibrations of the planets are in the server's table, and not in the code",
    "7878348: The About says what has changed since the version before",
    "edcae33: The saved spots on the map of the web panel",
]
