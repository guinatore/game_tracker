"""
The README's screenshots: three views of a running server, in a headless browser
(headless_browser.py), saved to --out with fixed names (each run replaces the last).

    python -m scripts.readme_screenshots 8790
    python -m scripts.readme_screenshots 8790 --out docs\\images\\readme

Screenshot a copy of a DB with real data, served on its own port, not the installed
server: the copy shows real apps and icons, and nothing clicked here writes to the real
DB. A poller runs on the copy too, or the Live page shows no session and the sidebar
"Not running". From the project root, in three terminals:

    python -m database.snapshot --to-dev   # the dev DB becomes a copy of the installed one
    python -m backend.server --port 8790   # serves frontend\\dist: npm run build first
    python -m poller --server-port 8790

"Per Category" picks the tag group named Category: rename it for another DB.
"""

import argparse
import json
import tempfile
from pathlib import Path

from scripts.headless_browser import PAGES, Page, launched_browser
from scripts.time_page import CLICK

# The file name of each screenshot: its page, then the buttons clicked, in order.
SHOTS = {
    "live": ("live", []),
    "dashboard-7-days-per-category": ("dashboard", ["7 days", "Per Category"]),
    "timeline": ("timeline", []),
}
# The README is in British English: dates too, whatever the Windows locale.
LOCALE = "en-GB"
# The README's palette, stored as the Settings page does (usePalette.ts).
PALETTE = "viridis"


def store_palette(page: Page, port: int) -> None:
    """Open the app with PALETTE, for this page and the next ones."""
    page.open(f"http://localhost:{port}/")
    page.evaluate(
        f"localStorage.setItem('game-tracker.palette', {json.dumps(PALETTE)})"
    )
    # The app reads the palette once, at load. The next pages only change the URL's
    # hash, so the app isn't loaded again.
    page.call("Page.reload")
    page.settle()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("port", type=int, help="Port of the server to screenshot.")
    parser.add_argument(
        "shots",
        nargs="*",
        default=list(SHOTS),
        help=f"Among {', '.join(SHOTS)}. Default: all.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(tempfile.gettempdir()) / "game-tracker-readme-screenshots",
        help="Where the PNGs go. Default: %(default)s",
    )
    # The Dashboard's height. The README's Timeline and Live are then cropped by hand,
    # 32 px below their last panel.
    parser.add_argument("--size", default="1280x1030", help="Viewport, WIDTHxHEIGHT.")
    args = parser.parse_args()

    if unknown := set(args.shots) - set(SHOTS):
        parser.error(
            f"unknown shots {sorted(unknown)}, choose among {', '.join(SHOTS)}"
        )
    width, height = map(int, args.size.split("x"))
    args.out.mkdir(parents=True, exist_ok=True)
    with launched_browser(lang=LOCALE) as devtools_port:
        with Page(devtools_port, width, height, verbose=False) as page:
            store_palette(page, args.port)
        for name in args.shots:
            page_name, clicks = SHOTS[name]
            with Page(devtools_port, width, height, verbose=False) as page:
                page.open(f"http://localhost:{args.port}/{PAGES[page_name]}")
                for text in clicks:
                    page.evaluate(CLICK % {"text": json.dumps(text)})
                    page.settle()
                page.screenshot(args.out / f"{name}.png")
    print(f"Screenshots in {args.out}")


if __name__ == "__main__":
    main()
