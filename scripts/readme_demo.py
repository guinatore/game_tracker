"""
The README's demo: a GIF of clicks through the pages, in a headless browser, saved as
demo.gif in --out (each run replaces the last). About 30 s.

    python -m scripts.readme_demo
    python -m scripts.readme_demo --out docs\\images\\readme

Works on a copy of the installed DB, served by this process: the DB is only read. The
server serves frontend/dist: `npm run build` first. No poller runs on the copy: the apps
of OPEN_APPS are shown as open, whatever runs now (_open_apps()).

It isn't filmed in real time: each view is one screenshot, taken once the page has
settled and shown for as long as _click_through() says. The loading and the charts'
animations don't show. Headless Edge has no mouse pointer: it is drawn on the frames, not
in the page, where an open dropdown would cover it.
"""

import argparse
import base64
import io
import json
import os
import sqlite3
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from database.config import INSTALLED_DATA_DIR, data_dir, database_path
from database.snapshot import database_file
from poller.config import POLLING_INTERVAL_SECONDS
from poller.session_handler import datetime_to_naive_sqlite_ms
from poller.tracking import TrackingEvent
from scripts.headless_browser import PAGES, Page, launched_browser
from scripts.scenarios.tags import CENTRE, ESCAPE, PORT, ClickPage, served
from scripts.time_endpoints import migrated_copy

# The apps open on the Live page, by exe_name. The first one is in the foreground.
OPEN_APPS = [
    "hollow_knight.exe",
    "chrome.exe",
    "code.exe",
    "discord.exe",
    "steamwebhelper.exe",
    "riot client.exe",
    "sndvol.exe",
    "explorer.exe",
]

# The README is in British English: dates too, whatever the Windows locale.
LOCALE = "en-GB"
# The README's palette, stored as the Settings page does (usePalette.ts).
PALETTE = "viridis"
GIF_COLORS = 256  # The format's maximum
MOVE_FRAMES = 8
MOVE_FRAME_MS = 40
# Between the pointer's arrival and what the click shows.
BEFORE_CLICK_MS = 200
LIVE_SECONDS = 2
# The arrow's outline, from its tip, in pixels of the page.
POINTER = [(0, 0), (0, 20), (5, 16), (8, 23), (12, 21), (9, 14), (15, 14)]
POINTER_SIZE = (18, 26)
# Pillow's polygons have jagged edges: drawn larger, then reduced.
POINTER_OVERSAMPLING = 8


def _pointer_image() -> Image.Image:
    scale = POINTER_OVERSAMPLING
    width, height = POINTER_SIZE
    image = Image.new("RGBA", (width * scale, height * scale))
    # 1 px from the corner: room for the outline.
    outline = [((x + 1) * scale, (y + 1) * scale) for x, y in POINTER]
    ImageDraw.Draw(image).polygon(outline, "white", "black", width=scale)
    return image.resize(POINTER_SIZE, Image.Resampling.LANCZOS)


@contextmanager
def _open_apps() -> Iterator[None]:
    """
    Continue the last session of each app of OPEN_APPS as if it had never closed, in
    place of a poller: updated every second in a thread, with the tracking event set.
    The sessions' starts, active times and foreground intervals are the real ones, so
    Live agrees with the Timeline.
    """
    tracking = TrackingEvent(data_dir())
    tracking.set()
    stop = threading.Event()
    with closing(sqlite3.connect(database_path(), check_same_thread=False)) as db:
        sessions = []
        for exe_name in OPEN_APPS:
            session = db.execute(
                """
                select game_session.app_id, max(game_session.started_at)
                from game_session
                join app on app.id = game_session.app_id
                where app.exe_name = ?
                """,
                (exe_name,),
            ).fetchone()
            if session[0] is None:
                raise SystemExit(f"No session of {exe_name}: change OPEN_APPS")
            sessions.append(session)

        def update(seconds: int) -> None:
            now = datetime_to_naive_sqlite_ms(datetime.now())
            with db:
                db.executemany(
                    """
                    update game_session
                    set last_updated_at = :now,
                        is_foreground_window = :is_foreground,
                        is_idle = 0,
                        activity_duration_seconds =
                            activity_duration_seconds + :is_foreground * :seconds
                    where app_id = :app_id and started_at = :started_at
                    """,
                    [
                        {
                            "now": now,
                            "is_foreground": int(index == 0),
                            "seconds": seconds,
                            "app_id": app_id,
                            "started_at": started_at,
                        }
                        for index, (app_id, started_at) in enumerate(sessions)
                    ],
                )

        def keep_updating() -> None:
            while not stop.wait(POLLING_INTERVAL_SECONDS):
                update(POLLING_INTERVAL_SECONDS)

        update(0)
        thread = threading.Thread(target=keep_updating)
        thread.start()
        try:
            yield
        finally:
            stop.set()
            thread.join()


