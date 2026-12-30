"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 9
MATURITY = "hephaestanite"
PATCH = "40c56ad"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "40c56ad: Mend what the review of the captures found",
    "f5a29e0: Say what a capture keeps",
    "3a7d4de: Show the helmet, the events and the spot of a capture while it plays",
    "2b03fc0: Play back what the Game.log said and the showlocations of a capture",
    "f53cd99: Record what the Game.log says, and the showlocations, in the captures",
    "d03522a: Plan of the Game.log in the captures",
    "d5919cc: Design of what the Game.log says, in the captures",
    "4fc96d1: The window keeps its size on a monitor of another scale, and its tabs answer where they are drawn",
]
