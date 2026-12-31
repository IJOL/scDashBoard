"""Edge with no window, driven from here: pages, their scripts, pictures of them and a finger.

    with Edge() as edge, edge.tab(390, 750, "es") as tab:
        tab.open("http://127.0.0.1:8800/")
        tab.run("document.title")
        tab.picture()  # a PNG

It is the one that Windows brings, spoken to by its own DevTools protocol, so nothing is installed. It has a folder of
its own, that goes when it ends: it never sees the pages, the cookies nor the settings of whoever uses this PC. Each tab
is apart from the others, with nothing kept from one to the next. Several threads may have a tab each.
"""

import base64
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from websockets.sync.client import connect

PLACES = [Path(os.environ.get(name) or ".") / "Microsoft" / "Edge" / "Application" / "msedge.exe" for name in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
FLAGS = ("--headless=new", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
         "--disable-background-networking", "--disable-component-update", "--disable-default-apps", "--disable-features=Translate,OptimizationHints,BackForwardCache,msEdgeFirstRunExperience",
         "--disable-gpu", "--disable-partial-raster", "--disable-checker-imaging", "--disable-lcd-text", "--force-device-scale-factor=1", "--force-color-profile=srgb",  # so that two pictures of the same are the same
         "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding")
START_S, ANSWER_S, COMING_S = 30.0, 60.0, 1.0


class Fault(RuntimeError):
    """What the browser, or a script of the page, says that went wrong."""


class Left(Fault):
    """The page went to another one before it answered."""


class _Line:
    """What is said to one of the browser's ends, and what it answers. `heard` has what it says by itself, and `coming` the
    files that it has asked for and are not here yet."""

    def __init__(self, address):
        self._socket = connect(address, max_size=None, open_timeout=START_S, compression=None)
        self._numbers, self._lock, self.heard, self.coming = itertools.count(1), threading.Lock(), [], set()

    def _hear(self, wait=ANSWER_S):
        said = json.loads(self._socket.recv(timeout=wait))
        what = said.get("method", "")
        if what == "Network.requestWillBeSent":
            self.coming.add(said["params"]["requestId"])
        elif what in ("Network.loadingFinished", "Network.loadingFailed"):
            self.coming.discard(said["params"]["requestId"])
        elif what and not what.startswith("Network."):
            self.heard.append(said)
        return said

    def ask(self, method, **what):
        with self._lock:
            number = next(self._numbers)
            self._socket.send(json.dumps({"id": number, "method": method, "params": what}))
            while True:
                said = self._hear()
                if said.get("id") == number:
                    if "error" in said:
                        words = f"{method}: {said['error'].get('message')}"
                        raise (Left if "navigated" in words else Fault)(words)
                    return said["result"]

    def wait(self, method):
        """Until it says that by itself."""
        with self._lock:
            while not any(one["method"] == method for one in self.heard):
                self._hear()

    def all_here(self) -> bool:
        """Until no file is on its way; False when there was none. One that a page left half way never ends: it is not waited for."""
        with self._lock:
            some = bool(self.coming)
            try:
                while self.coming:
                    self._hear(COMING_S)
            except TimeoutError:
                self.coming.clear()
            return some

    def close(self):
        self._socket.close()


class Edge:
    def __init__(self):
        exe = next((one for one in PLACES if one.is_file()), None)
        if exe is None:
            raise Fault("Edge is not on this PC")
        self._folder = Path(tempfile.mkdtemp(prefix="scdash-edge-"))
        self._process = subprocess.Popen([str(exe), *FLAGS, f"--user-data-dir={self._folder}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self._port, way = self._found()
            self._line = _Line(f"ws://127.0.0.1:{self._port}{way}")
            self.agent = self._line.ask("Browser.getVersion")["userAgent"].replace("HeadlessEdg", "Edg").replace("HeadlessChrome", "Chrome")
        except BaseException:
            self._end()
            raise

    def _found(self):
        """The port that it has taken, which it writes in its folder."""
        until = time.monotonic() + START_S
        while time.monotonic() < until:
            try:
                port, way = (self._folder / "DevToolsActivePort").read_text(encoding="ascii").split()
                return int(port), way
            except (OSError, ValueError):
                if self._process.poll() is not None:
                    raise Fault(f"Edge ended with {self._process.returncode}") from None
                time.sleep(.05)
        raise Fault("Edge does not start")

    def tab(self, width, height, language="en"):
        """A new page of that size, in a browser of that language ("en" or "es"), with nothing kept."""
        return Tab(self, width, height, language)

    def close(self):
        try:
            self._line.ask("Browser.close")
            self._line.close()
        except Exception:  # it goes in the middle of its answer
            pass
        self._end()

    def _end(self):
        try:
            self._process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait(timeout=10)
        for _ in range(20):  # Windows lets go of its files a little later
            shutil.rmtree(self._folder, ignore_errors=True)
            if not self._folder.exists():
                return
            time.sleep(.25)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


class Tab:
    def __init__(self, edge, width, height, language):
        self._edge = edge
        self._context = edge._line.ask("Target.createBrowserContext", disposeOnDetach=False)["browserContextId"]
        target = edge._line.ask("Target.createTarget", url="about:blank", browserContextId=self._context, newWindow=True, width=width, height=height)["targetId"]
        self._line = _Line(f"ws://127.0.0.1:{edge._port}/devtools/page/{target}")
        for part in ("Page", "Runtime", "Log", "Network"):
            self._line.ask(f"{part}.enable")
        tongue = {"en": "en-GB", "es": "es-ES"}[language]
        self.resize(width, height)
        self._line.ask("Emulation.setUserAgentOverride", userAgent=edge.agent, acceptLanguage=tongue)
        self._line.ask("Emulation.setLocaleOverride", locale=tongue)
        self._line.ask("Emulation.setTimezoneOverride", timezoneId="Europe/Madrid")
        self._line.ask("Emulation.setFocusEmulationEnabled", enabled=True)

    def resize(self, width, height):
        self.width, self.height = width, height
        self._line.ask("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=False)

    def before(self, script):
        """This runs in each page that is opened from now on, before the page's own scripts."""
        self._line.ask("Page.addScriptToEvaluateOnNewDocument", source=script)

    def open(self, address):
        self._line.heard.clear()
        self._line.coming.clear()
        where = self._line.ask("Page.navigate", url=address)
        if where.get("errorText"):
            raise Fault(f"{address}: {where['errorText']}")
        self._line.wait("Page.loadEventFired")

    def run(self, script):
        """What `script`, an expression, gives; or what its promise does."""
        said = self._line.ask("Runtime.evaluate", expression=script, awaitPromise=True, returnByValue=True, userGesture=False)
        if "exceptionDetails" in said:
            raise Fault(_words(said["exceptionDetails"]))
        return said["result"].get("value")

    def picture(self) -> bytes:
        """A PNG of what is seen, with all that its styles have asked for."""
        self.run("document.body && document.body.offsetWidth")
        while self._line.all_here():
            self.run("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        return base64.b64decode(self._line.ask("Page.captureScreenshot", format="png", optimizeForSpeed=True)["data"])

    def _mouse(self, kind, x, y, **more):
        self._line.ask("Input.dispatchMouseEvent", type=kind, x=x, y=y, **more)

    def down(self, x, y):
        self._mouse("mouseMoved", x, y)
        self._mouse("mousePressed", x, y, button="left", buttons=1, clickCount=1)

    def move(self, x, y):
        self._mouse("mouseMoved", x, y, button="left", buttons=1)

    def up(self, x, y):
        self._mouse("mouseReleased", x, y, button="left", clickCount=1)

    def write(self, text):
        """In the field that has the cursor."""
        self._line.ask("Input.insertText", text=text)

    def key(self, name):
        code = {"Enter": 13, "Escape": 27, "Backspace": 8}[name]
        for kind in ("keyDown", "keyUp"):
            self._line.ask("Input.dispatchKeyEvent", type=kind, key=name, code=name, windowsVirtualKeyCode=code, **({"text": "\r"} if name == "Enter" and kind == "keyDown" else {}))

    def slow(self, times):
        """As if the processor were so many times slower."""
        self._line.ask("Emulation.setCPUThrottlingRate", rate=times)

    @property
    def faults(self) -> list:
        """What the page has done wrong since it was opened: its errors, and the files that it did not get."""
        said = []
        for one in self._line.heard:
            what = one.get("params", {})
            if one.get("method") == "Runtime.exceptionThrown":
                said.append(_words(what["exceptionDetails"]))
            elif one.get("method") == "Runtime.consoleAPICalled" and what["type"] in ("error", "assert"):
                said.append(" ".join(str(part.get("value", part.get("description"))) for part in what["args"]))
            elif one.get("method") == "Log.entryAdded" and what["entry"]["level"] == "error":
                said.append(f"{what['entry']['text']} {what['entry'].get('url', '')}".strip())
        return said

    def close(self):
        self._line.close()
        self._edge._line.ask("Target.disposeBrowserContext", browserContextId=self._context)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def _words(details) -> str:
    thrown = details.get("exception", {})
    return thrown.get("description") or str(thrown.get("value", "")) or details.get("text", "")
