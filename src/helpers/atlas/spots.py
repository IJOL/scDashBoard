"""Where the game's words and its telemetry point to on the atlas.

A `Spot` is somewhere on a planet or a moon: a place with its km, or only the body when
nobody knows where on it. A `Finder` finds them in the sentences of a contract ("Go to
Padre's Storage"), in the place that the telemetry gives and in the destination of a jump. A
`ContractSpot` keeps the one of the contract while it lasts.

Better no place than a wrong one. A name of one word may be an ordinary one (Fetch,
Elsewhere), somebody's (Wheeler's) or a maker's (Hurston Dynamics): it counts only with a
capital, after where it is said to be, and not before another word with one. One like
HDMS-Bezdek or Area18 is nothing else. A name that the atlas has three times or more is not a
name but a kind ("Derelict Outpost").
"""

import math
import re
from collections import Counter
from functools import lru_cache
from typing import NamedTuple

ANYWHERE = 3         # the places of one name from which it is a kind
TEXTS_KEPT = 20      # of the objectives of one contract
MARKS_KEPT = 64      # of (a spot, a sentence): more than a full group's
APOSTROPHES = str.maketrans("\u2018\u2019\u00b4`", "''''")
STARTS, ENDS = re.compile(r"(?<!\w)(?=\w)"), re.compile(r"(?<=\w)(?!\w)")
NEXT_WORD = re.compile(r"\s+(\w)")
ONE_WORD = re.compile(r"[^\W\d]+(?:'[^\W\d]+)?")
# After these, a name of one word is where something is, in the two languages of the app.
BEFORE = re.compile(r"(?<!\w)(?:to|at|in|on|near|from|above|around|over|onto|towards?|outside|inside|below|orbiting|(?:surface|orbit|outskirts) of|"
                    r"a|en|desde|hasta|hacia|sobre|(?:cerca|superficie|\u00f3rbita|alrededor|afueras|encima) de)\s+$", re.IGNORECASE)


class Spot(NamedTuple):
    """Somewhere on a body: `km` as in the atlas, None when only the body is known."""

    body: str
    name: str
    km: tuple | None


def _fold(text) -> str:
    """As the words are compared: no capitals and one kind of apostrophe. As long as the
    text, letter by letter: a few capitals of other languages are two letters when small, and
    what is found in one has to be at the same place in the other."""
    return "".join(small if len(small := letter.lower()) == 1 else letter for letter in text.translate(APOSTROPHES))


def _key(name) -> str:
    return re.sub(r"^\W+|\W+$", "", " ".join(_fold(name).split()))


