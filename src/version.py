"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 7
MATURITY = "hephaestanite"
PATCH = "a9687f3"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "a9687f3: The corner of the web panel reads whole with a long name, and the wait is not under the buttons",
    "e5bc9dc: One's own server by one's name on every page of the web panel, and no ship but one's own",
    "40b9b2e: A key for each of the three windows: this one, the overlay and the web panel",
    "ef627ab: The pilots of the group are in GROUPS, squad by squad, and who created it moves them there",
]
