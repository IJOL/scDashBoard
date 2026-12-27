"""Writes one page to go through what the game's Data.p4k has: ships, parts, contracts, blueprints, places,
mining, the body, the law, actions, pictures, and a count of all the rest.

usage: review.py <install folder> <page.html> [<language>]        the language beside English: spanish_(spain)

The page needs nothing else: it opens in a browser, from the disk. Made again after a patch, it shows the
new game. It takes a minute and needs `zstandard` and `pillow`, in an environment of its own (pillow is
not one of the app's). What it writes is the game's: never in git nor on the internet.
"""

import base64
import collections
import concurrent.futures
import functools
import io
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from PIL import Image  # noqa: E402

from datacore import DataCore  # noqa: E402
from helpers.atlas.archive import read_xml  # noqa: E402
from helpers.atlas.tables import read_names  # noqa: E402
from pak import Pak, kind_of  # noqa: E402

HERE = Path(__file__).resolve().parent
# Entities that fly but nobody buys: the ones of the game's own pilots, of missions and of tests.
NOT_FOR_PLAYERS = re.compile(
    r"(?i)_(pu_ai|ai_|ai$|unmanned|template|tutorial|npc|derelict|wreck|crewless|drug|piano|hijacked|boarded|s42|shubin|indestructible|no_|nointerior|temp|swarm"
    r"|fw_?\d|tsg|dunlevy|showdown|eventonly|gamemaster|qig|event|advocacy|crim|civ|sec|mil|collector|exec|bis\d+|fleetweek|dm_|modifiers|cinematic|military|prison"
    r"|display|test|ea_|mission|bombless|s3bombs|nocrimes|boarding|tier_\d|survey|invictus|package|pir_)|^(eaobjective|orbital_sentry|probe_)")
UNFILLED = ("<=", "@", "PLACEHOLDER")
PARTS = {"QuantumDrive": "Quantum drive", "JumpDrive": "Jump drive", "Shield": "Shield", "PowerPlant": "Power plant", "Cooler": "Cooler", "Radar": "Radar",
         "LifeSupportGenerator": "Life support", "WeaponGun": "Gun", "Missile": "Missile", "Bomb": "Bomb", "WeaponMining": "Mining laser", "MiningModifier": "Mining module",
         "SalvageModifier": "Salvage module", "TractorBeam": "Tractor beam", "EMP": "EMP", "QuantumInterdictionGenerator": "Quantum interdiction", "FlightController": "Flight blade"}
# The silhouettes whose name is not how the ship's own begins.
SILHOUETTE_OF = {"ORIG_890J": "ORIG_890", "KRIG_Merlin": "KRIG_P", "ANVL_Pisces": "ANVL_C8", "Prowler": "ESPR_Prowler"}
SAME_HULL = {"ORIG_125a": "ORIG_100i", "ORIG_135c": "ORIG_100i", "ORIG_315p": "ORIG_300i", "ORIG_325a": "ORIG_300i", "ORIG_350r": "ORIG_300i", "RSI_Ursa_Medivac": "RSI_Ursa_Rover"}
ICONS = {"Marks of the map": "Data/UI/Textures/General/Markers", "Contracts": "Data/UI/Textures/Vector/MobiGlas/App_ContractsManager",
         "The body": "Data/UI/Textures/Vector/Visor/Status", "The ship": "Data/UI/Textures/Vector/Ships/ProfessionScreens/Engineering",
         "Common": "Data/UI/Textures/Vector/General/CommonIcons", "HUD": "Data/UI/Textures/Vector/H_HUDScreens", "Marks in space": "Data/UI/Textures/Vector/General/MarkerIcons",
         "Items": "Data/UI/Textures/Vector/General/Items", "Ranks": "Data/UI/Textures/Vector/MobiGlas/App_ReputationManager", "Brands": "Data/UI/Textures/Vector/General/BrandLogos"}
PICTURES = {"Places": "Data/UI/mobiGlas/assets/TIF/AssetManager/niknax_preview_", "Ships": "Data/UI/Frontend/assets/TIF/Ships/", "Backdrops": "Data/UI/Frontend/assets/TIF/Locations/PUBackdrop_"}
SOURCES = {"SpaceShip_Mineables": "By ship", "GroundVehicle_Mineables": "By vehicle", "FPS_Mineables": "By hand", "Harvestables": "To pick up", "Havestables": "To pick up",
           "Salvage_FreshDerelicts": "Salvage: whole wrecks", "Salvage_BrokenShips_Poor": "Salvage: poor", "Salvage_BrokenShips_Normal": "Salvage: normal", "Salvage_BrokenShips_Elite": "Salvage: elite"}


