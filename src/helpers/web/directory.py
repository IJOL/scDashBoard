"""The places that the game's files have, for the page where one looks for where to go (LOCATIONS › Explore).

The user of the panel, 2026-12-31: "entrar en localizaciones, elegir el sistema, luego el sistema planetario, luego la
luna o planeta y por último el punto exacto, y un buscador donde pueda escribir directamente". The page asks for all of
it once, and looks through it by itself; how far each one is goes apart, for a planet.
"""

import re

from ..atlas.spots import far

MOON = re.compile(r"(.*\d)[a-z]")  # "Stanton3b" goes round "Stanton3"
UP_THERE = "Station"               # in orbit: nobody knows whether it goes with the ground
# In Stanton and Pyro the files call nearly everything an outpost; what each one is, is in its id. The first that fits.
KINDS = tuple((re.compile(form), kind) for form, kind in (
    ("DrugLab", "Drug lab"), ("UGF_", "Bunker"), ("DistributionCentre", "Distribution centre"), ("ASD_", "Underground facility"),
    ("Security_?(Post|Center)", "Security post"), ("EMShelter", "Emergency shelter"), ("Stash_", "Outlaw cache"), ("Junk[Ss]ite|_scrp_", "Scrapyard"),
    ("Race_", "Race track"), ("PAF_|OLP_", "Orbital laser"), ("FOB_Abandoned", "Abandoned base"), ("RayariHydro", "Science site"),
    ("[Mm]ining|IndyMine|ArcCorp_Area|Shubin_|_mng_|_mnng_", "Mine"), ("IndyFarm|HydroFarm|_frm_", "Farm"), ("_drlct_", "Derelict"),
    ("_trdpst_|_trdp_|_tsrpst_", "Trading post"), ("_hmstd_", "Homes"), ("_dpt_", "Depot")))
ALSO = {"Drug lab": "Jumptown"}    # what people call them all, after the first (the user, 2026-12-31): it is found by that too


def kind_of(place) -> str:
    """What a place is: by its id, where the files say no more than that it is an outpost."""
    if place.kind not in ("Outpost", "Site"):
        return place.kind
    return next((kind for form, kind in KINDS if form.search(place.id)), place.kind)


def of(atlas) -> dict:
    """{"made", "systems": [{"id", "name", "planets": [{"id", "name", "bodies": [{"id", "name", "places": [[number, name,
    kind, area, what else it is found by], ...]}]}]}]}, in the order of the atlas; `made` changes when the numbers do."""
    if atlas is None:
        return {"made": "", "systems": []}
    on, systems = {}, {}
    for number, place in enumerate(atlas.places):
        if any(place.km) and place.kind != UP_THERE:
            kind = kind_of(place)
            on.setdefault(place.body, []).append([number, place.name, kind, place.area, f"{place.english} {ALSO.get(kind, '')}".strip()])
    for body in sorted(atlas.bodies.values(), key=lambda body: body.id):  # a planet before its moons
        round_it = MOON.fullmatch(body.id)
        planet = atlas.bodies.get(round_it[1], body) if round_it else body
        planets = systems.setdefault(body.system, {})
        planets.setdefault(planet.id, {"id": planet.id, "name": planet.name, "bodies": []})["bodies"].append({"id": body.id, "name": body.name, "places": on.get(body.id, [])})
    return {"made": f"{atlas.build} {len(atlas.places)}",
            "systems": [{"id": system, "name": system.capitalize(), "planets": list(planets.values())} for system, planets in systems.items()]}


class Directory:
    """Asked by the page: {} for the places, {"body": id} for how far the ones of that body are, by their numbers."""

    def __init__(self, places, spots):
        self._places, self._spots = places, spots  # helpers.atlas.spots.Finder or None; the service of the saved spots, or None
        self._made = None, None

    def asked(self, data) -> dict:
        finder = self._places()
        atlas = finder.atlas if finder is not None else None
        body = data.get("body")
        if isinstance(body, str):
            return {"far": {} if self._spots is None or atlas is None else {number: far(km) for number, km in self._spots.far_places(body).items()}}
        if self._made[0] is not atlas or atlas is None:
            self._made = atlas, of(atlas)
        return self._made[1]
