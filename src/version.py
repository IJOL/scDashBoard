"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 8
MATURITY = "hephaestanite"
PATCH = "11fa022"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "11fa022: The newer ships have a silhouette too, all in one picture that comes with the app",
    "43b02a6: The ship is full of its hull, as of a liquid, and those that the game does not draw have a plain mark",
    "5267b61: Who is on foot in the group: their oxygen, and whether they are hurt",
    "2c8c894: One's own shields round the ship on a phone and on a touch bar too",
]
