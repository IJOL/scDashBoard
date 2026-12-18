r"""Round-trip test for capture frames through the replay server's parser.

Run from the project root:  .venv\Scripts\python.exe tests\test_capture_roundtrip.py

Covers review finding 6: the game's no-data float (FLT_MAX) is recorded by
MessageToDict as 3.4028235e+38 — the shortest text that round-trips to
float32 — which read back as a double is slightly larger than float32's
maximum, and ParseDict rejects it. The replay server clamps before parsing.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from google.protobuf.json_format import MessageToDict, ParseDict, ParseError  # noqa: E402

import replay_server  # noqa: E402  (importing it also puts src/ on sys.path)
from sc.game.telemetry.v1 import api_pb2, types_pb2  # noqa: E402

FLT_MAX = 3.4028234663852886e38  # float32 maximum
NO_DATA_DOUBLE = 3.4028235e38  # what MessageToDict hands back for it

failures = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        failures.append(name)


def build_frame(altitude=None, seq=1):
    resp = api_pb2.TelemetryStreamResponse()
    resp.header.sequence = seq
    resp.game.state = types_pb2.GAME_STATE_IN_GAME
    resp.game.game_mode = "SC_Default"
    v = resp.vehicle.state
    v.name = "RSI Aurora MR"
    v.shields.level = 0.6
    v.shields.faces.extend([0.7, 0.5, 0.65, 0.55])
    v.flight.instruments.speed = 120.0
    if altitude is not None:
        v.flight.instruments.altitude = altitude
    return MessageToDict(resp, preserving_proto_field_name=True)


# 1. A frame with the no-data altitude records it as 3.4028235e+38
frame = build_frame(altitude=FLT_MAX)
recorded = frame["vehicle"]["state"]["flight"]["instruments"]["altitude"]
check("no-data float recorded as 3.4028235e+38", recorded == NO_DATA_DOUBLE, repr(recorded))

# 2. Naive parsing of that frame fails — the bug, kept as a regression guard
try:
    naive = api_pb2.TelemetryStreamResponse()
    ParseDict(frame, naive, ignore_unknown_fields=True)
    check("naive ParseDict rejects the no-data float", False, "no ParseError raised")
except ParseError as exc:
    check("naive ParseDict rejects the no-data float", True, str(exc)[:60])

# 3. The replay server's parser accepts it and the round trip is stable
response = replay_server.frame_to_response(frame)
check(
    "clamped altitude is float32 FLT_MAX",
    response.vehicle.state.flight.instruments.altitude == FLT_MAX,
    repr(response.vehicle.state.flight.instruments.altitude),
)
check(
    "round trip stable",
    MessageToDict(response, preserving_proto_field_name=True) == frame,
)

# 4. Ordinary frames are unaffected
normal = build_frame(altitude=900.0, seq=2)
check(
    "normal frame round trip",
    MessageToDict(replay_server.frame_to_response(normal), preserving_proto_field_name=True) == normal,
)

print()
print("FAILURES:", failures if failures else "none")
sys.exit(1 if failures else 0)