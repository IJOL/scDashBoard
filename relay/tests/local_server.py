"""The relay on this PC, for its checks: wrangler's own server on a free port, with a store
of its own that goes when it stops. Not a check itself.

`npm install` in relay/ brings wrangler; WRANGLER_JS says where another one is. Whoever
starts it stops it, by its process id: other local servers have the same name.
"""

import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

RELAY = Path(__file__).resolve().parents[1]  # wrangler.jsonc, src/, node_modules/
KEY = "test-key"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class Server:
    """One running relay. `worker_vars` are more variables of the Worker, as numbers or text."""

    def __init__(self, **worker_vars):
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.folder = Path(tempfile.mkdtemp(prefix="relay-check-"))
        self.store = self.folder / "store"
        wrangler = os.environ.get("WRANGLER_JS") or str(RELAY / "node_modules" / "wrangler" / "bin" / "wrangler.js")
        command = [shutil.which("node") or "node", wrangler, "dev", "--port", str(self.port), "--ip", "127.0.0.1",
                   "--persist-to", str(self.store), "--show-interactive-dev-session=false", "--var", f"RELAY_KEY:{KEY}"]
        for name, value in worker_vars.items():
            command += ["--var", f"{name}:{value}"]
        self._command = command
        self._start()

    def _start(self):
        self._log = open(self.folder / "wrangler.log", "a", encoding="utf-8")
        self._process = subprocess.Popen(self._command, cwd=RELAY, stdout=self._log, stderr=subprocess.STDOUT,
                                         env=dict(os.environ, WRANGLER_SEND_METRICS="false", CI="1"))

    def ready(self, timeout: float = 60.0) -> bool:
        until = time.monotonic() + timeout
        while time.monotonic() < until and self._process.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=1):
                    time.sleep(1.5)  # it listens a moment before its worker answers
                    return True
            except OSError:
                time.sleep(0.3)
        return False

    def said(self, whole: bool = False) -> str:
        """What wrangler and the relay wrote: the last of it, for a check that fails, or all."""
        self._log.flush()
        text = (self.folder / "wrangler.log").read_text(encoding="utf-8", errors="replace")
        return text if whole else text[-1500:]

    def again(self) -> bool:
        """Stops it and starts it with what it had kept."""
        self._end()
        self._start()
        return self.ready()

    def _end(self) -> None:
        if self._process.poll() is None:
            if os.name == "nt":  # wrangler starts others: the whole tree of ours, and nothing else
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(self._process.pid)], capture_output=True)
            else:
                self._process.terminate()
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
        self._log.close()

    def stop(self) -> None:
        self._end()
        until = time.monotonic() + 5  # Windows lets go of the files of a program that ended a moment later
        while self.folder.exists() and time.monotonic() < until:
            shutil.rmtree(self.folder, ignore_errors=True)
            time.sleep(0.1)
