"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 1
RELEASE = 7
MATURITY = "quartz"
PATCH = "7f83416"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "7f83416: Leave the list of objectives where it was scrolled",
    "461b753: Leave the touch screen of the PC for later",
    "526b7f7: Record the web panel and its review",
    "b0723b6: Show the helmet and every accepted contract on the web panel",
    "7eba2ba: Give TARGETED the whole window, which it never had",
    "e3130d0: Tell where the web panel's drawings come from",
    "1f4d3c0: Hand the game's drawings to the web panel's pages",
    "7e2835d: Mend what the review of the web panel's server found",
    "8761035: Show the ship that is flown and the game's own icons on the page",
    "a3c63c3: Make a mask of the game's silhouettes",
    "1ee83ef: Know where the game keeps its silhouettes and icons",
    "dd6f004: Plan the game's drawings in the web panel",
    "339b7fe: Join the web panel's settings with its part of the app",
    "6476c1a: Serve the web panel as a part of the app",
    "4f1cf14: Let a device into the web panel with a code of four digits",
    "4fecae6: Turn a telemetry frame into what the web panel shows",
    "76daded: Carry the web panel in the exe and tell how to use it",
    "3641b16: Switch the web panel on from SETTINGS and from the tray",
    "08a142b: Plan the web panel's switch in the tray's menu",
    "3ec76e0: Say TGT, LOCKED and MISSILE in the overlay, as the web panel does",
    "c95bb4b: Ask the stream of the web panel for a beat that its page can hear",
    "43481f6: Bring gutiforall's touch panel into the app",
    "477df6a: Say what the web panel's data, door and server must do",
    "794890a: Plan the first delivery of the web panel",
    "11d5eba: Design the web panel, made from gutiforall's",
    "3bf5a05: Note that v0.1.6 is out, and that the user's app changed itself to it",
]
