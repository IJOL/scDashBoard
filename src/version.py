"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 1
RELEASE = 5
MATURITY = "quartz"
PATCH = "34b67bf"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "34b67bf: Say what v0.1.5 is in the handover",
    "d823a11: Tell the time at the door, where no work makes it late",
    "e5b13ad: Say where a private group's channel comes from now, and how often the list is asked for",
    "52c0de0: Say how long a new key takes to be everywhere",
    "b8aa13b: Say what the server's trouble is, and spend fewer of its calls",
    "83337b8: Close the ways round a private group's password, and wake up with no writing",
    "e93a5bd: Refuse every control character in a group's name, and tidy the relay's words",
    "aa9574c: Record speaking of our own server in the relay",
    "e4fcdf6: Speak of our own server in the relay",
    "a4dbf8c: Record the relay as the whole server",
    "da0b523: Start the relay's checks with one server",
    "4d36d4a: Keep the groups and the shared settings on the relay",
    "e41551c: Check that each session goes to the server of the settings",
    "400a2ad: Ask the relay only for what a server on this PC can show",
    "ec6000d: Ask for the signature's package by its name",
    "d66b333: Take Supabase out",
    "27269c5: Say one's state every second, with any number of pilots",
    "dcf10c2: Connect to our own server, and say who calls",
    "a0e43ea: Design and plan a server of our own, with the checks of its groups",
]