class Components(dict):
    """The components of an entity by their kind, each read when it is asked for: most are never needed."""

    def __init__(self, core, entity):
        super().__init__()
        self._core = core
        self._where = dict(reversed(core.hanging(entity, "Components"))) if entity else {}

    def __contains__(self, kind):
        return kind in self._where

    def __missing__(self, kind):
        self[kind] = self._core.instance(self._core.numbers[kind], self._where[kind])
        return self[kind]

    def get(self, kind, default=None):
        return self[kind] if kind in self else default


class Game:
    """The archive, its tables and its words, with what is asked for more than once kept."""

    def __init__(self, install, language):
        self.pak = Pak(install)
        self.by_name = {one.name.lower(): one for one in self.pak.entries}
        self.core = DataCore(self.file("Data/Game2.dcb"))
        self.words = read_names(self.file("Data/Localization/english/global.ini"))
        self.other = read_names(self.file(f"Data/Localization/{language}/global.ini"))
        self.records = {"@" + one.name: one for one in self.core.records}
        self.entities = {one.name.split(".", 1)[1].lower(): one for one in self.core.of_kind("EntityClassDefinition")}
        self.parts = functools.cache(self._parts)
        self.record = functools.cache(self._record)

    def file(self, name) -> bytes:
        return self.pak.bytes_of(self.by_name[name.lower()])

    def say(self, key, words=None) -> str:
        """The words of a key, or nothing when the makers have not filled them."""
        text = (self.words if words is None else words).get((key or "").lstrip("@").lower(), "")
        return "" if text.startswith(UNFILLED) else text.replace("\\n", " ").strip()

    def _record(self, name):
        one = self.records.get(name or "")
        return self.core.whole(one) if one else {}

    def _parts(self, name):
        """{kind of component: component} of an entity, by its name with or without the kind before."""
        one = self.entities.get((name or "").removeprefix("@").removeprefix("EntityClassDefinition.").lower())
        return Components(self.core, one)

    def definition(self, name) -> dict:
        return (self.parts(name).get("SAttachableComponentParams") or {}).get("AttachDef") or {}

    def title(self, name) -> str:
        """What the game calls an entity: its item's name, or its commodity's."""
        parts = self.parts(name)
        return (self.say((self.definition(name).get("Localization") or {}).get("Name"))
                or self.say((parts.get("SCItemPurchasableParams") or {}).get("displayName")) or (name or "").split(".", 1)[-1])

    @functools.cached_property
    def makers(self):
        return {"@" + one.name: self.say((self.core.whole(one, 6).get("Localization") or {}).get("Name")) for one in self.core.of_kind("SCItemManufacturer")}

    @functools.cached_property
    def tags(self):
        """{"@Tag.<guid>": its whole path}."""
        rows = {one.guid: self.core.whole(one, 3) for one in self.core.of_kind("Tag")}
        parent = {str(child).removeprefix("@Tag."): name for name, row in rows.items() for child in row.get("children") or () if child}

        def path(name):
            out = []
            while name in rows and len(out) < 12:
                out.append(rows[name]["tagName"])
                name = parent.get(name)
            return "/".join(reversed(out))
        return {"@Tag." + name: path(name) for name in rows}


def amount(value):
    """The number inside one of the game's amounts, whatever its unit."""
    return next((number for key, number in (value or {}).items() if key != "_kind"), 0) if isinstance(value, dict) else value or 0


def damage(game, value) -> dict:
    """{what hurts: how much}. A few say a total and how it is shared out, in a record of its own."""
    value, total = value or {}, 100
    if "damageTotal" in value:
        value, total = game.record(value["damageMacro"]).get("damageInfo") or {}, value["damageTotal"]
    return {key.removeprefix("Damage").lower(): round(number * total / 100, 1) for key, number in value.items() if key != "_kind" and number * total}


# ---- ships and what they carry ----

def loadout(game, name):
    """Every item a ship comes with, whatever it hangs from."""
    def walk(node):
        for entry in (node or {}).get("entries") or ():
            item = entry.get("entityClassName") or entry.get("entityClassReference")
            if item:
                yield item.removeprefix("@EntityClassDefinition.")
            yield from walk(entry.get("loadout"))
    yield from walk((game.parts(name).get("SEntityComponentDefaultLoadoutParams") or {}).get("loadout"))