class FilmedPage(ClickPage):
    """A ClickPage that films its clicks and hovers, with the pointer moving to them."""

    def __init__(self, port: int, width: int, height: int):
        super().__init__(port, width, height, verbose=False)
        self.frames: list[Image.Image] = []
        self.durations_ms: list[int] = []
        self.pointer = (width // 2, height // 2)
        self.pointer_image = _pointer_image()

    def film(self, duration_ms: int) -> None:
        """Add the page as it is now, shown for this long."""
        self.__add_frame(self.__capture(), duration_ms)

    def click(self, x: int, y: int, settle: bool = True) -> None:
        self.__move_pointer(x, y)
        self.film(BEFORE_CLICK_MS)
        super().click(x, y, settle)

    def hover_on(self, selector: str) -> None:
        """Hover the centre of the first visible element matching the selector."""
        x, y = self.evaluate(
            CENTRE % {"selector": json.dumps(selector), "text": "null"}
        )
        self.__move_pointer(x, y)
        self.hover(x, y)

    def __capture(self) -> Image.Image:
        png = self.call("Page.captureScreenshot", format="png")["data"]
        return Image.open(io.BytesIO(base64.b64decode(png))).convert("RGB")

    def __move_pointer(self, x: float, y: float) -> None:
        page = self.__capture()
        start_x, start_y = self.pointer
        for step in range(1, MOVE_FRAMES + 1):
            progress = step / MOVE_FRAMES
            self.pointer = (
                round(start_x + (x - start_x) * progress),
                round(start_y + (y - start_y) * progress),
            )
            self.__add_frame(page.copy(), MOVE_FRAME_MS)
        # The page's own hover styles.
        self.hover(x, y)

    def __add_frame(self, image: Image.Image, duration_ms: int) -> None:
        image.paste(self.pointer_image, self.pointer, self.pointer_image)
        self.frames.append(image)
        self.durations_ms.append(duration_ms)


def _store_palette(page: Page) -> None:
    """Open the app with PALETTE, for this page and the next one."""
    page.open(f"http://localhost:{PORT}/")
    page.evaluate(
        f"localStorage.setItem('game-tracker.palette', {json.dumps(PALETTE)})"
    )
    # The app reads the palette once, at load. The next page only changes the URL's
    # hash, so the app isn't loaded again.
    page.call("Page.reload")
    page.settle()


def _click_through(page: FilmedPage) -> None:
    page.film(800)

    page.click_on("button", "7 days")
    page.settle()
    page.film(1000)

    page.click_on("button", "No grouping")
    page.settle()
    page.film(400)
    page.click_on(".dropdown:popover-open .dropdown__option", "Per Category")
    page.press(ESCAPE)  # A dropdown stays open after a pick.
    page.settle()
    page.film(1200)

    page.hover_on(".activity__chart canvas")
    page.film(1200)

    page.click_on("a", "Timeline")
    page.settle()
    page.film(1400)

    page.click_on("a", "Live")
    page.settle()
    for _ in range(LIVE_SECONDS):
        page.film(1000)
        time.sleep(1)


def _save_gif(page: FilmedPage, width: int, file: Path) -> None:
    height = round(page.height * width / page.width)
    frames = [
        frame.resize((width, height), Image.Resampling.LANCZOS) for frame in page.frames
    ]
    # One palette for all the frames, from all of them one above the other: with one
    # each, the same colour would change slightly from a frame to the next.
    all_frames = Image.new("RGB", (width, height * len(frames)))
    for index, frame in enumerate(frames):
        all_frames.paste(frame, (0, height * index))
    palette = all_frames.quantize(GIF_COLORS)
    # No dithering: its noise shows on flat colours, and compresses badly.
    first, *others = [
        frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames
    ]
    first.save(
        file,
        save_all=True,
        append_images=others,
        duration=page.durations_ms,
        loop=0,  # Forever
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--data-dir",
        default=INSTALLED_DATA_DIR,
        help="Data folder of the DB to copy. Default: %(default)s",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(tempfile.gettempdir()) / "game-tracker-readme-demo",
        help="Where demo.gif goes. Default: %(default)s",
    )
    parser.add_argument("--size", default="1280x1030", help="Viewport, WIDTHxHEIGHT.")
    parser.add_argument(
        "--width", type=int, default=1280, help="The GIF's width. Default: %(default)s"
    )
    args = parser.parse_args()
    width, height = map(int, args.size.split("x"))
    args.out.mkdir(parents=True, exist_ok=True)

    source = database_file(args.data_dir)
    if not os.path.exists(source):
        parser.error(f"no DB at {source}")

    with (
        migrated_copy(source),
        _open_apps(),
        served(),
        launched_browser(lang=LOCALE) as devtools_port,
    ):
        with Page(devtools_port, width, height, verbose=False) as page:
            _store_palette(page)
        with FilmedPage(devtools_port, width, height) as page:
            # Not open(): it makes the viewport as tall as the page, and a GIF's frames
            # have one size.
            url = f"http://localhost:{PORT}/{PAGES['dashboard']}"
            page.call("Page.navigate", url=url)
            page.settle()
            _click_through(page)
    file = args.out / "demo.gif"
    _save_gif(page, args.width, file)
    seconds = sum(page.durations_ms) / 1000
    print(f"{file}: {seconds:.1f} s, {file.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
