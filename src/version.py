"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 4
MATURITY = "hephaestanite"
PATCH = "fe716c6"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "fe716c6: Run the tests on GitHub, on each push to main and on each pull request",
    "e033d98: Leave nothing of the panel's browser behind, and ask for the groups only when they are looked at",
    "7432ab6: Touch our window with fingers that Windows makes, in its test",
    "62b413c: The wings' setting has a name of its own",
    "1dac24f: My panel: the corners of the buttons are whole",
    "4695fe5: My panel: a page that everyone arranges",
    "5490e29: Colour the height as the ground comes near",
    "bff186e: Open the panel on the touch screen with the app, the game running or not",
    "90140be: Join, create, leave and delete groups from the web panel",
    "1bc6154: Simulate a group on the web panel: sixteen pilots who fight, die and come back",
    "0bfa883: Call the ship's warning lights warnings, red or amber, and not what is broken",
    "a34e661: Show everybody in short lines, and a squad with all that is known of each pilot",
    "f6ca4b9: Let who created a group put its pilots in wings, from the web panel",
    "f39ab2f: Show the group on the web panel: each pilot, whoever is in trouble first",
    "a9a2742: Show the web panel in Spanish to a Spanish browser, and write down the player's money",
    "4149d54: Leave no arrow over the game after a touch, and keep the mouse in the game",
]