def ships(game, silhouettes):
    out = []
    for key, one in game.entities.items():
        if not re.search(r"/entities/(spaceships|groundvehicles)/", one.file) or NOT_FOR_PLAYERS.search(key):
            continue
        vehicle = game.parts(key).get("VehicleComponentParams")
        name = game.say(vehicle["vehicleName"]) if vehicle else ""
        if not name:
            continue
        box = vehicle["maxBoundingBoxSize"]
        row = {"id": one.name.split(".", 1)[1], "name": name, "maker": game.makers.get(vehicle["manufacturer"], ""), "career": game.say(vehicle["vehicleCareer"]), "role": game.say(vehicle["vehicleRole"]),
               "crew": vehicle["crewSize"], "size": [round(box[axis], 1) for axis in "yxz"], "about": game.say(vehicle["vehicleDescription"]), "ground": "groundvehicles" in one.file,
               "faces": 0, "shield": 0, "regen": 0, "qt": 0, "h2": 0, "decoys": 0, "noises": 0, "missiles": 0, "guns": []}
        for item in loadout(game, key):
            parts, definition = game.parts(item), game.definition(item)
            if "SCItemShieldEmitterParams" in parts:
                row["faces"] = 4 if parts["SCItemShieldEmitterParams"]["FaceType"] == "Quadrant" else 2 if parts["SCItemShieldEmitterParams"]["FaceType"] == "FrontBack" else 1
            if "SCItemShieldGeneratorParams" in parts:
                row["shield"] += parts["SCItemShieldGeneratorParams"]["MaxShieldHealth"]
                row["regen"] += parts["SCItemShieldGeneratorParams"]["MaxShieldRegen"]
            if "SCItemQuantumDriveParams" in parts:
                row["drive"], row["speed"], row["rate"] = game.title(item), round(parts["SCItemQuantumDriveParams"]["params"]["driveSpeed"] / 1e6, 1), parts["SCItemQuantumDriveParams"]["quantumFuelRequirement"]
            if definition.get("Type") in ("FuelTank", "QuantumFuelTank"):
                row["h2" if definition["Type"] == "FuelTank" else "qt"] += amount((parts.get("ResourceContainer") or {}).get("capacity"))
            if definition.get("SubType") == "CountermeasureLauncher":
                kind = "noises" if "noise" in game.say((definition.get("Localization") or {}).get("ShortName")).lower() else "decoys"
                row[kind] += (parts.get("SAmmoContainerComponentParams") or {}).get("maxAmmoCount") or 0
            if "IFCSParams" in parts:
                row["scm"], row["boost"], row["nav"] = (round(parts["IFCSParams"][name]) for name in ("scmSpeed", "boostSpeedForward", "maxSpeed"))
            if definition.get("Type") == "WeaponGun":
                row["guns"].append(f"S{definition['Size']} {game.title(item)}")
            row["missiles"] += definition.get("Type") == "Missile"
        row["guns"] = [f"{many} x {gun}" if many > 1 else gun for gun, many in collections.Counter(row["guns"]).items()]
        insurance = next((part["shipInsuranceParams"] for part in game.record("@" + one.name)["StaticEntityClassData"] if part and part["_kind"] == "SEntityInsuranceProperties"), None)
        if insurance:
            row["claim"] = [insurance["baseWaitTimeMinutes"], insurance["mandatoryWaitTimeMinutes"], insurance["baseExpeditingFee"]]
        low = next((hull for start, hull in SAME_HULL.items() if row["id"].startswith(start)), row["id"]).lower()
        row["shape"] = max((shape for shape in silhouettes if low.startswith(SILHOUETTE_OF.get(shape, shape).lower())), key=len, default="")
        out.append(row)
    return sorted(out, key=lambda row: row["name"])


def summary(game, name, kind) -> str:
    """The figures that matter of a part, in words."""
    parts = game.parts(name)
    if kind == "QuantumDrive" and "SCItemQuantumDriveParams" in parts:
        drive = parts["SCItemQuantumDriveParams"]
        return (f"{drive['params']['driveSpeed'] / 1e6:.1f} Mm/s, {drive['quantumFuelRequirement']:.4f} SCU of fuel per Gm, spools in {drive['params']['spoolUpTime']:g} s, "
                f"cools down in {drive['params']['cooldownTime']:g} s")
    if kind == "Shield" and "SCItemShieldGeneratorParams" in parts:
        shield = parts["SCItemShieldGeneratorParams"]
        return (f"{shield['MaxShieldHealth']:,.0f} points, {shield['MaxShieldRegen']:,.0f} back each second, {shield['DamagedRegenDelay']:g} s after a hit "
                f"and {shield['DownedRegenDelay']:g} s after it falls")
    if kind in ("PowerPlant", "Cooler"):
        for delta in ((parts.get("ItemResourceComponentParams") or {}).get("states") or [{"deltas": ()}])[0]["deltas"]:
            made = delta.get("generation")
            if made:
                return f"{amount(made['resourceAmountPerSecond']):g} {'of power' if kind == 'PowerPlant' else 'of cooling'}"
    if kind == "WeaponGun":
        box = parts.get("SAmmoContainerComponentParams") or {}
        ammo = game.record(box.get("ammoParamsRecord"))
        action = next(iter((parts.get("SCItemWeaponComponentParams") or {}).get("fireActions") or ()), {}) or {}
        rate = action.get("fireRate") or next((entry["delay"] for entry in action.get("sequenceEntries") or () if entry.get("unit") == "RPM"), 0)
        hit = damage(game, (ammo.get("projectileParams") or {}).get("damage"))
        words = [f"{value:g} {what}" for what, value in hit.items()]
        if rate:
            words.append(f"{rate:g} shots a minute")
        if ammo:
            words.append(f"reaches {ammo['speed'] * ammo['lifetime'] / 1000:.1f} km at {ammo['speed']:,.0f} m/s")
        if box.get("maxAmmoCount"):
            words.append(f"{box['maxAmmoCount']:,} rounds")
        return ", ".join(words)
    if kind in ("Missile", "Bomb"):
        missile = parts.get("SCItemMissileParams") or parts.get("SCItemBombParams") or {}
        words = [f"{value:g} {what}" for what, value in damage(game, (missile.get("explosionParams") or {}).get("damage")).items()]
        aim = missile.get("targetingParams") or {}
        if aim.get("trackingSignalType"):
            words.append({"CrossSection": "follows the size", "Electromagnetic": "follows the EM", "Infrared": "follows the heat"}.get(aim["trackingSignalType"], aim["trackingSignalType"]))
        if aim.get("lockRangeMax"):
            words.append(f"locks up to {aim['lockRangeMax'] / 1000:.1f} km")
        return ", ".join(words)
    return ""


