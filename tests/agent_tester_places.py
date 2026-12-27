r"""Edge cases of the invented pilots somewhere on a planet (2026-12-27) that the
reviewer's test_realtime_tester.py leaves out:

- the km travel as spot_payload sends them (two decimals), so what the app
  reads is the place the tester picked;
- a name the atlas repeats is no place of its own, on any planet;
- the planet that has most places is the one asked for by default, and the one
  asked for whatever the letter case;
- an atlas that cannot be read has no places, and the command line refuses it
  before it reads the configuration or joins anything;
- the meeting: none before the twentieth second, the moment began + 20 for the
  first, another place and moment each minute, and only one of them calls it;
- the pilot with the older app says nothing of any of it and keeps its own
  location, while the others' location says the system and the planet.

The tester itself is never run against a server; only its pure functions are
called, and the command line only where it cannot reach one (--help, and an
atlas that cannot be read, which is refused before anything is joined). Run
from the project root:

    .venv\Scripts\python.exe -B tests\agent_tester_places.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

failures = []


def check(name, cond, detail=""):
    line = ("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else "")
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    if not cond:
        failures.append(name)


import realtime_tester  # noqa: E402
from helpers.atlas.spots import Spot  # noqa: E402
from helpers.realtime.payload import participant_from_envelope  # noqa: E402

BEGAN = 1_800_000_000.0
P1, P2, P5 = (realtime_tester.PILOT_PREFIX + n for n in ("1", "2", "5"))
NYX = ["Nyx1", "Nyx I", "nyx", 1000.0, 2.48, None]
CONFIG = ROOT / "src" / "config.json"


def places_of(file, planet=""):
    """The places of that planet of the atlas on that file; none when it has none."""
    try:
        return realtime_tester.planet_from(file, planet)[0]
    except ValueError:
        return []


def atlas_file(folder, bodies, places, version=1, name="LIVE.json"):
    """An atlas of those bodies and places, as the app leaves it, on disk."""
    file = Path(folder) / name
    file.write_text(json.dumps({
        "version": version, "archive": {"size": 1, "modified": 2, "build": "9", "language": "english"},
        "bodies": [[*body, "", None] for body in bodies],
        "places": [[ident, name_, "Site", "", body, *km, ""] for ident, name_, body, km in places]}), encoding="utf-8")
    return file


def km_travel():
    with tempfile.TemporaryDirectory() as folder:
        file = atlas_file(folder, [NYX], [("", "Round Trip", "Nyx1", (123.456789, -987.654321, 0.5))])
        places = places_of(file)
        state = dict(realtime_tester.pilot_states(2, 0.0, places=places, began=BEGAN))[P1]
        row = participant_from_envelope(P1, json.loads(json.dumps(state)))
        check("the km travel as spot_payload sends them, so the app reads the place the tester picked",
              places[0].km == (123.46, -987.65, 0.5) and row["spot"].km == places[0].km,
              (places[:1], row["spot"]))


def repeated_names():
    with tempfile.TemporaryDirectory() as folder:
        file = atlas_file(folder, [NYX, ["Stanton1", "Hurston", "stanton", 1000.0, 2.48, None]],
                          [("", "Twice", "Nyx1", (100.0, 0.0, 0.0)), ("", "Twice", "Stanton1", (0.0, 100.0, 0.0)),
                           ("", "Kind", "Nyx1", (0.0, 0.0, 100.0)), ("", "Kind", "Nyx1", (0.0, 0.0, 200.0)),
                           ("", "Kind", "Nyx1", (0.0, 0.0, 300.0)), ("", "Alone", "Nyx1", (0.0, 100.0, 0.0))])
        check("a name the atlas repeats is no place of its own, on any planet",
              [spot.name for spot in places_of(file)] == ["Alone"]
              and places_of(file, "Stanton1") == [],
              places_of(file))


def planet_choice():
    bodies = [NYX, ["Stanton1", "Hurston", "stanton", 1000.0, 2.48, None],
              ["Pyro5e", "Pyro V", "pyro", None, None, None]]
    places = [("", f"Town {n}", "Nyx1", (float(10 * n), 0.0, 0.0)) for n in range(3)] + \
             [("", f"City {n}", "Stanton1", (float(10 * n), 0.0, 0.0)) for n in range(5)]
    with tempfile.TemporaryDirectory() as folder:
        file = atlas_file(folder, bodies, places)
        check("the planet that has most places is the one asked for by default",
              {spot.body for spot in places_of(file)} == {"Stanton1"})
        check("... and the one asked for, whatever the letter case",
              {spot.body for spot in places_of(file, " nyx1 ")} == {"Nyx1"})
        check("a planet with no place of its own has none", places_of(file, "Pyro5e") == [])


def unreadable():
    with tempfile.TemporaryDirectory() as folder:
        broken = Path(folder) / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        old = atlas_file(folder, [NYX], [("", "Town 0", "Nyx1", (0.0, 100.0, 0.0))], version=2, name="old.json")
        nowhere = atlas_file(folder, [NYX], [("", "Town 0", "Mars", (0.0, 100.0, 0.0))], name="nowhere.json")
        check("an atlas that cannot be read has no places",
              places_of(Path(folder) / "none.json") == []
              and places_of(broken) == []
              and places_of(old) == []
              and places_of(nowhere) == [])


def the_meeting():
    places = [Spot("Nyx1", f"Town {n}", (float(100 * n), 0.0, 0.0)) for n in range(4)]

    def meet_at(t, count=3):
        return dict(realtime_tester.pilot_states(count, t, places=places, began=BEGAN)).get(P1, {}).get("meet")

    check("there is no meeting before the twentieth second", meet_at(19.9) is None)
    first = meet_at(20.0)
    check("... and from it one calls a meeting with the moment began + 20",
          first is not None and first["at"] == BEGAN + 20 and first["name"] == "Town 0", first)
    check("... and only one of them calls it",
          [handle for handle, state in realtime_tester.pilot_states(3, 20.0, places=places, began=BEGAN)
           if "meet" in state] == [P1])
    check("the same meeting until the next minute", meet_at(79.9) == first)
    second = meet_at(80.0)
    check("... and another one a minute later, at another place and moment",
          second is not None and second["at"] == BEGAN + 80 and second["name"] == "Town 1", second)
    check("with one pilot, it is the one that calls the meeting", meet_at(25.0, count=1) is not None)


def the_older_app():
    places = [Spot("Stanton2b", f"Town {n}", (float(10 * n), 0.0, 0.0)) for n in range(5)]
    got = dict(realtime_tester.pilot_states(5, 25.0, places=places, began=BEGAN, planet="Stanton \u203a Daymar"))
    check("the pilot with the older app says nothing of any of it, and keeps its own location",
          not {"spot", "goal", "meet"} & set(got[P5]) and got[P5]["location"] == "ArcCorp › Area18", got[P5])
    check("... while the others' location says the system and the planet",
          all(got[realtime_tester.PILOT_PREFIX + str(n)]["location"] == "Stanton › Daymar"
              for n in range(1, 5)),
          [got[realtime_tester.PILOT_PREFIX + str(n)]["location"] for n in range(1, 6)])


def quantum_and_contract():
    places = [Spot("Stanton2b", f"Town {n}", (float(10 * n), 0.0, 0.0)) for n in range(5)]
    got = dict(realtime_tester.pilot_states(5, 7.0, places=places, began=BEGAN))  # the fighter is in quantum
    check("one in quantum travel is nowhere, but its contract is still at another",
          got[P1]["status"] == "QUANTUM" and "spot" not in got[P1]
          and got[P1]["goal"]["name"] == "Town 1", got[P1])
    check("each contract is at another of the places, and its objective says where",
          all(state["spot"]["name"] != state["goal"]["name"]
              for _handle, state in got.items() if "goal" in state and "spot" in state)
          and all(state["mission"][1] == f"Go to {state['goal']['name']}"
                  for _handle, state in got.items() if "goal" in state))
    check("... and the fighter keeps its own title, the one on foot gets a contract of its own",
          got[P1]["mission"][0] == "Bounty Hunt"
          and got[P2]["mission"][0] in realtime_tester.CONTRACT_TITLES,
          (got[P1]["mission"], got[P2]["mission"]))


def the_spread():
    with tempfile.TemporaryDirectory() as folder:
        file = atlas_file(folder, [NYX],
                          [("", "Near", "Nyx1", (1.0, 1.0, 1.0)), ("", "East", "Nyx1", (5000.0, 0.0, 0.0)),
                           ("", "West", "Nyx1", (-5000.0, 0.0, 0.0)), ("", "North", "Nyx1", (0.0, 5000.0, 0.0)),
                           ("", "Up", "Nyx1", (0.0, 0.0, 5000.0))])
        names = [spot.name for spot in places_of(file)]
        check("the order spreads the places over the planet: the far ones first, each as far from those taken as it can be",
              names == ["West", "East", "North", "Up", "Near"], names)


def without_places():
    check("without places they say nothing of them, the same with places=()",
          all(not {"spot", "goal", "meet"} & set(state)
              for _handle, state in realtime_tester.pilot_states(5, 25.0, places=())))


def the_command_line():
    script = str(ROOT / "tools" / "realtime_tester.py")
    help_out = subprocess.run([sys.executable, script, "--help"], capture_output=True, text=True, timeout=60, cwd=str(ROOT))
    check("the command line offers --places [FILE] and --planet",
          help_out.returncode == 0 and "--places [FILE]" in help_out.stdout and "--planet" in help_out.stdout,
          help_out.stdout[-300:])
    before = CONFIG.stat().st_mtime_ns if CONFIG.exists() else None  # whoever runs this may have the app here
    with tempfile.TemporaryDirectory() as folder:
        some = atlas_file(folder, [NYX], [("", "Alone", "Nyx1", (0.0, 100.0, 0.0))])
        for name, words, said in (("an atlas that cannot be read", ["--places", str(Path(folder) / "none.json")], "none.json"),
                                  ("a planet that is not in it", ["--places", str(some), "--planet", "Mars"], "Nyx1 (Nyx I)")):
            bad = subprocess.run([sys.executable, script, *words], capture_output=True, text=True, timeout=60, cwd=str(ROOT))
            check(f"... and {name} is refused before anything is read or joined",
                  bad.returncode == 1 and bad.stderr.startswith("error: ") and said in bad.stderr and not bad.stdout
                  and (CONFIG.stat().st_mtime_ns if CONFIG.exists() else None) == before,
                  (bad.returncode, bad.stderr[-300:]))


km_travel()
repeated_names()
planet_choice()
unreadable()
the_meeting()
the_older_app()
quantum_and_contract()
the_spread()
without_places()
the_command_line()

print()
if failures:
    line = f"FAILURES: {len(failures)}: " + ", ".join(failures)
    print(line.encode("ascii", "backslashreplace").decode("ascii"))
    sys.exit(1)
print("FAILURES: none")
