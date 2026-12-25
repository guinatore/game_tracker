"""
A headless Edge (or Chrome), driven over the DevTools protocol with websockets (from
uvicorn[standard]): launched_browser() starts and closes it, Page drives its start tab.
"""

import base64
import contextlib
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

# The router uses hash URLs (createWebHashHistory): /dashboard would show Live.
PAGES = {
    "live": "#/",
    "dashboard": "#/dashboard",
    "timeline": "#/timeline",
    "apps": "#/apps",
    "tags": "#/tags",
    "settings": "#/settings",
}
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
# The page is ready once no request has been in flight for this long, which also
# covers Chart.js's 1 s animation. The server events stream never ends: not counted.
QUIET_S = 1.5
TIMEOUT_S = 20


def find_browser() -> str:
    for path in BROWSERS:
        if Path(path).exists():
            return path
    for name in ("msedge", "chrome"):
        if found := shutil.which(name):
            return found
    raise SystemExit("No Edge or Chrome found: pass --browser.")


def _wait_for_devtools_port(profile: Path) -> int:
    """The port Edge took: the first line of the DevToolsActivePort file it writes."""
    deadline = time.monotonic() + TIMEOUT_S
    while time.monotonic() < deadline:
        # Not written yet, or not completely.
        with contextlib.suppress(OSError, IndexError, ValueError):
            return int((profile / "DevToolsActivePort").read_text().splitlines()[0])
        time.sleep(0.1)
    raise SystemExit(f"Edge did not open its DevTools port in {TIMEOUT_S}s.")


class Page(contextlib.ExitStack):
    """
    The tab Edge opens at start, driven over its DevTools websocket. A context manager.

    Not a new tab per page (/json/new): a run with 8 of them left one "Game Tracker"
    entry in Alt+Tab (2026-12-14). inspect.mjs also keeps to the start tab.
    """

    def __init__(self, port: int, width: int, height: int, verbose: bool):
        super().__init__()
        targets = json.load(
            urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list")
        )
        start_tab = next(target for target in targets if target["type"] == "page")
        self.ws = self.enter_context(
            connect(start_tab["webSocketDebuggerUrl"], max_size=None)
        )
        self.ids = itertools.count(1)
        self.width, self.height, self.verbose = width, height, verbose
        self.in_flight: dict[str, tuple[str, float]] = {}
        self.last_activity = time.monotonic()
        self.call("Page.enable")
        self.call("Network.enable")
        self.call(
            "Emulation.setDeviceMetricsOverride",
            width=width,
            height=height,
            deviceScaleFactor=1,
            mobile=False,
        )
        # Otherwise the tab can count as hidden, and usePolling skips refreshes.
        self.call("Emulation.setFocusEmulationEnabled", enabled=True)

    def call(self, method: str, **params) -> dict:
        message_id = next(self.ids)
        self.ws.send(json.dumps({"id": message_id, "method": method, "params": params}))
        while True:
            message = json.loads(self.ws.recv())
            if message.get("id") == message_id:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})
            self.on_event(message)

    def evaluate(self, expression: str):
        """The value of a JS expression in the page. Exits on a JS exception."""
        result = self.call(
            "Runtime.evaluate", expression=expression, returnByValue=True
        )
        if "exceptionDetails" in result:
            raise SystemExit(result["exceptionDetails"]["exception"]["description"])
        # No value when the expression is undefined.
        return result["result"].get("value")

    def on_event(self, message: dict) -> None:
        method, params = message.get("method"), message.get("params", {})
        now = time.monotonic()
        if (
            method == "Network.requestWillBeSent"
            and params.get("type") != "EventSource"
        ):
            self.in_flight[params["requestId"]] = (params["request"]["url"], now)
            self.last_activity = now
        elif method in ("Network.loadingFinished", "Network.loadingFailed"):
            if request := self.in_flight.pop(params["requestId"], None):
                self.last_activity = now
                if self.verbose and "/api/" in request[0]:
                    print(f"  {now - request[1]:.2f}s {request[0]}")

    def settle(self) -> None:
        """Wait until no request has been in flight for QUIET_S since the call."""
        # What the caller just started may not have sent its requests yet.
        self.last_activity = time.monotonic()
        deadline = time.monotonic() + TIMEOUT_S
        while time.monotonic() < deadline:
            if not self.in_flight and time.monotonic() - self.last_activity >= QUIET_S:
                return
            try:
                self.on_event(json.loads(self.ws.recv(timeout=0.1)))
            except TimeoutError:
                pass
        print(
            f"  still loading after {TIMEOUT_S}s: {[url for url, _ in self.in_flight.values()]}"
        )

    def open(self, url: str) -> None:
        self.call("Page.navigate", url=url)
        self.settle()
        self.__fit_to_page()

    def click(self, x: int, y: int, settle: bool = True) -> None:
        """Click at X,Y. With settle: wait for what it loads, fit the viewport again."""
        for event in ("mousePressed", "mouseReleased"):
            self.call(
                "Input.dispatchMouseEvent",
                type=event,
                x=x,
                y=y,
                button="left",
                clickCount=1,
            )
        if not settle:
            return
        self.settle()
        self.__fit_to_page()

    def __fit_to_page(self) -> None:
        """Make the viewport as tall as the page.

        Not captureBeyondViewport: it resizes the viewport during the capture, Chart.js
        redraws, and a hovered tooltip shows at its old place.
        """
        height = self.call("Page.getLayoutMetrics")["cssContentSize"]["height"]
        if height > self.height:
            self.call(
                "Emulation.setDeviceMetricsOverride",
                width=self.width,
                height=int(height),
                deviceScaleFactor=1,
                mobile=False,
            )
            time.sleep(1.5)  # Chart.js's resize, then its animation.

    def hover(self, x: int, y: int) -> None:
        self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        time.sleep(0.5)  # The tooltip's own animation.

    def screenshot(self, file: Path) -> None:
        file.write_bytes(
            base64.b64decode(self.call("Page.captureScreenshot", format="png")["data"])
        )