def items(game):
    """(parts of a ship, everything else that has a name), each once."""
    parts, others, seen = [], [], set()
    for key, one in game.entities.items():
        definition = game.definition(key)
        words = definition.get("Localization") or {}
        name, kind = game.say(words.get("Name")), definition.get("Type") or ""
        if not name or kind.startswith("NOITEM") or (name, kind, definition.get("Size")) in seen or "template" in key:
            continue
        seen.add((name, kind, definition.get("Size")))
        row = {"id": one.name.split(".", 1)[1], "name": name, "size": definition.get("Size"), "grade": "ABCDEFG"[definition["Grade"] - 1] if 0 < (definition.get("Grade") or 0) < 8 else "",
               "maker": game.makers.get(definition.get("Manufacturer"), "")}
        if kind in PARTS and "/ships/" in one.file:
            parts.append({**row, "kind": PARTS[kind], "figures": summary(game, key, kind), "about": game.say(words.get("Description"))})
        else:
            sub = definition.get("SubType") or ""
            others.append({**row, "kind": kind.replace("_", " ") + (f", {sub}" if sub not in ("", "UNDEFINED", "Default") else "")})
    return sorted(parts, key=lambda row: (row["kind"], row["size"] or 0, row["name"])), sorted(others, key=lambda row: (row["kind"], row["name"]))


# ---- contracts and blueprints ----

def filled(game, text) -> str:
    """The words of a contract, with what the server puts in them between marks: ~mission(Location|Address)."""
    return re.sub(r"~mission\(([^)|]*)[^)]*\)", r"‹\1›", re.sub(r"</?EM\d>", "", text))


def forces(game, name, value) -> str:
    """Which ships a contract brings, wave by wave, by what their tags say of them."""
    waves = []
    for wave in value.get("spawnDescriptions") or ():
        crews = collections.Counter()
        for ship in wave["ships"]:
            words = []
            for option in ship["options"]:
                tags = [game.tags.get(tag, "") for tag in option["tags"]["tags"]]
                what = [tag.rsplit("/", 1)[1] for tag in tags if re.match(r"AI/Ship/CombatClass/|Ship/(Model|Series|Manufacturer)/|Missions/VehicleType/Ship/", tag)]
                text = " ".join(what).replace("VeryEasy", "very easy").replace("VeryHard", "very hard").replace("_", " ") or "ship"
                many = option.get("concurrentAmount") or 1
                words.append(f"{many} x {text}" if many > 1 else text)
            crews[" or ".join(dict.fromkeys(words))] += 1
        if crews:
            waves.append((f"{wave['Name']}: " if wave["Name"] else "") + ", ".join(f"{many} x {crew}" if many > 1 else crew for crew, many in crews.items()))
    label = re.sub(r"(?i)_?(SpawnDescriptions?|BP|ToSpawn)", "", name).strip("_")
    return f"{re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', label)} - " + "; ".join(waves) if waves else ""


def settings(over) -> dict:
    return {one["param"]: one["value"] for key in ("stringParamOverrides", "boolParamOverrides", "intParamOverrides") for one in (over or {}).get(key) or ()}


