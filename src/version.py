"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 3
RELEASE = 1
MATURITY = "corundum"
PATCH = "b7d5790"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "b7d5790: The web panel says each thing the same on every page, and every iPad has the monitor's one",
    "82490dc: The checks of the web panel wait for a page that goes back to its door",
]