@contextlib.contextmanager
def launched_browser(
    executable: str | None = None, lang: str | None = None
) -> Iterator[int]:
    """
    A headless Edge (or Chrome), with a profile deleted at exit. Yields its DevTools
    port, a free one Edge takes. With lang ("en-GB"), the pages' locale, whatever
    Windows': DevTools' Emulation.setLocaleOverride changes nothing in headless Edge
    (2026-12-25).

    Closed with Browser.close, as frontend/scripts/inspect.mjs does: killed, it leaves
    an entry in Alt+Tab, titled "Game Tracker", with no window behind it, until
    Explorer restarts. terminate() is the fallback.
    """
    # Deleted at exit: Edge writes tens of MB of profile.
    profile = tempfile.TemporaryDirectory(prefix="game-tracker-edge-profile-")
    # Edge started with __COMPAT_LAYER set (VS Code has one, and passes it on) starts
    # itself again without it and exits: the wait below would then wait for a process
    # that has already exited, and delete the profile while Edge still holds it.
    browser = subprocess.Popen(
        [
            executable or find_browser(),
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            # Port 0: Edge takes a free port and writes it to DevToolsActivePort.
            "--remote-debugging-port=0",
            f"--user-data-dir={profile.name}",
            *([f"--lang={lang}"] if lang else []),
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={
            key: value for key, value in os.environ.items() if key != "__COMPAT_LAYER"
        },
    )
    port = None
    try:
        port = _wait_for_devtools_port(Path(profile.name))
        yield port
    finally:
        # None: Edge opened no DevTools port to send Browser.close to.
        if port is not None:
            with contextlib.suppress(OSError, WebSocketException):
                version = json.load(
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version")
                )
                with connect(version["webSocketDebuggerUrl"]) as ws:
                    ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
        try:
            browser.wait(5)
        except subprocess.TimeoutExpired:
            browser.terminate()
            browser.wait(10)
        profile.cleanup()