def contracts(game):
    templates = {"@" + one.name: game.core.whole(one) for one in game.core.of_kind("ContractTemplate")}
    amounts = {"@" + one.name: game.core.whole(one)["reputationAmount"] for one in game.core.of_kind("SReputationRewardAmount")}
    pools = {"@" + one.name: [entry["blueprintRecord"] for entry in game.core.whole(one)["blueprintRewards"] if entry["blueprintRecord"]] for one in game.core.of_kind("BlueprintPoolRecord")}

    def rank(name):
        return game.say(game.record(name).get("displayName"))

    def place(needs):
        for need in needs:
            if need and need.get("localityAvailable"):
                return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", need["localityAvailable"].split(".")[1])
            if need and need.get("locationAvailable"):
                return game.say(game.record(need["locationAvailable"]).get("name"))
        return ""

    out = []
    for record in game.core.of_kind("ContractGenerator"):
        for handler in game.core.whole(record)["generators"]:
            common = settings((handler or {}).get("contractParams"))
            for many in (handler or {}).values():
                for one in many if isinstance(many, list) else ():
                    if not isinstance(one, dict) or "paramOverrides" not in one:
                        continue
                    mine = {**common, **settings(one["paramOverrides"])}
                    template = templates.get(one.get("template")) or {}
                    display = template.get("contractDisplayInfo") or {}
                    results = one.get("contractResults") or {}
                    row = {"id": one["id"], "debug": one["debugName"], "kind": (display.get("type") or "").split(".")[-1].replace("_", " "), "lawful": not mine.get("Illegal", display.get("illegal")),
                           "minutes": results.get("timeToComplete") or 0, "from": rank(one.get("minStanding")), "to": rank(one.get("maxStanding")), "rep": [], "lost": [], "prints": [], "items": [], "money": 0,
                           "where": place((one.get("additionalPrerequisites") or []) + ((handler.get("defaultAvailability") or {}).get("prerequisites") or [])), "forces": [], "waves": 0, "delay": 0,
                           "open": not (one["notForRelease"] or handler["notForRelease"] or one["workInProgress"] or handler["workInProgress"])}
                    for result in results.get("contractResults") or ():
                        won = result["missionResults"][0]
                        if result["_kind"] == "ContractResult_LegacyReputation":
                            told = result["contractResultReputationAmounts"]
                            value = amounts.get(told["reward"], 0)
                            if value:
                                row["rep" if won else "lost"].append([game.say(game.record(told["factionReputation"]).get("displayName")) or told["factionReputation"].split("_")[-1], value])
                        elif result["_kind"] == "BlueprintRewards":
                            row["prints"].append([result["chance"], result["blueprintPool"]])
                        elif result["_kind"] == "ContractResult_Item":
                            row["items"].append(f"{result['amount']} x {game.title(result['entityClass'])}")
                        elif result["_kind"] == "ContractResult_Reward":
                            row["money"] = result["contractReward"]["reward"]
                    for over in one["paramOverrides"]["propertyOverrides"]:
                        name, value = over["missionVariableName"] or over["extendedTextToken"], over["value"] or {}
                        if value.get("_kind") == "MissionPropertyValue_ShipSpawnDescriptions":
                            row["forces"].append(forces(game, name, value))
                        elif name in ("NumberOfWaves_BP", "WaveDelay_BP") and value.get("options"):
                            row["waves" if name == "NumberOfWaves_BP" else "delay"] = value["options"][0]["value"]
                    row["forces"] = [text for text in row["forces"] if text]
                    for part, over in [(one, {})] + [(sub, settings(sub)) for sub in one.get("subContracts") or ()]:
                        said = {**mine, **over}
                        out.append({**row, "id": part["id"], "name": filled(game, game.say(said.get("Title"))), "giver": filled(game, game.say(said.get("Contractor"))), "about": filled(game, game.say(said.get("Description")))})
    return out, pools


