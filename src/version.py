"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 2
RELEASE = 10
MATURITY = "hephaestanite"
PATCH = "8bbb984"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "8bbb984: How Pyro IV turns, from Goner's Deal, and what the user has tried",
    "5f2a52c: Inside a station one is at it, though its middle is a mile away",
    "85f384b: The stations where they are, and what the review of the keys found",
    "4405034: No key with Ctrl, and SAVE beside LOCATE on the overlay",
    "4a8ff47: The stations by the names that the game gives them, and what the review of the map found",
    "e02cba3: The map of the system, in space, and spots saved there",
    "9a919e3: What goes round each star, in the atlas: jump points, stations, bases, clusters",
    "0f2249f: Design of the map of the system",
    "d154552: The bar of /showlocation from the number pad: with Shift and 7 the game could lose it",
    "22b2c20: A station in orbit is of its planet, and how Terminus turns",
    "9fbd000: No arrow nor HERE when nobody knows where one is by now",
    "7977f87: An arrow to the saved spot, and the distance goes down as one flies",
    "d194a2c: The heading as the game's own compass says it, which does not count from the north",
    "9c39594: A spot is named by the nearest place also when other planets have that name",
    "29f5c0b: Pyro's turn to the metre",
    "bb164be: Pyro where the game has it, and what the review of the saved spots found",
    "2364193: The way back to a saved spot, and Locate me by a key and from the overlay",
    "0fb2c18: Keep the spots that the player saves, and tell the way back to one",
    "f02b2d4: Plan of the saved spots",
    "8d02c4c: Write down the showlocations of a flight beside its capture",
    "a6d29ee: Design of the saved spots, and the way back to them",
    "cff7aff: Bring in the checks of the web panel's server that stayed in its branch",
    "5996706: Map what the game's own files know, and how it joins with the telemetry",
    "898dd22: Go through the whole of the game's Data.p4k: any file, any table, and a page of it all",
]
