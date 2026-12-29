"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 5
MATURITY = "hephaestanite"
PATCH = "c4bc6d6"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "c4bc6d6: The page of a monitor is approved: what is left to try with the game",
    "9762979: Tell the group's missiles in white while the window is red for one's own",
    "3079147: No map of before when nobody is in the game, and one in the simulation",
    "caec465: Put the planet's map on the big page, and use the group's room when there is none",
    "a0c166d: Let several devices open the panel at once",
    "d51bb18: Give a big screen a page of its own: everything at once, with letters of an ordinary size",
]