def blueprints(game, deals, pools):
    givers = collections.defaultdict(lambda: collections.defaultdict(set))
    for deal in deals:
        for _, pool in deal["prints"]:
            for print_ in pools.get(pool, ()):
                if deal["open"]:
                    givers[print_][deal["giver"] or deal["debug"]].add(deal["name"] or deal["debug"])
    out = []
    for one in game.core.of_kind("CraftingBlueprintRecord"):
        blueprint = game.core.whole(one)["blueprint"]
        entity = (blueprint.get("processSpecificData") or {}).get("entityClass")
        if not entity or "template" in one.name.lower():
            continue
        tier = (blueprint["tiers"] or [{}])[0]
        costs, changes, minutes = [], [], 0
        recipe = (tier.get("recipe") or {}).get("costs") or {}
        lasts = recipe.get("craftTime") or {}
        minutes = lasts.get("days", 0) * 1440 + lasts.get("hours", 0) * 60 + lasts.get("minutes", 0) + lasts.get("seconds", 0) / 60

        def walk(node, slot):
            if not isinstance(node, dict):
                return
            slot = game.say((node.get("nameInfo") or {}).get("displayName")) or slot
            for context in filter(None, node.get("context") or ()):
                for change in filter(None, (context.get("gameplayPropertyModifiers") or {}).get("gameplayPropertyModifiers") or ()):
                    what = game.say(game.record(change["gameplayPropertyRecord"]).get("propertyName"))
                    ends = [end for span in change.get("valueRanges") or () if span for end in (span.get("modifierAtStart"), span.get("modifierAtEnd")) if end is not None]
                    if what and ends:
                        changes.append(f"{what} {min(ends) * 100:.0f} to {max(ends) * 100:.0f} %")
            if node.get("resource"):
                costs.append(f"{amount(node['quantity']):g} SCU {game.say(game.record(node['resource']).get('displayName'))}" + (f" ({slot})" if slot else ""))
            elif node.get("entityClass"):
                costs.append(f"{node.get('quantity', 1)} x {game.title(node['entityClass'])}" + (f" ({slot})" if slot else ""))
            for option in node.get("options") or ():
                walk(option, slot)
        walk(recipe.get("mandatoryCost"), "")
        definition = game.definition(entity)
        out.append({"id": one.name.split(".", 1)[1], "name": game.title(entity), "kind": PARTS.get(definition.get("Type"), (definition.get("Type") or "").replace("_", " ")), "size": definition.get("Size"),
                    "minutes": round(minutes, 1), "costs": costs, "quality": list(dict.fromkeys(changes)), "from": {giver: sorted(names) for giver, names in sorted(givers.get("@" + one.name, {}).items())}})
    return sorted(out, key=lambda row: row["name"])


# ---- the world ----

def places(game):
    rows = {"@" + one.name: game.core.whole(one) for one in game.core.of_kind("StarMapObject")}
    kinds = {"@" + one.name: game.core.whole(one).get("name") for one in game.core.of_kind("StarMapObjectType")}
    services = {"@" + one.name: game.say(game.core.whole(one).get("displayName")) for one in game.core.of_kind("StarMapAmenityTypeEntry")}
    out = []
    for name, row in rows.items():
        title = game.say(row["name"])
        chain, one = [], row
        while one and len(chain) < 12:
            chain.append(one)
            one = rows.get(one.get("parent"))
        star = chain[-1]["_record"].split(".")[1]
        if not title or not star.endswith("Star"):
            continue
        law = next((one["jurisdiction"] for one in chain if one.get("jurisdiction")), None)
        out.append({"id": name.split(".", 1)[1], "name": title, "kind": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", (kinds.get(row["type"]) or "").split("_")[0]), "system": star.removesuffix("Star"),
                    "near": game.say(chain[1]["name"]) if len(chain) > 2 else "", "services": [services[a] for a in row["amenities"] if services.get(a)],
                    "law": game.say(game.record(law).get("name")) if law else "", "about": game.say(row["description"])})
    return sorted(out, key=lambda row: (row["system"], row["name"]))


def mining(game):
    titles = {one.name.split(".", 1)[1].lower(): game.say(game.core.whole(one)["name"]) for one in game.core.of_kind("StarMapObject")}
    out = []
    for one in game.core.of_kind("HarvestableProviderPreset"):
        name = one.name.split(".", 1)[1].removeprefix("HPP_")
        groups = {}
        for group in game.core.whole(one)["harvestableGroups"]:
            whole = sum(entry["relativeProbability"] for entry in group["harvestables"]) or 1
            found = collections.Counter()
            for entry in group["harvestables"]:
                what = (entry["harvestable"] or entry["harvestableEntityClass"] or "").split(".")[-1]
                what = re.sub(r"^(Mining|FPSMining|GroundVehicleMining|Plant|Fruit|Salvage|Salvageable|SalvageableDerelict)_", "", what)
                what = re.sub(r"^(Asteroid)?(Common|Uncommon|Rare|Epic|Legendary)_", "", what)
                found[what.replace("_", " ")] += entry["relativeProbability"] / whole * 100
            if found and not group["groupName"].startswith("Salvage_Broken"):
                groups[SOURCES.get(group["groupName"], group["groupName"])] = [[what, round(share, 1)] for what, share in found.most_common()]
        out.append({"id": one.name.split(".", 1)[1], "name": titles.get(name.lower()) or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name.replace("_", " ")), "groups": groups})
    return sorted(out, key=lambda row: row["name"])