class Finder:
    """What an atlas is asked. Made once for each atlas: it reads all its names."""

    def __init__(self, atlas):
        self.atlas = atlas
        self.mark = lru_cache(MARKS_KEPT)(self._mark)  # asked at each redraw, for each pilot
        self._ids = {place.id: Spot(place.body, place.name, place.km) for place in atlas.places if place.id}
        self._bodies = {_key(body.name): body.id for body in atlas.bodies.values()}
        self._named = {}  # name: {body: its spots}
        times = Counter(key for place in atlas.places for key in self._keys(place))
        for place in atlas.places:
            for key in self._keys(place):
                if times[key] < ANYWHERE:
                    self._named.setdefault(key, {}).setdefault(place.body, []).append(Spot(place.body, place.name, place.km))

    @staticmethod
    def _keys(place) -> set:
        """Its name, and the one in English when the game speaks another language."""
        return {_key(name) for name in (place.name, place.english) if name} - {""}

    # -- a sentence ---------------------------------------------------------------------

    @staticmethod
    def _said(text):
        """What may be a name in `text`, folded, the longest first."""
        text = " ".join(text.split())
        folded = _fold(text)
        ends = [found.start() for found in ENDS.finditer(folded)]
        said = []
        for start in (found.start() for found in STARTS.finditer(folded)):
            for end in ends:
                if end <= start:
                    continue
                words = folded[start:end]
                if ONE_WORD.fullmatch(words):
                    after = NEXT_WORD.match(text, end)
                    if not text[start].isupper() or not BEFORE.search(text, 0, start) or (after and after[1].isupper()):
                        continue
                said.append(words)
        return sorted(said, key=len, reverse=True)

    def in_text(self, text) -> "Spot | None":
        """The place that a sentence names, or its planet or moon alone, or None."""
        if not text:
            return None
        said = self._said(text)
        bodies = [self._bodies[words] for words in said if words in self._bodies]
        for words in said:
            there = self._named.get(words)
            if there is None:
                continue
            where = list(there) if len(there) == 1 else [body for body in there if body in bodies]
            if len(where) == 1:
                return self._one(there[where[0]])
        return Spot(bodies[0], self.atlas.bodies[bodies[0]].name, None) if bodies else None

    @staticmethod
    def _one(spots) -> Spot:
        """The spot of a name on one body: with two of them nobody knows which."""
        return spots[0] if len(spots) == 1 else spots[0]._replace(km=None)

    # -- the telemetry -------------------------------------------------------------------

    def of_id(self, ident) -> "Spot | None":
        """The place, or the planet or moon, that the telemetry calls so."""
        if ident in self._ids:
            return self._ids[ident]
        body = self.atlas.bodies.get(ident)
        return Spot(body.id, body.name, None) if body else None

    def of_location(self, hierarchy) -> "Spot | None":
        """Where a pilot is, from the names that the telemetry gives, the innermost last: by
        id, then by name on that body, and else the body alone. None in space."""
        nodes = [node for node in hierarchy or () if isinstance(node, dict)]
        body = next((node["id"] for node in reversed(nodes) if node.get("id") in self.atlas.bodies), None)
        for node in reversed(nodes):
            spot = self.of_id(node.get("id"))
            if spot is None and body is not None:
                spots = self._named.get(_key(str(node.get("display_name") or "")), {}).get(body)
                spot = self._one(spots) if spots else None
            if spot is not None:
                return spot
        return None

    # -- the words of a mark ---------------------------------------------------------------

    def _mark(self, spot, text) -> tuple:
        """mark(spot, text): (place, planet), what `text` does not say of that spot: each "" when it does. Both
        when there is no spot, or it is on a body that this atlas does not have."""
        body = self.atlas.bodies.get(spot.body) if spot else None
        if body is None:
            return "", ""
        said = set(self._said(text or ""))
        place = "" if _key(spot.name) in (_key(body.name), *said) else spot.name
        return place, "" if _key(body.name) in said else body.name


def surface_km(atlas, one, other) -> "float | None":
    """How far one spot is from another, over the ground; None when it cannot be known."""
    if not one or not other or one.body != other.body or not one.km or not other.km:
        return None
    body = atlas.bodies.get(one.body)
    sizes = math.hypot(*one.km) * math.hypot(*other.km)
    if body is None or not body.radius or not sizes:
        return None
    return body.radius * math.acos(max(-1.0, min(1.0, sum(a * b for a, b in zip(one.km, other.km)) / sizes)))


def far(km) -> str:
    """A distance as it reads."""
    if km < 0.995:
        return f"{round(km * 100) * 10} m"
    if km >= 999_500:  # between planets
        return f"{km / 1e6:,.1f} M km"
    return f"{km:.1f} km" if km < 9.95 else f"{km:,.0f} km"


class ContractSpot:
    """Where the contract that is being followed takes place: what its objectives named last,
    or its title. It stays while the contract does, for "Neutralize Tango Oram" names nothing
    and the last place named is still where it happens. An atlas that comes late finds it in
    the objectives that have gone by."""

    def __init__(self):
        self._which = None    # its title, the game's name for it and its end: two may be called alike
        self._texts = []      # the objectives there have been
        self._finder = None   # the one that found `_spot`
        self._spot = None

    def update(self, mission, finder) -> "Spot | None":
        title = mission["title"] if mission else None
        which = (title, mission.get("id"), mission.get("ends")) if mission else None
        if which != self._which:
            self._which, self._texts, self._finder, self._spot = which, [], None, None
        if not title:
            return None
        text = next((words for words, done in reversed(mission["objectives"]) if not done), "")
        new = bool(text) and text not in self._texts[-1:]
        if new:
            self._texts = [*self._texts, text][-TEXTS_KEPT:]
        if finder is None:
            return None
        if finder is not self._finder:
            self._finder = finder
            self._spot = next((spot for spot in map(finder.in_text, [*reversed(self._texts), title]) if spot), None)
        elif new:
            self._spot = finder.in_text(text) or self._spot
        return self._spot
