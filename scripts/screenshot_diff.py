"""
Screenshot the frontend's pages on two running frontends and diff them pixel by pixel,
to check that a change looks the same (or what it changed), e.g. the dev frontend of
main on :5173 against a branch's on :5175.

    python scripts/screenshot_diff.py 5173 5175
    python scripts/screenshot_diff.py 5173 5175 dashboard --hover dashboard:420,700
    python scripts/screenshot_diff.py 5173 5175 dashboard --click dashboard:450,53

--click comes first: the period isn't in the URL, so a click on "7 days" (450,53 at
the default size) chooses it before the page's screenshots and hovers.

Drives a headless Edge (or Chrome) over the DevTools protocol, with websockets (from
uvicorn[standard]) and Pillow (requirements.txt). Prints, per page, how many pixels
differ and their bounding box, and saves both screenshots and the diff (differing
pixels in red over the second one) to --out: a temp folder by default, with the same
file names at each run, so a run replaces the previous one's.

Live data moves between the two screenshots: the running session's timer, today's
totals and last spans, the cat. Differences there are expected.
"""

import argparse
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

from PIL import Image, ImageChops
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
DEBUG_PORT = 9333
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


class Page(contextlib.ExitStack):
    """
    The tab Edge opens at start, driven over its DevTools websocket. A context manager.

    Not a new tab per page (/json/new): a run with 8 of them left one "Game Tracker"
    entry in Alt+Tab (2026-12-14). inspect.mjs also keeps to the start tab.
    """

    def __init__(self, width: int, height: int, verbose: bool):
        super().__init__()
        targets = json.load(
            urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/list")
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


def diff(first: Path, second: Path, out: Path) -> str:
    a, b = Image.open(first).convert("RGB"), Image.open(second).convert("RGB")
    if a.size != b.size:
        return f"sizes differ, {a.size} vs {b.size}"
    mask = (
        ImageChops.difference(a, b)
        .convert("L")
        .point(lambda value: 255 if value else 0)
    )
    changed = sum(1 for value in mask.get_flattened_data() if value)
    Image.composite(Image.new("RGB", b.size, (255, 0, 0)), b, mask).save(out)
    return f"{changed} pixels differ, box {mask.getbbox()}"


def _points_by_page(specs: list[str]) -> dict[str, list[tuple[int, int]]]:
    """["dashboard:420,700", ...] → {"dashboard": [(420, 700), ...]}, in order."""
    points: dict[str, list[tuple[int, int]]] = {}
    for spec in specs:
        page, point = spec.split(":")
        points.setdefault(page, []).append(tuple(map(int, point.split(","))))
    return points


@contextlib.contextmanager
def headless_browser(executable: str | None = None) -> Iterator[None]:
    """
    A headless Edge (or Chrome) on DEBUG_PORT, with a profile deleted at exit.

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
            f"--remote-debugging-port={DEBUG_PORT}",
            f"--user-data-dir={profile.name}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={
            key: value for key, value in os.environ.items() if key != "__COMPAT_LAYER"
        },
    )
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version")
                break
            except OSError:
                time.sleep(0.1)
        yield
    finally:
        with contextlib.suppress(OSError, WebSocketException):
            version = json.load(
                urllib.request.urlopen(f"http://127.0.0.1:{DEBUG_PORT}/json/version")
            )
            with connect(version["webSocketDebuggerUrl"]) as ws:
                ws.send(json.dumps({"id": 1, "method": "Browser.close"}))
        try:
            browser.wait(5)
        except subprocess.TimeoutExpired:
            browser.terminate()
            browser.wait(10)
        profile.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("first_port", type=int, help="Port of the reference frontend.")
    parser.add_argument(
        "second_port", type=int, help="Port of the frontend to compare."
    )
    parser.add_argument(
        "pages",
        nargs="*",
        default=list(PAGES),
        help=f"Among {', '.join(PAGES)}. Default: all.",
    )
    parser.add_argument(
        "--hover",
        action="append",
        default=[],
        metavar="PAGE:X,Y",
        help="Also screenshot PAGE with the mouse at X,Y (a tooltip). Repeatable.",
    )
    parser.add_argument(
        "--click",
        action="append",
        default=[],
        metavar="PAGE:X,Y",
        help="Click PAGE at X,Y before its screenshots (a period). Repeatable, in order.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(tempfile.gettempdir()) / "game-tracker-screenshots",
        help="Where the PNGs go. Default: a temp folder, overwritten at each run.",
    )
    parser.add_argument("--size", default="1400x1000", help="Viewport, WIDTHxHEIGHT.")
    parser.add_argument(
        "--browser", default=None, help="Edge or Chrome executable. Default: found."
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print each API request and its time.",
    )
    args = parser.parse_args()

    if unknown := set(args.pages) - set(PAGES):
        parser.error(
            f"unknown pages {sorted(unknown)}, choose among {', '.join(PAGES)}"
        )
    width, height = map(int, args.size.split("x"))
    hovers, clicks = _points_by_page(args.hover), _points_by_page(args.click)
    args.out.mkdir(parents=True, exist_ok=True)

    with headless_browser(args.browser):
        for name in args.pages:
            shots = [(name, None)] + [
                (f"{name}_hover{i + 1}", point)
                for i, point in enumerate(hovers.get(name, []))
            ]
            files: dict[str, list[Path]] = {shot: [] for shot, _ in shots}
            # The two frontends one after the other, page by page: as little live data
            # as possible moves in between.
            for label, port in (
                ("first", args.first_port),
                ("second", args.second_port),
            ):
                if args.verbose:
                    print(f"{name} on :{port}")
                with Page(width, height, args.verbose) as page:
                    page.open(f"http://localhost:{port}/{PAGES[name]}")
                    for point in clicks.get(name, []):
                        page.click(*point)
                    for shot, point in shots:
                        if point:
                            page.hover(*point)
                        file = args.out / f"{shot}_{label}.png"
                        page.screenshot(file)
                        files[shot].append(file)
            for shot, (first, second) in files.items():
                print(f"{shot}: {diff(first, second, args.out / f'{shot}_diff.png')}")
        print(f"Screenshots and diffs in {args.out}")


if __name__ == "__main__":
    main()
