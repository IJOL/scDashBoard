r"""Record the game's telemetry stream to a JSONL capture file.

Run this while the game is running and loaded. The recorder connects like
any other client and needs the same passphrase (SCDASH_PASSPHRASE
environment variable or --passphrase). Every received frame is appended to
the capture as one JSON line: {"t": <unix seconds>, "frame": {...}}.

Serve such a file back as a fake game service with tools/replay_server.py,
so the app can be developed with the game closed. The game cannot run at
the same time as a local AI session, so recording is the only way to get
real data for development.

usage:
    python tools\record_telemetry.py --out captures\session-02.jsonl
    python tools\record_telemetry.py --out captures\session-02.jsonl --target 127.0.0.1:2942

Ctrl+C stops the recording and prints the frame count.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from helpers.core.telemetry_client import DEFAULT_TARGET, TelemetryClient  # noqa: E402

PASSPHRASE_ENV = "SCDASH_PASSPHRASE"


class FrameRecorder:
    """Appends received frames to a JSONL file, timestamped on arrival."""

    def __init__(self, path):
        self.path = Path(path)
        self.count = 0
        self._handle = None

    def open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = open(self.path, "a", encoding="utf-8")

    def on_frame(self, frame: dict):
        if self._handle is None:
            return
        self._handle.write(
            json.dumps({"t": time.time(), "frame": frame}, separators=(",", ":")) + "\n"
        )
        self.count += 1
        if self.count % 100 == 0:
            self._handle.flush()

    def flush(self):
        if self._handle is not None:
            self._handle.flush()

    def close(self):
        if self._handle is not None:
            self._handle.flush()
            self._handle.close()
            self._handle = None


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--out", required=True, help="capture file to write (.jsonl)")
    parser.add_argument(
        "--target",
        default=DEFAULT_TARGET,
        help=f"game telemetry address (default {DEFAULT_TARGET})",
    )
    parser.add_argument(
        "--passphrase",
        default=None,
        help=f"telemetry passphrase (default: {PASSPHRASE_ENV} environment variable)",
    )
    args = parser.parse_args()

    passphrase = args.passphrase or os.environ.get(PASSPHRASE_ENV)
    if not passphrase:
        print(
            f"warning: no passphrase ({PASSPHRASE_ENV} or --passphrase); "
            "the game's service will answer UNAUTHENTICATED",
            file=sys.stderr,
        )

    recorder = FrameRecorder(args.out)
    recorder.open()

    def on_status(state, **details):
        if state == "connected":
            print(f"connected to {args.target}; recording...", flush=True)
        elif state == "error":
            print(f"[{details.get('code')}] {details.get('details')}", file=sys.stderr)
            if details.get("hint"):
                print(f"hint: {details['hint']}", file=sys.stderr)

    client = TelemetryClient(
        target=args.target,
        passphrase=passphrase,
        on_frame=recorder.on_frame,
        on_status=on_status,
    )
    client.start()
    print(f"recording from {args.target} to {args.out} (Ctrl+C to stop)", flush=True)
    # Flush at least every second: a stop without Ctrl+C (closed terminal,
    # killed task) must not drop the tail buffered since the last hundred
    # frames (review item 37).
    last_flush = time.perf_counter()
    try:
        while True:
            time.sleep(0.5)
            if time.perf_counter() - last_flush >= 1.0:
                last_flush = time.perf_counter()
                recorder.flush()
    except KeyboardInterrupt:
        print("\nstopping...", flush=True)
    finally:
        client.stop()
        recorder.close()
        print(f"recorded {recorder.count} frames to {recorder.path}", flush=True)


if __name__ == "__main__":
    main()