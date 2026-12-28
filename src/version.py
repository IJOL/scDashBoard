"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 1
MATURITY = "hephaestanite"
PATCH = "51e502f"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "51e502f: Keep the browser's translation off the web panel, and tell of the touch screen",
    "a79d22b: Open the web panel on a touch screen without taking the game's focus",
    "c5df6bb: Tell the helmet's chips in the guide, and renew the overlay's pictures",
    "5d326eb: Tell the helmet on the overlay, and the ship's and the pilot's state in %",
]
