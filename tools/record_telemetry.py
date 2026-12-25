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

The passphrase is resolved in this order: --passphrase, the
SCDASH_PASSPHRASE environment variable, the USER.cfg of the install in use
(picked from game.installs in the configuration), then its game profile, so
recording during a live window needs no copy-paste of the secret (review
item 39). --profile-path reads that profile alone. The value is never
printed.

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

from helpers.core.game_cfg import cfg_passphrase  # noqa: E402
from helpers.core.game_env import GameEnvironment  # noqa: E402
from helpers.core.game_profile import read_passphrase  # noqa: E402
from helpers.core.telemetry_client import DEFAULT_TARGET, TelemetryClient  # noqa: E402

PASSPHRASE_ENV = "SCDASH_PASSPHRASE"


def resolve_passphrase(cli_passphrase, env_name, profile_path, install=None):
    """--passphrase, then the env var, then the install's USER.cfg, then the
    game profile; never logged."""
    return (cli_passphrase or os.environ.get(env_name)
            or (cfg_passphrase(install) if install else None)
            or (read_passphrase(profile_path) if profile_path else None))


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
        help=f"telemetry passphrase (default: {PASSPHRASE_ENV}, then the game's USER.cfg, then its profile)",
    )
    parser.add_argument(
        "--profile-path",
        default=None,
        help="game profile XML holding GameTelemetryPassphrase "
             "(default: the profile of the install in use)",
    )
    args = parser.parse_args()

    profile_path, install = args.profile_path, None
    if profile_path is None:
        env = GameEnvironment()
        active = env.active()
        if active:
            print(f"using the {active[0]} install ({active[1]})", flush=True)
            install = active[1]
        profile_path = env.profile_path()
    passphrase = resolve_passphrase(args.passphrase, PASSPHRASE_ENV, profile_path, install)
    if not passphrase:
        print(
            f"warning: no passphrase ({PASSPHRASE_ENV}, --passphrase, the game's "
            "USER.cfg or its profile); the game's service will answer UNAUTHENTICATED",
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
