"""Single source of truth for the application version (SCLogAnalyzer's format).

tools/build.py rewrites the NAME = value lines below; do not edit them by
hand. MATURITY is a mineral per MINOR version; PATCH is the commit hash.
"""

MAJOR = 0
MINOR = 1
RELEASE = 6
MATURITY = "quartz"
PATCH = "462d0ca"
VERSION = f"v{MAJOR}.{MINOR}.{RELEASE}-{PATCH}-{MATURITY}"
__version__ = VERSION


def get_version():
    """Return the full version string."""
    return VERSION


# Recent commit subjects, newest first (written by tools/build.py).
COMMIT_MESSAGES = [
    "462d0ca: Open the map on a planet of the system where one is, and not on the menu's",
    "ba01c00: Keep the trials of the map that can be used again",
    "9a65129: Delete the proof that the atlas was made from",
    "a350f01: Let whoever tries the app alone say where to meet",
    "e68f6f8: Put a made-up pilot in quantum travel in the system, and not at a planet",
    "f1a2203: Leave a person's folder out of the two plans",
    "5bf4684: List what is left of the maps, and how to try the map without the game",
    "5b902df: Check what four broken versions of the map went unnoticed for",
    "8999be9: Call the made-up pilots' planet by its name, and say why there is none",
    "4f4273d: Record made-up pilots on the map",
    "91a64c3: Put made-up pilots somewhere on a planet, with contracts and a meeting",
    "7bd871a: Check made-up pilots who are somewhere on a planet",
    "3f24472: Say in the documents what the review of the map changed",
    "3b56616: Look only at what is copied in the game, and take a pilot's meetings one by one",
    "7c1158b: Learn how a planet turns with care, and let the player say it again",
    "755a143: Click on the map that is drawn, and drag it with the mouse",
    "0da7fb7: Open the map on the first planet of the system when nothing says which",
    "00bb37e: Explain the map, the showlocation and the meetings, with a picture",
    "656e6b5: Put the map, the meeting and the showlocation in the app",
    "aa3e01d: Record a place to meet",
    "9f5310f: Tell a bridge that has stopped nothing more of the meeting",
    "5b3ed59: Check the meeting's edges: the moment's bounds, a capture that plays, one taken away",
    "6e83111: Tell of a meeting in the chat's lines and on the map",
    "5618045: Carry a meeting from one app to the others",
    "e1a24b3: Take hold of the map: nearer, farther, another planet, a place",
    "6c3f424: Record the map in the overlay",
    "93c07d4: Plan a place to meet and check how it should travel and be told",
    "fc8c83d: Hear the game's showlocation and learn how a planet turns",
    "b70942d: Open the map with a key or a button, as the pictures of the design have it",
    "7635d93: Cut a name to the room its side leaves, and check the edges of the band",
    "43d4d98: Keep the arrival on its frame, and the contract before the meeting",
    "30e534d: Draw the map band: the marks with their names, the list beside, the three nearest compact",
    "a1d2ccb: Say where each one is, and what the map shows",
    "313bc0f: Find the player's own spot from a showlocation",
    "b3b4d38: Cut the game's map to what the overlay shows of a planet",
    "72e5d2b: Plan the map in the overlay and check what it should show",
    "127f501: Tell the group of every objective, and keep the jump of who gets up",
    "2b41e71: Explain where a contract is and the jump, with a picture of both",
    "58da57f: Hold the last cases of the places and of the jump with a check",
    "3367ed4: Draw the jump: where from, how far along, and the planet at its end",
    "937dd18: Leave the line's free room to the words, and look into no sentence twice",
    "57440ba: Record where the contract takes place",
    "dcea98d: Pin the edge cases of the contract's place the arbiter leaves out",
    "9226a0b: Show where the contract takes place on my line and on the pilots' rows",
    "a5c78cb: Say where the contract takes place, from the tracker to the group",
    "c3e8997: Find the game's places in the words of a contract, and plan where they show",
    "001571c: Let the atlas outlive a patch, a file in use and another language",
    "0d3e163: Pin the cases of the atlas that no check held",
    "9a2a7f7: Keep the atlas up to date with the game's patches",
    "6fc3234: Read the game's planets, places and maps from the player's own files",
    "49f8157: Plan the atlas, and leave the maps where the game has them",
    "f185912: Check three more things of the pilot on foot",
    "e2132cf: Say everything the game tells of the pilot on foot, and show it in the docs",
    "02fd0bf: Record the pilot on foot",
    "7dea801: A word that does not fit is cut, a figure goes smaller",
    "e0a35c6: The tick's wall comes from the PC's clock",
    "046b39f: My checks for the pilot on foot",
    "f530d6d: The time that the contract has left",
    "a092251: The block on foot",
    "4a416f8: What the game says of the person",
    "ec4817b: Check what the pilot's block should say on foot",
    "2980242: Plan the pilot on foot",
    "bdb2efd: Put the player's own name where the overlay says PILOT",
    "57d1030: Design the maps in the overlay and the pilot on foot",
    "ed97fc7: Note that the packaged exe set itself up in the game's folder",
    "414ed3b: Add a decompiler for Python 3.13 that proves its result",
    "cfc05d2: Say that there is no folder aside any more",
    "fb0da49: Keep the tools and the notes of the work in the repository",
    "0278191: Look for the game's SDK where it is published",
    "c60f365: Point at where the SDK copy and the drawing trials are now",
]