def body(game):
    """What happens to a player's body, and at which figure."""
    out = []
    presets = [game.core.instance(game.core.numbers["ActorStatusPreset"], number) for number in range(game.core.many[game.core.numbers["ActorStatusPreset"]])]
    for stat in game.record("@ActorStatusComponent.PlayerStatusPU")["actorStats"]:
        setup = stat["effectSetup"] or {}
        if setup.get("preset"):
            setup = presets[int(setup["preset"].rsplit(" ", 1)[1])]["effectSetup"]
        states = []
        for status in setup.get("actorStatuses") or ():
            trigger = status["statusTrigger"]
            effects = []
            for effect in status["statusEffectTriggers"]:
                value = effect["value"]
                span = f"{value['effectMin']:g} to {value['effectMax']:g}" if "effectMin" in value and value["effectMin"] != value["effectMax"] else ""
                words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", effect["statusEffectType"])
                effects.append(words + (f" {value['value']:g}" if "value" in value and value["value"] != 1 else "") + (f" ({span})" if span else ""))
            states.append({"name": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", status["actorStatusType"]), "from": trigger.get("triggerMinThreshold", trigger.get("triggerMinPercentage")),
                           "to": trigger.get("triggerMaxThreshold", trigger.get("triggerMaxPercentage")), "effects": effects})
        out.append({"name": re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stat["statType"]), "start": stat["initialValue"], "least": stat["minimumStatValue"], "most": stat["maximumStatValue"], "decay": stat["decayRate"], "states": states})
    return out


def law(game):
    out = []
    for one in game.core.of_kind("Jurisdiction"):
        row = game.core.whole(one)
        def named(names):
            return sorted({name for name in (game.say(game.record(one).get("displayName")) for one in names) if name})
        out.append({"id": one.name.split(".", 1)[1], "name": game.say(row["name"]), "under": game.say(game.record(row["parentJurisdiction"]).get("name")), "crimes": len(row["infractions"]), "fine": row["baseFine"],
                    "banned": sorted({*named(row["prohibitedResources"]), *(game.title(name) for name in row["prohibitedGoods"])}),
                    "drugs": [f"class {letter}: {', '.join(names)}" for letter, kind in zip("ABC", row["controlledSubstanceClasses"]) if (names := named(kind["resources"]))],
                    "impounds": [f"{re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', rule['trigger']).lower()}, {rule['impoundingTimeSeconds'] / 60:g} minutes and {rule['impoundingFineUEC']:,} aUEC" for rule in row["impoundingDefinitions"]]})
    crimes = [{"id": one.name.split(".", 1)[1], "name": game.say(row["name"]), "about": game.say(row["description"]), "felony": row["defaultParameters"]["isFelony"] == 1}
              for one in game.core.of_kind("InfractionDefinition") for row in [game.core.whole(one)]]
    return out, sorted(crimes, key=lambda row: row["name"])


def ranks(game):
    out = []
    for one in game.core.of_kind("SReputationScopeParams"):
        row = game.core.whole(one)
        steps = [game.record(name) for name in row["standingMap"]["standings"]]
        steps = sorted(((step.get("minReputation", 0), game.say(step.get("displayName"))) for step in steps), key=lambda step: step[0])
        if any(name for _, name in steps):
            out.append({"id": one.name.split(".", 1)[1], "name": game.say(row["displayName"]) or row["scopeName"], "ranks": [[least, name] for least, name in steps if name]})
    factions = [{"id": one.name.split(".", 1)[1], "name": game.say(row["displayName"])} for one in game.core.of_kind("FactionReputation") for row in [game.core.whole(one)]]
    return sorted(out, key=lambda row: row["name"]), sorted((row for row in factions if row["name"]), key=lambda row: row["name"])


def actions(game):
    offered = {one["action_name"] for one in json.loads((HERE.parent / "actions-example.json").read_text(encoding="utf-8"))}
    out = {}

    def walk(node, group):
        tag, about, children = node
        if tag == "actionmap":
            group = game.say(about.get("UILabel")) or about.get("name", "")
        if tag == "action" and group:
            name = about["name"]
            out.setdefault(name, {"id": name, "group": group, "name": game.say(about.get("UILabel")), "other": game.say(about.get("UILabel"), game.other), "about": game.say(about.get("UIDescription")),
                                  "key": (about.get("keyboard") or about.get("mouse") or "").strip(), "pad": (about.get("gamepad") or "").strip(), "app": name in offered})
        for child in children:
            walk(child, group)
    walk(read_xml(game.file("Data/Libs/Config/defaultProfile.xml")), None)
    return list(out.values())


# ---- pictures ----

def link(data, kind) -> str:
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def small(data, size, kind="WEBP") -> str:
    """A picture of the game's made small, for the page."""
    with Image.open(io.BytesIO(data)) as picture:
        picture = picture.convert("RGBA")
    if kind == "WEBP" and picture.getchannel("A").getextrema()[0] < 255:
        box = picture.getchannel("A").getbbox()
        picture = picture.crop(box) if box else picture
    picture.thumbnail(size)
    out = io.BytesIO()
    picture.save(out, kind, quality=78)
    return link(out.getvalue(), "image/webp")


