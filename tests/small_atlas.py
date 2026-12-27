r"""What the tests of the places share: an atlas of a few bodies and places. The names are the
game's, and where each place is, is invented.

Not a test file: tests/test_spots.py, tests/test_contract_place.py and others import it.
"""

from helpers.atlas.atlas import VERSION, Atlas

R = 1000.0
BODIES = [["Nyx1", "Nyx I", "nyx", R, 2.48, None], ["Stanton1", "Hurston", "stanton", R, 2.48, None], ["Stanton2b", "Daymar", "stanton", 295.0, 2.48, None],
          ["Stanton4c", "Euterpe", "stanton", 213.0, 4.28, None], ["Pyro5e", "Fuego", "pyro", None, None, None]]
NAMED = [("", "Padre's Storage", "Nyx1", (-600.0, 0.0, -800.0)), ("", "Covalex Hub G7DD04", "Nyx1", (0.0, -800.0, 600.0)), ("", "Covalex Hub", "Nyx1", (0.0, R, 0.0)),
         ("Stanton1_Lorville", "Lorville", "Stanton1", (600.0, -800.0, 0.0)), ("", "Fetch", "Stanton1", (R, 0.0, 0.0)), ("", "Elsewhere", "Stanton2b", (295.0, 0.0, 0.0)),
         ("Stanton2b_Shubin", "Shubin Mining Facility SCD-1", "Stanton2b", (0.0, 295.0, 0.0)), ("", "The Yard", "Nyx1", (0.0, 0.0, R)), ("", "HDMS-Bezdek", "Stanton2b", (0.0, -295.0, 0.0)), ("", "Wheeler's", "Nyx1", (0.0, 0.0, -R)),
         ("", "Twice", "Nyx1", (R, 0.0, 0.0)), ("", "Twice", "Stanton2b", (0.0, 0.0, 295.0)), ("", "Two Doors", "Nyx1", (R, 0.0, 0.0)), ("", "Two Doors", "Nyx1", (-R, 0.0, 0.0)),
         *(("", "Derelict Outpost", body, (0.0, 0.0, 200.0)) for body in ("Nyx1", "Stanton1", "Stanton2b")),
         *(("", "Survey Site", "Nyx1", (0.0, 0.0, float(n))) for n in range(5))]


def the_atlas(extra=(), named=NAMED, bodies=BODIES):
    return Atlas({"version": VERSION, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"}, "bodies": [[*body, "", None] for body in bodies],
                  "places": [[ident, name, "Site", "", body, *km, ""] for ident, name, body, km in named if bodies] + list(extra)})
