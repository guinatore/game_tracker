import logging
import os
import threading
import webbrowser

import pystray
from PIL import Image, ImageDraw

from database.config import SERVER_PORT, data_dir, log_dir

logger = logging.getLogger(__name__)

RUNNING_COLOUR = (46, 160, 67)  # Green
PAUSED_COLOUR = (140, 140, 140)  # Grey
# NOTIFYICONDATAW.szTip is a WCHAR[128], terminator included: pystray raises
# on anything longer, which a deep data folder path could reach.
TOOLTIP_MAX_LENGTH = 127


def status_image(colour: tuple[int, int, int]) -> Image.Image:
    """A filled disc on a transparent background. Windows scales it to the tray size."""
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(image).ellipse((4, 4, 60, 60), fill=colour)
    return image


class TrayIcon:
    """
    Notification area icon: shows whether tracking runs, pauses and resumes it.

    Pausing only sets `paused`. The poll loop closes the open sessions itself on
    its next poll: menu actions run on the icon's thread, and the sqlite
    connection belongs to the poll loop's thread (sqlite3 refuses to use a
    connection from another thread).
    """

    def __init__(self, paused: threading.Event):
        self.paused = paused
        self._ready = threading.Event()
        self._icon = self.make_tray_icon()
        self._refresh()

    def make_tray_icon(self) -> pystray.Icon:
        # Texts are callables: pystray re-reads them every time it rebuilds the menu.
        return pystray.Icon(
            "game_tracker_poller",
            menu=pystray.Menu(
                pystray.MenuItem(
                    lambda item: f"{self._status()} - {data_dir()}", None, enabled=False
                ),
                # default: what a left click on the icon runs.
                pystray.MenuItem("Open dashboard", self.open_dashboard, default=True),
                pystray.MenuItem(
                    lambda item: "Resume" if self.paused.is_set() else "Pause",
                    self.toggle_pause,
                ),
                pystray.MenuItem("Open log", self.open_log),
            ),
        )

    def _status(self) -> str:
        return "Paused" if self.paused.is_set() else "Running"

    def _refresh(self):
        self._icon.icon = status_image(
            PAUSED_COLOUR if self.paused.is_set() else RUNNING_COLOUR
        )
        self._icon.title = f"Game Tracker: {self._status()}\n{data_dir()}"[
            :TOOLTIP_MAX_LENGTH
        ]

    def toggle_pause(self):
        if self.paused.is_set():
            self.paused.clear()
            logger.info("Tracking resumed from the tray icon")
        else:
            self.paused.set()
            logger.info("Tracking paused from the tray icon")
        self._refresh()

    def open_dashboard(self):
        # The startup server task's dashboard, whichever data folder this poller uses.
        webbrowser.open(f"http://localhost:{SERVER_PORT}")

    def open_log(self):
        # The default app for .log files, Notepad unless changed.
        os.startfile(os.path.join(log_dir(), "poller.log"))

    def start(self):
        """
        Show the icon from a thread of its own, and return once it is shown.

        Not pystray's run_detached(): its thread is not a daemon, so a missed
        stop() would keep a crashed poller's process alive, and the startup
        task's watchdog never relaunches a process that is still alive. Any
        thread works on Windows: the icon's hidden window gets its messages on
        the thread that created it. pystray's "main thread only" is for macOS.
        """
        self._thread = threading.Thread(
            target=self._icon.run, args=(self._on_ready,), name="tray", daemon=True
        )
        self._thread.start()
        # stop() is a no-op until the icon's loop runs: wait for it, so that a
        # crash right after start still removes the icon.
        if not self._ready.wait(timeout=10):
            logger.warning("Tray icon not shown after 10s, tracking goes on without it")

    def _on_ready(self, icon: pystray.Icon):
        # pystray runs this on a thread of its own, whose uncaught exceptions go
        # to stderr: lost under pythonw.
        try:
            icon.visible = True
            logger.info("Tray icon shown")
        except Exception:
            logger.exception("Could not show the tray icon")
        finally:
            self._ready.set()

    def stop(self):
        """
        Remove the icon. A process that exits without removing it leaves a
        ghost icon in the tray until the mouse hovers over it.
        """
        self._icon.stop()
        self._thread.join(timeout=5)
