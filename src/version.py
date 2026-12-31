"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 12
MATURITY = "hephaestanite"
PATCH = "77aa048"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "77aa048: What the review of LOCATIONS found",
    "aa09c82: LOCATIONS with the shared spots and the shared calibration",
    "1d9a3aa: LOCATIONS: a page of the web panel to go to any place, and to the ones that one saves",
    "6b3c69f: The altitude goes on over 500 m",
    "3631a7f: The atlas knows which places have a jump point, and how Wala turns",
    "7614cb1: The press that brings the game to the front writes nothing in it",
]
