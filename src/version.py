"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 1
RELEASE = 3
MATURITY = "quartz"
PATCH = "a87d189"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "a87d189: Give the repository a GitHub front page and move the full guide to docs",
    "ed0133a: Keep the AC tag next to a LOADING status",
    "7830c10: Never show, keep or send the menu's local_shard",
    "21bed7f: Keep a click on the overlay's mode button from also dragging it",
    "ebd6f0a: Drag the overlay by polling the mouse while it is grabbed",
    "d908c92: Give the app its own taskbar identity",
    "f611a50: Tell the group MENU or LOADING instead of DOWN",
    "bf007d8: Show the main menu and the loading screen as LIVE · MENU, not as a death",
    "cc76c50: Take ME out of STATUS: the overlay already shows it",
    "23941f5: Show the version with one v in the title and in SETTINGS",
    "4bd0495: Plan the main menu without alarms and the five fixes",
    "c34a010: Design the main menu without alarms and five fixes from the first look at v0.1.2",
]
