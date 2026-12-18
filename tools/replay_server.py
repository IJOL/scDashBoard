r"""Serve a recorded telemetry capture as a fake game service.

Implements sc.game.telemetry.v1.GameTelemetryService over gRPC so the app
(or any client) can be developed with the game closed:

- TelemetryStream replays the captured frames at their original pace,
  looping by default (each pass starts immediately);
- ListTriggerableActions returns an empty list;
- TriggerGameAction accepts anything, replies OK and appends it to
  <capture>.sent.jsonl, so you can see exactly what the app under test
  sends. The real game's rate limits are not enforced.

The passphrase is not enforced (local development tool); clients may send
it and it is ignored. Received frames are not recorded here: use
tools/record_telemetry.py against the real game for that.

usage:
    python tools\replay_server.py --capture captures\session-02.jsonl
    python tools\replay_server.py --capture captures\session-02.jsonl --port 29420
    python tools\replay_server.py --capture captures\session-02.jsonl --speed 2.0 --no-loop
    python tools\replay_server.py --capture captures\session-02.jsonl --start-seconds 420
"""

import argparse
import json
import math
import sys
import time
from concurrent import futures
from pathlib import Path

import grpc

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from google.protobuf.json_format import ParseDict  # noqa: E402

from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc  # noqa: E402

DEFAULT_GAP_S = 0.05  # used when two records carry the same timestamp

# float32 maximum. MessageToDict writes float32 values with the shortest text
# that round-trips to float32, so the game's no-data FLT_MAX is recorded as
# "3.4028235e+38"; read back as a double that is slightly larger than float32
# max and ParseDict rejects it ("Float value too large"). Clamp before parsing.
FLOAT32_MAX = 3.4028234663852886e38


def clamp_floats(node):
    if isinstance(node, dict):
        return {k: clamp_floats(v) for k, v in node.items()}
    if isinstance(node, list):
        return [clamp_floats(v) for v in node]
    if isinstance(node, float) and abs(node) > FLOAT32_MAX:
        return math.copysign(FLOAT32_MAX, node)
    return node


def frame_to_response(frame: dict) -> api_pb2.TelemetryStreamResponse:
    """Rebuild a TelemetryStreamResponse from a recorded frame dict."""
    response = api_pb2.TelemetryStreamResponse()
    ParseDict(clamp_floats(frame), response, ignore_unknown_fields=True)
    return response


def load_capture(path: Path):
    """Return [(t, frame_dict), ...] with t the arrival timestamp in seconds."""
    records = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            if "frame" in entry:
                records.append((float(entry["t"]), entry["frame"]))
    return records


def apply_start_offset(records, start_seconds):
    """Drop the records before `start_seconds` and seed the first kept one.

    The game sends ActorContract.details only when the revision changes, so
    a replay that starts mid-capture would show "No mission" until the next
    revision change. Seeding the first replayed frame with the last details
    seen before the offset (same revision) makes it behave like a client
    that has been connected all along (review item 41). Returns
    (records, seeded).
    """
    if start_seconds <= 0:
        return records, False
    base = records[0][0]
    cut = next((i for i, r in enumerate(records) if r[0] - base >= start_seconds),
               len(records))
    kept = records[cut:]
    if not kept:
        return kept, False
    seed = None
    for _t, frame in records[:cut]:
        tracked = ((frame.get("actor") or {}).get("state") or {}).get("tracked_contract") or {}
        if tracked.get("details"):
            seed = tracked
    state = (kept[0][1].get("actor") or {}).get("state") or {}
    tracked = state.get("tracked_contract")
    if seed and tracked is not None and "details" not in tracked:
        tracked["details"] = seed["details"]
        tracked["revision"] = seed.get("revision")
        return kept, True
    return kept, False


class ReplayServicer(api_pb2_grpc.GameTelemetryServiceServicer):
    def __init__(self, records, loop: bool = True, speed: float = 1.0, sent_path=None):
        self._records = records
        self._loop = loop
        self._speed = max(speed, 0.01)
        self._sent_path = Path(sent_path) if sent_path else None

    def TelemetryStream(self, request, context):
        if not self._records:
            context.abort(grpc.StatusCode.UNAVAILABLE, "the capture has no frames")
            return
        while True:
            previous_t = None
            for t, frame in self._records:
                if previous_t is not None:
                    time.sleep(max(0.0, t - previous_t) / self._speed)
                previous_t = t
                yield frame_to_response(frame)
            if not self._loop:
                break

    def ListTriggerableActions(self, request, context):
        return api_pb2.ListTriggerableActionsResponse()

    def TriggerGameAction(self, request, context):
        hold_ms = request.hold_ms if request.HasField("hold_ms") else None
        entry = {"t": time.time(), "action_name": request.action_name, "hold_ms": hold_ms}
        detail = f" hold_ms={hold_ms}" if hold_ms else ""
        print(f"[sent] {entry['action_name']}{detail}", flush=True)
        if self._sent_path is not None:
            try:
                self._sent_path.parent.mkdir(parents=True, exist_ok=True)
                with open(self._sent_path, "a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry, separators=(",", ":")) + "\n")
            except OSError:
                print(f"[sent] could not log to {self._sent_path}", file=sys.stderr)
        return api_pb2.TriggerGameActionResponse(
            status=api_pb2.TriggerGameActionStatus.TRIGGER_GAME_ACTION_STATUS_OK,
            message="mock: action accepted, not forwarded to a game",
        )


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--capture",
        required=True,
        help="capture file recorded with tools/record_telemetry.py",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=2942,
        help="port to serve on (default 2942, the game's port; use another one "
        "while the game is running)",
    )
    parser.add_argument(
        "--speed", type=float, default=1.0, help="replay speed factor (default 1.0)"
    )
    parser.add_argument(
        "--no-loop",
        action="store_true",
        help="end the stream after the last frame instead of looping",
    )
    parser.add_argument(
        "--start-seconds",
        type=float,
        default=0.0,
        help="skip the first N seconds of the capture (a recording starts in "
        "the menu and loading screens; this jumps to the interesting part)",
    )
    args = parser.parse_args()

    capture_path = Path(args.capture)
    records = load_capture(capture_path)
    if not records:
        print(f"error: {capture_path} has no frames", file=sys.stderr)
        sys.exit(1)
    records, seeded = apply_start_offset(records, args.start_seconds)
    if not records:
        print(
            f"error: --start-seconds {args.start_seconds} skips the whole capture",
            file=sys.stderr,
        )
        sys.exit(1)
    if seeded:
        print("seeded the first replayed frame with the contract details "
              "seen before the offset", flush=True)

    span = records[-1][0] - records[0][0]
    rate = len(records) / span if span > 0 else 0.0
    print(
        f"serving {capture_path}: {len(records)} frames over {span:.1f}s "
        f"({rate:.1f} fps), speed {args.speed}x, loop={'off' if args.no_loop else 'on'}, "
        f"start +{args.start_seconds:.0f}s",
        flush=True,
    )

    sent_path = capture_path.parent / (capture_path.stem + ".sent.jsonl")
    servicer = ReplayServicer(
        records, loop=not args.no_loop, speed=args.speed, sent_path=sent_path
    )
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=4))
    api_pb2_grpc.add_GameTelemetryServiceServicer_to_server(servicer, server)
    server.add_insecure_port(f"127.0.0.1:{args.port}")
    server.start()
    print(f"listening on 127.0.0.1:{args.port}; sent actions logged to {sent_path}", flush=True)
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        print("\nshutting down...", flush=True)
        server.stop(grace=1.0)


if __name__ == "__main__":
    main()