def pictures(game):
    icons = {}
    for title, folder in ICONS.items():
        icons[title] = [[one.name.rsplit("/", 1)[1].removesuffix(".svg"), link(game.pak.bytes_of(one), "image/svg+xml")] for one in game.pak.entries
                        if one.name.lower().endswith(".svg") and one.name.rsplit("/", 1)[0].lower() == folder.lower()]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:  # the pictures are read one by one, and made small at the same time
        def album(start, size):
            files = [one for one in game.pak.entries if one.name.startswith(start) and one.name.endswith(".dds")]
            made = [pool.submit(small, game.pak.bytes_of(one), size) for one in files]
            return [[one.name.removeprefix(start).removesuffix(".dds"), picture.result()] for one, picture in zip(files, made)]
        shapes = dict(album("Data/UI/Textures/EA/VehicleIcons/VehicleIcon_", (260, 160)))
        photos = {title: album(start, (360, 220)) for title, start in PICTURES.items()}
    maps = []
    for one in game.pak.entries:
        if re.fullmatch(r"Data/UI/starmap/textures/\w+/ui_sm_\w+\.dds", one.name, re.IGNORECASE):
            piece = game.by_name.get(one.name.lower() + ".5")
            if piece:
                head = bytearray(game.pak.bytes_of(one)[:128])  # the file has only its smallest sizes; this one is kept beside it
                head[12:16], head[16:20], head[28:32] = (512).to_bytes(4, "little"), (1024).to_bytes(4, "little"), (1).to_bytes(4, "little")
                try:
                    maps.append([one.name.rsplit("/", 1)[1].removesuffix(".dds").removeprefix("ui_sm_"), small(bytes(head) + game.pak.bytes_of(piece), (420, 210))])
                except (OSError, ValueError) as exc:
                    print("no map:", one.name, exc)
    return icons, shapes, {"Planets": sorted(maps), **photos}


# ---- the rest ----

def files(game):
    def summed(key):
        groups = collections.defaultdict(lambda: [0, 0, 0])
        for one in game.pak.entries:
            group = groups[key(one.name)]
            group[0] += 1
            group[1] += one.packed
            group[2] += one.locked
        return [[name, *group] for name, group in sorted(groups.items(), key=lambda item: -item[1][1])]
    return {"folders": summed(lambda name: "/".join(name.split("/")[:-1][:3]) or "(top)"), "top": summed(lambda name: "/".join(name.split("/")[:-1][:2]) or "(top)"), "types": summed(kind_of),
            "videos": sorted([one.name.removeprefix("Data/"), one.size] for one in game.pak.entries if one.name.lower().endswith((".bk2", ".usm"))),
            "languages": sorted([one.name.split("/")[2], len(read_names(game.pak.bytes_of(one)))] for one in game.pak.entries if re.fullmatch(r"Data/Localization/[^/]+/global\.ini", one.name))}


def main(install, page, language="spanish_(spain)"):
    started = time.perf_counter()

    def said(what):
        print(f"{time.perf_counter() - started:6.1f} s  {what}", flush=True)
    game = Game(install, language)
    said(f"{len(game.pak.entries):,} files and {len(game.core.records):,} records")
    icons, shapes, photos = pictures(game)
    said("pictures")
    fleet = ships(game, shapes)
    said(f"{len(fleet)} ships")
    parts, others = items(game)
    said(f"{len(parts)} parts and {len(others)} other items")
    deals, pools = contracts(game)
    said(f"{len(deals)} contracts")
    prints = blueprints(game, deals, pools)
    said(f"{len(prints)} blueprints")
    titles = {"@CraftingBlueprintRecord." + row["id"]: row["name"] for row in prints}
    kinds = collections.Counter(game.core.struct_names[one.kind] for one in game.core.records)
    regions, crimes = law(game)
    scopes, factions = ranks(game)
    build = json.loads((Path(install) / "build_manifest.id").read_text(encoding="utf-8"))["Data"]
    data = {"build": build["Version"], "made": time.strftime("%Y-%m-%d"), "language": language, "ships": fleet, "parts": parts, "items": others, "contracts": deals,
            "pools": {name: [titles.get(one, one.split("BP_CRAFT_")[-1]) for one in many] for name, many in pools.items()}, "blueprints": prints, "places": places(game), "mining": mining(game), "body": body(game),
            "law": regions, "crimes": crimes, "ranks": scopes, "factions": factions, "actions": actions(game), "icons": icons, "shapes": shapes, "photos": photos, "files": files(game),
            "kinds": kinds.most_common(), "total": [len(game.pak.entries), sum(one.packed for one in game.pak.entries), len(game.core.records)]}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    page = Path(page)
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text((HERE / "review.html").read_text(encoding="utf-8").replace("/*DATA*/null", text, 1), encoding="utf-8", newline="\n")
    said(f"{page} ({page.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
